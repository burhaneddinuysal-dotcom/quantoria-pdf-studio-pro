"""Rich content block editing, vector annotations, and bookmark/outline tools."""
from __future__ import annotations

import math
import os
from pathlib import Path
import statistics
import sys

import fitz

from pro_tools import _document, _write


FONT_FILES = {
    "DejaVuSans": ("assets", "DejaVuSans.ttf"),
    "Helvetica": None,
    "Times-Roman": None,
    "Courier": None,
}

_WINDOWS_FONTS = {
    "Arial": "arial.ttf",
    "Arial Bold": "arialbd.ttf",
    "Calibri": "calibri.ttf",
    "Times New Roman": "times.ttf",
    "Georgia": "georgia.ttf",
    "Segoe UI": "segoeui.ttf",
    "Verdana": "verdana.ttf",
    "Consolas": "consola.ttf",
    "Tahoma": "tahoma.ttf",
}


def discover_system_fonts() -> dict[str, str | None]:
    """Return available font display names mapped to TTF paths (or None for PDF built-ins)."""
    fonts: dict[str, str | None] = {}
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    for name, rel in FONT_FILES.items():
        if rel is None:
            fonts[name] = None
        else:
            cand = base.joinpath(*rel)
            if cand.is_file():
                fonts[name] = str(cand)
    win_fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    if win_fonts.is_dir():
        for label, fname in _WINDOWS_FONTS.items():
            cand = win_fonts / fname
            if cand.is_file():
                fonts[label] = str(cand)
    return fonts


def _resolve_font_file(font_name: str) -> str | None:
    rel = FONT_FILES.get(font_name)
    if rel:
        base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
        candidate = base.joinpath(*rel)
        if candidate.is_file():
            return str(candidate)
    return discover_system_fonts().get(font_name)


def _match_available_font(raw_font: str, available: dict[str, str | None]) -> str:
    """Map an embedded PDF font name to the closest selectable font in `available`."""
    cleaned = str(raw_font or "").split("+", 1)[-1].lower()
    mapping = (
        ("times", ("Times New Roman", "Times-Roman")),
        ("arial", ("Arial", "Helvetica")),
        ("helv", ("Helvetica",)),
        ("calibri", ("Calibri", "DejaVuSans")),
        ("georgia", ("Georgia", "Times-Roman")),
        ("verdana", ("Verdana", "DejaVuSans")),
        ("tahoma", ("Tahoma", "DejaVuSans")),
        ("segoe", ("Segoe UI", "DejaVuSans")),
        ("consola", ("Consolas", "Courier")),
        ("cour", ("Courier",)),
        ("mono", ("Courier",)),
        ("dejavu", ("DejaVuSans",)),
    )
    for token, candidates in mapping:
        if token in cleaned:
            for cand in candidates:
                if cand in available:
                    return cand
    if "DejaVuSans" in available:
        return "DejaVuSans"
    return next(iter(available), "Helvetica")


def _find_table_cells(page: fitz.Page) -> tuple[list[fitz.Rect], list[fitz.Rect]]:
    """Safely detect table bounding boxes and individual cell rectangles on `page`."""
    table_bboxes: list[fitz.Rect] = []
    cell_rects: list[fitz.Rect] = []
    try:
        found = page.find_tables()
        for tbl in getattr(found, "tables", []):
            tb = fitz.Rect(tbl.bbox)
            if not tb.is_empty and not tb.is_infinite:
                table_bboxes.append(tb)
            for raw_cell in getattr(tbl, "cells", []) or []:
                if not raw_cell:
                    continue
                cr = fitz.Rect(raw_cell)
                if not cr.is_empty and not cr.is_infinite and cr.width >= 4.0 and cr.height >= 4.0:
                    cell_rects.append(cr)
    except Exception:
        pass
    return table_bboxes, cell_rects


def _containing_cell(box: fitz.Rect, cell_rects: list[fitz.Rect]) -> fitz.Rect | None:
    center = fitz.Point((box.x0 + box.x1) / 2.0, (box.y0 + box.y1) / 2.0)
    matches = [cr for cr in cell_rects if cr.contains(center)]
    if not matches:
        return None
    return min(matches, key=lambda r: r.width * r.height)


