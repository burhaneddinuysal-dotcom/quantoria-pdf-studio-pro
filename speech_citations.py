"""Conservative sentence-final citation filtering for speech only."""
import re
import unicodedata

_YEAR = r"(?:18|19|20|21)\d{2}[a-z]?"
_REFERENCE = re.compile(
    rf"^(?P<names>.+?)(?:,\s*|\s+){_YEAR}"
    rf"(?:\s*,\s*{_YEAR})*"
    r"(?:\s*,\s*(?:pp?\.|ss?\.)\s*\d+(?:\s*[–—-]\s*\d+)?)?$")
_PARTICLES = {"et", "al", "vd", "ve", "and", "y", "e", "und",
              "de", "del", "della", "da", "dos", "das", "do",
              "van", "von", "der", "den", "la", "le", "du", "di"}
_GROUP = re.compile(r"\(([^()\[\]]{1,600})\)|\[([^()\[\]]{1,300})\]")
_NUMERIC = re.compile(r"\d{1,3}(?:\s*[–—-]\s*\d{1,3})?(?:\s*[,;]\s*\d{1,3}(?:\s*[–—-]\s*\d{1,3})?)*")
# A citation may sit just before or just after the sentence-ending mark.
_AFTER = re.compile(r"\s*[.!?。！？؟](?:[\"”’»])?(?=\s|$)")


def _author_year(value):
    for part in value.split(";"):
        match = _REFERENCE.fullmatch(" ".join(part.split()))
        if not match:
            return False
        names = match["names"].strip(" ,")
        if any(not (c.isalpha() or c.isspace() or c in ".,&'’‑-") for c in names):
            return False
        words = re.findall(r"[^\W\d_]+", names, re.UNICODE)
        if not words:
            return False
        has_name = False
        for word in words:
            if word.casefold() in _PARTICLES:
                continue
            # Case-less CJK names are valid; ordinary lowercase prose is not.
            caseless = all(unicodedata.category(c) == "Lo" for c in word)
            if not word[0].isupper() and not caseless:
                return False
            has_name = True
        if not has_name:
            return False
    return True


def omit_sentence_citations(text):
    """Keep prose, parentheses and numbers unless a final citation is identified."""
    edits = []
    for match in _GROUP.finditer(text):
        parenthetical, bracketed = match.groups()
        content = parenthetical if parenthetical is not None else bracketed
        before = text[:match.start()].rstrip()
        numbered = bracketed is not None and bool(_NUMERIC.fullmatch(content.strip()))
        if numbered and (not before or before[-1] in "=+−*/:" or re.search(
                r"(?:\b(?:eq|equation|fig|figure|table|tablo|şekil|denklem)\.?|\b[A-Za-z])$",
                before, re.IGNORECASE)):
            numbered = False
        is_reference = _author_year(content) or numbered
        if not is_reference:
            continue
        after = text[match.end():]
        final_before_period = bool(_AFTER.match(after))
        # After a period, require end, newline, or a capitalized next sentence.
        after_stripped = after.lstrip()
        final_after_period = (
            bool(before) and before[-1] in ".!?。！？؟" and
            (not after_stripped or after.startswith("\n") or
             after_stripped[0].isupper()))
        if not (final_before_period or final_after_period):
            continue
        left = match.start()
        while left > 0 and text[left - 1] in " \t":
            left -= 1
        right = match.end()
        if final_before_period:
            while right < len(text) and text[right] in " \t":
                right += 1
        if final_before_period and before and right < len(text) and before[-1] == text[right] and before[-1] in ".!?":
            right += 1
        edits.append((left, right))
    for left, right in reversed(edits):
        text = text[:left] + text[right:]
    return text
