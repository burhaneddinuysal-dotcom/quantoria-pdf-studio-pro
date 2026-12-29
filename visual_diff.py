"""Visual pixel-level + text-level PDF comparison engine and report exporter (PyMuPDF-free)."""
from __future__ import annotations

import base64
import difflib
from html import escape
from io import BytesIO
from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageDraw
import pypdfium2 as pdfium


def _diff_font_file() -> str | None:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    candidate = base / "assets" / "DejaVuSans.ttf"
    return str(candidate) if candidate.is_file() else None


def _open_pdfium(path: str, password: str | None = None) -> pdfium.PdfDocument:
    target = Path(path).expanduser().resolve()
    if not target.is_file():
        raise FileNotFoundError(f"PDF bulunamadı: {target}")
    try:
        doc = pdfium.PdfDocument(str(target), password=password)
        try:
            doc.init_forms(config=pdfium.raw.FPDF_FORMFILLINFO(version=2, xfa_disabled=True))
        except Exception:
            pass
        return doc
    except Exception as exc:
        msg = str(exc).lower()
        if "password" in msg or "security" in msg:
            raise ValueError("PDF parolası eksik veya hatalı.") from exc
        raise


def _page_text(page: pdfium.PdfPage) -> list[str]:
    tp = page.get_textpage()
    try:
        return tp.get_text_range().splitlines()
    finally:
        tp.close()


def _render_rgb(page: pdfium.PdfPage, dpi: int) -> np.ndarray:
    scale = max(0.1, float(dpi) / 72.0)
    bitmap = page.render(scale=scale)
    try:
        with bitmap.to_pil() as pil_img:
            rgb = pil_img.convert("RGB")
            try:
                return np.array(rgb, dtype=np.uint8)
            finally:
                rgb.close()
    finally:
        bitmap.close()


