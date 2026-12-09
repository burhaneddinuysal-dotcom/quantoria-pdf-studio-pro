"""Conservative multilingual speech preparation; no invented pronunciations."""
from dataclasses import dataclass
import re
import unicodedata


@dataclass(frozen=True)
class SpeechUnit:
    text: str
    pause_ms: int = 0


_ABBREVIATIONS = {
    "tr": {
        "dr", "prof", "doç", "yrd", "sn", "av", "vb", "vd", "bkz", "örn",
        "say", "mad", "md", "yy", "m.ö", "m.s", "tl", "kr", "km", "cm", "mm",
        "kg", "gr", "lt", "mah", "cad", "sok", "no", "apt", "kat", "tel",
        "fax", "şb", "tic", "ltd", "şti", "a.ş", "t.c", "alb", "bnb", "gen",
        "arş", "gör", "uzm", "okt",
    },
    "en": {"dr", "prof", "mr", "mrs", "ms", "sr", "jr", "st", "vs", "e.g", "i.e", "no", "etc", "fig", "vol"},
    "de": {"dr", "prof", "hr", "fr", "bzw", "usw", "z.b", "d.h", "u.a", "nr", "str", "ca", "vgl", "abs", "mio", "mrd"},
    "fr": {"dr", "pr", "prof", "m", "mme", "mlle", "p.ex", "etc", "fig", "env"},
    "es": {"dr", "dra", "sr", "sra", "srta", "prof", "ud", "uds", "p.ej", "etc", "núm", "pág"},
    "it": {"dr", "dott", "prof", "sig", "sig.ra", "ecc", "es", "n", "pag", "tel", "vs", "avv", "ing"},
    "pt": {"dr", "dra", "sr", "sra", "prof", "profa", "ex", "p.ex", "obs", "pág"},
    "ru": {"г", "гг", "др", "пр", "см", "стр", "рис", "т.д", "т.п", "т.е", "ул", "д", "кв", "млн", "млрд", "руб"},
    "ar": {"د", "أ", "م", "ص"},
    "zh": set(),
    "ja": set(),
    "ko": set(),
    "nl": {"dr", "prof", "dhr", "mevr", "bijv", "enz", "o.a", "d.w.z", "nr", "pag", "blz", "str"},
    "pl": {"dr", "prof", "mgr", "inż", "ul", "nr", "str", "np", "itd", "itp", "tzw", "ok", "tys", "mln"},
    "sv": {"dr", "prof", "t.ex", "osv", "bl.a", "dvs", "nr", "sid", "ca", "st", "kr"},
    "el": {"δρ", "καθ", "κ", "π.χ", "κ.λπ", "κ.ά", "σελ", "αρ", "τηλ", "εκατ"},
    "hi": {"डॉ", "प्रो", "श्री", "श्रीमती", "सुश्री", "ई", "पृ", "सं"},
    "uk": {"р", "рр", "др", "пр", "див", "стор", "рис", "т.д", "т.п", "тобто", "вул", "буд", "кв", "млн", "млрд", "грн"},
}
_LIGATURES = str.maketrans({"ﬁ": "fi", "ﬂ": "fl", "ﬀ": "ff", "ﬃ": "ffi", "ﬄ": "ffl", "ﬅ": "st", "ﬆ": "st"})
_ENDINGS = ".!?。！？؟।"
_CLOSING = "\"'”’»）)]」』"

# Line-end hyphenation pattern across Unicode scripts (joins broken line wraps cleanly).
_LINE_HYPHEN_RE = re.compile(r"([^\W\d_]+['’]?)[-‐‑][ \t]*\n+[ \t]*([^\W\d_]+)", re.UNICODE)
_RULE_LINE_RE = re.compile(r"(?m)^[ \t]*[-_=~*•·─━═]{4,}[ \t]*$")
_DOT_LEADER_RE = re.compile(r"[ \t]*\.{4,}[ \t]*")
_TIGHT_DASH_RE = re.compile(r"(?<=\w)[—–](?=\w)")
_LEADING_BULLET_RE = re.compile(r"^[•●◦▪▫►■□◆◇]+\s*")


def _join_hyphenated_line(match):
    left, right = match.group(1), match.group(2)
    if right[0].islower() or (left.isupper() and right.isupper() and len(left) >= 2 and len(right) >= 2):
        return left + right
    return match.group(0)


def _tr_lower(word: str) -> str:
    return word.replace("İ", "i").replace("I", "ı").lower()


def _looks_like_list_item(line: str) -> bool:
    return bool(re.match(r"^(?:[•●◦▪▫–—*-]\s|\d{1,3}[.)]\s|[a-zA-ZçğıöşüÇĞİÖŞÜ][.)]\s)", line))


