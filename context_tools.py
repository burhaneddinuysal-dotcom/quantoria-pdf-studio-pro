"""Selection context menu operations on actual PDF annotations, links and outline.

Always save to a distinct temporary output. The main application commits it atomically
with its own in-place/undo mechanism. PDF annotation notes are not redactions.
"""
from __future__ import annotations
from pathlib import Path
from html import escape
import re
from pro_tools import _document, _write


def _page(doc, page_index):
    if not isinstance(page_index, int) or not 0 <= page_index < len(doc):
        raise ValueError('Geçersiz sayfa.')
    return doc[page_index]


def _rect(doc, page_index, rect):
    import fitz
    page = _page(doc, page_index)
    area = fitz.Rect(*rect)
    if area.is_empty or not page.rect.intersects(area):
        raise ValueError('Geçersiz seçim alanı.')
    return page, area


def add_selection_note(source, output, page_index, rect, message, kind='comment', password=None, author=''):
    if not message.strip():
        raise ValueError('Not boş olamaz.')
    if kind not in ('comment', 'replacement'):
        raise ValueError('Not türü geçersiz.')
    doc = _document(source, password)
    try:
        page, area = _rect(doc, page_index, rect)
        from annotation_manager import ensure_annot_nm, pdf_timestamp
        ts = pdf_timestamp()
        if kind == 'replacement':
            marker = page.add_strikeout_annot(area)
            marker.set_info(
                content='Önerilen metin: '+message.strip(),
                title=author or 'Quantoria metin değiştirme önerisi',
                creationDate=ts,
                modDate=ts,
            )
        else:
            marker = page.add_text_annot(area.tl, message.strip(), icon='Note')
            info = {'creationDate': ts, 'modDate': ts}
            if author:
                info['title'] = author
            marker.set_info(info)
        marker.update()
        ensure_annot_nm(doc, marker.xref)
        return _write(doc,source,output)
    finally:
        doc.close()


def add_selection_bookmark(source, output, page_index, title, password=None):
    if not title.strip():
        raise ValueError('Yer imi adı boş olamaz.')
    doc=_document(source,password)
    try:
        _page(doc,page_index)
        toc=doc.get_toc()
        # Add a top-level bookmark, preserving existing nested bookmarks.
        toc.append([1,title.strip(),page_index+1])
        doc.set_toc(toc)
        return _write(doc,source,output)
    finally:
        doc.close()


def add_selection_link(source, output, page_index, rect, url, password=None):
    import fitz
    from urllib.parse import urlsplit
    target=url.strip()
    parsed=urlsplit(target)
    if parsed.scheme.lower() != 'https' or not parsed.hostname or any(ord(c)<32 for c in target):
        raise ValueError('Güvenlik için yalnızca geçerli https:// bağlantıları desteklenir.')
    doc=_document(source,password)
    try:
        page,area=_rect(doc,page_index,rect)
        page.insert_link({'kind':fitz.LINK_URI,'from':area,'uri':target})
        return _write(doc,source,output)
    finally:
        doc.close()


def selection_html(source, page_index, selection, rects, password=None):
    """Provide basic HTML for pasted text. Does not pretend to reconstruct Word layout."""
    doc=_document(source,password)
    try:
        page=_page(doc,page_index)
        # Use selected words, not unrelated text in the same bounding rectangle.
        # PDF font/color spans can split arbitrarily; preserve simple line breaks.
        lines=[escape(line) for line in selection.splitlines()]
        return '<html><body><div style="white-space:pre-wrap">'+('<br>'.join(lines))+'</div></body></html>'
    finally:
        doc.close()
