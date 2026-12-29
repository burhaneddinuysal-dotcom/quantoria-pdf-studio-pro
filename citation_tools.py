"""Reference metadata and one-click citations (APA 7, BibTeX, RIS) for the open article.

Pure Python on top of pypdf: metadata is read locally from the PDF information dictionary and the
first pages (DOI, year, title). Crossref enrichment is opt-in and only runs after explicit UI consent.
"""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from datetime import date
from html import escape
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

from smart_tools import find_dois

EDITABLE_FIELDS = ("title", "year", "journal", "volume", "issue", "pages", "doi", "url", "publisher")

_JUNK_TITLE_RE = re.compile(r"^(microsoft word\b|untitled|başlıksız|adsız|document\d*|slayt|powerpoint)|\.(docx?|pdf|tex|indd)$", re.I)
_HEADER_NOISE_RE = re.compile(r"(doi|https?://|www\.|@|©|copyright|issn|received|accepted|published|volume|vol\.|downloaded|journal of|dergisi|creative commons)", re.I)
_YEAR_RE = re.compile(r"(?<!\d)(19[5-9]\d|20[0-4]\d)(?!\d)")
_PARTICLES = {"van", "von", "de", "del", "della", "der", "den", "di", "da", "la", "le", "bin", "ibn", "al", "el", "ter", "ten", "dos", "du"}
_TR_FOLD = str.maketrans({"ç": "c", "Ç": "C", "ğ": "g", "Ğ": "G", "ı": "i", "İ": "I", "ö": "o", "Ö": "O", "ş": "s", "Ş": "S", "ü": "u", "Ü": "U"})
_TITLE_STOP = {"a", "an", "the", "of", "on", "in", "and", "for", "to", "bir", "ve", "ile", "icin", "uzerine", "ne"}
_ACADEMIC_TITLES_RE = re.compile(
    r"(?<!\w)(?:dr\.?\s*[öo][ğg]r\.?\s*[üu]yesi|yrd\.?\s*do[çc]\.?\s*dr\.?|yrd\.?\s*do[çc]\.?|"
    r"prof\.?\s*dr\.?|do[çc]\.?\s*dr\.?|ar[şs]\.?\s*g[öo]r\.?\s*dr\.?|ara[şs]\.?\s*g[öo]r\.?\s*dr\.?|"
    r"ar[şs]\.?\s*g[öo]r\.?|ara[şs]\.?\s*g[öo]r\.?|[öo][ğg]r\.?\s*g[öo]r\.?\s*dr\.?|[öo][ğg]r\.?\s*g[öo]r\.?|"
    r"assoc\.?\s*prof\.?|asst\.?\s*prof\.?|prof\.?|profes[öo]r|do[çc]\.?|do[çc]ent|"
    r"dr\.?|doktor|uzm\.?|ph\.?d\.?|m\.?d\.?|m\.?sc\.?)(?=\s|,|$)",
    re.IGNORECASE,
)
_AFFILIATION_NOISE_RE = re.compile(
    r"(?:üniversite|fakülte|bölüm|enstitü|merkez|hastane|bakanlı|müdürlü|dergi|abstract|özet|^öz\b|giriş|introduction|"
    r"university|department|faculty|institute|college|school|hospital|journal|doi|http|www\.|@|received|accepted)",
    re.IGNORECASE,
)
_JOURNAL_TR_RE = re.compile(
    r"^(.{5,110}?)[,\s]+(?:(19[5-9]\d|20[0-4]\d)[,\s]+)?"
    r"(?:cilt|vol\.?|volume)\s*(\d+)\s*[,;:\s]+(?:say[ıi]|no\.?|issue)\s*(\d+)"
    r"(?:\s*[,;:\s]+(?:ss?\.?\s*|pp?\.?\s*)?(\d{1,5}\s*[-–—]\s*\d{1,5}))?",
    re.IGNORECASE,
)
_JOURNAL_EN_RE = re.compile(
    r"^(.{5,110}?)[,\s]+(?:(19[5-9]\d|20[0-4]\d)[,\s]+)?"
    r"(\d{1,4})\s*\(\s*(\d{1,4})\s*\)\s*[,:\s]+(\d{1,5}\s*[-–—]\s*\d{1,5})",
    re.IGNORECASE,
)


