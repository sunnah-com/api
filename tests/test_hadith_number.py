import unittest
from unittest.mock import patch

from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import event
from werkzeug.exceptions import NotFound

from hadith_number import HadithNumberQuery, matches_hadith_number


class TestMatchesHadithNumber(unittest.TestCase):
    """Regression test for sunnah-com/api#614.

    Some hadiths are stored under a combined number such as "6924, 6925",
    so looking up either number on its own must still find that hadith.
    """

    def test_comma_separated_parts(self):
        for number in ("6924", "6925"):
            self.assertTrue(matches_hadith_number("6924, 6925", number))
        self.assertTrue(matches_hadith_number("6924,6925,6926", "6926"))

    def test_dash_separated_parts(self):
        for number in ("6924", "6925"):
            self.assertTrue(matches_hadith_number("6924 - 6925", number))

    def test_mixed_separators(self):
        for number in ("1", "2", "3"):
            self.assertTrue(matches_hadith_number("1, 2-3", number))
            self.assertTrue(matches_hadith_number("1-2, 3", number))
        self.assertTrue(matches_hadith_number("7000-7001, 7002", "7000-7001"))
        self.assertTrue(matches_hadith_number("1, 2-3", "1, 2"))

    def test_exact_number(self):
        self.assertTrue(matches_hadith_number("6924", "6924"))

    def test_substring_is_not_a_match(self):
        for number in ("692", "924", "69246", ""):
            self.assertFalse(matches_hadith_number("6924, 6925", number))
        self.assertFalse(matches_hadith_number("16924", "6924"))


class TestHadithNumberQuery(unittest.TestCase):
    """Exact matches take precedence and cost no extra query."""

    @classmethod
    def setUpClass(cls):
        cls.app = Flask(__name__)
        cls.app.config.update(SQLALCHEMY_DATABASE_URI="sqlite://", SQLALCHEMY_TRACK_MODIFICATIONS=False)
        cls.db = db = SQLAlchemy(cls.app)

        class Hadith(db.Model):
            arabicURN = db.Column(db.Integer, primary_key=True)
            englishURN = db.Column(db.Integer)
            collection = db.Column(db.String)
            hadithNumber = db.Column(db.String)

        cls.Hadith = Hadith
        cls.ctx = cls.app.test_request_context()
        cls.ctx.push()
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

    @classmethod
    def tearDownClass(cls):
        cls.ctx.pop()

    def lookup(self, number, collection="bukhari"):
        query = self.Hadith.query.filter_by(collection=collection).order_by(self.Hadith.englishURN)
        return HadithNumberQuery(query, self.Hadith, number)

    def count_queries(self, fn):
        result, statements = self.record_queries(fn)
        return result, len(statements)

    def record_queries(self, fn):
        statements = []

        def record(conn, cursor, statement, *args):
            statements.append(statement)

        event.listen(self.db.engine, "before_cursor_execute", record)
        try:
            result = fn()
        finally:
            event.remove(self.db.engine, "before_cursor_execute", record)
        return result, statements

    def test_exact_hit_runs_a_single_query(self):
        row, queries = self.count_queries(lambda: self.lookup("6925").first_or_404())
        self.assertEqual(row.arabicURN, 2)
        self.assertEqual(queries, 1)

    def test_exact_hit_paginates_without_extra_queries(self):
        page, queries = self.count_queries(lambda: self.lookup("6925").paginate(page=1, per_page=50))
        self.assertEqual([h.arabicURN for h in page.items], [2])
        self.assertEqual(queries, 2)

    def test_exact_takes_precedence_over_combined(self):
        page = HadithNumberQuery(self.Hadith.query, self.Hadith, "6924").paginate(page=1, per_page=50)
        self.assertEqual([h.arabicURN for h in page.items], [6])

    def test_falls_back_to_combined_number(self):
        self.assertEqual(self.lookup("6924").first_or_404().arabicURN, 1)
        self.assertEqual(self.lookup("7001").first_or_404().arabicURN, 3)

    def test_falls_back_to_middle_of_mixed_combined_number(self):
        self.assertEqual(self.lookup("9002").first_or_404().arabicURN, 7)

    def test_fallback_scan_is_unordered(self):
        query = self.lookup("6924")
        row, statements = self.record_queries(query.first_or_404)
        self.assertEqual(row.arabicURN, 1)
        exact, candidates, result = statements
        self.assertIn("ORDER BY", exact)
        self.assertNotIn("ORDER BY", candidates)
        self.assertIn("ORDER BY", result)

    def test_out_of_range_probe_is_unordered(self):
        def paginate():
            with self.assertRaises(NotFound):
                self.lookup("6925").paginate(page=2, per_page=2)

        _, statements = self.record_queries(paginate)
        self.assertNotIn("ORDER BY", statements[-1])

    def test_fallback_respects_filters(self):
        self.assertEqual(self.lookup("6924", "muslim").first_or_404().arabicURN, 6)
        with self.assertRaises(NotFound):
            self.lookup("7000", "muslim").first_or_404()

    def test_number_is_matched_literally(self):
        self.assertEqual(self.lookup("1%").first_or_404().arabicURN, 4)
        with self.assertRaises(NotFound):
            self.lookup("1_").first_or_404()
        with self.assertRaises(NotFound):
            self.lookup("692").first_or_404()

    def test_fallback_paginates_past_the_first_page(self):
        page = self.lookup("8001").paginate(page=2, per_page=2)
        self.assertEqual([h.arabicURN for h in page.items], [12])
        self.assertEqual(page.total, 3)

    def test_out_of_range_exact_page_is_not_found(self):
        with self.assertRaises(NotFound):
            self.lookup("6925").paginate(page=2, per_page=2)
        with self.assertRaises(NotFound):
            self.lookup("8000").paginate(page=2, per_page=2)
        with self.assertRaises(NotFound):
            self.lookup("8001").paginate(page=3, per_page=2)

    def test_no_match_is_empty(self):
        page, queries = self.count_queries(lambda: self.lookup("9999").paginate(page=1, per_page=50))
        self.assertEqual((page.items, page.total), ([], 0))
        self.assertEqual(queries, 3)
        with self.assertRaises(NotFound):
            self.lookup("9999").paginate(page=2, per_page=50)

    def test_miss_skips_standalone_numbers(self):
        with patch("hadith_number.matches_hadith_number", wraps=matches_hadith_number) as match, self.assertRaises(NotFound):
            self.lookup("0").first_or_404()
        candidates = [call.args[0] for call in match.call_args_list]
        self.assertIn("7000-7001", candidates)
        self.assertNotIn("10", candidates)
