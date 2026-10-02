import functools
import math

from flask import abort, jsonify, request
from sqlalchemy import and_, func, or_
from werkzeug.exceptions import HTTPException

from app_setup import app
from hadith_number import matches_hadith_number
from models import Book, Chapter, Hadith, HadithCollection

# sunnah.com publishes these as standalone collections, but their hadiths are
# stored as books of `forty`, so every lookup must also match the book.
COLLECTION_ALIASES = {
    "nawawi40": ("forty", "1"),
    "qudsi40": ("forty", "2"),
    "shahwaliullah40": ("forty", "3"),
}


def resolve_collection(name):
    """Return the collection and book that store the hadiths of `name`."""
    name = name.lower()
    return COLLECTION_ALIASES.get(name, (name, None))


def serialize_as(name):
    """Use the public alias in place of the stored collection name."""
    name = (name or "").lower()
    return {"collection": name} if name in COLLECTION_ALIASES else {}


def alias_collection(name):
    """Build the collection resource of an alias from its book row."""
    collection, book_number = COLLECTION_ALIASES[name]
    book = Book.query.filter_by(collection=collection, status=4, ourBookID=book_number).first()

    if book is None:
        return None

    return {
        "name": name,
        "hasBooks": "no",
        "hasChapters": "no",
        "collection": [
            {"lang": "en", "title": book.englishBookName, "shortIntro": ""},
            {"lang": "ar", "title": book.arabicBookName, "shortIntro": ""},
        ],
        "totalHadith": book.totalNumber,
        "totalAvailableHadith": book.totalNumber,
    }


def resolve_book_collection(name, book_id):
    """Resolve `name`, rejecting a book that is not the alias's own."""
    collection, book_number = resolve_collection(name)

    if book_number is not None and book_id != book_number:
        abort(404)

    return collection


def ref_condition(collection, hadith_number):
    """Build the filter matching one `collection:hadithNumber` reference."""
    name, book_number = resolve_collection(collection)
    condition = and_(Hadith.collection == name, Hadith.hadithNumber == hadith_number)
    return condition if book_number is None else and_(condition, Hadith.bookNumber == book_number)


def ref_match(results, collection, hadith_number):
    """Find the hadith matching one reference, scoped to an alias's own book."""
    name, book_number = resolve_collection(collection)

    for h in results:
        if h.collection == name and h.hadithNumber == hadith_number and book_number in (None, h.bookNumber):
            return h

    return None


def filter_hadith_number(query, hadith_number):
    """Match `hadith_number` exactly, else as one part of a combined number like "6924, 6925"."""
    exact = query.filter(Hadith.hadithNumber == hadith_number)

    if exact.first() is not None:
        return exact

    candidates = query.filter(Hadith.hadithNumber.contains(hadith_number, autoescape=True)).with_entities(Hadith.arabicURN, Hadith.hadithNumber)
    urns = [urn for urn, stored in candidates if matches_hadith_number(stored, hadith_number)]
    return query.filter(Hadith.arabicURN.in_(urns))


@app.before_request
def verify_secret():
    if app.debug:
        return

    secret = request.headers.get("x-aws-secret")
    if secret is None:
        abort(401, "Missing 'x-aws-secret' header.")
    if secret != app.config["AWS_SECRET"]:
        abort(401, "Invalid 'x-aws-secret' header value.")


@app.errorhandler(HTTPException)
def jsonify_http_error(error):
    response = {"error": {"details": error.description, "code": error.code}}

    return jsonify(response), error.code


MAX_PARAM_ECHO_LEN = 50
MAX_OFFSET = 2**63 - 1


def _truncate_param(value):
    if len(value) > MAX_PARAM_ECHO_LEN:
        return value[:MAX_PARAM_ECHO_LEN] + "..."
    return value


def positive_int_param(name, default):
    raw = request.args.get(name)
    if raw is None:
        return default
    try:
        value = int(raw)
    except ValueError:
        abort(400, f"Invalid '{name}' query parameter: '{_truncate_param(raw)}' is not an integer.")
    if value < 1:
        abort(400, f"Invalid '{name}' query parameter: must be >= 1.")
    return value


def pagination_params():
    limit = min(positive_int_param("limit", 50), 100)
    page = positive_int_param("page", 1)
    if (page - 1) * limit > MAX_OFFSET:
        abort(400, "Invalid 'page' query parameter: offset exceeds the database limit.")
    return limit, page


def unpack_query(result):
    """Allow a route to return a query, or a (query, serialize kwargs) pair."""
    return result if isinstance(result, tuple) else (result, {})