def sample_background_color(
    page: fitz.Page,
    box: fitz.Rect,
    clip_rect: fitz.Rect | None = None,
) -> tuple[float, float, float]:
    """Sample median RGB background color from a 2px perimeter around `box`."""
    try:
        padded = fitz.Rect(box.x0 - 4, box.y0 - 4, box.x1 + 4, box.y1 + 4) & page.rect
        if clip_rect is not None and not clip_rect.is_empty:
            clipped = padded & clip_rect
            if not clipped.is_empty and clipped.width >= 4 and clipped.height >= 4:
                padded = clipped
        if padded.is_empty or padded.width < 4 or padded.height < 4:
            return (1.0, 1.0, 1.0)
        pix = page.get_pixmap(dpi=72, clip=padded, alpha=False)
        if pix.width < 4 or pix.height < 4 or pix.n < 3:
            return (1.0, 1.0, 1.0)
        samples = pix.samples
        stride = pix.width * pix.n
        rs, gs, bs = [], [], []
        for y in range(pix.height):
            for x in range(pix.width):
                if y < 2 or y >= pix.height - 2 or x < 2 or x >= pix.width - 2:
                    off = y * stride + x * pix.n
                    rs.append(samples[off])
                    gs.append(samples[off + 1])
                    bs.append(samples[off + 2])
        if not rs:
            return (1.0, 1.0, 1.0)
        return (
            round(statistics.median(rs) / 255.0, 3),
            round(statistics.median(gs) / 255.0, 3),
            round(statistics.median(bs) / 255.0, 3),
        )
    except Exception:
        return (1.0, 1.0, 1.0)


def _int_color_to_rgb(color_int: int) -> tuple[float, float, float]:
    r = ((color_int >> 16) & 0xFF) / 255.0
    g = ((color_int >> 8) & 0xFF) / 255.0
    b = (color_int & 0xFF) / 255.0
    return (round(r, 3), round(g, 3), round(b, 3))


def list_text_blocks(source: str, page_index: int, password: str | None = None) -> list[dict]:
    """Extract editable text blocks (splitting table cells individually) with font metadata."""
    doc = _document(source, password)
    try:
        if not 0 <= page_index < len(doc):
            raise ValueError("Sayfa numarası geçersiz.")
        page = doc[page_index]
        available_fonts = discover_system_fonts()
        _, cell_rects = _find_table_cells(page)
        raw = page.get_text("dict", sort=True)

        normal_buckets: dict[int, list[tuple[tuple[int, int], str, list[float], list[tuple[float, float, float]], list[str], fitz.Rect]]] = {}
        cell_buckets: dict[int, list[tuple[tuple[int, int], str, list[float], list[tuple[float, float, float]], list[str], fitz.Rect]]] = {}

        for raw_idx, block in enumerate(raw.get("blocks", [])):
            if block.get("type") != 0:
                continue
            for line_idx, line in enumerate(block.get("lines", [])):
                for span in line.get("spans", []):
                    text = span.get("text", "")
                    if not text.strip():
                        continue
                    srect = fitz.Rect(span["bbox"])
                    if srect.is_empty:
                        continue
                    sz = float(span.get("size", 11.0))
                    col = _int_color_to_rgb(int(span.get("color", 0)))
                    fname = str(span.get("font", ""))
                    matched_cell = _containing_cell(srect, cell_rects) if cell_rects else None
                    if matched_cell is not None:
                        cell_key = cell_rects.index(matched_cell)
                        cell_buckets.setdefault(cell_key, []).append(
                            ((raw_idx, line_idx), text, [sz], [col], [fname], srect)
                        )
                    else:
                        normal_buckets.setdefault(raw_idx, []).append(
                            ((raw_idx, line_idx), text, [sz], [col], [fname], srect)
                        )

        def _build_entry(items, raw_idx: int, cell_rect: fitz.Rect | None) -> dict | None:
            line_groups: dict[tuple[int, int], list[str]] = {}
            sizes: list[float] = []
            colors: list[tuple[float, float, float]] = []
            raw_fonts: list[str] = []
            union = fitz.Rect()
            for key, text, sz_l, col_l, fn_l, srect in items:
                line_groups.setdefault(key, []).append(text)
                sizes.extend(sz_l)
                colors.extend(col_l)
                raw_fonts.extend(fn_l)
                union = srect if union.is_empty else (union | srect)
            lines_text = ["".join(parts).rstrip() for parts in line_groups.values()]
            lines_text = [ln for ln in lines_text if ln.strip()]
            full_text = "\n".join(lines_text).strip()
            if not full_text or union.is_empty:
                return None
            source_font = raw_fonts[0] if raw_fonts else ""
            entry = {
                "index": 0,
                "raw_index": raw_idx,
                "bbox": tuple(round(float(v), 2) for v in union),
                "text": full_text,
                "font_size": round(statistics.median(sizes), 1) if sizes else 11.0,
                "color": colors[0] if colors else (0.0, 0.0, 0.0),
                "line_count": len(lines_text),
                "source_font": source_font,
                "font_name": _match_available_font(source_font, available_fonts),
                "in_table": cell_rect is not None,
            }
            if cell_rect is not None:
                entry["cell_bbox"] = tuple(round(float(v), 2) for v in cell_rect)
            return entry

        blocks = []
        for raw_idx, items in normal_buckets.items():
            entry = _build_entry(items, raw_idx, None)
            if entry:
                blocks.append(entry)
        for cell_idx, items in cell_buckets.items():
            entry = _build_entry(items, -1 - cell_idx, cell_rects[cell_idx])
            if entry:
                blocks.append(entry)

        blocks.sort(key=lambda b: (round(b["bbox"][1], 1), round(b["bbox"][0], 1)))
        for idx, b in enumerate(blocks):
            b["index"] = idx
        return blocks
    finally:
        doc.close()