def _pad_to_match(a: np.ndarray, b: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    h = max(a.shape[0], b.shape[0])
    w = max(a.shape[1], b.shape[1])
    if a.shape[:2] != (h, w):
        canvas = np.full((h, w, 3), 255, dtype=np.uint8)
        canvas[:a.shape[0], :a.shape[1]] = a
        a = canvas
    if b.shape[:2] != (h, w):
        canvas = np.full((h, w, 3), 255, dtype=np.uint8)
        canvas[:b.shape[0], :b.shape[1]] = b
        b = canvas
    return a, b


def _changed_regions(mask: np.ndarray, cell: int = 24) -> list[tuple[int, int, int, int]]:
    """Group changed pixels into coarse rectangular regions for fast highlighting."""
    h, w = mask.shape
    boxes = []
    for y0 in range(0, h, cell):
        y1 = min(h, y0 + cell)
        for x0 in range(0, w, cell):
            x1 = min(w, x0 + cell)
            if mask[y0:y1, x0:x1].any():
                boxes.append((x0, y0, x1, y1))
    return boxes


def _png_bytes(arr: np.ndarray) -> bytes:
    buf = BytesIO()
    Image.fromarray(arr, mode="RGB").save(buf, format="PNG")
    return buf.getvalue()


def compare_visual(
    path_a: str,
    path_b: str,
    dpi: int = 110,
    threshold: int = 20,
    password_a: str | None = None,
    password_b: str | None = None,
) -> dict:
    """Compare two PDFs visually (pixel diff + overlay) and textually page-by-page."""
    doc_a = _open_pdfium(path_a, password_a)
    doc_b = _open_pdfium(path_b, password_b)
    try:
        count_a, count_b = len(doc_a), len(doc_b)
        total = max(count_a, count_b)
        pages = []
        changed_pages = 0

        for idx in range(total):
            has_a = idx < count_a
            has_b = idx < count_b
            page_a = doc_a[idx] if has_a else None
            page_b = doc_b[idx] if has_b else None
            try:
                text_a = _page_text(page_a) if page_a is not None else []
                text_b = _page_text(page_b) if page_b is not None else []
                text_diff = "\n".join(
                    difflib.unified_diff(
                        text_a,
                        text_b,
                        fromfile=f"A - Sayfa {idx + 1}",
                        tofile=f"B - Sayfa {idx + 1}",
                        lineterm="",
                    )
                )

                if page_a is not None and page_b is not None:
                    arr_a = _render_rgb(page_a, dpi)
                    arr_b = _render_rgb(page_b, dpi)
                    arr_a, arr_b = _pad_to_match(arr_a, arr_b)
                elif page_a is not None:
                    arr_a = _render_rgb(page_a, dpi)
                    arr_b = np.full_like(arr_a, 255)
                else:
                    arr_b = _render_rgb(page_b, dpi)
                    arr_a = np.full_like(arr_b, 255)
            finally:
                if page_a is not None:
                    page_a.close()
                if page_b is not None:
                    page_b.close()

            diff_abs = np.max(np.abs(arr_a.astype(np.int16) - arr_b.astype(np.int16)), axis=2)
            mask = diff_abs > int(threshold)
            changed_px = int(mask.sum())
            total_px = int(mask.size)
            diff_pct = round((changed_px / max(1, total_px)) * 100.0, 2)

            # Build visual overlay: dim unchanged pixels slightly, paint changed pixels bright red
            overlay = (arr_b.astype(np.float32) * 0.65 + 255.0 * 0.35).astype(np.uint8)
            overlay[mask] = np.array([230, 35, 60], dtype=np.uint8)

            regions = _changed_regions(mask)
            if regions:
                img = Image.fromarray(overlay, mode="RGB")
                draw = ImageDraw.Draw(img)
                for rx0, ry0, rx1, ry1 in regions:
                    draw.rectangle([rx0, ry0, rx1, ry1], outline=(200, 20, 40), width=1)
                overlay = np.array(img)

            is_diff = changed_px > 0 or bool(text_diff)
            if is_diff:
                changed_pages += 1

            pages.append({
                "page": idx + 1,
                "in_a": has_a,
                "in_b": has_b,
                "diff_percent": diff_pct,
                "changed_pixels": changed_px,
                "changed_regions": len(regions),
                "different": is_diff,
                "text_diff": text_diff,
                "image_a": _png_bytes(arr_a),
                "image_b": _png_bytes(arr_b),
                "image_overlay": _png_bytes(overlay),
            })

        return {
            "path_a": str(path_a),
            "path_b": str(path_b),
            "pages_a": count_a,
            "pages_b": count_b,
            "total_pages": total,
            "changed_pages": changed_pages,
            "different": changed_pages > 0,
            "pages": pages,
        }
    finally:
        doc_a.close()
        doc_b.close()


def export_visual_diff_pdf(result: dict, output: str) -> Path:
    """Export a side-by-side + overlay visual diff PDF report using ReportLab."""
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas

    target = Path(output).expanduser().resolve()
    if target.suffix.lower() != ".pdf":
        raise ValueError("Çıktı uzantısı .pdf olmalıdır.")

    font_file = _diff_font_file()
    fname = "QntDiff"
    if fname not in pdfmetrics.getRegisteredFontNames():
        if font_file:
            pdfmetrics.registerFont(TTFont(fname, font_file))
        else:
            fname = "Helvetica"

    pw, ph = 841.89, 595.28  # A4 landscape
    c = canvas.Canvas(str(target), pagesize=(pw, ph))
    for item in result["pages"]:
        c.setFont(fname, 12)
        c.setFillColorRGB(0.1, 0.15, 0.3)
        c.drawString(
            24,
            ph - 28,
            f"Sayfa {item['page']} — Fark: %{item['diff_percent']} ({item['changed_regions']} bölge)",
        )
        col_w = (pw - 64) / 3.0
        col_h = ph - 72
        labels = [
            ("Belge A", item["image_a"]),
            ("Belge B", item["image_b"]),
            ("Görsel Fark", item["image_overlay"]),
        ]
        for i, (title, png) in enumerate(labels):
            x0 = 20 + i * (col_w + 12)
            c.setFont(fname, 9)
            c.setFillColorRGB(0.25, 0.25, 0.3)
            c.drawString(x0, ph - 46, title)
            c.drawImage(
                ImageReader(BytesIO(png)),
                x0,
                16,
                width=col_w,
                height=col_h,
                preserveAspectRatio=True,
                anchor="n",
            )
        c.showPage()
    c.save()
    return target


def export_visual_diff_html(result: dict, output: str) -> Path:
    """Export a standalone HTML visual + text comparison report."""
    target = Path(output).expanduser().resolve()
    if target.suffix.lower() not in {".html", ".htm"}:
        raise ValueError("Çıktı uzantısı .html olmalıdır.")
    sections = []
    for item in result["pages"]:
        b64_a = base64.b64encode(item["image_a"]).decode("ascii")
        b64_b = base64.b64encode(item["image_b"]).decode("ascii")
        b64_o = base64.b64encode(item["image_overlay"]).decode("ascii")
        diff_html = (
            f"<pre>{escape(item['text_diff'], quote=True)}</pre>"
            if item["text_diff"]
            else "<p><em>Metin farkı yok.</em></p>"
        )
        sections.append(
            f"<section class='page'>"
            f"<h2>Sayfa {item['page']} — Görsel Fark: %{item['diff_percent']} ({item['changed_regions']} bölge)</h2>"
            f"<div class='grid'>"
            f"<div><h4>Belge A</h4><img src='data:image/png;base64,{b64_a}'/></div>"
            f"<div><h4>Belge B</h4><img src='data:image/png;base64,{b64_b}'/></div>"
            f"<div><h4>Fark Haritası</h4><img src='data:image/png;base64,{b64_o}'/></div>"
            f"</div>{diff_html}</section>"
        )
    html = (
        "<!doctype html><html lang='tr'><head><meta charset='utf-8'/>"
        "<title>Quantoria PDF Görsel Karşılaştırma Raporu</title>"
        "<style>body{font-family:Segoe UI,sans-serif;background:#f5f7fb;margin:24px;color:#172135}"
        ".page{background:#fff;border:1px solid #d9e1ef;border-radius:10px;padding:16px;margin-bottom:20px}"
        ".grid{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}"
        "img{width:100%;border:1px solid #cfd8ea;border-radius:6px}"
        "pre{background:#0f172a;color:#e2e8f0;padding:12px;border-radius:6px;overflow:auto}</style>"
        "</head><body>"
        f"<h1>Quantoria PDF Karşılaştırma Raporu</h1>"
        f"<p>Değişen sayfa: {result['changed_pages']} / {result['total_pages']}</p>"
        + "".join(sections)
        + "</body></html>"
    )
    target.write_text(html, encoding="utf-8")
    return target
