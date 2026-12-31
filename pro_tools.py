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
    import fitz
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
        doc.save(str(tmp), garbage=4, deflate=True, encryption=fitz.PDF_ENCRYPT_KEEP)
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
            from annotation_manager import ensure_annot_nm, pdf_timestamp
            ts = pdf_timestamp()
            info = {'creationDate': ts, 'modDate': ts}
            if author:
                info['title'] = author
            annot.set_info(info)
            annot.set_colors(stroke=color)
            annot.update()
            ensure_annot_nm(doc, annot.xref)
        return _write(doc, source, output)
    finally:
        doc.close()


HIGHLIGHT_PALETTE: dict[str, tuple[float, float, float]] = {
    "yellow": (1.0, 0.92, 0.25),
    "green": (0.53, 0.94, 0.67),
    "pink": (0.98, 0.66, 0.83),
    "blue": (0.58, 0.77, 0.99),
}

INK_PALETTE: dict[str, tuple[float, float, float]] = {
    "red": (0.86, 0.15, 0.15),
    "blue": (0.15, 0.39, 0.92),
    "black": (0.09, 0.11, 0.16),
    "green": (0.09, 0.64, 0.29),
}


def apply_ink_drawings(
    source: str,
    output: str,
    page_strokes_map: dict,
    *,
    password: str | None = None,
    author: str = "",
):
    """Apply staged freehand ink strokes as native PDF Ink annotations atomically."""
    import fitz
    from annotation_manager import ensure_annot_nm, pdf_timestamp

    cleaned: dict[int, list[dict]] = {}
    for p_key, strokes in (page_strokes_map or {}).items():
        p_idx = int(p_key)
        bucket = []
        for s in strokes or ():
            raw_pts = s.get("points") or ()
            pts = [(float(p[0]), float(p[1])) for p in raw_pts if len(p) >= 2]
            if len(pts) < 2:
                continue
            col = s.get("color", "red")
            rgb = INK_PALETTE.get(col, INK_PALETTE["red"]) if isinstance(col, str) else tuple(float(c) for c in col[:3])
            width = max(0.5, min(20.0, float(s.get("width", 2.5))))
            opacity = max(0.1, min(1.0, float(s.get("opacity", 1.0))))
            bucket.append({"points": pts, "rgb": rgb, "width": width, "opacity": opacity})
        if bucket:
            cleaned[p_idx] = bucket
    if not cleaned:
        raise ValueError("Kaydedilecek çizim bulunamadı.")

    doc = _document(source, password)
    try:
        ts = pdf_timestamp()
        for page_index, strokes in sorted(cleaned.items()):
            if not 0 <= page_index < len(doc):
                raise ValueError("Sayfa numarası geçersiz.")
            page = doc[page_index]
            for s in strokes:
                annot = page.add_ink_annot([s["points"]])
                annot.set_colors(stroke=s["rgb"])
                annot.set_border(width=s["width"])
                annot.set_opacity(s["opacity"])
                info = {"creationDate": ts, "modDate": ts}
                if author:
                    info["title"] = author
                annot.set_info(info)
                annot.update()
                ensure_annot_nm(doc, annot.xref)
        return _write(doc, source, output)
    finally:
        doc.close()


