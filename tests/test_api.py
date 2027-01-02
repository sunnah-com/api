import random
import sqlite3
import sys
from contextlib import closing
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from flask import Flask
from werkzeug.test import Client


@pytest.fixture(scope="module")
def db():
    # The models reflect the schema when main imports them.
    with closing(sqlite3.connect(":memory:", isolation_level=None)) as connection:
        connection.create_function("rand", 0, random.random)
        connection.executescript("""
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
        yield connection


@pytest.fixture(scope="module")
def api(db):
    app = Flask(__name__)
    app.config.update(
        TESTING=True,
        DEBUG=False,
        AWS_SECRET="test",
        SQLALCHEMY_DATABASE_URI="sqlite://",
        SQLALCHEMY_ENGINE_OPTIONS={"creator": lambda: db},
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
    )
    with patch.dict(sys.modules, app_setup=SimpleNamespace(app=app)):
        sys.modules.pop("main", None)
        sys.modules.pop("models", None)
        import main

    return main


@pytest.fixture
def client(api, db):
    db.executescript("""
        DELETE FROM HadithTable;
        INSERT INTO HadithTable (englishURN, collection, bookNumber, hadithNumber, englishgrade1) VALUES
            (10, 'bukhari', '1', '1', 'Sahih'),
            (1410010, 'forty', '2', '1', '');
    """)
    return Client(api.app)


@pytest.fixture
def get(client):
    def get_json(path, status=200):
        response = client.get("/v1/" + path, headers={"x-aws-secret": "test"})
        assert response.status_code == status
        return response.json

    return get_json


def add_nawawi(db):
    db.execute("INSERT INTO HadithTable (englishURN, collection, bookNumber, hadithNumber) VALUES (1400010, 'forty', '1', '1')")


@pytest.mark.parametrize(
    ("headers", "details"),
    [
        ({}, "Missing 'x-aws-secret' header."),
        ({"x-aws-secret": "wrong"}, "Invalid 'x-aws-secret' header value."),
    ],
)
def test_secret_errors(client, headers, details):
    response = client.get("/v1/hadiths?limit=bad", headers=headers)
    assert response.status_code == 401
    assert response.json == {"error": {"code": 401, "details": details}}


@pytest.mark.parametrize("path", ["collections", "hadiths"])
@pytest.mark.parametrize(("param", "value"), [("limit", "bad"), ("page", ""), ("limit", "0"), ("page", "-1"), ("page", str(10**18))])
def test_invalid_pagination(get, path, param, value):
    error = get(f"{path}?{param}={value}", 400)["error"]
    assert error["code"] == 400
    assert f"'{param}'" in error["details"]


@pytest.mark.parametrize("path", ["collections", "hadiths"])
def test_pagination_bounds(get, path):
    assert get(path)["limit"] == 50
    assert get(path + "?limit=101")["limit"] == 100
    page = get(path + "?limit=1&page=2")
    assert (len(page["data"]), page["previous"], page["next"]) == (1, 1, None)
    get(path + "?limit=1&page=3", 404)


@pytest.mark.parametrize("value", ["", "bad", "nan", "-inf", "1e400"])
def test_invalid_chapter_id(get, value):
    error = get(f"hadiths?chapterId={value}", 400)["error"]
    assert error["code"] == 400
    assert "'chapterId'" in error["details"]


def test_chapter_id_filter(get, db):
    db.execute("UPDATE HadithTable SET babID = 1.5 WHERE englishURN = 10")
    assert get("hadiths?chapterId=1.5")["data"] == [get("hadiths/10")]


def test_long_invalid_parameter(get):
    error = get("hadiths?limit=" + "x" * 100, 400)["error"]
    assert "'" + "x" * 50 + "...'" in error["details"]


def test_shamail_book_number_round_trip(get, db):
    db.execute("""
        INSERT INTO HadithTable (englishURN, collection, bookNumber, hadithNumber)
        VALUES (1800685, 'shamail', '8b', '368'), (1800688, 'shamail', '8b', '369')
    """)
    book = get("collections/shamail/books")["data"][0]
    path = f"collections/shamail/books/{book['bookNumber']}"
    assert get(path) == book
    page = get(path + "/hadiths")
    assert page["total"] == book["numberOfHadith"]
    assert [h["hadithNumber"] for h in page["data"]] == ["368", "369"]
    assert book["bookNumber"] == "8b"


def test_collection_introductions(get, api, monkeypatch):
    def check(arabic):
        listed = get("collections")["data"][0]
        assert listed == get("collections/Bukhari")
        assert {i["lang"]: i["shortIntro"] for i in listed["collection"]} == {"en": "English introduction", "ar": arabic}

    check("")
    for intro in (None, "مقدمة"):
        monkeypatch.setattr(api.HadithCollection, "shortIntroArabic", intro, raising=False)
        check(intro or "")


@pytest.mark.parametrize("number", ["6924", "6925"])
def test_combined_hadith_number(get, db, number):
    db.execute("INSERT INTO HadithTable (englishURN, collection, bookNumber, hadithNumber) VALUES (65140, 'bukhari', '88', '6924, 6925')")
    combined = get("collections/bukhari/hadiths/6924,%206925")
    assert get(f"collections/bukhari/hadiths/{number}") == combined
    assert get(f"hadiths?collection=bukhari&bookNumber=88&hadithNumber={number}")["data"] == [combined]
    assert get("hadiths?collection=bukhari&bookNumber=1&hadithNumber=6924")["total"] == 0


def test_combined_hadith_suffixes(get, db):
    db.execute("""
        INSERT INTO HadithTable (englishURN, collection, hadithNumber) VALUES
            (212420, 'muslim', '596 b-c'), (219240, 'muslim', '884 b, c'), (630500, 'tirmidhi', '2824, 2824b')
    """)
    get("collections/muslim/hadiths/c", 404)
    assert get("hadiths?hadithNumber=c")["total"] == 0
    assert get("collections/muslim/hadiths/596%20b")["hadithNumber"] == "596 b-c"
    assert get("collections/tirmidhi/hadiths/2824B")["hadithNumber"] == "2824, 2824b"


def test_mixed_case_references(get, db):
    add_nawawi(db)
    batch = get("hadiths/refs?refs=Bukhari:1,bukhari:1,Qudsi40:1,Unknown:1")
    assert batch["missing"] == ["Unknown:1"]
    bukhari = get("collections/Bukhari/hadiths/1")
    qudsi = get("collections/Qudsi40/hadiths/1")
    assert batch["data"] == [bukhari, bukhari, qudsi]
    assert bukhari["hadith"][0]["urn"] == 10
    assert (qudsi["collection"], qudsi["bookNumber"], qudsi["hadith"][0]["urn"]) == ("qudsi40", "2", 1410010)
    assert get("hadiths?collection=Qudsi40&hadithNumber=1")["data"] == [qudsi]


def test_random_only_includes_nawawi_from_forty(get, db):
    get("hadiths/random", 404)
    add_nawawi(db)
    assert get("hadiths/random")["collection"] == "nawawi40"


@pytest.mark.parametrize("name", ["shamail", "riyadussalihin", "adab"])
def test_random_default_pool(get, db, name):
    db.execute("INSERT INTO HadithTable (collection) VALUES (?)", (name,))
    assert get("hadiths/random")["collection"] == name


@pytest.mark.parametrize(
    ("name", "collection", "urn"),
    [("bukhari", "bukhari", 10), ("Bukhari", "bukhari", 10), ("nawawi40", "nawawi40", 1400010), ("Qudsi40", "qudsi40", 1410010)],
)
def test_random_from_collection(get, db, name, collection, urn):
    add_nawawi(db)
    for _ in range(10):
        hadith = get(f"hadiths/random?collection={name}")
        assert (hadith["collection"], hadith["hadith"][0]["urn"]) == (collection, urn)


def test_random_from_stored_collection(get, db):
    add_nawawi(db)
    for _ in range(10):
        assert get("hadiths/random?collection=forty")["collection"] == "forty"


@pytest.mark.parametrize("name", ["unknown", "adab", "shahwaliullah40"])
def test_random_from_collection_without_hadiths(get, db, name):
    add_nawawi(db)
    get(f"hadiths/random?collection={name}", 404)


def test_random_with_blank_collection_uses_default_pool(get, db):
    get("hadiths/random?collection=", 404)
    add_nawawi(db)
    assert get("hadiths/random?collection=")["collection"] == "nawawi40"


def test_random_loads_both_languages_and_grades_in_one_query(get, db):
    db.execute("""
        INSERT INTO HadithTable (collection, englishText, arabicText, englishgrade1, arabicgrade1)
        VALUES ('adab', 'Text', 'نص', 'Sahih', 'صحيح')
    """)
    statements = []
    db.set_trace_callback(statements.append)
    try:
        en, ar = get("hadiths/random")["hadith"]
    finally:
        db.set_trace_callback(None)
    assert len(statements) == 1
    assert (en["lang"], en["body"], en["grades"]) == ("en", "<p>Text</p>", [{"graded_by": "Al-Albani", "grade": "Sahih"}])
    assert (ar["lang"], ar["body"], ar["grades"]) == ("ar", "<p>نص</p>", [{"graded_by": "الألباني", "grade": "صحيح"}])
