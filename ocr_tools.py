"""Offline OCR adds an invisible text layer while retaining original page objects."""
from dataclasses import dataclass
import shutil
import tempfile
from contextlib import contextmanager
import math
from pathlib import Path
import sys

import fitz
from PIL import Image, ImageFilter

from advanced_pdf_tools import save_copy
from pro_tools import _document


@dataclass(frozen=True)
class OcrProgress:
    done: int
    total: int
    recognized: int
    skipped: int
    message: str


@dataclass(frozen=True)
class OcrResult:
    output: Path
    recognized: int
    skipped: int


def model_directory():
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / "assets" / "tessdata"


def installed_languages():
    return [code for code in ("tur", "eng") if (model_directory() / (code + ".traineddata")).is_file()]


@contextmanager
def ocr_model_path(languages):
    # Tesseract's Windows file API cannot reliably open non-ASCII paths.
    directory = model_directory()
    if str(directory).isascii():
        yield str(directory)
        return
    with tempfile.TemporaryDirectory(prefix="quantoria-ocr-models-") as temporary:
        destination = Path(temporary)
        for code in languages:
            shutil.copyfile(directory / (code + ".traineddata"), destination / (code + ".traineddata"))
        path = str(destination)
        if not path.isascii() and sys.platform == "win32":
            import ctypes
            buffer = ctypes.create_unicode_buffer(32768)
            count = ctypes.windll.kernel32.GetShortPathNameW(path, buffer, len(buffer))
            if 0 < count < len(buffer):
                path = buffer.value
        if not path.isascii():
            raise ValueError("OCR modelleri için Türkçe karakter içermeyen bir geçici klasör gerekir.")
        yield path


def _histogram_percentile(hist: list[int], total: int, fraction: float) -> int:
    acc = 0
    target = total * fraction
    for value, count in enumerate(hist):
        acc += count
        if acc >= target:
            return value
    return 255


def _enhance_low_quality_image(img: Image.Image) -> tuple[Image.Image, bool]:
    """Despeckle and stretch contrast only when a scan looks low-contrast or noisy."""
    gray = img.convert("L")
    hist = gray.histogram()
    total = max(1, sum(hist))
    p002 = _histogram_percentile(hist, total, 0.002)
    p95 = _histogram_percentile(hist, total, 0.95)

    med = gray.filter(ImageFilter.MedianFilter(size=3))
    g_bytes = gray.tobytes()
    m_bytes = med.tobytes()
    step = max(1, len(g_bytes) // 25000)
    sampled = range(0, len(g_bytes), step)
    noisy_px = sum(1 for i in sampled if abs(g_bytes[i] - m_bytes[i]) > 20)
    noise_ratio = noisy_px / max(1, len(sampled))

    low_contrast = (p95 < 240) or (p002 > 55) or ((p95 - p002) < 180)
    noisy = noise_ratio > 0.008
    if not (low_contrast or noisy):
        return gray, False

    out = gray
    if noisy:
        w, h = gray.size
        sw, sh = max(1, int(w * 0.55)), max(1, int(h * 0.55))
        out = gray.resize((sw, sh), Image.BILINEAR)
        out = out.filter(ImageFilter.MedianFilter(size=3))
        out = out.resize((w, h), Image.BICUBIC)

    out_hist = out.histogram()
    out_total = max(1, sum(out_hist))
    lo = _histogram_percentile(out_hist, out_total, 0.002)
    hi = max(lo + 20, _histogram_percentile(out_hist, out_total, 0.75) - 12)
    scale = 255.0 / (hi - lo)
    out = out.point(lambda v: 0 if v <= lo else (255 if v >= hi else int((v - lo) * scale)))
    return out, True


def _estimate_skew_angle(gray_img: Image.Image, max_angle: float = 10.0) -> float:
    """Estimate page skew angle in degrees via horizontal projection variance."""
    w, h = gray_img.size
    scale = min(1.0, 700.0 / max(1, w, h))
    small = gray_img.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.BILINEAR)

    hist = small.histogram()
    total = sum(hist)
    sum_total = sum(i * hist[i] for i in range(256))
    sum_b = 0
    w_b = 0
    max_var = -1.0
    thresh = 160
    for t in range(256):
        w_b += hist[t]
        if w_b == 0:
            continue
        w_f = total - w_b
        if w_f == 0:
            break
        sum_b += t * hist[t]
        m_b = sum_b / w_b
        m_f = (sum_total - sum_b) / w_f
        var = w_b * w_f * (m_b - m_f) ** 2
        if var > max_var:
            max_var = var
            thresh = t

    cutoff = min(thresh, 210)
    bw = small.point(lambda p: 255 if p < cutoff else 0, mode="L")
    if bw.getbbox() is None:
        return 0.0

    def score(ang: float) -> float:
        rot = bw.rotate(-ang, resample=Image.NEAREST, expand=False, fillcolor=0)
        rw, rh = rot.size
        data = rot.tobytes()
        s = 0.0
        for y in range(0, rh, 2):
            row = data[y * rw:(y + 1) * rw]
            cnt = row.count(255)
            s += cnt * cnt
        return s

    zero_sc = score(0.0)
    best_ang = 0.0
    best_sc = zero_sc
    for a in range(-int(max_angle), int(max_angle) + 1):
        if a == 0:
            continue
        sc = score(float(a))
        if sc > best_sc:
            best_sc = sc
            best_ang = float(a)

    ang = best_ang - 1.0
    hi = best_ang + 1.0
    while ang <= hi + 1e-6:
        sc = score(ang)
        if sc > best_sc:
            best_sc = sc
            best_ang = ang
        ang += 0.25

    if abs(best_ang) < 0.75 or best_sc < zero_sc * 1.05:
        return 0.0
    return round(best_ang, 2)


