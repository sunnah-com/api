import re

from sqlalchemy import or_
from werkzeug.exceptions import NotFound

_SEPARATORS = re.compile(r"[,-]")


def matches_hadith_number(stored, number):
    """Check if `number` is one part of a combined number like "6924, 6925" or "6924-6925"."""
    # Preserve groups such as "2-3" in "1, 2-3" when the request includes a separator.
    if "-" in number:
        parts = stored.split(",")
    elif "," in number:
        parts = stored.split("-")
    else:
        parts = _SEPARATORS.split(stored)
    number = number.casefold()
    return any(part.strip().casefold() == number for part in parts)


class HadithNumberQuery:
    """Run the route's exact query first so exact matches cost no extra round trip."""

    def __init__(self, query, model, number):
        self.query = query
        self.model = model
        self.number = number
        self.exact = query.filter(model.hadithNumber == number)

    def combined(self):
        # A suffix such as the "c" in "596 b-c" cannot identify a hadith by itself.
        if not any(char.isdigit() for char in self.number):
            return None

        column = self.model.hadithNumber
        candidates = self.query.order_by(None).with_entities(self.model.arabicURN, column)
        candidates = candidates.filter(column.contains(self.number, autoescape=True), or_(column.contains(","), column.contains("-")))
        urns = [urn for urn, stored in candidates if matches_hadith_number(stored, self.number)]
        return self.query.filter(self.model.arabicURN.in_(urns)) if urns else None

    def first_or_404(self):
        row = self.exact.first()
        if row is not None:
            return row
        combined = self.combined()
        if combined is None:
            raise NotFound
        return combined.first_or_404()

    def paginate(self, **kwargs):
        # The total distinguishes an out-of-range page from an exact lookup with no matches.
        page = self.exact.paginate(error_out=False, **kwargs)
        if not page.total:
            combined = self.combined()
            if combined is not None:
                return combined.paginate(**kwargs)
        if not page.items and page.page != 1:
            raise NotFound
        return page