def _overlap_area(a: fitz.Rect, b: fitz.Rect) -> float:
    inter = a & b
    if inter.is_empty:
        return 0.0
    return inter.width * inter.height


def replace_text_block(
    source: str,
    output: str,
    page_index: int,
    rect: tuple[float, float, float, float],
    new_text: str,
    font_name: str = "DejaVuSans",
    font_size: float = 11.0,
    color: tuple[float, float, float] = (0.0, 0.0, 0.0),
    align: int = 0,
    bg_color: tuple[float, float, float] | str | None = "auto",
    password: str | None = None,
    allow_overflow: bool = False,
) -> Path:
    """Permanently redact text inside `rect` and reflow `new_text` within safe bounds."""
    if align not in (0, 1, 2, 3):
        raise ValueError("Hizalama 0 (sol), 1 (orta), 2 (sağ) veya 3 (iki yana) olmalıdır.")
    if not (4.0 <= float(font_size) <= 96.0):
        raise ValueError("Yazı tipi boyutu 4 ile 96 pt arasında olmalıdır.")
    doc = _document(source, password)
    try:
        if not 0 <= page_index < len(doc):
            raise ValueError("Sayfa numarası geçersiz.")
        page = doc[page_index]
        box = fitz.Rect(*rect)
        if box.is_empty or box.is_infinite or not page.rect.intersects(box):
            raise ValueError("Düzenlenecek metin bloğu geçersiz.")

        table_bboxes, cell_rects = _find_table_cells(page)
        matched_cell = _containing_cell(box, cell_rects) if cell_rects else None
        raw_blocks = page.get_text("dict").get("blocks", [])

        clip_bg: fitz.Rect | None = None
        if matched_cell is not None:
            inner_cell = fitz.Rect(
                matched_cell.x0 + 1.2,
                matched_cell.y0 + 1.2,
                matched_cell.x1 - 1.2,
                matched_cell.y1 - 1.2,
            )
            if inner_cell.is_empty or inner_cell.width < 4.0 or inner_cell.height < 4.0:
                inner_cell = matched_cell
            clipped_box = box & inner_cell
            redact_box = clipped_box if not clipped_box.is_empty else box
            clip_bg = inner_cell
            target_box = fitz.Rect(
                matched_cell.x0 + 2.0,
                matched_cell.y0 + 1.0,
                max(matched_cell.x0 + 10.0, matched_cell.x1 - 2.0),
                max(matched_cell.y0 + 6.0, matched_cell.y1 - 1.5),
            )
            safe_y1 = target_box.y1
        else:
            redact_box = box
            target_box = fitz.Rect(
                max(4.0, box.x0),
                max(4.0, box.y0),
                min(page.rect.x1 - 4.0, max(box.x1, box.x0 + 40.0)),
                min(page.rect.y1 - 4.0, max(box.y1, box.y0 + font_size * 1.6)),
            )
            safe_y1 = page.rect.y1 - 8.0
            if not allow_overflow:
                box_area = max(1.0, box.width * box.height)
                for ob in raw_blocks:
                    ob_type = ob.get("type")
                    if ob_type not in (0, 1):
                        continue
                    ob_rect = fitz.Rect(ob["bbox"])
                    if ob_rect.is_empty:
                        continue
                    if ob_type == 0:
                        min_area = max(1.0, min(box_area, ob_rect.width * ob_rect.height))
                        if _overlap_area(box, ob_rect) >= 0.25 * min_area:
                            continue
                    # Horizontal overlap with target_box?
                    if ob_rect.x1 <= target_box.x0 or ob_rect.x0 >= target_box.x1:
                        continue
                    if ob_rect.y0 >= box.y1 - 1.5:
                        safe_y1 = min(safe_y1, ob_rect.y0 - 3.0)
                for tb in table_bboxes:
                    if tb.x1 <= target_box.x0 or tb.x0 >= target_box.x1:
                        continue
                    if tb.y0 >= box.y1 - 1.5:
                        safe_y1 = min(safe_y1, tb.y0 - 3.0)
            safe_y1 = max(target_box.y1, safe_y1)

        if bg_color == "auto":
            fill_rgb = sample_background_color(page, redact_box, clip_rect=clip_bg)
        elif bg_color is None:
            fill_rgb = (1.0, 1.0, 1.0)
        else:
            fill_rgb = tuple(max(0.0, min(1.0, float(c))) for c in bg_color)

        page.add_redact_annot(redact_box, fill=fill_rgb, cross_out=False)
        page.apply_redactions(images=0, graphics=0, text=0)

        cleaned = new_text.strip()
        if cleaned:
            font_file = _resolve_font_file(font_name)
            if font_file:
                page.insert_font(fontname="QuantoriaBlockFont", fontfile=font_file)
                fname = "QuantoriaBlockFont"
            else:
                builtin_map = {
                    "Helvetica": "helv",
                    "Times-Roman": "tiro",
                    "Courier": "cour",
                }
                fname = builtin_map.get(font_name, "helv")
                try:
                    cleaned.encode("latin-1")
                except UnicodeEncodeError:
                    fallback = _resolve_font_file("DejaVuSans")
                    if not fallback:
                        raise ValueError("Türkçe/Unicode karakterler için DejaVuSans gereklidir.")
                    page.insert_font(fontname="QuantoriaBlockFont", fontfile=fallback)
                    fname = "QuantoriaBlockFont"

            rgb = tuple(max(0.0, min(1.0, float(c))) for c in color)
            expand_y1 = (page.rect.y1 - 8.0) if (allow_overflow and matched_cell is None) else safe_y1
            expanded_box = fitz.Rect(target_box.x0, target_box.y0, target_box.x1, expand_y1)

            inserted = False
            attempts = [
                (target_box, (0.0, -0.5, -1.0)),
                (expanded_box, (0.0, -0.5, -1.0, -1.5, -2.0, -3.0, -4.0, -5.0, -6.0)),
            ]
            for area, steps in attempts:
                for step in steps:
                    sz = max(6.0, float(font_size) + step)
                    rc = page.insert_textbox(
                        area,
                        cleaned,
                        fontsize=sz,
                        fontname=fname,
                        color=rgb,
                        align=align,
                        overlay=True,
                    )
                    if rc >= 0:
                        inserted = True
                        break
                if inserted:
                    break
            if not inserted:
                raise ValueError(
                    "Yeni metin altındaki içerikle veya tablo sınırıyla çakışmadan bu alana sığmadı. "
                    "Daha kısa metin veya daha küçük punto seçin."
                )

        return _write(doc, source, output)
    finally:
        doc.close()