def _merge_broken_paragraphs(paragraphs: list[str]) -> list[str]:
    """Rejoin paragraphs that are really mid-sentence line breaks from PDF layout.

    Many PDFs store each visual line as a separate text block, so get_text()
    returns double-newlines between every line.  We merge consecutive fragments
    when the previous fragment does NOT end with sentence-ending punctuation
    (or colon) and the next fragment is a continuation rather than a new list item
    or a line after a short heading.
    """
    if len(paragraphs) <= 1:
        return paragraphs
    merged: list[str] = [paragraphs[0]]
    for fragment in paragraphs[1:]:
        prev = merged[-1].rstrip()
        cur = fragment.lstrip()
        if not prev or not cur:
            merged.append(fragment)
            continue
        prev_end = prev[-1]
        cur_start = cur[0]
        ends_sentence = (
            prev_end in _ENDINGS + ":"
            or (prev_end in _CLOSING and len(prev) >= 2 and prev[-2] in _ENDINGS + ":")
        )
        lowercase_or_punct = (
            cur_start.islower()
            or cur_start.isdigit()
            or cur_start in ",;:–—-/([\"'"
            or unicodedata.category(cur_start) == "Lo"
        )
        wrapped_prose = (
            not _looks_like_list_item(prev)
            and not _looks_like_list_item(cur)
            and (len(prev) >= 24 or len(prev.split()) >= 4)
            and not prev.isupper()
        )
        if not ends_sentence and (lowercase_or_punct or wrapped_prose):
            merged[-1] = prev + " " + cur
        else:
            merged.append(fragment)
    return merged


def prepare_speech_text(text: str, language: str = "") -> str:
    # Normalize decomposed Unicode diacritics (e.g. c+\u0327 -> ç, I+\u0307 -> İ).
    text = unicodedata.normalize("NFC", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"\u00ad[ \t]*\n[ \t]*", "", text)
    text = text.replace("\u00ad", "").replace("\u200b", "").translate(_LIGATURES)
    # Join words split across line breaks with a hyphen (e.g. "bilgi-\nsayar", "Türkiye'-\nnin").
    text = _LINE_HYPHEN_RE.sub(_join_hyphenated_line, text)
    text = _RULE_LINE_RE.sub("", text)
    text = _DOT_LEADER_RE.sub(", ", text)
    text = _TIGHT_DASH_RE.sub(" — ", text)
    if language == "tr":
        text = text.replace("’", "'").replace("‘", "'")
    paragraphs = re.split(r"\n[ \t]*\n+", text)
    paragraphs = [" ".join(part.split()) for part in paragraphs if part.strip()]
    paragraphs = _merge_broken_paragraphs(paragraphs)
    paragraphs = [_LEADING_BULLET_RE.sub("", p).strip() for p in paragraphs]
    paragraphs = [p for p in paragraphs if p]
    return "\n\n".join(paragraphs)


def _is_end(text, index, language):
    mark = text[index]
    if mark != ".":
        return True
    if index and index + 1 < len(text) and text[index - 1].isdigit() and text[index + 1].isdigit():
        return False
    # Ordinal numbers followed by lowercase words (e.g. "1. madde", "1. Kapitel") are not stops.
    if language in {"tr", "de", "nl", "pl", "sv"} and index and text[index - 1].isdigit():
        rest = text[index + 1:].lstrip()
        if rest and rest[0].islower():
            return False
    # A dot inside an email, URL, dotted abbreviation or file name is not a stop.
    if index + 1 < len(text) and not text[index + 1].isspace() and text[index + 1] not in _CLOSING + _ENDINGS:
        return False
    prefix = text[:index]
    token = re.search(r"([^\W\d_][\w.]*)$", prefix, re.UNICODE)
    if token:
        word = token.group(1)
        lowered = _tr_lower(word) if language == "tr" else word.casefold()
        if lowered in _ABBREVIATIONS.get(language, set()):
            return False
        if len(word) == 1 and word.isalpha():
            return False
    return True


def speech_units(text, language, natural=True, limit=3000):
    text = prepare_speech_text(text, language=language)
    if not natural:
        rest = " ".join(text.split())
        plain = []
        while rest:
            cut = min(limit, len(rest))
            if cut < len(rest):
                boundary = rest.rfind(" ", 0, cut)
                if boundary > 0:
                    cut = boundary
            plain.append(SpeechUnit(rest[:cut].rstrip(), 0))
            rest = rest[cut:].lstrip()
        return plain
    output = []
    for paragraph in text.split("\n\n"):
        start = 0
        for index, char in enumerate(paragraph):
            if char not in _ENDINGS or not _is_end(paragraph, index, language):
                continue
            end = index + 1
            while end < len(paragraph) and paragraph[end] in _CLOSING + _ENDINGS:
                end += 1
            if index and paragraph[index - 1] in _ENDINGS:
                continue
            piece = paragraph[start:end].strip()
            if piece:
                pause = 240 if char in "!?؟？！" else 210
                output.append(SpeechUnit(piece, pause if natural else 0))
            start = end
        tail = paragraph[start:].strip()
        if tail:
            output.append(SpeechUnit(tail, 210 if natural else 0))
        if output and natural:
            output[-1] = SpeechUnit(output[-1].text, 420)
    # Bound engine input for very long sentences without modifying their contents.
    bounded = []
    for unit in output:
        rest = unit.text
        while len(rest) > limit:
            cut = rest.rfind(" ", 0, limit)
            cut = cut if cut > 0 else limit
            bounded.append(SpeechUnit(rest[:cut], 90 if natural else 0))
            rest = rest[cut:].lstrip()
        if rest:
            bounded.append(SpeechUnit(rest, unit.pause_ms))
    if bounded:
        bounded[-1] = SpeechUnit(bounded[-1].text, 0)
    return bounded