def paginate_results(f):
    @functools.wraps(f)
    def decorated_function(*args, **kwargs):
        limit, page = pagination_params()
        query, opts = unpack_query(f(*args, **kwargs))
        queryset = query.paginate(page=page, per_page=limit)
        result = {
            "data": [x.serialize(**opts) for x in queryset.items],
            "total": queryset.total,
            "limit": queryset.per_page,
            "previous": queryset.prev_num,
            "next": queryset.next_num,
        }
        return jsonify(result)

    return decorated_function


def single_resource(f):
    @functools.wraps(f)
    def decorated_function(*args, **kwargs):
        query, opts = unpack_query(f(*args, **kwargs))
        result = query.first_or_404().serialize(**opts)
        return jsonify(result)

    return decorated_function


def paginate_items(items, limit, page):
    """Paginate a serialized list the way `paginate_results` paginates a query."""
    start = (page - 1) * limit
    window = items[start:][:limit]

    if not window and page != 1:
        abort(404)

    return jsonify(
        {
            "data": window,
            "total": len(items),
            "limit": limit,
            "previous": page - 1 if page > 1 else None,
            "next": page + 1 if start + limit < len(items) else None,
        }
    )


@app.route("/", methods=["GET"])
def home():
    return "<h1>Welcome to sunnah.com API.</h1>"


@app.route("/v1/collections", methods=["GET"])
def api_collections():
    limit, page = pagination_params()
    items = [x.serialize() for x in HadithCollection.query.order_by(HadithCollection.collectionID)]
    stored = {x["name"] for x in items}
    aliases = [alias_collection(name) for name in COLLECTION_ALIASES if name not in stored]
    return paginate_items(items + [x for x in aliases if x is not None], limit, page)


@app.route("/v1/collections/<string:name>", methods=["GET"])
def api_collection(name):
    name = name.lower()
    row = HadithCollection.query.filter_by(name=name).first()
    result = row.serialize() if row is not None else alias_collection(name) if name in COLLECTION_ALIASES else None

    if result is None:
        abort(404)

    return jsonify(result)


@app.route("/v1/collections/<string:name>/books", methods=["GET"])
@paginate_results
def api_collection_books(name):
    collection, book_number = resolve_collection(name)
    query = Book.query.filter_by(collection=collection, status=4).order_by(func.abs(Book.ourBookID))
    return query if book_number is None else query.filter_by(ourBookID=book_number)


@app.route("/v1/collections/<string:name>/books/<string:bookNumber>", methods=["GET"])
@single_resource
def api_collection_book(name, bookNumber):
    book_id = Book.get_id_from_number(bookNumber)
    collection = resolve_book_collection(name, book_id)
    return Book.query.filter_by(collection=collection, status=4, ourBookID=book_id)


@app.route("/v1/collections/<string:collection_name>/books/<string:bookNumber>/hadiths", methods=["GET"])
@paginate_results
def api_collection_book_hadiths(collection_name, bookNumber):
    collection = resolve_book_collection(collection_name, bookNumber)
    query = Hadith.query.filter_by(collection=collection, bookNumber=bookNumber).order_by(Hadith.englishURN)
    return query, serialize_as(collection_name)


@app.route("/v1/collections/<string:collection_name>/hadiths/<string:hadithNumber>", methods=["GET"])
@single_resource
def api_collection_hadith(collection_name, hadithNumber):
    collection, book_number = resolve_collection(collection_name)
    # `forty` numbers each of its books from 1, so order to keep the pick stable
    query = Hadith.query.filter_by(collection=collection).order_by(Hadith.englishURN)

    if book_number is not None:
        query = query.filter_by(bookNumber=book_number)

    return filter_hadith_number(query, hadithNumber), serialize_as(collection_name)


@app.route("/v1/collections/<string:collection_name>/books/<string:bookNumber>/chapters", methods=["GET"])
@paginate_results
def api_collection_book_chapters(collection_name, bookNumber):
    book_id = Book.get_id_from_number(bookNumber)
    collection = resolve_book_collection(collection_name, book_id)
    return Chapter.query.filter_by(collection=collection, arabicBookID=book_id).order_by(Chapter.babID)


@app.route("/v1/collections/<string:collection_name>/books/<string:bookNumber>/chapters/<float:chapterId>", methods=["GET"])
@single_resource
def api_collection_book_chapter(collection_name, bookNumber, chapterId):
    book_id = Book.get_id_from_number(bookNumber)
    collection = resolve_book_collection(collection_name, book_id)
    return Chapter.query.filter_by(collection=collection, arabicBookID=book_id, babID=chapterId)


