import json
from typing import ClassVar

from flask_sqlalchemy import SQLAlchemy

from app_setup import app
from text_transform import cleanup_chapter_title, cleanup_en_chapter_title, cleanup_en_text, cleanup_text

db = SQLAlchemy(app)
db.reflect()

# sunnah.com publishes these as standalone collections, but their hadiths are
# stored as books of `forty`, so every lookup must also match the book.
COLLECTION_ALIASES = {
    "nawawi40": ("forty", "1"),
    "qudsi40": ("forty", "2"),
    "shahwaliullah40": ("forty", "3"),
}
# The books of `forty` each number their hadiths from 1, so a hadith is only
# found again from its public collection name.
PUBLIC_COLLECTION = {stored: name for name, stored in COLLECTION_ALIASES.items()}


class HadithCollection(db.Model):
    __tablename__ = "Collections"

    def serialize(self):
        return {
            "name": self.name,
            "hasBooks": self.hasbooks,
            "hasChapters": self.haschapters,
            "collection": [
                {"lang": "en", "title": self.englishTitle, "shortIntro": self.shortintro},
                {"lang": "ar", "title": self.arabicTitle, "shortIntro": getattr(self, "shortIntroArabic", None) or ""},
            ],
            "totalHadith": self.totalhadith,
            "totalAvailableHadith": self.numhadith,
        }


class Book(db.Model):
    __tablename__ = "BookData"

    id_number_map: ClassVar[dict[int, str]] = {-1: "introduction", -8: "8b", -35: "35b"}

    @staticmethod
    def get_number_from_id(book_id):
        # Logic for dealing with non-straightforward ourBookIDs
        book_number = Book.id_number_map.get(book_id, int(book_id))
        return str(book_number)

    @staticmethod
    def get_id_from_number(book_number):
        try:
            return str(int(book_number))
        except ValueError:
            number_id_map = {v: k for k, v in Book.id_number_map.items()}
            return str(number_id_map.get(book_number))

    def serialize(self):
        bookNumber = Book.get_number_from_id(self.ourBookID)
        return {
            "bookNumber": bookNumber,
            "book": [{"lang": "en", "name": self.englishBookName}, {"lang": "ar", "name": self.arabicBookName}],
            "hadithStartNumber": self.firstNumber,
            "hadithEndNumber": self.lastNumber,
            "numberOfHadith": self.totalNumber,
        }


class Chapter(db.Model):
    __tablename__ = "ChapterData"

    def serialize(self):
        bookNumber = Book.get_number_from_id(self.arabicBookID)
        return {
            "bookNumber": bookNumber,
            "chapterId": str(self.babID),
            "chapter": [
                {
                    "lang": "en",
                    "chapterNumber": str(self.englishBabNumber),
                    "chapterTitle": cleanup_en_chapter_title(self.englishBabName),
                    "intro": cleanup_en_text(self.englishIntro),
                    "ending": cleanup_en_text(self.englishEnding),
                },
                {
                    "lang": "ar",
                    "chapterNumber": str(self.arabicBabNumber),
                    "chapterTitle": cleanup_chapter_title(self.arabicBabName),
                    "intro": cleanup_text(self.arabicIntro),
                    "ending": cleanup_text(self.arabicEnding),
                },
            ],
        }


class CollectionGrades(db.Model):
    __table__ = HadithCollection.__table__
    __mapper_args__: ClassVar[dict[str, list[str]]] = {"include_properties": ["collectionID", "englishgrade1", "arabicgrade1"]}


class Hadith(db.Model):
    __tablename__ = "HadithTable"
    __mapper_args__: ClassVar[dict[str, list[str]]] = {"exclude_properties": ["ourHadithNumber", "last_updated", "xrefs"]}

    rel_collection = db.relationship(
        CollectionGrades,
        primaryjoin=lambda: db.foreign(Hadith.collection) == CollectionGrades.__table__.c.name,
        lazy="joined",
        viewonly=True,
    )

    def get_grade(self, field_name):
        grade_val = getattr(self, field_name)
        if not grade_val:
            return []

        # If the field has a json value, return it
        # Otherwise build same data structure from individual string fields
        try:
            vals = json.loads(grade_val)
            return [{k: x[k] for k in ("graded_by", "grade")} for x in vals]
        except ValueError:
            return [{"graded_by": getattr(self.rel_collection, field_name), "grade": grade_val}]

    def serialize(self, collection=None):
        grades = {"en": self.get_grade("englishgrade1"), "ar": self.get_grade("arabicgrade1")}

        return {
            "collection": collection or PUBLIC_COLLECTION.get((self.collection, self.bookNumber), self.collection),
            "bookNumber": self.bookNumber,
            "chapterId": str(self.babID),
            "hadithNumber": self.hadithNumber,
            "hadith": [
                {
                    "lang": "en",
                    "chapterNumber": self.englishBabNumber,
                    "chapterTitle": cleanup_en_chapter_title(self.englishBabName),
                    "urn": self.englishURN,
                    "body": cleanup_en_text(self.englishText),
                    "grades": grades["en"],
                },
                {
                    "lang": "ar",
                    "chapterNumber": self.arabicBabNumber,
                    "chapterTitle": cleanup_chapter_title(self.arabicBabName),
                    "urn": self.arabicURN,
                    "body": cleanup_text(self.arabicText),
                    "grades": grades["ar"],
                },
            ],
        }