# ---------------------------------------------------------------- names
def parse_author(name: str) -> dict | None:
    """Parse "Family, Given" or "Given Family" into {'family', 'given'}, stripping academic titles."""
    clean = re.sub(r"\S+@\S+|\d+|[\*\u2020\u2021\u00b9\u00b2\u00b3\u2070-\u2079]", " ", name or "")
    clean = _ACADEMIC_TITLES_RE.sub(" ", clean)
    clean = " ".join(clean.replace("\u00a0", " ").split()).strip(" ,;.")
    if not clean:
        return None
    if "," in clean:
        family, _, given = clean.partition(",")
        return {"family": family.strip(), "given": given.strip(" ,")}
    tokens = clean.split()
    if len(tokens) == 1:
        return {"family": tokens[0], "given": ""}
    idx = len(tokens) - 1
    while idx > 1 and tokens[idx - 1].casefold() in _PARTICLES:
        idx -= 1
    return {"family": " ".join(tokens[idx:]), "given": " ".join(tokens[:idx])}


def parse_authors(raw: str) -> list[dict]:
    """Split a PDF /Author string (';', 'and', 've', '&' separated, or comma-separated)."""
    text = (raw or "").replace("\n", ";").strip()
    if not text:
        return []
    parts = [p for p in re.split(r"\s*;\s*|\s+(?:and|ve|&)\s+|\s*&\s*", text) if p.strip()]
    if len(parts) == 1 and "," in parts[0]:
        pieces = [p.strip() for p in parts[0].split(",") if p.strip()]
        if len(pieces) == 2 and len(pieces[0].split()) == 1:
            parts = [parts[0]]  # "Family, Given"
        elif pieces and all(len(p.split()) >= 2 for p in pieces):
            parts = pieces      # "Given Family, Given Family"
        else:
            parts = [", ".join(pieces[:2])]
    result: list[dict] = []
    for part in parts:
        # "Family, Given, Family2, Given2" style leftovers are kept as one author.
        parsed = parse_author(part)
        if parsed and parsed["family"]:
            result.append(parsed)
    return result


def _initials(given: str) -> str:
    is_tr = any(ch in given for ch in "çğıöşüÇĞİÖŞÜ")
    out = []
    for token in given.replace(".", ". ").split():
        pieces = [p for p in token.split("-") if p]
        inits = []
        for p in pieces:
            first = p[0]
            cap = "İ" if (is_tr and first == "i") else first.upper()
            inits.append(f"{cap}.")
        initial = "-".join(inits)
        if initial:
            out.append(initial)
    return " ".join(out)


def _ascii_fold(text: str) -> str:
    folded = unicodedata.normalize("NFKD", text.translate(_TR_FOLD))
    return "".join(ch for ch in folded if not unicodedata.combining(ch))


# ---------------------------------------------------------------- extraction
def _clean_text(text: str) -> str:
    return " ".join(str(text or "").replace("\x00", " ").split())


def _pdf_year(raw) -> str:
    match = re.search(r"D:(\d{4})", str(raw or ""))
    return match.group(1) if match else ""


def _guess_title(page_text: str) -> str:
    lines = [_clean_text(l) for l in page_text.splitlines() if _clean_text(l)]
    for idx, line in enumerate(lines[:25]):
        if not (12 <= len(line) <= 220) or len(line.split()) < 3 or _HEADER_NOISE_RE.search(line):
            continue
        if re.fullmatch(r"[\d\W]+", line):
            continue
        title = line
        if idx + 1 < len(lines):
            nxt = lines[idx + 1]
            wrapped = (not re.search(r"[.?!]$", line)) and len(nxt) < 110 and not _HEADER_NOISE_RE.search(nxt) \
                and (nxt[:1].islower() or line.endswith((":", ",", "-")) or line.split()[-1].casefold() in _TITLE_STOP)
            if wrapped:
                title = f"{line} {nxt}"
        return title.rstrip(" .")
    return ""


def _guess_year(page_text: str) -> str:
    current = date.today().year + 1
    years = [y for y in _YEAR_RE.findall(page_text) if int(y) <= current]
    if not years:
        return ""
    ranked = sorted(set(years), key=lambda y: (-years.count(y), -int(y)))
    return ranked[0]


