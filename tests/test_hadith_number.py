from unittest.mock import patch

import pytest
from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import event
from werkzeug.exceptions import NotFound

from hadith_number import HadithNumberQuery, matches_hadith_number


@pytest.mark.parametrize("stored", ["6924, 6925", "6924 - 6925"])
@pytest.mark.parametrize("number", ["6924", "6925"])
def test_matches_either_part(stored, number):
    """Either number in a combined reference identifies the same hadith (#614)."""
    assert matches_hadith_number(stored, number)


@pytest.mark.parametrize("stored", ["1, 2-3", "1-2, 3"])
@pytest.mark.parametrize("number", ["1", "2", "3"])
def test_mixed_separators(stored, number):
    assert matches_hadith_number(stored, number)


@pytest.mark.parametrize(
    ("stored", "number"),
    [
        ("6924", "6924"),
        ("6924,6925,6926", "6926"),
        ("7000-7001, 7002", "7000-7001"),
        ("1, 2-3", "1, 2"),
    ],
)
def test_matches_complete_number(stored, number):
    assert matches_hadith_number(stored, number)


@pytest.mark.parametrize(
    ("stored", "number"),
    [
        ("6924, 6925", "692"),
        ("6924, 6925", "924"),
        ("6924, 6925", "69246"),
        ("6924, 6925", ""),
        ("16924", "6924"),
    ],
)
def test_substring_is_not_a_match(stored, number):
    assert not matches_hadith_number(stored, number)


@pytest.fixture(scope="module")
def hadith_model():
    app = Flask(__name__)
    app.config.update(SQLALCHEMY_DATABASE_URI="sqlite://", SQLALCHEMY_TRACK_MODIFICATIONS=False)
    db = SQLAlchemy(app)

    class Hadith(db.Model):
        arabicURN = db.Column(db.Integer, primary_key=True)
        englishURN = db.Column(db.Integer)
        collection = db.Column(db.String)
        hadithNumber = db.Column(db.String)

    with app.test_request_context():
        db.create_all()
        rows = [
            (1, "bukhari", "6924, 6925"),
            (2, "bukhari", "6925"),
            (3, "bukhari", "7000-7001"),
            (4, "bukhari", "1%"),
            (5, "bukhari", "10"),
            (6, "muslim", "6924"),
            (7, "bukhari", "9001, 9002-9003"),
            (8, "bukhari", "8000"),
        ]
        rows += [(10 + i, "bukhari", "8000, 8001") for i in range(3)]
        db.session.add_all([Hadith(arabicURN=urn, englishURN=urn, collection=c, hadithNumber=n) for urn, c, n in rows])
        db.session.commit()
        yield Hadith


@pytest.fixture
def lookup(hadith_model):
    def by_number(number, collection="bukhari"):
        query = hadith_model.query.filter_by(collection=collection).order_by(hadith_model.englishURN)
        return HadithNumberQuery(query, hadith_model, number)

    return by_number


@pytest.fixture
def statements(hadith_model):
    engine = hadith_model.query.session.get_bind()
    queries = []

    def record(conn, cursor, statement, *args):
        queries.append(statement)

    event.listen(engine, "before_cursor_execute", record)
    yield queries
    event.remove(engine, "before_cursor_execute", record)


def test_exact_hit_runs_a_single_query(lookup, statements):
    assert lookup("6925").first_or_404().arabicURN == 2
    assert len(statements) == 1


def test_exact_hit_paginates_without_extra_queries(lookup, statements):
    page = lookup("6925").paginate(page=1, per_page=50)
    assert [h.arabicURN for h in page.items] == [2]
    assert len(statements) == 2


def test_exact_takes_precedence_over_combined(hadith_model):
    page = HadithNumberQuery(hadith_model.query, hadith_model, "6924").paginate(page=1, per_page=50)
    assert [h.arabicURN for h in page.items] == [6]


@pytest.mark.parametrize(("number", "urn"), [("6924", 1), ("7001", 3), ("9002", 7)])
def test_falls_back_to_combined_number(lookup, number, urn):
    assert lookup(number).first_or_404().arabicURN == urn


def test_fallback_scan_is_unordered(lookup, statements):
    assert lookup("6924").first_or_404().arabicURN == 1
    exact, candidates, result = statements
    assert "ORDER BY" in exact
    assert "ORDER BY" not in candidates
    assert "ORDER BY" in result


def test_out_of_range_probe_is_unordered(lookup, statements):
    with pytest.raises(NotFound):
        lookup("6925").paginate(page=2, per_page=2)
    assert "ORDER BY" not in statements[-1]


def test_fallback_respects_filters(lookup):
    assert lookup("6924", "muslim").first_or_404().arabicURN == 6
    with pytest.raises(NotFound):
        lookup("7000", "muslim").first_or_404()


def test_number_is_matched_literally(lookup):
    assert lookup("1%").first_or_404().arabicURN == 4
    with pytest.raises(NotFound):
        lookup("1_").first_or_404()
    with pytest.raises(NotFound):
        lookup("692").first_or_404()


def test_fallback_paginates_past_the_first_page(lookup):
    page = lookup("8001").paginate(page=2, per_page=2)
    assert [h.arabicURN for h in page.items] == [12]
    assert page.total == 3


@pytest.mark.parametrize(("number", "page"), [("6925", 2), ("8000", 2), ("8001", 3)])
def test_out_of_range_page_is_not_found(lookup, number, page):
    with pytest.raises(NotFound):
        lookup(number).paginate(page=page, per_page=2)


def test_no_match_is_empty(lookup, statements):
    page = lookup("9999").paginate(page=1, per_page=50)
    assert (page.items, page.total) == ([], 0)
    assert len(statements) == 3
    with pytest.raises(NotFound):
        lookup("9999").paginate(page=2, per_page=50)


def test_miss_skips_standalone_numbers(lookup):
    with patch("hadith_number.matches_hadith_number", wraps=matches_hadith_number) as match, pytest.raises(NotFound):
        lookup("0").first_or_404()
    candidates = [call.args[0] for call in match.call_args_list]
    assert "7000-7001" in candidates
    assert "10" not in candidates
