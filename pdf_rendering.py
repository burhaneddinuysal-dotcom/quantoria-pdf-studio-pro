"""DPI-aware, supersampled PDF rasterization with a bounded working image."""
import math

import numpy as np
from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap

MAX_RENDER_PIXELS = 16_000_000
MAX_RENDER_SIDE = 6000

# Invert + 180° hue rotation: dark paper and light text while photos and colored charts
# keep their original hues (same idea as CSS ``invert(1) hue-rotate(180deg)``).
_NIGHT_MATRIX = (
    0.574, -1.430, -0.144, 255.0,
    -0.426, -0.430, -0.144, 255.0,
    -0.426, -1.430, 0.856, 255.0,
)
_NIGHT_MAT_3X3 = np.array(
    [
        [0.574, -1.430, -0.144],
        [-0.426, -0.430, -0.144],
        [-0.426, -1.430, 0.856],
    ],
    dtype=np.float32,
).T
_NIGHT_LOW, _NIGHT_HIGH = 24, 222
_NIGHT_LUT = [_NIGHT_LOW + (v * (_NIGHT_HIGH - _NIGHT_LOW)) // 255 for v in range(256)]
_NIGHT_LUT_NP = np.array(_NIGHT_LUT, dtype=np.uint8)
_SEPIA_PAPER = (243, 231, 204)
_SEPIA_VEC_NP = np.array(_SEPIA_PAPER, dtype=np.uint16).reshape((1, 1, 3))


def _smart_night(image: Image.Image) -> Image.Image:
    """Eye-friendly night page: soft charcoal paper, off-white text, colors preserved."""
    flipped = image.convert("RGB", _NIGHT_MATRIX)
    try:
        return flipped.point(_NIGHT_LUT * 3)
    finally:
        flipped.close()


def _warm_paper(image: Image.Image) -> Image.Image:
    """Sepia page: warm cream paper tint multiplied over the page, images stay colored."""
    from PIL import ImageChops
    tint = Image.new("RGB", image.size, _SEPIA_PAPER)
    try:
        return ImageChops.multiply(image, tint)
    finally:
        tint.close()


def _apply_appearance_qimage(qt_image: QImage, appearance: str) -> QImage:
    """Apply vectorized sepia or smart-night transform directly onto a QImage."""
    rgb_img = qt_image if qt_image.format() == QImage.Format.Format_RGB888 else qt_image.convertToFormat(QImage.Format.Format_RGB888)
    w, h = rgb_img.width(), rgb_img.height()
    bpl = rgb_img.bytesPerLine()
    raw = np.frombuffer(rgb_img.bits(), dtype=np.uint8)
    rows = raw[: h * bpl].reshape((h, bpl))
    rgb = rows[:, : w * 3].reshape((h, w, 3))
    if appearance == "night":
        out = np.clip(rgb.astype(np.float32) @ _NIGHT_MAT_3X3 + 255.0, 0.0, 255.0).astype(np.uint8)
        out = _NIGHT_LUT_NP[out]
    else:
        out = ((rgb.astype(np.uint16) * _SEPIA_VEC_NP) // 255).astype(np.uint8)
    out = np.ascontiguousarray(out)
    return QImage(out.data, w, h, w * 3, QImage.Format.Format_RGB888).copy()


def _render_via_numpy(bitmap, size: tuple[int, int], appearance: str) -> QPixmap | None:
    """Fast native C++ Qt / NumPy raster path avoiding PIL decode/resize overhead."""
    arr = bitmap.to_numpy()
    if arr.ndim != 3 or arr.dtype != np.uint8:
        return None
    bh, bw, ch = arr.shape
    if ch == 3:
        fmt = QImage.Format.Format_BGR888
    elif ch == 4:
        fmt = QImage.Format.Format_ARGB32
    else:
        return None
    qimg = QImage(arr.data, bw, bh, arr.strides[0], fmt)
    if (bw, bh) != size:
        qt_image = qimg.scaled(
            size[0],
            size[1],
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
    elif appearance == "normal":
        return QPixmap.fromImage(qimg)
    else:
        qt_image = qimg
    if appearance != "normal":
        qt_image = _apply_appearance_qimage(qt_image, appearance)
    return QPixmap.fromImage(qt_image)


def render_page_pixmap(page, scale: float, *, device_pixel_ratio: float = 1.0,
                       quality: int = 2, appearance: str = "normal") -> QPixmap:
    if quality not in (1, 2) or appearance not in {"normal", "night", "sepia"}:
        raise ValueError("Geçersiz görüntüleme tercihi.")
    width, height = page.get_size()
    values = (width, height, scale, device_pixel_ratio)
    if any(not math.isfinite(value) or value <= 0 for value in values):
        raise ValueError("Sayfa boyutu ve görüntü ölçeği pozitif olmalıdır.")
    # Reserve a small margin for PDFium's rounding of raster dimensions.
    ceiling = min(MAX_RENDER_SIDE / max(width, height),
                  math.sqrt(MAX_RENDER_PIXELS / (width * height)) * .999)
    target_scale = min(scale * device_pixel_ratio, ceiling)
    render_scale = min(scale * device_pixel_ratio * quality, ceiling)
    bitmap = page.render(scale=render_scale)
    image = None
    try:
        size = (max(1, round(width * target_scale)), max(1, round(height * target_scale)))
        if hasattr(bitmap, "to_numpy"):
            fast_pixmap = _render_via_numpy(bitmap, size, appearance)
            if fast_pixmap is not None:
                # Logical page size stays tied to zoom; selection coordinates do not change.
                fast_pixmap.setDevicePixelRatio(target_scale / scale)
                return fast_pixmap
        with bitmap.to_pil() as original:
            image = original.convert("RGB")
        if image.size != size:
            resized = image.resize(size, Image.Resampling.LANCZOS)
            image.close()
            image = resized
        if appearance != "normal":
            if appearance == "night":
                adjusted = _smart_night(image)
            else:
                adjusted = _warm_paper(image)
            image.close()
            image = adjusted
        raw = image.tobytes("raw", "RGB")
        qt_image = QImage(raw, image.width, image.height, image.width * 3,
                          QImage.Format.Format_RGB888).copy()
        pixmap = QPixmap.fromImage(qt_image)
        # Logical page size stays tied to zoom; selection coordinates do not change.
        pixmap.setDevicePixelRatio(target_scale / scale)
        return pixmap
    finally:
        if image is not None:
            image.close()
        bitmap.close()