def apply_colored_highlights(
    source: str,
    output: str,
    page_items_map: dict,
    *,
    password: str | None = None,
    author: str = "",
):
    """Apply staged multi-color highlight annotations across multiple pages in one atomic save."""
    import fitz
    from annotation_manager import ensure_annot_nm, pdf_timestamp

    cleaned: dict[int, list[tuple[tuple[float, float, float, float], tuple[float, float, float]]]] = {}
    for p_key, items in (page_items_map or {}).items():
        p_idx = int(p_key)
        bucket = []
        for item in items or ():
            if isinstance(item, dict):
                rect = item.get("rect")
                col = item.get("color", "yellow")
            else:
                rect, col = item
            if isinstance(col, str):
                rgb = HIGHLIGHT_PALETTE.get(col, HIGHLIGHT_PALETTE["yellow"])
            else:
                rgb = tuple(float(c) for c in col[:3])
            if rect and len(rect) == 4:
                bucket.append((tuple(float(v) for v in rect), rgb))
        if bucket:
            cleaned[p_idx] = bucket
    if not cleaned:
        raise ValueError("Kaydedilecek vurgu bulunamadı.")

    doc = _document(source, password)
    try:
        ts = pdf_timestamp()
        for page_index, entries in sorted(cleaned.items()):
            if not 0 <= page_index < len(doc):
                raise ValueError("Sayfa numarası geçersiz.")
            page = doc[page_index]
            for rect_t, rgb in entries:
                rect = fitz.Rect(*rect_t)
                if rect.is_empty or not page.rect.intersects(rect):
                    continue
                annot = page.add_highlight_annot(rect)
                info = {"creationDate": ts, "modDate": ts}
                if author:
                    info["title"] = author
                annot.set_info(info)
                annot.set_colors(stroke=rgb)
                annot.update()
                ensure_annot_nm(doc, annot.xref)
        return _write(doc, source, output)
    finally:
        doc.close()


def _word_is_selected(word_rect, selected_rects) -> bool:
    """Return True if a word bbox belongs to the user's selected region."""
    import fitz
    cx = (word_rect.x0 + word_rect.x1) * 0.5
    cy = (word_rect.y0 + word_rect.y1) * 0.5
    w_area = word_rect.get_area()
    for sr in selected_rects:
        if sr.contains(fitz.Point(cx, cy)):
            return True
        inter = sr & word_rect
        if not inter.is_empty and w_area > 0 and (inter.get_area() / w_area) >= 0.5:
            return True
    return False


def clamp_redaction_rects_on_page(
    page,
    rects,
    *,
    margin_pt: float = 0.25,
) -> list[tuple[float, float, float, float]]:
    """Trim redaction rectangles so they stay clear of unselected neighbor word bboxes."""
    import fitz
    raw_rects = []
    for r in rects or ():
        area = fitz.Rect(*r) & page.rect
        if not area.is_empty and area.width > 0.1 and area.height > 0.1:
            raw_rects.append(area)
    if not raw_rects:
        return []

    words = page.get_text("words", sort=True)
    selected_words = []
    unselected_words = []
    for w in words:
        wr = fitz.Rect(w[:4])
        if wr.is_empty:
            continue
        if _word_is_selected(wr, raw_rects):
            selected_words.append(wr)
        else:
            unselected_words.append(wr)

    eps = max(0.05, float(margin_pt))
    result: list[tuple[float, float, float, float]] = []
    seen: set[tuple[float, float, float, float]] = set()
    for area in raw_rects:
        cur = fitz.Rect(area)
        owned_centers_x = []
        owned_centers_y = []
        for sw in selected_words:
            if cur.intersects(sw):
                owned_centers_x.append((sw.x0 + sw.x1) * 0.5)
                owned_centers_y.append((sw.y0 + sw.y1) * 0.5)
        for uw in unselected_words:
            if not cur.intersects(uw):
                continue
            h_overlap = min(cur.x1, uw.x1) - max(cur.x0, uw.x0)
            v_overlap = min(cur.y1, uw.y1) - max(cur.y0, uw.y0)
            ccx = (cur.x0 + cur.x1) * 0.5
            ccy = (cur.y0 + cur.y1) * 0.5
            ucx = (uw.x0 + uw.x1) * 0.5
            ucy = (uw.y0 + uw.y1) * 0.5
            if h_overlap > v_overlap:
                if ucy > ccy:  # neighbor below
                    new_y1 = min(cur.y1, uw.y0 - eps)
                    min_y1 = max(cur.y0 + 1.0, max(owned_centers_y) if owned_centers_y else cur.y0 + 1.0)
                    if new_y1 >= min_y1:
                        cur.y1 = new_y1
                    elif new_y1 > cur.y0 + 0.5:
                        cur.y1 = new_y1
                else:  # neighbor above
                    new_y0 = max(cur.y0, uw.y1 + eps)
                    max_y0 = min(cur.y1 - 1.0, min(owned_centers_y) if owned_centers_y else cur.y1 - 1.0)
                    if new_y0 <= max_y0:
                        cur.y0 = new_y0
                    elif new_y0 < cur.y1 - 0.5:
                        cur.y0 = new_y0
            else:
                if ucx > ccx:  # neighbor right
                    new_x1 = min(cur.x1, uw.x0 - eps)
                    min_x1 = max(cur.x0 + 1.0, max(owned_centers_x) if owned_centers_x else cur.x0 + 1.0)
                    if new_x1 >= min_x1:
                        cur.x1 = new_x1
                    elif new_x1 > cur.x0 + 0.5:
                        cur.x1 = new_x1
                else:  # neighbor left
                    new_x0 = max(cur.x0, uw.x1 + eps)
                    max_x0 = min(cur.x1 - 1.0, min(owned_centers_x) if owned_centers_x else cur.x1 - 1.0)
                    if new_x0 <= max_x0:
                        cur.x0 = new_x0
                    elif new_x0 < cur.x1 - 0.5:
                        cur.x0 = new_x0
        if not cur.is_empty and cur.width > 0.2 and cur.height > 0.2:
            key = (round(cur.x0, 2), round(cur.y0, 2), round(cur.x1, 2), round(cur.y1, 2))
            if key not in seen:
                seen.add(key)
                result.append((float(cur.x0), float(cur.y0), float(cur.x1), float(cur.y1)))
    return result


