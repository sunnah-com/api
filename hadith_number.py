from werkzeug.exceptions import NotFound


def matches_hadith_number(stored, number):
    """Check if `number` is one part of a combined number like "6924, 6925" or "6924-6925"."""
    return any(part.strip() == number for separator in (",", "-") for part in stored.split(separator))


class HadithNumberQuery:
    """Match a hadith number exactly, else as one part of a combined number like "6924, 6925".

    The exact query runs first, as the route would run it anyway, so an exact
    hit costs no extra round trip. The combined-number fallback only runs when
    the exact query finds nothing.
    """

    def __init__(self, query, model, number):
        self.query = query
        self.model = model
        self.number = number

    def order_by(self, *criterion):
        return HadithNumberQuery(self.query.order_by(*criterion), self.model, self.number)

    @property
    def exact(self):
        return self.query.filter(self.model.hadithNumber == self.number)

    def combined(self):
        candidates = self.query.filter(self.model.hadithNumber.contains(self.number, autoescape=True))
        candidates = candidates.with_entities(self.model.arabicURN, self.model.hadithNumber)
        urns = [urn for urn, stored in candidates if matches_hadith_number(stored, self.number)]
        return self.query.filter(self.model.arabicURN.in_(urns))

    def first_or_404(self):
        row = self.exact.first()
        return row if row is not None else self.combined().first_or_404()

    def paginate(self, **kwargs):
        try:
            page = self.exact.paginate(**kwargs)
            if page.total:
                return page
        except NotFound:
            # An empty page past the first: only an out of range page if exact rows exist
            if self.exact.with_entities(self.model.arabicURN).first() is not None:
                raise

        return self.combined().paginate(**kwargs)
