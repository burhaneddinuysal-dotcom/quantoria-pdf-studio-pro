import math
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import fitz
import pypdfium2 as pdfium
import pytest
from PySide6.QtCore import QPointF
from PySide6.QtWidgets import QApplication

from pdf_rendering import render_page_pixmap, MAX_RENDER_PIXELS, MAX_RENDER_SIDE


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def source(tmp_path):
    path = tmp_path / "render.pdf"
    with fitz.open() as doc:
        page = doc.new_page(width=200, height=300)
        page.insert_text((20, 50), "SHARP PDF TEXT", fontsize=11)
        page.draw_rect(fitz.Rect(10, 20, 190, 80), width=.6)
        doc.save(path)
    return path


@pytest.mark.parametrize("ratio", [1, 1.25, 1.5, 2])
def test_native_pixels_grow_with_dpi_but_logical_page_does_not(app, source, ratio):
    with pdfium.PdfDocument(str(source)) as doc:
        page = doc[0]
        try:
            pixmap = render_page_pixmap(page, 1.25, device_pixel_ratio=ratio)
            assert pixmap.width() == round(250 * ratio)
            assert pixmap.height() == round(375 * ratio)
            assert pixmap.devicePixelRatioF() == ratio
            assert abs(pixmap.deviceIndependentSize().width() - 250) < 1
            assert abs(pixmap.deviceIndependentSize().height() - 375) < 1
            image = pixmap.toImage()
            assert len(set(bytes(image.bits()))) > 3
        finally:
            page.close()


def test_supersampling_and_bitmap_release(app):
    from PIL import Image

    class Bitmap:
        closed = False
        def to_pil(self):
            return Image.new("RGB", (400, 600), "white")
        def close(self):
            self.closed = True

    class Page:
        bitmap = Bitmap()
        def get_size(self):
            return (100, 150)
        def render(self, scale):
            self.scale = scale
            return self.bitmap

    page = Page()
    pixmap = render_page_pixmap(page, 1, device_pixel_ratio=2)
    assert page.scale == 4
    assert page.bitmap.closed
    assert pixmap.width() == 200


def test_bitmap_released_when_conversion_fails(app):
    class Bitmap:
        closed = False
        def to_pil(self):
            raise RuntimeError("conversion failed")
        def close(self):
            self.closed = True

    class Page:
        bitmap = Bitmap()
        def get_size(self):
            return (100, 100)
        def render(self, scale):
            return self.bitmap

    page = Page()
    with pytest.raises(RuntimeError, match="conversion failed"):
        render_page_pixmap(page, 1)
    assert page.bitmap.closed


def test_huge_page_render_has_memory_bound(app):
    class Page:
        def get_size(self):
            return (10000, 10000)
        def render(self, scale):
            assert math.ceil(10000 * scale) <= MAX_RENDER_SIDE
            assert math.ceil(10000 * scale) ** 2 <= MAX_RENDER_PIXELS
            raise RuntimeError("budget verified")

    with pytest.raises(RuntimeError, match="budget verified"):
        render_page_pixmap(Page(), 4, device_pixel_ratio=2)


def test_cache_refreshes_for_changed_dpi_and_preserves_selection_coordinates(app, source, monkeypatch):
    import main

    calls = []
    real = main._pixmap_from_page
    def tracked(page, scale, **kwargs):
        pixmap = real(page, scale, **kwargs)
        if "device_pixel_ratio" in kwargs:
            calls.append((kwargs["device_pixel_ratio"], pixmap.width(), pixmap.devicePixelRatioF()))
        return pixmap

    monkeypatch.setattr(main, "_pixmap_from_page", tracked)
    tab = main.DocumentTab(str(source))
    try:
        label = tab.page_labels[0]
        monkeypatch.setattr(label, "devicePixelRatioF", lambda: 1.0)
        tab._render_visible()
        first = len(calls)
        point = label._pdf_point(QPointF(100, 100))
        tab._render_visible()
        assert len(calls) == first
        monkeypatch.setattr(label, "devicePixelRatioF", lambda: 2.0)
        tab._render_visible()
        assert len(calls) == first + 1
        assert calls[-1] == (2.0, 460, 2.0)
        assert label._pdf_point(QPointF(100, 100)) == point
    finally:
        tab.close()