def compute_safe_redaction_rects(
    source: str,
    page_rects_map: dict[int, list],
    password: str | None = None,
    *,
    preserve_neighbors: bool = True,
) -> dict[int, list[tuple[float, float, float, float]]]:
    """Compute final per-page redaction rects shared between Preview and Apply."""
    import fitz
    doc = _document(source, password)
    try:
        safe_map: dict[int, list[tuple[float, float, float, float]]] = {}
        for page_index in sorted(page_rects_map):
            rects = page_rects_map.get(page_index) or []
            if not rects:
                continue
            idx = int(page_index)
            if not 0 <= idx < len(doc):
                raise ValueError('Sayfa numarası geçersiz.')
            page = doc[idx]
            if preserve_neighbors:
                safe = clamp_redaction_rects_on_page(page, rects)
            else:
                safe = []
                for r in rects:
                    area = fitz.Rect(*r) & page.rect
                    if not area.is_empty and area.width > 0.1 and area.height > 0.1:
                        safe.append((float(area.x0), float(area.y0), float(area.x1), float(area.y1)))
            if safe:
                safe_map[idx] = safe
        return safe_map
    finally:
        doc.close()


def redact_area(
    source: str,
    output: str,
    page_index: int,
    rect,
    password: str | None = None,
    *,
    preserve_neighbors: bool = True,
    remove_intersecting_annots: bool = True,
    scrub_metadata: bool = False,
):
    """Permanently remove intersecting text, image, and graphic content without touching neighbors."""
    import fitz
    area = fitz.Rect(*rect)
    if area.is_empty:
        raise ValueError('Karartılacak alan geçersiz.')
    return redact_areas(
        source,
        output,
        {int(page_index): [tuple(area)]},
        password=password,
        preserve_neighbors=preserve_neighbors,
        remove_intersecting_annots=remove_intersecting_annots,
        scrub_metadata=scrub_metadata,
    )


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
                from annotation_manager import ensure_annot_nm, pdf_timestamp
                ts = pdf_timestamp()
                info = {'creationDate': ts, 'modDate': ts}
                if author:
                    info['title'] = author
                annot.set_info(info)
                annot.set_colors(stroke=color)
                annot.update()
                ensure_annot_nm(doc, annot.xref)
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
    *,
    preserve_neighbors: bool = True,
    remove_intersecting_annots: bool = True,
    scrub_metadata: bool = False,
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
            idx = int(page_index)
            if not 0 <= idx < len(doc):
                raise ValueError('Sayfa numarası geçersiz.')
            page = doc[idx]
            safe_rects = (
                clamp_redaction_rects_on_page(page, rects)
                if preserve_neighbors
                else [
                    (float(a.x0), float(a.y0), float(a.x1), float(a.y1))
                    for r in rects
                    for a in (fitz.Rect(*r) & page.rect,)
                    if not a.is_empty and a.width > 0.1 and a.height > 0.1
                ]
            )
            if not safe_rects:
                continue
            safe_fitz_rects = [fitz.Rect(*r) for r in safe_rects]

            if remove_intersecting_annots:
                for annot in list(page.annots() or ()):
                    try:
                        atype = annot.type[1] if annot.type else ""
                        if atype == "Redact":
                            continue
                        if any(annot.rect.intersects(sr) for sr in safe_fitz_rects):
                            page.delete_annot(annot)
                    except Exception:
                        continue
                for link in list(page.get_links() or ()):
                    try:
                        lrect = link.get("from")
                        if lrect is not None and any(fitz.Rect(lrect).intersects(sr) for sr in safe_fitz_rects):
                            page.delete_link(link)
                    except Exception:
                        continue
                for widget in list(page.widgets() or ()):
                    try:
                        if any(widget.rect.intersects(sr) for sr in safe_fitz_rects):
                            page.delete_widget(widget)
                    except Exception:
                        continue

            for area in safe_fitz_rects:
                page.add_redact_annot(area, fill=(0, 0, 0), cross_out=False)
            # 2 blanks images overlapping redaction rect; 1 removes overlapping vector graphics.
            page.apply_redactions(images=2, graphics=1, text=0)
            applied_pages += 1

        if applied_pages == 0:
            raise ValueError('Karartılacak alan geçersiz.')
        if scrub_metadata:
            doc.set_metadata({})
            doc.del_xml_metadata()
        return _write(doc, source, output)
    finally:
        doc.close()


