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


def sample_background_color(page: fitz.Page, box: fitz.Rect) -> tuple[float, float, float]:
    """Sample median RGB background color from a 2px perimeter around `box`."""
    try:
        padded = fitz.Rect(box.x0 - 4, box.y0 - 4, box.x1 + 4, box.y1 + 4) & page.rect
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
    """Extract editable text blocks with bbox, text, dominant font size, and color."""
    doc = _document(source, password)
    try:
        if not 0 <= page_index < len(doc):
            raise ValueError("Sayfa numarası geçersiz.")
        page = doc[page_index]
        raw = page.get_text("dict", sort=True)
        blocks = []
        for idx, block in enumerate(raw.get("blocks", [])):
            if block.get("type") != 0:
                continue
            lines_text = []
            sizes = []
            colors = []
            for line in block.get("lines", []):
                spans = line.get("spans", [])
                line_str = "".join(s.get("text", "") for s in spans).rstrip()
                if line_str:
                    lines_text.append(line_str)
                for s in spans:
                    if s.get("text", "").strip():
                        sizes.append(float(s.get("size", 11.0)))
                        colors.append(_int_color_to_rgb(int(s.get("color", 0))))
            full_text = "\n".join(lines_text).strip()
            if not full_text:
                continue
            bbox = tuple(round(float(v), 2) for v in block["bbox"])
            blocks.append({
                "index": len(blocks),
                "raw_index": idx,
                "bbox": bbox,
                "text": full_text,
                "font_size": round(statistics.median(sizes), 1) if sizes else 11.0,
                "color": colors[0] if colors else (0.0, 0.0, 0.0),
                "line_count": len(lines_text),
            })
        return blocks
    finally:
        doc.close()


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
) -> Path:
    """Permanently redact text inside `rect` and reflow `new_text` within the block."""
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

        if bg_color == "auto":
            fill_rgb = sample_background_color(page, box)
        elif bg_color is None:
            fill_rgb = (1.0, 1.0, 1.0)
        else:
            fill_rgb = tuple(max(0.0, min(1.0, float(c))) for c in bg_color)

        page.add_redact_annot(box, fill=fill_rgb, cross_out=False)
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
                    "Times-Roman": "times",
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
            target_box = fitz.Rect(
                max(4.0, box.x0),
                max(4.0, box.y0),
                min(page.rect.x1 - 4.0, max(box.x1, box.x0 + 40.0)),
                min(page.rect.y1 - 4.0, max(box.y1, box.y0 + font_size * 1.6)),
            )

            # Try requested size first; if overflowing, expand downward up to page bottom,
            # then step down font size gently so multi-line paragraphs reflow cleanly.
            inserted = False
            candidate_boxes = [
                target_box,
                fitz.Rect(target_box.x0, target_box.y0, target_box.x1, page.rect.y1 - 8.0),
            ]
            for area in candidate_boxes:
                for step in (0.0, -1.0, -2.0, -3.5):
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
                raise ValueError("Yeni metin bloğa sığmadı. Daha kısa metin veya daha küçük punto seçin.")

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
        if author:
            annot.set_info(title=author)
        annot.update()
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
