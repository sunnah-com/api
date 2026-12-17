import unittest

from text_transform import cleanup_text, cleanup_en_text, cleanup_chapter_title, cleanup_en_chapter_title, fix_html


class TestCleanupWhitespaceOnlyText(unittest.TestCase):
    """Regression test for sunnah-com/api#158 / #403.

    Bukhari chapters 89 & 96 returned a 500 because some hadith/chapter
    text fields contain a non-empty, whitespace-only string (e.g. a
    single space). `fix_html` stripped it down to an empty string and
    passed it to `lxml.html.document_fromstring`, which raises
    `lxml.etree.ParserError: Document is empty` for empty input.
    """

    def test_cleanup_text_whitespace_only(self):
        for value in (" ", "\n", "\n \n", "   \n  "):
            self.assertEqual(cleanup_text(value), "")

    def test_cleanup_en_text_whitespace_only(self):
        for value in (" ", "\n", "\n \n"):
            self.assertEqual(cleanup_en_text(value), "")

    def test_cleanup_chapter_title_whitespace_only(self):
        for value in (" ", "\n"):
            self.assertEqual(cleanup_chapter_title(value), "")

    def test_cleanup_en_chapter_title_whitespace_only(self):
        for value in (" ", "\n"):
            self.assertEqual(cleanup_en_chapter_title(value), "")

    def test_cleanup_text_keeps_elements_with_child_elements(self):
        # A paragraph whose content starts with an inline tag has no text of its
        # own, and a wrapper element has none either. Both used to be dropped
        # entirely, losing the content inside them.
        self.assertEqual(cleanup_text("<p><i>it</i> tail</p>"), "<p><i>it</i> tail</p>")
        self.assertEqual(cleanup_text("<div><p>text</p></div>"), "<div><p>text</p></div>")
        self.assertEqual(
            cleanup_text("<ul><li>a</li><li>b</li></ul>"),
            "<ul><li>a</li><li>b</li></ul>",
        )
        self.assertEqual(
            cleanup_text("<blockquote><p>q</p></blockquote>"),
            "<blockquote><p>q</p></blockquote>",
        )

    def test_cleanup_text_keeps_tail_after_empty_element(self):
        # The element renders nothing, but the text after it is content of its own
        # and used to be dropped along with the element.
        self.assertEqual(cleanup_text("<p></p> tail"), "tail")
        self.assertEqual(cleanup_text("<br/> tail"), "tail")
        self.assertEqual(cleanup_text("<p></p> a & b"), "a &amp; b")
        self.assertEqual(fix_html("<p></p> a & b"), " a &amp; b")

    def test_cleanup_text_drops_wrappers_holding_only_empty_tags(self):
        self.assertEqual(cleanup_text("<div><p></p></div>"), "")
        self.assertEqual(cleanup_text("<p><!-- note --></p>"), "")
        self.assertEqual(cleanup_text("<p>   </p>"), "")

    def test_cleanup_text_still_drops_genuinely_empty_elements(self):
        self.assertEqual(cleanup_text("<p></p>"), "")
        self.assertEqual(cleanup_text("<p></p><div></div>"), "")
        self.assertEqual(cleanup_text("<p>a</p><p></p>"), "<p>a</p>")

    def test_cleanup_chapter_title_removes_wrapper_with_attributes(self):
        self.assertEqual(cleanup_chapter_title("<p>Title</p>"), "Title")
        self.assertEqual(cleanup_chapter_title('<p class="title">Title</p>'), "Title")

    def test_cleanup_text_none_and_empty_unaffected(self):
        self.assertIsNone(cleanup_text(None))
        self.assertEqual(cleanup_text(""), "")

    def test_cleanup_text_normal_html_still_works(self):
        self.assertEqual(cleanup_text("<p>Hello</p>"), "<p>Hello</p>")

    def test_cleanup_text_keeps_text_that_has_no_markup(self):
        # A field with no tags at all is still text. document_fromstring puts it in body as
        # a text node, and the element walk used to leave nothing behind.
        self.assertEqual(cleanup_text("باب الوضوء"), "باب الوضوء")
        self.assertEqual(cleanup_chapter_title("Kitab al-Wudu"), "Kitab al-Wudu")
        self.assertEqual(fix_html("a & b"), "a & b")


if __name__ == "__main__":
    unittest.main()