def verify_redaction_output(
    path: str,
    page_rects_map: dict[int, list] | None = None,
    *,
    removed_terms: tuple[str, ...] | list[str] = (),
    preserved_terms: tuple[str, ...] | list[str] = (),
    password: str | None = None,
    expect_scrubbed_metadata: bool = False,
) -> dict:
    """Independently verify a redacted PDF across PyMuPDF, pypdfium2, and pypdf."""
    import fitz
    import pypdfium2 as pdfium
    from pypdf import PdfReader

    target = Path(path)
    issues: list[str] = []
    removed_absent = True
    preserved_intact = True
    streams_clean = True
    annots_clean = True
    metadata_clean = True

    raw_bytes = target.read_bytes()
    eof_count = raw_bytes.count(b"%%EOF")
    single_revision = eof_count == 1
    if not single_revision:
        issues.append(f"Dosya birden fazla revizyon içeriyor (%%EOF={eof_count}).")

    norm_removed = [str(t).strip() for t in removed_terms if str(t).strip()]
    norm_preserved = [str(t).strip() for t in preserved_terms if str(t).strip()]

    # Engine 1: PyMuPDF text, search, streams, annotations, metadata
    fitz_text_parts: list[str] = []
    stream_blobs: list[bytes] = []
    doc = _document(str(target), password)
    try:
        for p_idx in range(len(doc)):
            page = doc[p_idx]
            txt = page.get_text("text") or ""
            fitz_text_parts.append(txt)
            for term in norm_removed:
                if term.casefold() in txt.casefold() or page.search_for(term):
                    removed_absent = False
                    issues.append(f"PyMuPDF (sayfa {p_idx + 1}): karartılan metin hâlâ bulundu.")
            for xref in page.get_contents():
                try:
                    data = doc.xref_stream(xref) or b""
                    stream_blobs.append(data)
                except Exception:
                    continue
            if page_rects_map and p_idx in page_rects_map:
                check_rects = [fitz.Rect(*r) for r in page_rects_map[p_idx]]
                for annot in list(page.annots() or ()):
                    atype = annot.type[1] if annot.type else ""
                    if atype != "Redact" and any(annot.rect.intersects(sr) for sr in check_rects):
                        annots_clean = False
                        issues.append(f"Sayfa {p_idx + 1}: kesişen açıklama hâlâ mevcut ({atype}).")
                for link in list(page.get_links() or ()):
                    lr = link.get("from")
                    if lr is not None and any(fitz.Rect(lr).intersects(sr) for sr in check_rects):
                        annots_clean = False
                        issues.append(f"Sayfa {p_idx + 1}: kesişen bağlantı hâlâ mevcut.")
        if expect_scrubbed_metadata:
            meta = {
                k: v
                for k, v in (doc.metadata or {}).items()
                if k not in {"format", "encryption"} and v
            }
            xml_meta = (doc.get_xml_metadata() or "").strip()
            if meta or xml_meta:
                metadata_clean = False
                issues.append("Üstveri veya XMP tamamen temizlenmemiş.")
    finally:
        doc.close()

    fitz_all = "\n".join(fitz_text_parts)
    for term in norm_preserved:
        if term.casefold() not in fitz_all.casefold():
            preserved_intact = False
            issues.append(f"PyMuPDF: korunması gereken metin eksik ({term[:40]}).")

    joined_streams = b"\n".join(stream_blobs)
    for term in norm_removed:
        enc_utf8 = term.encode("utf-8", errors="ignore")
        enc_l1 = term.encode("latin-1", errors="ignore")
        if (enc_utf8 and enc_utf8 in joined_streams) or (enc_l1 and enc_l1 in joined_streams):
            streams_clean = False
            issues.append("Ham sayfa akışında (content stream) karartılan metin izi bulundu.")

    # Engine 2: pypdfium2 text extraction
    pdfium_doc = pdfium.PdfDocument(str(target), password=password)
    try:
        p_texts = []
        for i in range(len(pdfium_doc)):
            pg = pdfium_doc[i]
            tp = pg.get_textpage()
            try:
                p_texts.append(tp.get_text_bounded() or "")
            finally:
                tp.close()
                pg.close()
    finally:
        pdfium_doc.close()
    pdfium_all = "\n".join(p_texts)
    for term in norm_removed:
        if term.casefold() in pdfium_all.casefold():
            removed_absent = False
            issues.append("PDFium: karartılan metin hâlâ çıkarılabiliyor.")
    for term in norm_preserved:
        if term.casefold() not in pdfium_all.casefold():
            preserved_intact = False
            issues.append(f"PDFium: korunması gereken metin eksik ({term[:40]}).")

    # Engine 3: pypdf independent text & stream verification
    reader = PdfReader(str(target))
    if reader.is_encrypted:
        reader.decrypt(password or "")
    pypdf_texts = []
    for p in reader.pages:
        pypdf_texts.append(p.extract_text() or "")
        try:
            c = p.get_contents()
            if c is not None:
                c_data = c.get_data() or b""
                for term in norm_removed:
                    enc_u = term.encode("utf-8", errors="ignore")
                    enc_l = term.encode("latin-1", errors="ignore")
                    if (enc_u and enc_u in c_data) or (enc_l and enc_l in c_data):
                        streams_clean = False
                        issues.append("pypdf: sayfa akışında karartılan metin izi bulundu.")
        except Exception:
            pass
    pypdf_all = "\n".join(pypdf_texts)
    for term in norm_removed:
        if term.casefold() in pypdf_all.casefold():
            removed_absent = False
            issues.append("pypdf: karartılan metin hâlâ çıkarılabiliyor.")
    for term in norm_preserved:
        if term.casefold() not in pypdf_all.casefold():
            preserved_intact = False
            issues.append(f"pypdf: korunması gereken metin eksik ({term[:40]}).")

    ok = removed_absent and preserved_intact and streams_clean and single_revision and annots_clean and metadata_clean
    return {
        "ok": ok,
        "removed_absent": removed_absent,
        "preserved_intact": preserved_intact,
        "streams_clean": streams_clean,
        "single_revision": single_revision,
        "annots_clean": annots_clean,
        "metadata_clean": metadata_clean,
        "issues": issues,
    }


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
