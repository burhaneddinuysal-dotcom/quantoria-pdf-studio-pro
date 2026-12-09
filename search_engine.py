"""Search actual PDF text with precise bounding rectangles (PyMuPDF)."""
from __future__ import annotations
import fitz

def search_document(path: str, phrase: str, password: str | None = None):
    phrase = phrase.strip()
    if not phrase:
        return []
    results = []
    with fitz.open(path) as doc:
        if doc.needs_pass and not doc.authenticate(password or ''):
            raise ValueError('PDF parolası yanlış veya eksik.')
        for number, page in enumerate(doc):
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
    return results