def _detect_two_column_split_x(gray_img: Image.Image) -> int | None:
    """Detect a clear vertical gutter between two text columns, returning pixel x or None."""
    w, h = gray_img.size
    scale = min(1.0, 600.0 / max(1, w, h))
    sw, sh = max(1, int(w * scale)), max(1, int(h * scale))
    small = gray_img.resize((sw, sh), Image.BILINEAR)
    bw = small.point(lambda p: 1 if p < 185 else 0, mode="L")
    data = bw.tobytes()
    col_sums = [0] * sw
    for y in range(sh):
        row = data[y * sw:(y + 1) * sw]
        for x in range(sw):
            if row[x]:
                col_sums[x] += 1

    nonzero = [x for x, c in enumerate(col_sums) if c >= 3]
    if len(nonzero) < 40:
        return None
    if (nonzero[-1] - nonzero[0]) < sw * 0.45:
        return None

    mid_lo = int(sw * 0.35)
    mid_hi = int(sw * 0.65)
    min_gutter = max(10, int(sw * 0.025))
    gutter_tol = max(1, int(sh * 0.004))

    best_len = 0
    best_center = 0
    run_start = None
    for x in range(mid_lo, mid_hi):
        if col_sums[x] <= gutter_tol:
            if run_start is None:
                run_start = x
        elif run_start is not None:
            length = x - run_start
            if length > best_len:
                best_len = length
                best_center = (run_start + x) // 2
            run_start = None
    if run_start is not None:
        length = mid_hi - run_start
        if length > best_len:
            best_len = length
            best_center = (run_start + mid_hi) // 2

    if best_len < min_gutter:
        return None

    split_s = best_center
    left_ink = sum(col_sums[:split_s])
    right_ink = sum(col_sums[split_s:])
    total_ink = left_ink + right_ink
    if total_ink < 100 or left_ink < total_ink * 0.18 or right_ink < total_ink * 0.18:
        return None

    left_rows = set()
    right_rows = set()
    for y in range(sh):
        row = data[y * sw:(y + 1) * sw]
        if any(row[:split_s]):
            left_rows.add(y)
        if any(row[split_s:]):
            right_rows.add(y)
    min_rows = min(len(left_rows), len(right_rows))
    if min_rows == 0 or len(left_rows & right_rows) < min_rows * 0.4:
        return None
    return int(round(split_s / scale))


