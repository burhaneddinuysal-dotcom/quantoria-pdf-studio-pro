"""Tests: smart sepia/night paper filters, toast cards, split view upgrades, full-screen organizer."""
from __future__ import annotations

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path
import time

import fitz
import pypdfium2 as pdfium
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QWidget

from pdf_rendering import render_page_pixmap
from toast_notifications import ToastManager


def _pdf(path: Path, pages: int = 6, red_box: bool = False) -> Path:
    with fitz.open() as doc:
        for i in range(pages):
            p = doc.new_page(width=300, height=300)
            p.insert_text((20, 40), f"Page {i + 1}", fontsize=14)
            if red_box:
                p.draw_rect(fitz.Rect(100, 100, 250, 250), color=None, fill=(1, 0, 0))
        doc.save(str(path))
    return path


def _pix(path: Path, appearance: str):
    pdf = pdfium.PdfDocument(str(path))
    try:
        page = pdf[0]
        try:
            return render_page_pixmap(page, 1.0, appearance=appearance).toImage()
        finally:
            page.close()
    finally:
        pdf.close()


def test_sepia_night_filters_keep_colors_and_soften_contrast(tmp_path: Path):
    _ = QApplication.instance() or QApplication([])
    src = _pdf(tmp_path / "color.pdf", pages=1, red_box=True)

    normal = _pix(src, "normal")
    sepia = _pix(src, "sepia")
    night = _pix(src, "night")
    ratio = normal.devicePixelRatio() or 1.0
    bg = (int(250 * ratio), int(20 * ratio))
    box = (int(175 * ratio), int(175 * ratio))

    n_bg = normal.pixelColor(*bg)
    assert (n_bg.red(), n_bg.green(), n_bg.blue()) == (255, 255, 255)

    s_bg = sepia.pixelColor(*bg)
    assert s_bg.red() > s_bg.green() > s_bg.blue() and s_bg.blue() > 150
    s_box = sepia.pixelColor(*box)
    assert s_box.red() > 200 and s_box.green() < 60  # image keeps its red

    d_bg = night.pixelColor(*bg)
    assert max(d_bg.red(), d_bg.green(), d_bg.blue()) < 60  # dark paper, not pure black
    assert min(d_bg.red(), d_bg.green(), d_bg.blue()) >= 20
    d_box = night.pixelColor(*box)
    assert d_box.red() > d_box.green() + 30 and d_box.red() > d_box.blue() + 30  # still reddish


def test_toast_cards_actions_dismiss_and_limit():
    app = QApplication.instance() or QApplication([])
    host = QWidget()
    host.resize(900, 600)
    host.show()
    mgr = ToastManager(host)
    clicked: list[str] = []
    try:
        card = mgr.show_toast("Tamamlandı", "dosya.pdf",
                              [("Aç", lambda: clicked.append("open")),
                               ("Klasörde Göster", lambda: clicked.append("folder"))],
                              timeout_ms=0)
        app.processEvents()
        assert card.isVisible() and len(card.action_buttons) == 2
        assert card.x() + card.width() <= host.width() and card.y() + card.height() <= host.height()
        card.action_buttons[1].click()
        app.processEvents()
        assert clicked == ["folder"] and card not in mgr.cards

        for i in range(ToastManager.MAX_VISIBLE + 2):
            mgr.show_toast(f"T{i}", timeout_ms=0)
        assert len(mgr.cards) == ToastManager.MAX_VISIBLE
        mgr.clear()
        assert mgr.cards == []
    finally:
        mgr.clear()
        host.close()
        app.processEvents()


def test_window_reading_mode_toast_and_split_upgrades(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("QUANTORIA_DEVELOPMENT", "1")
    from main import MainWindow

    app = QApplication.instance() or QApplication([])
    src = _pdf(tmp_path / "long.pdf", pages=12)
    other = _pdf(tmp_path / "other.pdf", pages=3)
    win = MainWindow()
    orig_store = win.preference_store
    try:
        win.resize(1200, 800)
        win.show()
        win.open_path(str(src))
        app.processEvents()
        tab = win.current()

        win.set_page_appearance("sepia")
        assert win.preferences.appearance == "sepia" and tab.preferences.appearance == "sepia"
        assert win.reading_mode_actions["sepia"].isChecked()
        win.cycle_page_appearance()
        assert win.preferences.appearance == "night"
        win.set_page_appearance("normal")
        assert win.preferences.appearance == "normal"

        toast = win.notify("Çeviri tamamlandı", src.name, path=str(src))
        assert toast is not None and len(toast.action_buttons) == 2
        toast.dismiss()

        win.toggle_split_view()
        assert win.split_pane is not None
        assert win.workspace_splitter.orientation() == Qt.Orientation.Horizontal
        win.toggle_split_orientation()
        assert win.workspace_splitter.orientation() == Qt.Orientation.Vertical
        win.toggle_split_orientation()
        assert win.workspace_splitter.orientation() == Qt.Orientation.Horizontal

        win.toggle_split_sync()
        assert win._split_sync is True
        app.processEvents()
        bar = tab.scroll.verticalScrollBar()
        pane_bar = win.split_pane.scroll.verticalScrollBar()
        if bar.maximum() > 0 and pane_bar.maximum() > 0:
            bar.setValue(bar.maximum() // 2)
            app.processEvents()
            assert abs(pane_bar.value() / pane_bar.maximum() - 0.5) < 0.08
        win.toggle_split_view()
        assert win.split_pane is None
        assert str(other)  # second file exists for manual split testing
    finally:
        win.access_timer.stop()
        win.preference_store = orig_store
        win.close()
        app.processEvents()


def test_organizer_opens_maximized_with_large_thumbnails(tmp_path: Path):
    from organize_pages_dialog import OrganizePagesDialog

    app = QApplication.instance() or QApplication([])
    src = _pdf(tmp_path / "org.pdf", pages=5)
    dlg = OrganizePagesDialog(str(src))
    try:
        assert dlg.windowState() & Qt.WindowState.WindowMaximized
        assert dlg.size_slider.maximum() >= 300 and dlg.size_slider.value() == 170
        dlg.list_widget.selectAll()
        dlg.rotate_selected(90)
        plan = dlg.page_plan()
        assert len(plan) == 5 and all(int(p.get("rotate", 0)) == 90 for p in plan)
    finally:
        dlg._lazy_timer.stop()
        dlg.close()
        app.processEvents()
