"""Page engineering: crop, standardize page size, N-up imposition, and booklet layout."""
from __future__ import annotations

from pathlib import Path
import fitz

from pro_tools import _document, _write


PAGE_SIZES_PT = {
    "A4": (595.28, 841.89),
    "A3": (841.89, 1190.55),
    "A5": (419.53, 595.28),
    "Letter": (612.0, 792.0),
    "Legal": (612.0, 1008.0),
}


def crop_pages(
    source: str,
    output: str,
    page_indices: list[int] | None,
    margins_mm: tuple[float, float, float, float],
    password: str | None = None,
) -> Path:
    """Crop selected pages by (left, top, right, bottom) margins in millimeters."""
    left_mm, top_mm, right_mm, bottom_mm = (float(v) for v in margins_mm)
    if any(v < 0 for v in (left_mm, top_mm, right_mm, bottom_mm)):
        raise ValueError("Kırpma kenar boşlukları negatif olamaz.")
    mm_to_pt = 72.0 / 25.4
    dl, dt, dr, db = left_mm * mm_to_pt, top_mm * mm_to_pt, right_mm * mm_to_pt, bottom_mm * mm_to_pt

    doc = _document(source, password)
    try:
        targets = list(range(len(doc))) if page_indices is None else list(dict.fromkeys(page_indices))
        if not targets or any(i < 0 or i >= len(doc) for i in targets):
            raise ValueError("Geçerli sayfa seçilmedi.")
        for idx in targets:
            page = doc[idx]
            cur = page.cropbox
            new_rect = fitz.Rect(cur.x0 + dl, cur.y0 + dt, cur.x1 - dr, cur.y1 - db)
            if new_rect.width < 36 or new_rect.height < 36:
                raise ValueError(f"Sayfa {idx + 1} için kırpma alanı çok küçük.")
            page.set_cropbox(new_rect)
        return _write(doc, source, output)
    finally:
        doc.close()


def resize_pages(
    source: str,
    output: str,
    page_indices: list[int] | None,
    target_size: str = "A4",
    landscape: bool = False,
    password: str | None = None,
) -> Path:
    """Scale and center selected pages onto a standard page size (e.g. A4, Letter)."""
    if target_size not in PAGE_SIZES_PT:
        raise ValueError(f"Desteklenmeyen sayfa boyutu: {target_size}")
    w, h = PAGE_SIZES_PT[target_size]
    if landscape:
        w, h = h, w

    src = _document(source, password)
    out = fitz.open()
    try:
        targets = set(range(len(src))) if page_indices is None else set(page_indices)
        if not targets or any(i < 0 or i >= len(src) for i in targets):
            raise ValueError("Geçerli sayfa seçilmedi.")
        for idx in range(len(src)):
            if idx not in targets:
                out.insert_pdf(src, from_page=idx, to_page=idx)
                continue
            sp = src[idx]
            new_page = out.new_page(width=w, height=h)
            sw, sh = sp.rect.width, sp.rect.height
            scale = min(w / max(1.0, sw), h / max(1.0, sh))
            dw, dh = sw * scale, sh * scale
            dx, dy = (w - dw) / 2.0, (h - dh) / 2.0
            new_page.show_pdf_page(fitz.Rect(dx, dy, dx + dw, dy + dh), src, idx, keep_proportion=True)
        return _write(out, source, output)
    finally:
        out.close()
        src.close()


def impose_nup(
    source: str,
    output: str,
    n_up: int = 2,
    target_size: str = "A4",
    landscape: bool = True,
    margin_pt: float = 12.0,
    password: str | None = None,
) -> Path:
    """Place 2, 4, or 6 pages per sheet (N-Up imposition)."""
    if n_up not in (2, 4, 6):
        raise ValueError("Sayfa başına yerleşim 2, 4 veya 6 olmalıdır.")
    if target_size not in PAGE_SIZES_PT:
        raise ValueError(f"Desteklenmeyen sayfa boyutu: {target_size}")
    w, h = PAGE_SIZES_PT[target_size]
    if landscape:
        w, h = h, w
    cols, rows = {2: (2, 1), 4: (2, 2), 6: (3, 2)}[n_up]
    if not landscape and n_up == 2:
        cols, rows = 1, 2
    elif not landscape and n_up == 6:
        cols, rows = 2, 3

    src = _document(source, password)
    out = fitz.open()
    try:
        total = len(src)
        cell_w = (w - margin_pt * (cols + 1)) / cols
        cell_h = (h - margin_pt * (rows + 1)) / rows
        for start in range(0, total, n_up):
            sheet = out.new_page(width=w, height=h)
            for slot in range(n_up):
                idx = start + slot
                if idx >= total:
                    break
                r, c = divmod(slot, cols)
                x0 = margin_pt + c * (cell_w + margin_pt)
                y0 = margin_pt + r * (cell_h + margin_pt)
                sheet.show_pdf_page(
                    fitz.Rect(x0, y0, x0 + cell_w, y0 + cell_h),
                    src,
                    idx,
                    keep_proportion=True,
                )
        return _write(out, source, output)
    finally:
        out.close()
        src.close()