def _apply_inverse_rotation_ctm(doc: fitz.Document, angle_deg: float) -> None:
    """Rotate invisible OCR text layer back onto the original skewed page coordinates."""
    op = doc[0]
    cx = op.rect.width / 2.0
    cy = op.rect.height / 2.0
    rad = math.radians(angle_deg)
    c, s = math.cos(rad), math.sin(rad)
    tx = cx - (c * cx - s * cy)
    ty = cy - (s * cx + c * cy)
    op.clean_contents()
    raw_stream = op.read_contents()
    contents = op.get_contents()
    if not contents:
        return
    wrapped = (
        f"q {c:.6f} {s:.6f} {-s:.6f} {c:.6f} {tx:.4f} {ty:.4f} cm\n".encode("ascii")
        + raw_stream
        + b"\nQ\n"
    )
    doc.update_stream(contents[0], wrapped)


def _ocr_rgb_image_to_doc(rgb_img: Image.Image, *, language: str, tessdata: str) -> fitz.Document:
    p_pix = fitz.Pixmap(fitz.csRGB, rgb_img.width, rgb_img.height, rgb_img.tobytes(), False)
    try:
        data = p_pix.pdfocr_tobytes(language=language, tessdata=tessdata)
    finally:
        del p_pix
    text_pdf = fitz.open("pdf", data)
    ocr_page = text_pdf[0]
    for xref in {image[0] for image in ocr_page.get_images(full=True)}:
        ocr_page.delete_image(xref)
    return text_pdf


def _build_ocr_overlay(
    pixmap: fitz.Pixmap,
    area: fitz.Rect,
    *,
    language: str,
    tessdata: str,
    preprocess: bool,
) -> fitz.Document | None:
    """Run Tesseract OCR and return a single-page invisible-text PDF (caller closes), or None."""
    if not preprocess:
        data = pixmap.pdfocr_tobytes(language=language, tessdata=tessdata)
        text_pdf = fitz.open("pdf", data)
        ocr_page = text_pdf[0]
        if not ocr_page.get_text("text").strip():
            text_pdf.close()
            return None
        for xref in {image[0] for image in ocr_page.get_images(full=True)}:
            ocr_page.delete_image(xref)
        return text_pdf

    img = Image.frombytes("RGB", [pixmap.width, pixmap.height], pixmap.samples)
    enhanced, _ = _enhance_low_quality_image(img)
    est_ang = _estimate_skew_angle(enhanced)
    if est_ang != 0.0:
        work = enhanced.rotate(-est_ang, resample=Image.BICUBIC, expand=False, fillcolor=255)
    else:
        work = enhanced
    split_x = _detect_two_column_split_x(work)

    if split_x is None and est_ang == 0.0:
        text_pdf = _ocr_rgb_image_to_doc(work.convert("RGB"), language=language, tessdata=tessdata)
        if not text_pdf[0].get_text("text").strip():
            text_pdf.close()
            return None
        return text_pdf

    combined = fitz.open()
    cp = combined.new_page(width=area.width, height=area.height)
    if split_x is not None:
        parts = [
            (work.crop((0, 0, split_x, work.height)).convert("RGB"), 0.0, split_x / work.width),
            (work.crop((split_x, 0, work.width, work.height)).convert("RGB"), split_x / work.width, 1.0),
        ]
        # Place Left FIRST and Right SECOND with overlay=True so PDF reading order is Left -> Right.
        for part_img, x0_ratio, x1_ratio in parts:
            with _ocr_rgb_image_to_doc(part_img, language=language, tessdata=tessdata) as part_pdf:
                if part_pdf[0].get_text("text").strip():
                    target = fitz.Rect(
                        area.width * x0_ratio,
                        0.0,
                        area.width * x1_ratio,
                        area.height,
                    )
                    cp.show_pdf_page(target, part_pdf, 0, overlay=True)
    else:
        with _ocr_rgb_image_to_doc(work.convert("RGB"), language=language, tessdata=tessdata) as part_pdf:
            if part_pdf[0].get_text("text").strip():
                cp.show_pdf_page(fitz.Rect(0.0, 0.0, area.width, area.height), part_pdf, 0, overlay=True)

    if not cp.get_text("text").strip():
        combined.close()
        return None
    if est_ang != 0.0:
        _apply_inverse_rotation_ctm(combined, est_ang)
    return combined