def _guess_journal_info(page_text: str) -> dict:
    """Extract journal name, volume, issue, pages, and year from a header line if present."""
    lines = [_clean_text(ln) for ln in (page_text or "").splitlines() if _clean_text(ln)]
    for line in lines[:12]:
        for pattern in (_JOURNAL_TR_RE, _JOURNAL_EN_RE):
            m = pattern.match(line)
            if not m:
                continue
            journal = m.group(1).strip(" ,;:-")
            if len(journal) < 5 or re.search(r"^(doi|http|www\.|abstract|özet)", journal, re.I):
                continue
            out = {
                "journal": journal,
                "volume": (m.group(3) or "").strip(),
                "issue": (m.group(4) or "").strip(),
                "pages": re.sub(r"\s*[-–—]\s*", "-", (m.group(5) or "").strip()),
            }
            if m.group(2):
                out["year"] = m.group(2).strip()
            return out
    return {}


def _guess_authors_from_page(page_text: str, title: str) -> list[dict]:
    """Conservative fallback extracting author lines immediately after title when /Author is absent."""
    lines = [_clean_text(ln) for ln in (page_text or "").splitlines() if _clean_text(ln)]
    if not lines:
        return []
    title_fold = (title or "").casefold()
    start_idx = 0
    if title_fold:
        for i, ln in enumerate(lines[:20]):
            if ln.casefold() in title_fold or title_fold.startswith(ln.casefold()[:20]):
                start_idx = i + 1
    candidates = lines[start_idx:start_idx + 4] if start_idx else lines[:8]
    for ln in candidates:
        if re.match(r"^(?:öz|özet|abstract|giriş|introduction|anahtar|keywords)\b", ln, re.I):
            break
        if _AFFILIATION_NOISE_RE.search(ln):
            continue
        has_title = bool(_ACADEMIC_TITLES_RE.search(ln))
        cleaned_ln = re.sub(r"[\*\u2020\u2021\u00b9\u00b2\u00b3\u2070-\u2079]", "", ln)
        parts = [p.strip() for p in re.split(r"\s*;\s*|\s*,\s*|\s+(?:and|ve|&)\s+", cleaned_ln) if p.strip()]
        if not parts:
            continue
        parsed = []
        valid = True
        for part in parts:
            au = parse_author(part)
            if not au or not au["family"] or not au["given"]:
                valid = False
                break
            words = (au["given"] + " " + au["family"]).split()
            if not (2 <= len(words) <= 4) or any(not w[:1].isupper() for w in words):
                valid = False
                break
            parsed.append(au)
        if valid and parsed and (has_title or len(parsed) >= 2):
            return parsed
    return []


_TR_FUNC_WORDS = frozenset({
    "ve", "bir", "bu", "için", "ile", "olan", "olarak", "göre", "çalışma", "özet",
    "öz", "bulgular", "sonuç", "sonuçlar", "yöntem", "amaç", "giriş", "kaynakça",
    "araştırma", "örneklem", "veriler", "değerlendirme", "türkiye", "tarih",
})
_EN_FUNC_WORDS = frozenset({
    "the", "and", "of", "with", "from", "this", "study", "abstract", "results",
    "method", "methods", "introduction", "references", "research", "data",
    "analysis", "conclusion", "between", "using", "were", "that", "for", "are",
})
_TR_UNIQUE_CHARS = frozenset("ğĞıİşŞ")
_TR_SHARED_CHARS = frozenset("çÇöÖüÜ")


def _detect_citation_lang(text: str) -> str:
    """Fast zero-dependency TR vs EN detector (avoids loading 18-language lingua models)."""
    sample = (text or "")[:3000]
    if not sample.strip():
        return "en"
    tr_score = sum(2 for ch in sample if ch in _TR_UNIQUE_CHARS)
    tr_score += sum(1 for ch in sample if ch in _TR_SHARED_CHARS)
    words = re.findall(r"[^\W\d_]{2,}", sample.casefold(), re.UNICODE)
    tr_score += sum(2 for w in words if w in _TR_FUNC_WORDS)
    en_score = sum(2 for w in words if w in _EN_FUNC_WORDS)
    return "tr" if (tr_score > en_score and tr_score >= 2) else "en"


