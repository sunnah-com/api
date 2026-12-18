import re
from xml.sax.saxutils import escape

from lxml import etree, html


def fix_html(text, remove_wrapper=False):
    """Clean an HTML fragment and optionally unwrap a single paragraph."""
    text = text.strip().replace("\r", "")
    if not text:
        return ""
    # Keep the API's paragraph format across libxml2 versions.
    if not text.startswith("<"):
        text = "<p>" + text

    body = html.fragment_fromstring(text, create_parent="div")
    for anchor in body.iterfind(".//a"):
        anchor.attrib.pop("id", None)
        anchor.attrib.pop("name", None)

    for elem in list(body):
        if not isinstance(elem.tag, str) or not any(part.strip() for part in elem.itertext()):
            elem.drop_tree()  # Keep the text that follows the element.

    if remove_wrapper and len(body) == 1 and body[0].tag == "p" and not body.text and not body[0].tail:
        body = body[0]
    else:
        for elem in body:
            if not elem.tail and elem.getnext() is not None:
                elem.tail = "\n"

    text = escape(body.text or "") + "".join(etree.tostring(elem, encoding="unicode") for elem in body)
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
