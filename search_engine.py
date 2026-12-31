"""Search actual PDF text with precise bounding rectangles (PyMuPDF + MCID/encoding fallback)."""
from __future__ import annotations
import fitz

from pdf_core import words_on_page


def _search_fold(text: str) -> str:
    """Casefold with Turkish dotted/dotless I normalization."""
    return text.replace("İ", "i").replace("I", "ı").casefold()


def _word_window_rects(words, phrase: str) -> list[fitz.Rect]:
    """Match ``phrase`` against ordered words, returning per-line bounding rects."""
    parts_raw = phrase.strip().split()
    if not parts_raw or not words:
        return []
    strip_chars = ".,:;!?()[]{}\"'“”‘’-"
    target_norm = [_search_fold(p).strip(strip_chars) for p in parts_raw]
    target_ascii = [p.casefold().strip(strip_chars) for p in parts_raw]
    found: list[fitz.Rect] = []
    n = len(parts_raw)
    w_norm = [_search_fold(str(w[4])).strip(strip_chars) for w in words]
    w_ascii = [str(w[4]).casefold().strip(strip_chars) for w in words]
    for start in range(len(words) - n + 1):
        if w_norm[start:start + n] == target_norm or w_ascii[start:start + n] == target_ascii:
            window = words[start:start + n]
            line_groups: dict[tuple[int, int], fitz.Rect] = {}
            order: list[tuple[int, int]] = []
            for w in window:
                key = (int(w[5]), int(w[6])) if len(w) >= 7 else (0, 0)
                wr = fitz.Rect(float(w[0]), float(w[1]), float(w[2]), float(w[3]))
                if key not in line_groups:
                    line_groups[key] = wr
                    order.append(key)
                else:
                    line_groups[key] |= wr
            for key in order:
                if line_groups[key].width > 0.2 and line_groups[key].height > 0.2:
                    found.append(line_groups[key])
    return found


def _build_snippet_from_words(words, rect: fitz.Rect, phrase: str, max_len: int = 78) -> str:
    """Extract a short context excerpt around ``rect`` from ordered page words."""
    if not words:
        return phrase.strip()[:max_len]
    cx = (rect.x0 + rect.x1) * 0.5
    cy = (rect.y0 + rect.y1) * 0.5
    best_i = 0
    best_d = float("inf")
    for idx, w in enumerate(words):
        wx = (float(w[0]) + float(w[2])) * 0.5
        wy = (float(w[1]) + float(w[3])) * 0.5
        d = abs(wy - cy) * 3.0 + abs(wx - cx)
        if d < best_d:
            best_d = d
            best_i = idx
    lo = max(0, best_i - 5)
    hi = min(len(words), best_i + 8)
    parts = [str(w[4]).strip() for w in words[lo:hi] if str(w[4]).strip()]
    text = " ".join(parts)
    if lo > 0:
        text = "…" + text
    if hi < len(words):
        text = text + "…"
    if len(text) > max_len:
        text = text[: max_len - 1].rstrip() + "…"
    return text


def search_document_detailed(
    path: str,
    phrase: str,
    password: str | None = None,
    *,
    progress_cb=None,
) -> dict:
    """Search a PDF with per-page progress and text-layer statistics for accurate OCR hints."""
    phrase = phrase.strip()
    if not phrase:
        return {
            "matches": [],
            "snippets": [],
            "total_pages": 0,
            "text_pages": 0,
            "textless_pages": 0,
            "needs_ocr_hint": False,
            "is_fully_scanned": False,
        }
    results = []
    snippets: list[str] = []
    text_pages = 0
    total_pages = 0
    with fitz.open(path) as doc:
        if doc.needs_pass and not doc.authenticate(password or ''):
            raise ValueError('PDF parolası yanlış veya eksik.')
        total_pages = len(doc)
        for number, page in enumerate(doc):
            has_text = bool((page.get_text('text') or '').strip())
            if has_text:
                text_pages += 1
                rects = list(page.search_for(phrase))
                fallback_words = None
                # Fall back to normalized/MCID-recovered word stream if PyMuPDF returned
                # no hits or degenerate zero-width boxes (e.g. image-/ActualText or legacy Turkish).
                if not rects or any(r.width < 0.5 for r in rects):
                    fallback_words = words_on_page(path, number, password, smart_columns=True)
                    fallback_rects = _word_window_rects(fallback_words, phrase)
                    if fallback_rects:
                        rects = fallback_rects
                if rects:
                    if fallback_words is None:
                        fallback_words = page.get_text("words", sort=True)
                    for rect in rects:
                        results.append((number, tuple(rect)))
                        snippets.append(_build_snippet_from_words(fallback_words, rect, phrase))
            if progress_cb is not None:
                try:
                    progress_cb(number + 1, total_pages, len(results))
                except Exception:
                    pass
    textless_pages = max(0, total_pages - text_pages)
    return {
        "matches": results,
        "snippets": snippets,
        "total_pages": total_pages,
        "text_pages": text_pages,
        "textless_pages": textless_pages,
        "needs_ocr_hint": textless_pages > 0,
        "is_fully_scanned": total_pages > 0 and text_pages == 0,
    }


def search_document(path: str, phrase: str, password: str | None = None):
    return search_document_detailed(path, phrase, password)["matches"]