@app.route("/v1/hadiths", methods=["GET"])
@paginate_results
def api_hadiths():
    query = Hadith.query

    # Apply filters based on query parameters
    collection = request.args.get("collection")
    if collection:
        name, book_number = resolve_collection(collection)
        query = query.filter_by(collection=name)
        if book_number is not None:
            query = query.filter_by(bookNumber=book_number)

    book_number = request.args.get("bookNumber")
    if book_number:
        query = query.filter_by(bookNumber=book_number)

    chapter_id = request.args.get("chapterId")
    if chapter_id is not None:
        try:
            parsed_chapter_id = float(chapter_id)
        except ValueError:
            abort(400, f"Invalid 'chapterId' query parameter: '{_truncate_param(chapter_id)}' is not a number.")
        if not math.isfinite(parsed_chapter_id):
            abort(400, f"Invalid 'chapterId' query parameter: '{_truncate_param(chapter_id)}' is not a finite number.")
        query = query.filter_by(babID=parsed_chapter_id)

    hadith_number = request.args.get("hadithNumber")
    if hadith_number:
        query = filter_hadith_number(query, hadith_number)

    # Order by URN for consistent results
    return query.order_by(Hadith.englishURN), serialize_as(collection)


@app.route("/v1/hadiths/<int:urn>", methods=["GET"])
@single_resource
def api_hadith(urn):
    return Hadith.query.filter(or_(Hadith.arabicURN == urn, Hadith.englishURN == urn))


MAX_BATCH_SIZE = 100


def parse_batch(param, example, label, parse):
    values = request.args.getlist(param)
    if len(values) != 1:
        abort(400, f"Query parameter '{param}' must be provided exactly once. Example: ?{param}={example}")

    items = {}
    invalid = []
    for part in values[0].split(","):
        part = part.strip()
        if not part:
            continue
        try:
            items[parse(part)] = None
        except ValueError:
            invalid.append(part)

    if invalid:
        abort(400, f"Invalid {label}(s): {', '.join(invalid)}")
    if not items:
        abort(400, f"Query parameter '{param}' is required. Example: ?{param}={example}")
    if len(items) > MAX_BATCH_SIZE:
        abort(400, f"Too many {label}s (max {MAX_BATCH_SIZE}).")

    return list(items)


def parse_ref(value):
    collection, hadith_number = (part.strip() for part in value.split(":", 1))
    if not collection or not hadith_number:
        raise ValueError
    return collection, hadith_number


@app.route("/v1/hadiths/urns", methods=["GET"])
def api_hadiths_by_urns():
    urns = parse_batch("urns", "305,306", "URN", int)
    results = Hadith.query.filter(or_(Hadith.englishURN.in_(urns), Hadith.arabicURN.in_(urns))).all()

    by_eng = {h.englishURN: h for h in results}
    by_ar = {h.arabicURN: h for h in results}

    data = []
    missing = []
    for u in urns:
        h = by_eng.get(u) or by_ar.get(u)
        if h is None:
            missing.append(u)
        else:
            data.append(h.serialize())

    return jsonify({"count": len(data), "missing": missing, "data": data})


@app.route("/v1/hadiths/refs", methods=["GET"])
def api_hadiths_by_refs():
    refs = parse_batch("refs", "bukhari:1,bukhari:2", "ref", parse_ref)
    results = Hadith.query.filter(or_(*[ref_condition(c, n) for c, n in refs])).order_by(Hadith.englishURN).all()

    data = []
    missing = []
    for collection, hadith_number in refs:
        h = ref_match(results, collection, hadith_number)
        if h is None:
            missing.append(f"{collection}:{hadith_number}")
        else:
            data.append(h.serialize(**serialize_as(collection)))

    return jsonify({"count": len(data), "missing": missing, "data": data})


@app.route("/v1/hadiths/random", methods=["GET"])
def api_hadiths_random():
    nawawi_collection, nawawi_book = COLLECTION_ALIASES["nawawi40"]
    pool = or_(
        Hadith.collection.in_(("shamail", "riyadussalihin", "adab")),
        and_(Hadith.collection == nawawi_collection, Hadith.bookNumber == nawawi_book),
    )
    choice = Hadith.query.with_entities(Hadith.arabicURN).filter(pool).order_by(func.rand()).limit(1).subquery()
    hadith = Hadith.query.join(choice, Hadith.arabicURN == choice.c.arabicURN).first_or_404()
    return jsonify(hadith.serialize(collection="nawawi40" if hadith.collection == nawawi_collection else None))


if __name__ == "__main__":
    app.run(host="0.0.0.0")
