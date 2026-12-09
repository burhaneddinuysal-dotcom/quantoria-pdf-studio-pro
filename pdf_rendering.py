"""DPI-aware, supersampled PDF rasterization with a bounded working image."""
import math

from PIL import Image, ImageOps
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
_NIGHT_LOW, _NIGHT_HIGH = 24, 222
_NIGHT_LUT = [_NIGHT_LOW + (v * (_NIGHT_HIGH - _NIGHT_LOW)) // 255 for v in range(256)]
_SEPIA_PAPER = (243, 231, 204)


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
        with bitmap.to_pil() as original:
            image = original.convert("RGB")
        size = (max(1, round(width * target_scale)), max(1, round(height * target_scale)))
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