def impose_booklet(
    source: str,
    output: str,
    target_size: str = "A4",
    margin_pt: float = 10.0,
    password: str | None = None,
) -> Path:
    """Saddle-stitch booklet imposition: pads to multiple of 4 and pairs [N,1], [2,N-1], ..."""
    if target_size not in PAGE_SIZES_PT:
        raise ValueError(f"Desteklenmeyen sayfa boyutu: {target_size}")
    # Landscape sheet holds 2 portrait pages side-by-side
    pw, ph = PAGE_SIZES_PT[target_size]
    sheet_w, sheet_h = max(pw, ph), min(pw, ph)

    src = _document(source, password)
    out = fitz.open()
    try:
        n = len(src)
        padded = ((n + 3) // 4) * 4
        half_w = (sheet_w - margin_pt * 3) / 2.0
        cell_h = sheet_h - margin_pt * 2

        left_rect = fitz.Rect(margin_pt, margin_pt, margin_pt + half_w, margin_pt + cell_h)
        right_rect = fitz.Rect(margin_pt * 2 + half_w, margin_pt, margin_pt * 2 + half_w * 2, margin_pt + cell_h)

        for i in range(padded // 2):
            sheet = out.new_page(width=sheet_w, height=sheet_h)
            if i % 2 == 0:
                left_idx = padded - 1 - i
                right_idx = i
            else:
                left_idx = i
                right_idx = padded - 1 - i
            if left_idx < n:
                sheet.show_pdf_page(left_rect, src, left_idx, keep_proportion=True)
            if right_idx < n:
                sheet.show_pdf_page(right_rect, src, right_idx, keep_proportion=True)
        return _write(out, source, output)
    finally:
        out.close()
        src.close()


def compute_polygon_metrics(
    points: list[tuple[float, float]],
    unit: str = "cm",
    scale_per_pt: float = 2.54 / 72.0,
) -> tuple[float, float]:
    """Compute (area, perimeter) in `unit^2` and `unit` using the Shoelace formula."""
    if len(points) < 3:
        raise ValueError("Alan ölçümü için en az 3 köşe noktası seçin.")
    if scale_per_pt <= 0:
        raise ValueError("Ölçek çarpanı pozitif olmalıdır.")
    pts = [(float(x), float(y)) for x, y in points]
    n = len(pts)
    perim_pt = sum(
        ((pts[(i + 1) % n][0] - pts[i][0]) ** 2 + (pts[(i + 1) % n][1] - pts[i][1]) ** 2) ** 0.5
        for i in range(n)
    )
    shoelace = abs(
        sum(pts[i][0] * pts[(i + 1) % n][1] - pts[(i + 1) % n][0] * pts[i][1] for i in range(n))
    ) * 0.5
    perimeter = perim_pt * scale_per_pt
    area = shoelace * (scale_per_pt ** 2)
    return round(area, 2), round(perimeter, 2)


def add_area_perimeter_measurement(
    source: str,
    output: str,
    page_index: int,
    points: list[tuple[float, float]],
    unit: str = "cm",
    scale_per_pt: float = 2.54 / 72.0,
    author: str = "",
    password: str | None = None,
) -> tuple[Path, float, float]:
    """Add a real PDF polygon annotation storing computed area and perimeter."""
    area, perimeter = compute_polygon_metrics(points, unit=unit, scale_per_pt=scale_per_pt)
    doc = _document(source, password)
    try:
        if not 0 <= page_index < len(doc):
            raise ValueError("Sayfa numarası geçersiz.")
        page = doc[page_index]
        fitz_pts = [fitz.Point(float(x), float(y)) * page.derotation_matrix for x, y in points]
        annot = page.add_polygon_annot(fitz_pts)
        annot.set_colors(stroke=(0.08, 0.45, 0.85), fill=(0.2, 0.6, 0.95))
        annot.set_border(width=1.8)
        annot.set_opacity(0.35)
        label = f"Alan: {area} {unit}² | Çevre: {perimeter} {unit}"
        annot.set_info(title=author or "Quantoria Ölçüm", content=label, subject="2D Alan ve Çevre")
        annot.update()
        saved = _write(doc, source, output)
        return saved, area, perimeter
    finally:
        doc.close()


def compress_pdf_smart(
    source: str,
    output: str,
    image_dpi: int = 150,
    jpeg_quality: int = 75,
    password: str | None = None,
) -> tuple[Path, int, int]:
    """Compress embedded raster images while preserving vector text/art, returning (path, old_bytes, new_bytes)."""
    from io import BytesIO
    from PIL import Image

    if not (50 <= int(image_dpi) <= 600):
        raise ValueError("Görsel DPI değeri 50 ile 600 arasında olmalıdır.")
    if not (20 <= int(jpeg_quality) <= 95):
        raise ValueError("JPEG kalitesi 20 ile 95 arasında olmalıdır.")

    src_path = Path(source).expanduser().resolve()
    old_size = src_path.stat().st_size if src_path.is_file() else 0
    doc = _document(source, password)
    processed_xrefs: set[int] = set()
    try:
        for page in doc:
            for info in page.get_image_info(xrefs=True):
                xref = int(info.get("xref", 0))
                if xref <= 0 or xref in processed_xrefs:
                    continue
                processed_xrefs.add(xref)
                bbox = fitz.Rect(info["bbox"])
                if bbox.is_empty:
                    continue
                try:
                    extracted = doc.extract_image(xref)
                    raw_bytes = extracted.get("image")
                    if not raw_bytes:
                        continue
                    with Image.open(BytesIO(raw_bytes)) as im:
                        if im.mode not in ("RGB", "L"):
                            im = im.convert("RGB")
                        max_w = max(64, int((bbox.width / 72.0) * image_dpi))
                        max_h = max(64, int((bbox.height / 72.0) * image_dpi))
                        if im.width > max_w or im.height > max_h:
                            im.thumbnail((max_w, max_h), Image.Resampling.LANCZOS)
                        buf = BytesIO()
                        im.save(buf, format="JPEG", quality=int(jpeg_quality), optimize=True)
                        new_bytes = buf.getvalue()
                        if len(new_bytes) < len(raw_bytes):
                            page.replace_image(xref, stream=new_bytes)
                except Exception:
                    continue
        saved = _write(doc, source, output)
        new_size = Path(saved).stat().st_size if Path(saved).is_file() else 0
        return saved, old_size, new_size
    finally:
        doc.close()