def extract_reference_metadata(path: str, password: str | None = None, settings=None) -> dict:
    """Best-effort bibliographic metadata of a local PDF (+ saved user overrides)."""
    meta: dict = {"title": "", "authors": [], "year": "", "journal": "", "volume": "", "issue": "",
                  "pages": "", "doi": "", "url": "", "publisher": "", "lang": "en", "source": "pdf"}
    info: dict = {}
    texts: list[str] = []
    try:
        import fitz

        with fitz.open(str(path)) as doc:
            if doc.needs_pass:
                doc.authenticate(password or "")
            raw_info = doc.metadata or {}
            info = {
                "/Title": raw_info.get("title") or "",
                "/Author": raw_info.get("author") or "",
                "/CreationDate": raw_info.get("creationDate") or "",
            }
            for idx in range(min(3, len(doc))):
                try:
                    texts.append(doc[idx].get_text("text") or "")
                except Exception:
                    texts.append("")
    except Exception:
        from pypdf import PdfReader

        reader = PdfReader(str(path))
        try:
            if reader.is_encrypted:
                reader.decrypt(password or "")
            info = dict(reader.metadata or {})
            for page in list(reader.pages)[:3]:
                try:
                    texts.append(page.extract_text() or "")
                except Exception:
                    texts.append("")
        finally:
            if hasattr(reader, "close"):
                reader.close()

    raw_title = _clean_text(info.get("/Title", ""))
    stem = Path(path).stem
    if raw_title and not _JUNK_TITLE_RE.search(raw_title) and raw_title.casefold() != stem.casefold():
        meta["title"] = raw_title
    meta["authors"] = parse_authors(_clean_text(info.get("/Author", "")) if info.get("/Author") else "")
    first_page = texts[0] if texts else ""
    everything = "\n".join(texts) + "\n" + " ".join(str(v) for v in info.values() if v)
    dois = find_dois(everything)
    if dois:
        meta["doi"] = dois[0]
    if not meta["title"]:
        meta["title"] = _guess_title(first_page)
    j_info = _guess_journal_info(first_page)
    for k, v in j_info.items():
        if v and not meta.get(k):
            meta[k] = v
    if not meta["authors"]:
        meta["authors"] = _guess_authors_from_page(first_page, meta["title"])
    if not meta["year"]:
        meta["year"] = _guess_year(first_page) or _pdf_year(info.get("/CreationDate", ""))
    meta["lang"] = _detect_citation_lang(first_page[:3000])
    if settings is not None:
        apply_overrides(meta, load_overrides(settings, path))
    return meta


# ---------------------------------------------------------------- overrides
def _override_key(path: str) -> str:
    return "citation/" + hashlib.sha256(str(Path(path).resolve()).casefold().encode("utf-8")).hexdigest()


def load_overrides(settings, path: str) -> dict:
    try:
        value = json.loads(settings.value(_override_key(path), "{}"))
        return value if isinstance(value, dict) else {}
    except (TypeError, ValueError):
        return {}


def save_overrides(settings, path: str, meta: dict) -> None:
    data = {k: str(meta.get(k, "") or "") for k in EDITABLE_FIELDS}
    data["authors"] = [{"family": str(a.get("family", "")), "given": str(a.get("given", ""))}
                       for a in meta.get("authors", []) if a.get("family")]
    data["lang"] = "tr" if meta.get("lang") == "tr" else "en"
    settings.setValue(_override_key(path), json.dumps(data, ensure_ascii=False))
    settings.sync()


def apply_overrides(meta: dict, overrides: dict) -> dict:
    for key in EDITABLE_FIELDS:
        if key in overrides:
            meta[key] = str(overrides[key])
    if isinstance(overrides.get("authors"), list):
        meta["authors"] = [{"family": str(a.get("family", "")), "given": str(a.get("given", ""))}
                           for a in overrides["authors"] if isinstance(a, dict) and a.get("family")]
    if overrides.get("lang") in {"tr", "en"}:
        meta["lang"] = overrides["lang"]
    return meta


def authors_to_text(authors: list[dict]) -> str:
    return "\n".join(f"{a['family']}, {a['given']}".strip(", ") for a in authors)


def text_to_authors(text: str) -> list[dict]:
    result = []
    for line in (text or "").splitlines():
        parsed = parse_author(line)
        if parsed and parsed["family"]:
            result.append(parsed)
    return result