def add_vector_annotation(
    source: str,
    output: str,
    page_index: int,
    shape: str,
    geometry,
    stroke_color: tuple[float, float, float] = (0.85, 0.15, 0.15),
    fill_color: tuple[float, float, float] | None = None,
    width: float = 2.0,
    opacity: float = 1.0,
    author: str = "",
    password: str | None = None,
) -> Path:
    """Add real PDF vector annotations: rect, circle, line, arrow, or ink."""
    if shape not in {"rect", "circle", "line", "arrow", "ink"}:
        raise ValueError("Desteklenmeyen vektör şekil türü.")
    if not (0.5 <= float(width) <= 24.0):
        raise ValueError("Çizgi kalınlığı 0.5 ile 24 arasında olmalıdır.")
    if not (0.05 <= float(opacity) <= 1.0):
        raise ValueError("Opaklık 0.05 ile 1.0 arasında olmalıdır.")

    stroke = tuple(max(0.0, min(1.0, float(c))) for c in stroke_color)
    fill = tuple(max(0.0, min(1.0, float(c))) for c in fill_color) if fill_color else None

    doc = _document(source, password)
    try:
        if not 0 <= page_index < len(doc):
            raise ValueError("Sayfa numarası geçersiz.")
        page = doc[page_index]

        if shape in {"rect", "circle"}:
            rect = fitz.Rect(*geometry)
            if rect.is_empty or not page.rect.intersects(rect):
                raise ValueError("Şekil alanı sayfa sınırları içinde olmalıdır.")
            annot = page.add_rect_annot(rect) if shape == "rect" else page.add_circle_annot(rect)
            colors = {"stroke": stroke}
            if fill is not None:
                colors["fill"] = fill
            annot.set_colors(**colors)
        elif shape in {"line", "arrow"}:
            p1, p2 = geometry
            pt1, pt2 = fitz.Point(*p1), fitz.Point(*p2)
            if math.hypot(pt2.x - pt1.x, pt2.y - pt1.y) < 3.0:
                raise ValueError("Çizgi uzunluğu en az 3 pt olmalıdır.")
            annot = page.add_line_annot(pt1, pt2)
            annot.set_colors(stroke=stroke)
            if shape == "arrow":
                annot.set_line_ends(fitz.PDF_ANNOT_LE_NONE, fitz.PDF_ANNOT_LE_CLOSED_ARROW)
        else:
            strokes = [[tuple(map(float, pt)) for pt in path] for path in geometry if len(path) >= 2]
            if not strokes:
                raise ValueError("Serbest çizim için en az iki nokta gereklidir.")
            annot = page.add_ink_annot(strokes)
            annot.set_colors(stroke=stroke)

        annot.set_border(width=float(width))
        annot.set_opacity(float(opacity))
        from annotation_manager import ensure_annot_nm, pdf_timestamp
        ts = pdf_timestamp()
        info = {"creationDate": ts, "modDate": ts}
        if author:
            info["title"] = author
        annot.set_info(info)
        annot.update()
        ensure_annot_nm(doc, annot.xref)
        return _write(doc, source, output)
    finally:
        doc.close()


