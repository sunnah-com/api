import re
import xml.sax.saxutils

import lxml
import lxml.html


def _has_text(elem):
    """Return whether an element holds any visible text of its own or below it."""
    if elem.text and elem.text.strip():
        return True
    return any(_has_text(child) for child in elem if isinstance(child.tag, str))


def fix_html(text, remove_wrapper=False):
    """Fix invalid html, remove unnecessary attribs, tags and whitespace"""
    text = text.strip()
    text = text.replace("\r", "")  # remove \r as lxml escapes it
    if not text:
        return ""
    doc = lxml.html.document_fromstring(text)

    anchors = doc.body.findall(".//a")
    for anchor in anchors:
        anchor.attrib.pop("id", None)
        anchor.attrib.pop("name", None)

    children = []
    for elem in doc.body:
        # Keep an element unless it is genuinely empty. Testing `elem.text` alone
        # dropped every element whose content starts with a child tag: a paragraph
        # such as <p><i>...</i> text</p> has no text of its own, and a <div> or
        # <ul> wrapper has none either, so their whole content was lost. The test
        # is recursive so that a wrapper holding only empty tags still counts as
        # empty, and a comment node is not content.
        if _has_text(elem):
            children.append(lxml.etree.tostring(elem, encoding="unicode"))
        elif elem.tail and elem.tail.strip():
            # The element renders nothing, but the text after it is content of its
            # own: <p></p> tail keeps its tail the same way <p>a</p> tail does.
            children.append(xml.sax.saxutils.escape(elem.tail))
    if not children:
        # A field with no markup at all is text, not an empty document: lxml puts it in
        # body as a text node, and dropping it blanked every plain-text field.
        return "" if len(doc.body) else text
    text = "\n".join(children)
    if remove_wrapper:
        # The wrapper can carry attributes, e.g. <p class="...">.
        text = re.sub(r"^<p(?:\s[^>]*)?>", "", text)
        text = re.sub(r"</p>$", "", text)
    text = re.sub(r"</?c_q\d+>", "", text)  # remove <c_q10> like tags
    return text


def standardize_terms(text):
    terms = [
        ("PBUH", "\ufdfa"),
        ("P.B.U.H.", "\ufdfa"),
        ("peace_be_upon_him", "\ufdfa"),
        ("(may peace be upon him)", "(\ufdfa)"),
        ("(saws)", "(\ufdfa)"),
        ("(SAW)", "(\ufdfa)"),
        ("(saw)", "(\ufdfa)"),
        ("he Apostle of Allah", "he Messenger of Allah"),
        ("he Apostle of Allaah", "he Messenger of Allah"),
        ("Allah's Apostle", "Allah's Messenger"),
        ("he Holy Prophet ", "he Prophet "),
    ]

    for old, new in terms:
        text = text.replace(old, new)

    text = re.sub(r"Allah\'s Messenger (?!\()", "Allah's Messenger (\ufdfa) ", text)
    text = re.sub(r"he Messenger of Allah (?!\()", "he Messenger of Allah (\ufdfa) ", text)
    text = re.sub(r"he Prophet (?!\()", "he Prophet (\ufdfa) ", text)

    return text


def fix_hyperlinks(text):
    """Converts links to ayah and hadith to quran.com and sunnah.com respectively"""
    text = text.replace('href="/', 'href="https://sunnah.com/')

    quran_links = re.findall(r"javascript:openquran\((.+?)\)", text)
    for link_match in quran_links:
        surah, begin, end = link_match.split(",")
        text = text.replace("javascript:openquran({})".format(link_match), "https://quran.com/{}/{}-{}".format(int(surah) + 1, begin, end))
    return text


def strip_shortcodes(text):
    return re.sub(r"""\[/?[a-z]+(?:\s+[a-z]+=(?:"[^"]*"|'[^']*'))*\]""", "", text)


def cleanup_text(text):
    if not text:
        return text
    text = re.sub(r"\n+", "\n", text)
    text = re.sub(r" +", " ", text)
    text = strip_shortcodes(text)
    text = fix_html(text)
    text = fix_hyperlinks(text)
    text = text.strip()
    return text


def cleanup_en_text(text):
    if not text:
        return text
    text = cleanup_text(text)
    text = standardize_terms(text)
    return text


def cleanup_chapter_title(text):
    if not text:
        return text
    text = re.sub(r"\n+", "\n", text)
    text = re.sub(r" +", " ", text)
    text = strip_shortcodes(text)
    text = fix_html(text, remove_wrapper=True)
    text = fix_hyperlinks(text)
    text = text.strip()
    return text


def cleanup_en_chapter_title(text):
    if not text:
        return text
    text = cleanup_chapter_title(text)
    text = standardize_terms(text)
    return text
