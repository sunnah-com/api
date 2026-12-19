import random
import sqlite3
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from flask import Flask
from werkzeug.test import Client


class TestApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # The models reflect the schema when main imports them.
        cls.db = sqlite3.connect(":memory:", isolation_level=None)
        cls.addClassCleanup(cls.db.close)
        cls.db.create_function("rand", 0, random.random)
        cls.db.executescript("""
            CREATE TABLE Collections (
                collectionID INTEGER PRIMARY KEY, name TEXT, englishTitle TEXT, arabicTitle TEXT,
                hasbooks TEXT, haschapters TEXT, numhadith INTEGER, totalhadith INTEGER,
                shortintro TEXT, englishgrade1 TEXT, arabicgrade1 TEXT
            );
            CREATE TABLE BookData (
                collection TEXT, ourBookID INTEGER PRIMARY KEY, status INTEGER, englishBookName TEXT,
                arabicBookName TEXT, firstNumber INTEGER, lastNumber INTEGER, totalNumber INTEGER
            );
            CREATE TABLE ChapterData (babID INTEGER PRIMARY KEY);
            CREATE TABLE HadithTable (
                arabicURN INTEGER PRIMARY KEY, englishURN INTEGER, collection TEXT, bookNumber TEXT,
                hadithNumber TEXT, babID INTEGER, englishBabNumber TEXT, arabicBabNumber TEXT,
                englishBabName TEXT, arabicBabName TEXT, englishText TEXT, arabicText TEXT,
                englishgrade1 TEXT, arabicgrade1 TEXT
            );
            INSERT INTO Collections (name, shortintro) VALUES ('bukhari', 'English introduction');
            INSERT INTO Collections (name, englishgrade1, arabicgrade1) VALUES ('adab', 'Al-Albani', 'الألباني');
            INSERT INTO BookData (collection, ourBookID, status, firstNumber, lastNumber, totalNumber)
                VALUES ('shamail', -8, 4, 368, 369, 2);
        """)
        app = Flask(__name__)
        app.config.update(
            TESTING=True,
            DEBUG=False,
            AWS_SECRET="test",
            SQLALCHEMY_DATABASE_URI="sqlite://",
            SQLALCHEMY_ENGINE_OPTIONS={"creator": lambda: cls.db},
            SQLALCHEMY_TRACK_MODIFICATIONS=False,
        )
        with patch.dict(sys.modules, app_setup=SimpleNamespace(app=app)):
            sys.modules.pop("main", None)
            sys.modules.pop("models", None)
            from main import HadithCollection

        cls.collection = HadithCollection
        cls.client = Client(app)

    def setUp(self):
        self.db.executescript("""
            DELETE FROM HadithTable;
            INSERT INTO HadithTable (englishURN, collection, bookNumber, hadithNumber, englishgrade1) VALUES
                (10, 'bukhari', '1', '1', 'Sahih'),
                (1410010, 'forty', '2', '1', '');
        """)

    def get(self, path, status=200):
        response = self.client.get("/v1/" + path, headers={"x-aws-secret": "test"})
        self.assertEqual(response.status_code, status)
        return response.json

    def add_nawawi(self):
        self.db.execute("INSERT INTO HadithTable (englishURN, collection, bookNumber, hadithNumber) VALUES (1400010, 'forty', '1', '1')")

    def test_secret_errors(self):
        for headers, details in (({}, "Missing 'x-aws-secret' header."), ({"x-aws-secret": "wrong"}, "Invalid 'x-aws-secret' header value.")):
            with self.subTest(headers=headers):
                response = self.client.get("/v1/hadiths?limit=bad", headers=headers)
                self.assertEqual(response.status_code, 401)
                self.assertEqual(response.json, {"error": {"code": 401, "details": details}})

    def test_invalid_pagination(self):
        for path in ("collections", "hadiths"):
            for param, value in (("limit", "bad"), ("page", ""), ("limit", "0"), ("page", "-1"), ("page", str(10**18))):
                with self.subTest(path=path, param=param, value=value):
                    error = self.get(f"{path}?{param}={value}", 400)["error"]
                    self.assertEqual(error["code"], 400)
                    self.assertIn(f"'{param}'", error["details"])

    def test_pagination_bounds(self):
        for path in ("collections", "hadiths"):
            with self.subTest(path=path):
                self.assertEqual(self.get(path)["limit"], 50)
                self.assertEqual(self.get(path + "?limit=101")["limit"], 100)
                page = self.get(path + "?limit=1&page=2")
                self.assertEqual((len(page["data"]), page["previous"], page["next"]), (1, 1, None))
                self.get(path + "?limit=1&page=3", 404)

    def test_chapter_id_filter(self):
        for value in ("", "bad", "nan", "-inf", "1e400"):
            with self.subTest(value=value):
                error = self.get(f"hadiths?chapterId={value}", 400)["error"]
                self.assertEqual(error["code"], 400)
                self.assertIn("'chapterId'", error["details"])

        self.db.execute("UPDATE HadithTable SET babID = 1.5 WHERE englishURN = 10")
        self.assertEqual(self.get("hadiths?chapterId=1.5")["data"], [self.get("hadiths/10")])

    def test_long_invalid_parameter(self):
        error = self.get("hadiths?limit=" + "x" * 100, 400)["error"]
        self.assertIn("'" + "x" * 50 + "...'", error["details"])

    def test_shamail_book_number_round_trip(self):
        self.db.execute("""
            INSERT INTO HadithTable (englishURN, collection, bookNumber, hadithNumber)
            VALUES (1800685, 'shamail', '8b', '368'), (1800688, 'shamail', '8b', '369')
        """)
        book = self.get("collections/shamail/books")["data"][0]
        path = f"collections/shamail/books/{book['bookNumber']}"
        self.assertEqual(self.get(path), book)
        page = self.get(path + "/hadiths")
        self.assertEqual(page["total"], book["numberOfHadith"])
        self.assertEqual([h["hadithNumber"] for h in page["data"]], ["368", "369"])
        self.assertEqual(book["bookNumber"], "8b")

    def test_collection_introductions(self):
        def check(arabic):
            listed = self.get("collections")["data"][0]
            self.assertEqual(listed, self.get("collections/Bukhari"))
            self.assertEqual({i["lang"]: i["shortIntro"] for i in listed["collection"]}, {"en": "English introduction", "ar": arabic})

        check("")
        for intro in (None, "مقدمة"):
            with patch.object(self.collection, "shortIntroArabic", intro, create=True):
                check(intro or "")

    def test_combined_hadith_number(self):
        self.db.execute("INSERT INTO HadithTable (englishURN, collection, bookNumber, hadithNumber) VALUES (65140, 'bukhari', '88', '6924, 6925')")
        combined = self.get("collections/bukhari/hadiths/6924,%206925")
        for number in ("6924", "6925"):
            with self.subTest(number=number):
                self.assertEqual(self.get(f"collections/bukhari/hadiths/{number}"), combined)
                self.assertEqual(self.get(f"hadiths?collection=bukhari&bookNumber=88&hadithNumber={number}")["data"], [combined])
        self.assertEqual(self.get("hadiths?collection=bukhari&bookNumber=1&hadithNumber=6924")["total"], 0)

    def test_combined_hadith_suffixes(self):
        self.db.execute("""
            INSERT INTO HadithTable (englishURN, collection, hadithNumber) VALUES
                (212420, 'muslim', '596 b-c'), (219240, 'muslim', '884 b, c'), (630500, 'tirmidhi', '2824, 2824b')
        """)
        with self.subTest("bare suffix"):
            self.get("collections/muslim/hadiths/c", 404)
        with self.subTest("bare suffix filter"):
            self.assertEqual(self.get("hadiths?hadithNumber=c")["total"], 0)
        self.assertEqual(self.get("collections/muslim/hadiths/596%20b")["hadithNumber"], "596 b-c")
        self.assertEqual(self.get("collections/tirmidhi/hadiths/2824B")["hadithNumber"], "2824, 2824b")

    def test_mixed_case_references(self):
        self.add_nawawi()
        batch = self.get("hadiths/refs?refs=Bukhari:1,bukhari:1,Qudsi40:1,Unknown:1")
        self.assertEqual(batch["missing"], ["Unknown:1"])
        bukhari = self.get("collections/Bukhari/hadiths/1")
        qudsi = self.get("collections/Qudsi40/hadiths/1")
        self.assertEqual(batch["data"], [bukhari, bukhari, qudsi])
        self.assertEqual(bukhari["hadith"][0]["urn"], 10)
        self.assertEqual((qudsi["collection"], qudsi["bookNumber"], qudsi["hadith"][0]["urn"]), ("qudsi40", "2", 1410010))
        self.assertEqual(self.get("hadiths?collection=Qudsi40&hadithNumber=1")["data"], [qudsi])

    def test_random_only_includes_nawawi_from_forty(self):
        self.get("hadiths/random", 404)
        self.add_nawawi()
        self.assertEqual(self.get("hadiths/random")["collection"], "nawawi40")

    def test_random_loads_both_languages_and_grades_in_one_query(self):
        self.db.execute("""
            INSERT INTO HadithTable (collection, englishText, arabicText, englishgrade1, arabicgrade1)
            VALUES ('adab', 'Text', 'نص', 'Sahih', 'صحيح')
        """)
        statements = []
        self.db.set_trace_callback(statements.append)
        self.addCleanup(self.db.set_trace_callback, None)
        en, ar = self.get("hadiths/random")["hadith"]
        self.assertEqual(len(statements), 1)
        self.assertEqual((en["lang"], en["body"], en["grades"]), ("en", "<p>Text</p>", [{"graded_by": "Al-Albani", "grade": "Sahih"}]))
        self.assertEqual((ar["lang"], ar["body"], ar["grades"]), ("ar", "<p>نص</p>", [{"graded_by": "الألباني", "grade": "صحيح"}]))
