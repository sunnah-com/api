import unittest

from text_transform import cleanup_chapter_title, cleanup_en_chapter_title, cleanup_en_text, cleanup_text, fix_html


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
    def test_keeps_nested_content(self):
        for text in (
            "<p><i>it</i> tail</p>",
            "<div><p>text</p></div>",
            "<ul><li>a</li><li>b</li></ul>",
            "<blockquote><p>q</p></blockquote>",
        ):
            self.assertEqual(cleanup_text(text), text)

    def test_keeps_text_after_top_level_elements(self):
        for text in ("<p></p> tail", "<br/> tail"):
            self.assertEqual(cleanup_text(text), "tail", msg=text)
        self.assertEqual(cleanup_text("<p>a</p> tail"), "<p>a</p> tail")
        self.assertEqual(cleanup_text("<p>One</p><!-- note --> tail"), "<p>One</p> tail")
        self.assertEqual(cleanup_text("<p></p> a & b"), "a &amp; b")
        self.assertEqual(fix_html("<p></p> a & b"), " a &amp; b")

    def test_keeps_text_after_nested_elements(self):
        self.assertEqual(cleanup_text("<p> <br/>Text</p>"), "<p> <br/>Text</p>")
        self.assertEqual(cleanup_text("<p><span></span>Text</p>"), "<p><span/>Text</p>")

    def test_keeps_leading_text_and_inline_markup(self):
        text = "One & two <i>three</i> four"
        self.assertEqual(cleanup_text(text), "<p>One &amp; two <i>three</i> four</p>")
        self.assertEqual(cleanup_chapter_title(text), "One &amp; two <i>three</i> four")

    def test_separates_paragraphs_with_one_newline(self):
        text = "<p>One</p>\n<p><i>Two</i></p>"
        self.assertEqual(cleanup_text("<p>One</p><p><i>Two</i></p>"), text)
        self.assertEqual(cleanup_text(text), text)

    def test_drops_empty_elements_and_comments(self):
        for text in ("<p></p>", "<p>   </p>", "<p></p><div></div>", "<div><p></p></div>", "<p><!-- note --></p>", "<!-- note -->"):
            self.assertEqual(cleanup_text(text), "", msg=text)
        self.assertEqual(cleanup_text("<p>a</p><p></p>"), "<p>a</p>")

    def test_chapter_title_unwraps_a_single_paragraph(self):
        for title in ("<p>Title</p>", '<p class="title">Title</p>'):
            self.assertEqual(cleanup_chapter_title(title), "Title", msg=title)
        self.assertEqual(cleanup_chapter_title('<p class="title"><i>One</i> & two</p>'), "<i>One</i> &amp; two")

    def test_chapter_title_keeps_paragraphs_with_siblings(self):
        self.assertEqual(cleanup_chapter_title('<p class="a">One</p><p class="b">Two</p>'), '<p class="a">One</p>\n<p class="b">Two</p>')
        self.assertEqual(cleanup_chapter_title("<p>Title</p> tail"), "<p>Title</p> tail")
        self.assertEqual(cleanup_chapter_title("Prefix <p>Title</p>"), "<p>Prefix </p>\n<p>Title</p>")

    def test_chapter_title_keeps_nested_verse_link(self):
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
        for text in ("a & b", "a &amp; b"):
            self.assertEqual(fix_html(text), "<p>a &amp; b</p>", msg=text)


if __name__ == "__main__":
    unittest.main()
