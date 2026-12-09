"""Additional local PDF operations. All operations create a new file atomically.

Important: PDF is fixed-layout; annotations are not Word-style text reflow.
"""
from __future__ import annotations
from pathlib import Path
import os
import tempfile


def _document(source: str, password: str | None):
    import fitz
    doc = fitz.open(source)
    if doc.needs_pass and not doc.authenticate(password or ''):
        doc.close()
        raise ValueError('PDF parolası eksik veya yanlış.')
    return doc


def _write(doc, source: str, destination: str):
    source_path = Path(source).resolve()
    destination_path = Path(destination).resolve()
    if source_path == destination_path:
        raise ValueError('Kaynak PDF üzerine yazmayın. Farklı bir çıktı adı seçin.')
    if not destination_path.parent.is_dir():
        raise ValueError('Hedef klasör mevcut değil.')
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(prefix='.quantoria-',suffix='.pdf',dir=destination_path.parent,delete=False) as handle:
            tmp = Path(handle.name)
        doc.save(str(tmp), garbage=4, deflate=True)
        os.replace(tmp, destination_path)
        return destination_path
    finally:
        if tmp is not None and tmp.exists():
            tmp.unlink()


def annotate_selection(source: str, output: str, page_index: int, rects, mode: str,
                       password: str | None = None, color: tuple = (1, .84, .15), author: str = ""):
    """Highlight/underline/strike out a selection using actual PDF annotations."""
    import fitz
    if mode not in {'highlight','underline','strikeout','squiggly'}:
        raise ValueError('Açıklama türü geçersiz.')
    if not rects:
        raise ValueError('Önce metin seçin.')
    doc = _document(source, password)
    try:
        if not 0 <= page_index < len(doc):
            raise ValueError('Sayfa numarası geçersiz.')
        page=doc[page_index]
        for r in rects:
            rect=fitz.Rect(*r)
            if rect.is_empty or not page.rect.intersects(rect):
                raise ValueError('Seçili metin koordinatları geçersiz.')
            method = {'highlight':page.add_highlight_annot, 'underline':page.add_underline_annot,
                      'strikeout':page.add_strikeout_annot, 'squiggly':page.add_squiggly_annot}[mode]
            annot=method(rect)
            if author:
                annot.set_info(title=author)
            annot.set_colors(stroke=color)
            annot.update()
        return _write(doc, source, output)
    finally:
        doc.close()


def redact_area(source: str, output: str, page_index: int, rect, password: str | None = None):
    """Actually removes intersecting text and image content, not just black overlay."""
    import fitz
    doc=_document(source,password)
    try:
        if not 0 <= page_index < len(doc):
            raise ValueError('Sayfa numarası geçersiz.')
        page=doc[page_index]
        area=fitz.Rect(*rect)
        if area.is_empty or not page.rect.intersects(area):
            raise ValueError('Karartılacak alan geçersiz.')
        page.add_redact_annot(area,fill=(0,0,0),cross_out=False)
        # 2 blanks images overlapping redaction rect; 1 removes overlapping vector graphics.
        page.apply_redactions(images=2,graphics=1,text=0)
        return _write(doc,source,output)
    finally:
        doc.close()


def annotate_selection_pages(
    source: str,
    output: str,
    page_rects_map: dict[int, list],
    mode: str,
    password: str | None = None,
    color: tuple = (1, .84, .15),
    author: str = "",
):
    """Apply PDF text annotations (highlight/underline/strikeout/squiggly) across multiple pages atomically."""
    import fitz
    if mode not in {'highlight', 'underline', 'strikeout', 'squiggly'}:
        raise ValueError('Açıklama türü geçersiz.')
    if not page_rects_map:
        raise ValueError('Önce metin seçin.')
    doc = _document(source, password)
    try:
        applied = 0
        for page_index in sorted(page_rects_map):
            rects = page_rects_map.get(page_index) or []
            if not rects:
                continue
            if not 0 <= int(page_index) < len(doc):
                raise ValueError('Sayfa numarası geçersiz.')
            page = doc[int(page_index)]
            method = {
                'highlight': page.add_highlight_annot,
                'underline': page.add_underline_annot,
                'strikeout': page.add_strikeout_annot,
                'squiggly': page.add_squiggly_annot,
            }[mode]
            for r in rects:
                rect = fitz.Rect(*r)
                if rect.is_empty or not page.rect.intersects(rect):
                    continue
                annot = method(rect)
                if author:
                    annot.set_info(title=author)
                annot.set_colors(stroke=color)
                annot.update()
                applied += 1
        if applied == 0:
            raise ValueError('Seçili metin koordinatları geçersiz.')
        return _write(doc, source, output)
    finally:
        doc.close()


def redact_areas(
    source: str,
    output: str,
    page_rects_map: dict[int, list],
    password: str | None = None,
):
    """Permanently redact intersecting content across multiple pages in a single atomic save."""
    import fitz
    if not page_rects_map:
        raise ValueError('Karartılacak alan seçilmedi.')
    doc = _document(source, password)
    try:
        applied_pages = 0
        for page_index in sorted(page_rects_map):
            rects = page_rects_map.get(page_index) or []
            if not rects:
                continue
            if not 0 <= int(page_index) < len(doc):
                raise ValueError('Sayfa numarası geçersiz.')
            page = doc[int(page_index)]
            added = 0
            for r in rects:
                area = fitz.Rect(*r)
                if area.is_empty or not page.rect.intersects(area):
                    continue
                page.add_redact_annot(area, fill=(0, 0, 0), cross_out=False)
                added += 1
            if added:
                page.apply_redactions(images=2, graphics=1, text=0)
                applied_pages += 1
        if applied_pages == 0:
            raise ValueError('Karartılacak alan geçersiz.')
        return _write(doc, source, output)
    finally:
        doc.close()


def place_image(source: str, output: str, page_index: int, image: str,
                x: float = 50, y: float = 50, width: float = 200,
                password: str | None = None):
    import fitz
    image_path=Path(image)
    if not image_path.is_file():
        raise FileNotFoundError('Görsel dosyası bulunamadı.')
    if width <= 0:
        raise ValueError('Görsel genişliği pozitif olmalıdır.')
    pix=fitz.Pixmap(str(image_path))
    ratio=pix.height/pix.width
    doc=_document(source,password)
    try:
        if not 0 <= page_index < len(doc):
            raise ValueError('Sayfa numarası geçersiz.')
        page=doc[page_index]
        rect=fitz.Rect(x,y,x+width,y+width*ratio)
        if not page.rect.contains(rect):
            raise ValueError('Görsel sayfa sınırlarını aşıyor. Daha küçük genişlik seçin.')
        page.insert_image(rect,filename=str(image_path),keep_proportion=True,overlay=True)
        return _write(doc,source,output)
    finally:
        doc.close()


def optimize_pdf(source: str, output: str, password: str | None = None):
    """Lossless PDF stream compression; no guaranteed size decrease."""
    doc=_document(source,password)
    try:
        return _write(doc,source,output)
    finally:
        doc.close()


def clean_metadata(source: str, output: str, password: str | None = None):
    """Remove document-info and XMP metadata; not a privacy guarantee for embedded files."""
    doc=_document(source,password)
    try:
        doc.set_metadata({})
        doc.del_xml_metadata()
        return _write(doc,source,output)
    finally:
        doc.close()