def ocr_steps(source, output, *, password=None, pages=None, language="tur+eng", dpi=200,
              overwrite=False, preprocess=True):
    source, output = Path(source).resolve(), Path(output).resolve()
    if source == output or (output.exists() and output.samefile(source)):
        raise ValueError("OCR için farklı bir çıktı adı seçin.")
    if output.suffix.lower() != ".pdf":
        raise ValueError("OCR çıktısı PDF olmalıdır.")
    if output.exists() and not overwrite:
        raise FileExistsError("Çıktı dosyası zaten var.")
    if dpi not in (150, 200, 300):
        raise ValueError("OCR çözünürlüğü 150, 200 veya 300 DPI olmalıdır.")
    languages = language.split("+")
    if not languages or any(code not in installed_languages() for code in languages):
        raise ValueError("Seçilen OCR dil modeli kurulu değil.")
    initial = source.stat()
    recognized = skipped = 0
    with _document(source, password) as doc, ocr_model_path(languages) as tessdata:
        selected = list(range(len(doc))) if pages is None else list(dict.fromkeys(pages))
        if not selected or any(type(n) is not int or not 0 <= n < len(doc) for n in selected):
            raise ValueError("Geçersiz OCR sayfa seçimi.")
        yield OcrProgress(0, len(selected), 0, 0, "Yerel OCR hazırlanıyor…")
        for position, number in enumerate(selected):
            page = doc[number]
            if page.get_text("text").strip():
                skipped += 1
                message = f"{number+1}. sayfada metin var; yeniden OCR yapılmadı."
            else:
                rotation = page.rotation
                try:
                    page.set_rotation(0)
                    area = page.rect
                    if math.ceil(area.width*dpi/72) * math.ceil(area.height*dpi/72) > 24_000_000:
                        raise ValueError(f"{number+1}. sayfa çok büyük. Daha düşük DPI seçin.")
                    pixmap = page.get_pixmap(dpi=dpi, alpha=False, annots=False)
                    try:
                        overlay_doc = _build_ocr_overlay(
                            pixmap, area, language=language, tessdata=tessdata, preprocess=preprocess
                        )
                    finally:
                        del pixmap
                    if overlay_doc is not None:
                        try:
                            page.show_pdf_page(area, overlay_doc, 0, overlay=False)
                            recognized += 1
                            message = f"{number+1}. sayfaya aranabilir metin eklendi."
                        finally:
                            overlay_doc.close()
                    else:
                        message = f"{number+1}. sayfada OCR metni bulunamadı."
                finally:
                    page.set_rotation(rotation)
            yield OcrProgress(position+1, len(selected), recognized, skipped, message)
        final = source.stat()
        if (initial.st_size, initial.st_mtime_ns) != (final.st_size, final.st_mtime_ns):
            raise ValueError("Kaynak PDF işlem sırasında değişti.")
        if output.exists() and not overwrite:
            raise FileExistsError("Çıktı dosyası işlem sırasında oluşturuldu.")
        save_copy(doc, source, output, overwrite=overwrite)
    yield OcrResult(output, recognized, skipped)