def get_bookmarks(source: str, password: str | None = None) -> list[list]:
    """Return PDF outline/TOC as [[level, title, page_1based], ...]."""
    doc = _document(source, password)
    try:
        toc = doc.get_toc(simple=True)
        return [[int(lvl), str(title), int(page)] for lvl, title, page in toc]
    finally:
        doc.close()


def set_bookmarks(source: str, output: str, entries: list[list], password: str | None = None) -> Path:
    """Write PDF outline/TOC entries [[level, title, page_1based], ...]."""
    doc = _document(source, password)
    try:
        cleaned = []
        total = len(doc)
        for item in entries:
            if len(item) < 3:
                raise ValueError("Her yer imi [seviye, başlık, sayfa] biçiminde olmalıdır.")
            lvl = int(item[0])
            title = str(item[1]).strip()
            page = int(item[2])
            if lvl < 1 or not title or not 1 <= page <= total:
                raise ValueError(f"Geçersiz yer imi: {item}")
            cleaned.append([lvl, title, page])
        if cleaned and cleaned[0][0] != 1:
            cleaned[0][0] = 1
        doc.set_toc(cleaned)
        return _write(doc, source, output)
    finally:
        doc.close()


def auto_generate_bookmarks(
    source: str,
    output: str,
    min_font_ratio: float = 1.18,
    max_entries: int = 120,
    password: str | None = None,
) -> tuple[Path, int]:
    """Automatically detect heading-sized lines and write a hierarchical PDF outline."""
    doc = _document(source, password)
    try:
        span_sizes = []
        candidates = []
        for page_idx, page in enumerate(doc):
            d = page.get_text("dict")
            for block in d.get("blocks", []):
                if block.get("type") != 0:
                    continue
                for line in block.get("lines", []):
                    spans = line.get("spans", [])
                    text = "".join(s.get("text", "") for s in spans).strip()
                    if not text or len(text) > 120:
                        continue
                    sizes = [float(s.get("size", 0)) for s in spans if s.get("text", "").strip()]
                    if not sizes:
                        continue
                    max_sz = max(sizes)
                    span_sizes.extend(sizes)
                    candidates.append((page_idx + 1, max_sz, text))

        if not span_sizes:
            raise ValueError("Belgede başlık tespiti için seçilebilir metin bulunamadı.")

        body_size = statistics.median(span_sizes)
        threshold = body_size * float(min_font_ratio)
        headings = [c for c in candidates if c[1] >= threshold]
        if not headings:
            raise ValueError("Gövde metninden belirgin biçimde büyük başlık bulunamadı.")

        unique_sizes = sorted({round(h[1], 1) for h in headings}, reverse=True)
        size_to_level = {sz: min(3, i + 1) for i, sz in enumerate(unique_sizes)}

        toc = []
        for page_num, sz, text in headings[:max_entries]:
            lvl = size_to_level[round(sz, 1)]
            if not toc:
                lvl = 1
            elif lvl > toc[-1][0] + 1:
                lvl = toc[-1][0] + 1
            toc.append([lvl, text, page_num])

        doc.set_toc(toc)
        saved = _write(doc, source, output)
        return saved, len(toc)
    finally:
        doc.close()
