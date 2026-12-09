"""Offline, deterministic document analysis; no data leaves the computer (PyMuPDF-free).

This is not generative AI. Works for text-layer PDFs only.
"""
from __future__ import annotations

import csv
import difflib
from pathlib import Path

from pypdf import PdfReader
import pypdfium2 as pdfium


def _extract_pages_text(path: str | Path) -> list[str]:
    doc = pdfium.PdfDocument(str(path))
    try:
        pages_text = []
        for idx in range(len(doc)):
            page = doc[idx]
            try:
                tp = page.get_textpage()
                try:
                    pages_text.append(tp.get_text_range())
                finally:
                    tp.close()
            finally:
                page.close()
        return pages_text
    finally:
        doc.close()


def inspect_document(path: str) -> dict:
    texts = _extract_pages_text(path)
    pages = len(texts)
    characters = sum(len(t) for t in texts)
    text_pages = sum(1 for t in texts if t.strip())
    image_count = 0
    try:
        reader = PdfReader(str(path))
        try:
            for p in reader.pages:
                try:
                    image_count += len(p.images)
                except Exception:
                    pass
        finally:
            if hasattr(reader, "close"):
                reader.close()
    except Exception:
        image_count = 0
    return {
        'file': Path(path).name,
        'pages': pages,
        'text_pages': text_pages,
        'image_only_pages': pages - text_pages,
        'characters': characters,
        'images': image_count,
        'needs_ocr': text_pages < pages,
    }


def search_folder(folder: str, term: str, *, recursive=False, max_files=500) -> list[dict]:
    if not term.strip():
        raise ValueError('Arama metni boş olamaz.')
    directory = Path(folder)
    if not directory.is_dir():
        raise ValueError('Klasör bulunamadı.')
    files = sorted(directory.rglob('*.pdf') if recursive else directory.glob('*.pdf'))
    if len(files) > max_files:
        raise ValueError(f'Çok fazla dosya ({len(files)}); en fazla {max_files} PDF taranabilir.')
    results = []
    needle = term.casefold()
    for path in files:
        try:
            for index, content in enumerate(_extract_pages_text(path)):
                if not content.strip():
                    continue
                lower = content.casefold()
                start = 0
                while True:
                    idx = lower.find(needle, start)
                    if idx < 0:
                        break
                    excerpt = ' '.join(content[max(0, idx - 65):min(len(content), idx + len(term) + 85)].split())
                    results.append({
                        'file': str(path),
                        'page': index + 1,
                        'match': content[idx:idx + len(term)],
                        'context': excerpt,
                        'error': '',
                    })
                    start = idx + max(1, len(term))
        except Exception as exc:
            results.append({'file': str(path), 'page': '', 'match': '', 'context': '', 'error': str(exc)[:200]})
    return results


def export_search_csv(records: list[dict], output: str):
    columns = ['file', 'page', 'match', 'context', 'error']
    with open(output, 'w', newline='', encoding='utf-8-sig') as file:
        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writeheader()
        writer.writerows(records)


def compare_documents(first: str, second: str, *, max_diff_lines=250) -> dict:
    a, b = _extract_pages_text(first), _extract_pages_text(second)
    before = '\n'.join(a).splitlines()
    after = '\n'.join(b).splitlines()
    difference = list(difflib.unified_diff(
        before,
        after,
        fromfile=Path(first).name,
        tofile=Path(second).name,
        lineterm='',
    ))
    return {
        'old_pages': len(a),
        'new_pages': len(b),
        'different': bool(difference),
        'diff': '\n'.join(difference[:max_diff_lines]),
        'truncated': len(difference) > max_diff_lines,
    }
