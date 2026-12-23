import pytest

from text_transform import cleanup_chapter_title, cleanup_en_chapter_title, cleanup_en_text, cleanup_text, fix_html, fix_hyperlinks


@pytest.mark.parametrize("cleanup", [cleanup_text, cleanup_en_text, cleanup_chapter_title, cleanup_en_chapter_title])
@pytest.mark.parametrize("value", [" ", "\n", "\n \n", "   \n  "])
def test_cleanup_whitespace_only(cleanup, value):
    """Bukhari chapters 89 and 96 contain whitespace-only fields (#158, #403)."""
    assert cleanup(value) == ""


@pytest.mark.parametrize(
    "text",
    [
        "<p><i>it</i> tail</p>",
        "<div><p>text</p></div>",
        "<ul><li>a</li><li>b</li></ul>",
        "<blockquote><p>q</p></blockquote>",
    ],
)
def test_keeps_nested_content(text):
    assert cleanup_text(text) == text


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("<p></p> tail", "tail"),
        ("<br/> tail", "tail"),
        ("<p>a</p> tail", "<p>a</p> tail"),
        ("<p>One</p><!-- note --> tail", "<p>One</p> tail"),
        ("<p></p> a & b", "a &amp; b"),
    ],
)
def test_keeps_text_after_top_level_elements(text, expected):
    assert cleanup_text(text) == expected


def test_fix_html_preserves_leading_space_in_tail():
    assert fix_html("<p></p> a & b") == " a &amp; b"


def test_keeps_text_after_nested_elements():
    assert cleanup_text("<p> <br/>Text</p>") == "<p> <br/>Text</p>"
    assert cleanup_text("<p><span></span>Text</p>") == "<p><span/>Text</p>"


def test_keeps_leading_text_and_inline_markup():
    text = "One & two <i>three</i> four"
    assert cleanup_text(text) == "<p>One &amp; two <i>three</i> four</p>"
    assert cleanup_chapter_title(text) == "One &amp; two <i>three</i> four"


def test_separates_paragraphs_with_one_newline():
    text = "<p>One</p>\n<p><i>Two</i></p>"
    assert cleanup_text("<p>One</p><p><i>Two</i></p>") == text
    assert cleanup_text(text) == text


@pytest.mark.parametrize("text", ["<p></p>", "<p>   </p>", "<p></p><div></div>", "<div><p></p></div>", "<p><!-- note --></p>", "<!-- note -->"])
def test_drops_empty_elements_and_comments(text):
    assert cleanup_text(text) == ""


def test_drops_trailing_empty_paragraph():
    assert cleanup_text("<p>a</p><p></p>") == "<p>a</p>"


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("<p>Title</p>", "Title"),
        ('<p class="title">Title</p>', "Title"),
        ('<p class="title"><i>One</i> & two</p>', "<i>One</i> &amp; two"),
    ],
)
def test_chapter_title_unwraps_a_single_paragraph(title, expected):
    assert cleanup_chapter_title(title) == expected


def test_chapter_title_keeps_paragraphs_with_siblings():
    assert cleanup_chapter_title('<p class="a">One</p><p class="b">Two</p>') == '<p class="a">One</p>\n<p class="b">Two</p>'
    assert cleanup_chapter_title("<p>Title</p> tail") == "<p>Title</p> tail"
    assert cleanup_chapter_title("Prefix <p>Title</p>") == "<p>Prefix </p>\n<p>Title</p>"


def test_chapter_title_keeps_nested_verse_link():
    title = '<a id="q79" name="q79" href="javascript:openquran(3,83,83)"><c_q79>Verse</c_q79></a> tail'
    assert cleanup_chapter_title(title) == '<a href="https://quran.com/4/83-83">Verse</a> tail'


@pytest.mark.parametrize("text", [None, "", "<p>Hello</p>"])
def test_cleanup_text_unchanged(text):
    assert cleanup_text(text) == text


def test_plain_text_uses_body_and_title_formats():
    assert cleanup_text("باب الوضوء") == "<p>باب الوضوء</p>"
    assert cleanup_chapter_title("باب الوضوء") == "باب الوضوء"
    assert cleanup_chapter_title("Kitab al-Wudu") == "Kitab al-Wudu"


@pytest.mark.parametrize("text", ["a & b", "a &amp; b"])
def test_fix_html_escapes_ampersands_once(text):
    assert fix_html(text) == "<p>a &amp; b</p>"


def test_fix_hyperlinks_strips_spaces_around_openquran_args():
    html_link = '<a href="javascript:openquran(1, 255, 255)">Ayat al-Kursi</a>'
    assert fix_hyperlinks(html_link) == '<a href="https://quran.com/2/255-255">Ayat al-Kursi</a>'


def test_standardize_terms_adds_sallallahu_alayhi_wasallam_at_sentence_end():
    from text_transform import standardize_terms

    assert standardize_terms("...the Messenger of Allah.") == "...the Messenger of Allah (ﷺ)."
    assert standardize_terms("The Prophet said") == "The Prophet (ﷺ) said"
    assert standardize_terms("the Prophet (peace be upon him) said") == "the Prophet (peace be upon him) said"