# ---------------------------------------------------------------- Crossref (opt-in)
def fetch_crossref_metadata(doi: str, timeout: int = 9) -> dict:
    if not re.fullmatch(r"10\.\d{4,9}/[^\s<>]+", doi or "", re.I):
        raise ValueError("Geçersiz DOI biçimi.")
    request = Request("https://api.crossref.org/works/" + quote(doi, safe=""),
                      headers={"User-Agent": "QuantoriaPDFStudio/1.4 (citation metadata)", "Accept": "application/json"})
    with urlopen(request, timeout=timeout) as response:
        data = json.load(response)["message"]
    date_parts = None
    for key in ("issued", "published-print", "published-online", "published"):
        parts = (data.get(key) or {}).get("date-parts")
        if parts and parts[0] and parts[0][0]:
            date_parts = parts[0]
            break
    return {
        "title": _clean_text((data.get("title") or [""])[0]),
        "authors": [{"family": a.get("family", ""), "given": a.get("given", "")}
                    for a in data.get("author", []) if a.get("family")],
        "journal": _clean_text((data.get("container-title") or [""])[0]),
        "volume": str(data.get("volume", "") or ""),
        "issue": str(data.get("issue", "") or ""),
        "pages": str(data.get("page", "") or ""),
        "year": str(date_parts[0]) if date_parts else "",
        "publisher": _clean_text(data.get("publisher", "")),
        "doi": data.get("DOI", doi),
        "url": data.get("URL", ""),
    }


def merge_crossref(meta: dict, crossref: dict) -> dict:
    merged = dict(meta)
    for key, value in crossref.items():
        if value:
            merged[key] = value
    merged["source"] = "crossref"
    return merged


# ---------------------------------------------------------------- formatting
def _link(meta: dict) -> str:
    doi = (meta.get("doi") or "").strip()
    if doi:
        return doi if doi.lower().startswith("http") else f"https://doi.org/{doi}"
    return (meta.get("url") or "").strip()


def _year(meta: dict) -> str:
    return (meta.get("year") or "").strip() or ("t.y." if meta.get("lang") == "tr" else "n.d.")


def _apa_name(author: dict) -> str:
    initials = _initials(author.get("given", ""))
    return f"{author['family']}, {initials}".strip(", ")


def _apa_authors(authors: list[dict]) -> str:
    names = [_apa_name(a) for a in authors]
    if not names:
        return ""
    if len(names) == 1:
        return names[0]
    if len(names) == 2:
        return f"{names[0]}, & {names[1]}"
    if len(names) <= 20:
        return ", ".join(names[:-1]) + f", & {names[-1]}"
    return ", ".join(names[:19]) + f", . . . {names[-1]}"


def _end(text: str) -> str:
    text = text.strip()
    return text if text.endswith((".", "?", "!")) else text + "."


def format_apa7(meta: dict, html: bool = False) -> str:
    """APA 7 reference entry. ``html=True`` adds italics for clipboard rich text."""
    def ital(value: str) -> str:
        return f"<i>{escape(value)}</i>" if html else value

    def plain(value: str) -> str:
        return escape(value) if html else value

    authors = _apa_authors(meta.get("authors", []))
    title = _clean_text(meta.get("title", "")) or ("Başlıksız belge" if meta.get("lang") == "tr" else "Untitled document")
    year = f"({_year(meta)})"
    journal = _clean_text(meta.get("journal", ""))
    pages = (meta.get("pages") or "").replace("--", "–").replace("-", "–")
    link = _link(meta)
    parts: list[str] = []
    if journal:
        head = f"{plain(authors)} {year}." if authors else f"{plain(_end(title))} {year}."
        parts.append(head)
        if authors:
            parts.append(plain(_end(title)))
        source = ital(journal)
        if meta.get("volume"):
            source += ", " + ital(str(meta["volume"]))
            if meta.get("issue"):
                source += f"({plain(str(meta['issue']))})"
        if pages:
            source += f", {plain(pages)}"
        parts.append(source + ".")
    else:
        parts.append(f"{plain(authors)} {year}." if authors else f"{ital(_end(title))} {year}.")
        if authors:
            parts.append(ital(_end(title)))
        if meta.get("publisher"):
            parts.append(plain(_end(meta["publisher"])))
    if link:
        parts.append(plain(link))
    return " ".join(p for p in parts if p.strip())


def _in_text_authors(authors: list[dict], title: str, lang: str) -> str:
    if not authors:
        short = " ".join(title.split()[:4]) or ("Başlıksız" if lang == "tr" else "Untitled")
        return f"“{short}”"
    families = [a["family"] for a in authors]
    if len(families) == 1:
        return families[0]
    if len(families) == 2:
        return f"{families[0]} & {families[1]}"
    return f"{families[0]} {'vd.' if lang == 'tr' else 'et al.'}"


def page_label(pages: tuple[int, int] | int | None, lang: str = "tr") -> str:
    if pages is None:
        return ""
    lo, hi = (pages, pages) if isinstance(pages, int) else (min(pages), max(pages))
    if lo == hi:
        return f"{'s.' if lang == 'tr' else 'p.'} {lo}"
    return f"{'ss.' if lang == 'tr' else 'pp.'} {lo}–{hi}"


