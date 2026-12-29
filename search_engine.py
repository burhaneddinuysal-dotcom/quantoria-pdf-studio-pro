"""Search actual PDF text with precise bounding rectangles (PyMuPDF)."""
from __future__ import annotations
import fitz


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
            "total_pages": 0,
            "text_pages": 0,
            "textless_pages": 0,
            "needs_ocr_hint": False,
            "is_fully_scanned": False,
        }
    results = []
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
                # PyMuPDF search_for handles most scripts, including case-insensitive Latin.
                # The word fallback handles Turkish dotted/dotless I and extraction quirks.
                if not rects:
                    words = page.get_text('words', sort=True)
                    parts = phrase.casefold().split()
                    if parts:
                        for start in range(len(words) - len(parts) + 1):
                            window = words[start:start + len(parts)]
                            if [w[4].casefold().strip('.,:;!?()') for w in window] == [p.strip('.,:;!?()') for p in parts]:
                                rect = fitz.Rect(window[0][:4])
                                for w in window[1:]:
                                    rect |= fitz.Rect(w[:4])
                                rects.append(rect)
                for rect in rects:
                    results.append((number, tuple(rect)))
            if progress_cb is not None:
                try:
                    progress_cb(number + 1, total_pages, len(results))
                except Exception:
                    pass
    textless_pages = max(0, total_pages - text_pages)
    return {
        "matches": results,
        "total_pages": total_pages,
        "text_pages": text_pages,
        "textless_pages": textless_pages,
        "needs_ocr_hint": textless_pages > 0,
        "is_fully_scanned": total_pages > 0 and text_pages == 0,
    }


def search_document(path: str, phrase: str, password: str | None = None):
    return search_document_detailed(path, phrase, password)["matches"]
