import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import fitz
import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import QApplication
from pdf_scroll_area import PdfScrollArea


def wheel(delta, control=True, pixel=0, inverted=False):
    return QWheelEvent(QPointF(60, 60), QPointF(60, 60),
        QPoint(0, pixel), QPoint(0, delta), Qt.NoButton,
        Qt.ControlModifier if control else Qt.NoModifier,
        Qt.NoScrollPhase, inverted)


def test_wheel_direction_and_normal_scroll():
    app = QApplication.instance() or QApplication([])
    scroll = PdfScrollArea()
    factors = []
    scroll.zoom_requested.connect(factors.append)
    scroll.wheelEvent(wheel(-120))
    scroll.wheelEvent(wheel(120))
    assert factors == pytest.approx([1.1, 1 / 1.1])
    scroll.wheelEvent(wheel(-120, control=False))
    assert len(factors) == 2
    scroll.wheelEvent(wheel(0, pixel=-30))
    assert factors[-1] > 1
    scroll.wheelEvent(wheel(120, inverted=True))
    assert factors[-1] > 1
    scroll.close()


def test_document_wheel_updates_percentage_and_clamps(tmp_path):
    from main import MainWindow
    app = QApplication.instance() or QApplication([])
    path = tmp_path / "sample.pdf"
    with fitz.open() as doc:
        doc.new_page()
        doc.save(path)
    window = MainWindow()
    try:
        window.open_path(str(path))
        tab = window.current()
        before = tab.zoom
        QApplication.sendEvent(tab.scroll.viewport(), wheel(-120))
        assert tab.zoom == pytest.approx(before * 1.1)
        assert window.zoom_box.value() == round(tab.zoom * 100)
        QApplication.sendEvent(tab.scroll.viewport(), wheel(120))
        assert tab.zoom == pytest.approx(before)
        tab.zoom = 4
        tab.scroll.wheelEvent(wheel(-120))
        assert tab.zoom == 4
        tab.zoom = .25
        tab.scroll.wheelEvent(wheel(120))
        assert tab.zoom == .25
    finally:
        window.close()