def format_in_text(meta: dict, pages=None) -> str:
    lang = meta.get("lang", "en")
    parts = [_in_text_authors(meta.get("authors", []), meta.get("title", ""), lang), _year(meta)]
    label = page_label(pages, lang)
    if label:
        parts.append(label)
    return "(" + ", ".join(parts) + ")"


def format_quote(text: str, meta: dict, pages=None, max_inline_words: int = 40) -> str:
    """Selected text as an APA citation: "..." (Author, Year, s. X); 40+ words become a block quote."""
    body = " ".join((text or "").split())
    cite = format_in_text(meta, pages)
    if len(body.split()) > max_inline_words:
        return f"    {body}\n    {cite}"
    return f"“{body}” {cite}"


def bibtex_key(meta: dict) -> str:
    authors = meta.get("authors") or []
    family = _ascii_fold(authors[0]["family"]) if authors else "anon"
    family = re.sub(r"[^A-Za-z0-9]", "", family).lower() or "anon"
    word = ""
    for token in re.findall(r"[^\W_]+", _ascii_fold(meta.get("title", "")).lower()):
        if token not in _TITLE_STOP and len(token) > 2:
            word = token
            break
    return f"{family}{(meta.get('year') or '').strip() or 'nd'}{word}"


def _bib_escape(value: str) -> str:
    return re.sub(r"([&%$#_])", r"\\\1", str(value or "")).replace("{", "\\{").replace("}", "\\}")


def format_bibtex(meta: dict) -> str:
    kind = "article" if meta.get("journal") else "misc"
    fields = []
    if meta.get("authors"):
        fields.append(("author", " and ".join(f"{a['family']}, {a['given']}".strip(", ") for a in meta["authors"])))
    fields.append(("title", "{" + _bib_escape(meta.get("title", "")) + "}"))
    for key, bib in (("journal", "journal"), ("year", "year"), ("volume", "volume"), ("issue", "number"),
                     ("publisher", "publisher")):
        if meta.get(key):
            fields.append((bib, _bib_escape(meta[key])))
    if meta.get("pages"):
        fields.append(("pages", re.sub(r"[\u2013\u2014-]+", "--", meta["pages"])))
    if meta.get("doi"):
        fields.append(("doi", meta["doi"]))
    if meta.get("url") and not meta.get("doi"):
        fields.append(("url", meta["url"]))
    lines = [f"@{kind}{{{bibtex_key(meta)},"]
    for name, value in fields:
        if name in {"title"}:
            lines.append(f"  {name} = {value},")
        else:
            lines.append(f"  {name} = {{{value}}},")
    lines.append("}")
    return "\n".join(lines)


def format_ris(meta: dict) -> str:
    lines = ["TY  - " + ("JOUR" if meta.get("journal") else "GEN")]
    for a in meta.get("authors", []):
        lines.append("AU  - " + f"{a['family']}, {a['given']}".strip(", "))
    if meta.get("title"):
        lines.append("TI  - " + meta["title"])
    if meta.get("journal"):
        lines.append("T2  - " + meta["journal"])
    if meta.get("year"):
        lines.append("PY  - " + meta["year"])
    if meta.get("volume"):
        lines.append("VL  - " + meta["volume"])
    if meta.get("issue"):
        lines.append("IS  - " + meta["issue"])
    pages = re.split(r"[\u2013\u2014-]+", meta.get("pages", "") or "", maxsplit=1)
    if pages and pages[0]:
        lines.append("SP  - " + pages[0].strip())
        if len(pages) > 1 and pages[1].strip():
            lines.append("EP  - " + pages[1].strip())
    if meta.get("publisher"):
        lines.append("PB  - " + meta["publisher"])
    if meta.get("doi"):
        lines.append("DO  - " + meta["doi"])
    if _link(meta):
        lines.append("UR  - " + _link(meta))
    lines.append("ER  - ")
    return "\r\n".join(lines) + "\r\n"


FORMATTERS = {"apa7": format_apa7, "bibtex": format_bibtex, "ris": format_ris}


def missing_fields(meta: dict) -> list[str]:
    missing = []
    if not meta.get("authors"):
        missing.append("yazar")
    if not (meta.get("year") or "").strip():
        missing.append("yıl")
    if not (meta.get("title") or "").strip():
        missing.append("başlık")
    return missing
