import unittest

from text_transform import cleanup_text, cleanup_en_text, cleanup_chapter_title, cleanup_en_chapter_title, fix_html


class TestCleanupWhitespaceOnlyText(unittest.TestCase):
    """Bukhari chapters 89 and 96 contain whitespace-only fields (#158, #403)."""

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


class TestFixHtml(unittest.TestCase):
    def test_cleanup_text_keeps_elements_with_child_elements(self):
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
        self.assertEqual(cleanup_text("<p></p> tail"), "tail")
        self.assertEqual(cleanup_text("<br/> tail"), "tail")
        self.assertEqual(cleanup_text("<p></p> a & b"), "a &amp; b")
        self.assertEqual(fix_html("<p></p> a & b"), " a &amp; b")
        self.assertEqual(cleanup_text("<p>a</p> tail"), "<p>a</p> tail")
        self.assertEqual(cleanup_text("<p> <br/>Text</p>"), "<p> <br/>Text</p>")
        self.assertEqual(cleanup_text("<p><span></span>Text</p>"), "<p><span/>Text</p>")

    def test_cleanup_text_keeps_leading_text_and_inline_markup(self):
        self.assertEqual(cleanup_text("One & two <i>three</i> four"), "<p>One &amp; two <i>three</i> four</p>")
        self.assertEqual(cleanup_chapter_title("One & two <i>three</i> four"), "One &amp; two <i>three</i> four")

    def test_cleanup_text_preserves_paragraph_separators(self):
        text = "<p>One</p>\n<p><i>Two</i></p>"
        self.assertEqual(cleanup_text("<p>One</p><p><i>Two</i></p>"), text)
        self.assertEqual(cleanup_text(text), text)

    def test_cleanup_text_drops_wrappers_holding_only_empty_tags(self):
        self.assertEqual(cleanup_text("<div><p></p></div>"), "")
        self.assertEqual(cleanup_text("<p><!-- note --></p>"), "")
        self.assertEqual(cleanup_text("<!-- note -->"), "")
        self.assertEqual(cleanup_text("<p>One</p><!-- note --> tail"), "<p>One</p> tail")
        self.assertEqual(cleanup_text("<p>   </p>"), "")

    def test_cleanup_text_still_drops_genuinely_empty_elements(self):
        self.assertEqual(cleanup_text("<p></p>"), "")
        self.assertEqual(cleanup_text("<p></p><div></div>"), "")
        self.assertEqual(cleanup_text("<p>a</p><p></p>"), "<p>a</p>")

    def test_cleanup_chapter_title_removes_wrapper_with_attributes(self):
        self.assertEqual(cleanup_chapter_title("<p>Title</p>"), "Title")
        self.assertEqual(cleanup_chapter_title('<p class="title">Title</p>'), "Title")
        self.assertEqual(cleanup_chapter_title('<p class="title"><i>One</i> & two</p>'), "<i>One</i> &amp; two")

    def test_cleanup_chapter_title_keeps_paragraphs_with_siblings(self):
        self.assertEqual(cleanup_chapter_title('<p class="a">One</p><p class="b">Two</p>'), '<p class="a">One</p>\n<p class="b">Two</p>')
        self.assertEqual(cleanup_chapter_title("<p>Title</p> tail"), "<p>Title</p> tail")
        self.assertEqual(cleanup_chapter_title("Prefix <p>Title</p>"), "<p>Prefix </p>\n<p>Title</p>")

    def test_cleanup_chapter_title_keeps_nested_verse_link(self):
        title = '<a id="q79" name="q79" href="javascript:openquran(3,83,83)"><c_q79>Verse</c_q79></a> tail'
        self.assertEqual(cleanup_chapter_title(title), '<a href="https://quran.com/4/83-83">Verse</a> tail')

    def test_cleanup_text_none_and_empty_unaffected(self):
        self.assertIsNone(cleanup_text(None))
        self.assertEqual(cleanup_text(""), "")

    def test_cleanup_text_normal_html_still_works(self):
        self.assertEqual(cleanup_text("<p>Hello</p>"), "<p>Hello</p>")

    def test_plain_text_uses_body_and_title_formats(self):
        self.assertEqual(cleanup_text("باب الوضوء"), "<p>باب الوضوء</p>")
        self.assertEqual(cleanup_chapter_title("باب الوضوء"), "باب الوضوء")
        self.assertEqual(cleanup_chapter_title("Kitab al-Wudu"), "Kitab al-Wudu")
        self.assertEqual(fix_html("a & b"), "<p>a &amp; b</p>")
        self.assertEqual(fix_html("a &amp; b"), "<p>a &amp; b</p>")


if __name__ == "__main__":
    unittest.main()
