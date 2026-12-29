"""KOMUT 11 — Text selection visibility, contrast across zooms/backgrounds, Ctrl+A & Escape flows."""
from __future__ import annotations

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path

import fitz
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QKeyEvent, QPixmap
from PySide6.QtWidgets import QApplication

import main as main_mod
from pdf_core import words_on_page
from studio_preferences import Preferences
from ui_document_tab import DocumentTab


def _app() -> QApplication:
    return QApplication.instance() or QApplication([])


def _render_label_image(label):
    pix = QPixmap(label.size())
    pix.fill(Qt.GlobalColor.white)
    label.render(pix)
    return pix.toImage()


def _diff_stats(before, after, rects, zoom: float) -> tuple[int, float]:
    changed = 0
    total_delta = 0.0
    for x0, y0, x1, y1 in rects:
        left = max(0, int(x0 * zoom))
        top = max(0, int(y0 * zoom))
        right = min(before.width(), max(left + 1, int(x1 * zoom)))
        bottom = min(before.height(), max(top + 1, int(y1 * zoom)))
        for y in range(top, bottom):
            for x in range(left, right):
                c0 = before.pixelColor(x, y)
                c1 = after.pixelColor(x, y)
                delta = abs(c1.red() - c0.red()) + abs(c1.green() - c0.green()) + abs(c1.blue() - c0.blue())
                if delta >= 18:
                    changed += 1
                    total_delta += delta / 3.0
    mean_delta = (total_delta / changed) if changed else 0.0
    return changed, mean_delta


def _make_single_word_and_multicolumn_pdf(path: Path) -> Path:
    with fitz.open() as d:
        p0 = d.new_page(width=595, height=842)
        p0.insert_text((100, 120), "TekKelime", fontsize=16, fontname="helv")

        p1 = d.new_page(width=595, height=842)
        p1.insert_text((60, 100), "Sol sutun birinci satir", fontsize=13, fontname="helv")
        p1.insert_text((60, 130), "Sol sutun ikinci satir", fontsize=13, fontname="helv")
        p1.insert_text((320, 100), "Sag sutun birinci satir", fontsize=13, fontname="helv")
        p1.insert_text((320, 130), "Sag sutun ikinci satir", fontsize=13, fontname="helv")
        d.save(str(path))
    return path


def test_select_all_page_highlights_all_words_including_single_word_and_multicolumn(tmp_path: Path, monkeypatch):
    _app()
    pdf = _make_single_word_and_multicolumn_pdf(tmp_path / "sel_all.pdf")
    win = main_mod.MainWindow()
    monkeypatch.setattr(win, "ensure_pro", lambda: True)
    try:
        win.open_path(str(pdf))
        QApplication.processEvents()
        tab = win.current()
        assert tab is not None

        # (a) Single-word page: Ctrl+A must select and visibly paint it
        tab.goto(0)
        tab._render_visible()
        lbl0 = tab.page_labels[0]
        before0 = _render_label_image(lbl0)
        win.select_all_page()
        assert tab.selection is not None
        assert "TekKelime" in tab.selection[1]
        assert len(lbl0._fixed_rects) == 1
        assert lbl0._external_rects == []
        after0 = _render_label_image(lbl0)
        changed0, mean0 = _diff_stats(before0, after0, lbl0._fixed_rects, lbl0.zoom)
        assert changed0 > 100, f"Single-word Ctrl+A painted too few pixels ({changed0})"
        assert mean0 >= 30.0
        assert "tüm sayfa" in win.statusBar().currentMessage()
        assert "1 kelime" in win.statusBar().currentMessage()

        # (b) Two-column page: Ctrl+A selects both columns visibly
        tab.goto(1)
        tab._render_visible()
        lbl1 = tab.page_labels[1]
        before1 = _render_label_image(lbl1)
        win.select_all_page()
        assert tab.selection is not None
        sel_text = tab.selection[1]
        assert "Sol sutun birinci satir" in sel_text
        assert "Sag sutun ikinci satir" in sel_text
        assert len(lbl1._fixed_rects) >= 12
        after1 = _render_label_image(lbl1)
        changed1, mean1 = _diff_stats(before1, after1, lbl1._fixed_rects, lbl1.zoom)
        assert changed1 > 500
        assert mean1 >= 30.0
        assert "Sayfa 2 (tüm sayfa)" in win.statusBar().currentMessage()
    finally:
        for idx in range(win.tabs.count() - 1, 0, -1):
            win.close_tab(idx)
        win.close()
        win.deleteLater()
        QApplication.processEvents()


def test_selection_high_contrast_across_zoom_levels_and_appearances(tmp_path: Path):
    _app()
    pdf = tmp_path / "contrast.pdf"
    with fitz.open() as d:
        p = d.new_page(width=595, height=842)
        p.insert_text((72, 110), "Yuksek kontrastli metin secim testi satiri", fontsize=14, fontname="helv")
        p.insert_text((72, 140), "Ikinci satir okuma gorunurlugu kontrolu", fontsize=14, fontname="helv")
        d.save(str(pdf))

    for appearance in ("normal", "sepia", "night"):
        for zoom in (0.5, 1.0, 2.0):
            tab = DocumentTab(str(pdf), preferences=Preferences(appearance=appearance))
            try:
                tab.zoom = zoom
                tab.resize(900, 700)
                tab.render()
                QApplication.processEvents()
                lbl = tab.page_labels[0]
                assert lbl.appearance == appearance
                before = _render_label_image(lbl)
                assert tab.select_all_on_page(0) is True
                after = _render_label_image(lbl)
                changed, mean_delta = _diff_stats(before, after, lbl._fixed_rects, zoom)
                assert changed > 100, (appearance, zoom, changed)
                assert mean_delta >= 35.0, (appearance, zoom, mean_delta)
            finally:
                tab.close()
                tab.deleteLater()
                QApplication.processEvents()


def test_mouse_drag_double_triple_click_shift_and_escape_clear_flows(tmp_path: Path):
    _app()
    pdf = tmp_path / "flows.pdf"
    with fitz.open() as d:
        p0 = d.new_page(width=595, height=842)
        p0.insert_text((72, 100), "Alfa Beta Gama Delta", fontsize=14, fontname="helv")
        p0.insert_text((72, 120), "Ikinci satir devam ediyor", fontsize=14, fontname="helv")
        p1 = d.new_page(width=595, height=842)
        p1.insert_text((72, 100), "Sonraki sayfa hedef metni", fontsize=14, fontname="helv")
        d.save(str(pdf))

    w0 = words_on_page(str(pdf), 0)
    w1 = words_on_page(str(pdf), 1)
    tab = DocumentTab(str(pdf))
    try:
        tab.resize(900, 700)
        tab.show()
        tab.stack.layout().activate()
        tab.render()
        QApplication.processEvents()
        z = tab.zoom
        lbl0 = tab.page_labels[0]
        lbl1 = tab.page_labels[1]

        # Mouse drag on page 0
        s = ((w0[0][0] + w0[0][2]) / 2, (w0[0][1] + w0[0][3]) / 2)
        e = ((w0[2][0] + w0[2][2]) / 2, (w0[2][1] + w0[2][3]) / 2)
        g_end = QPointF(lbl0.mapToGlobal(QPoint(int(e[0] * z), int(e[1] * z))))
        tab._on_page_drag_started(0, s[0], s[1], False)
        tab._on_page_drag_moved(0, g_end)
        tab._on_page_drag_finished(0, g_end)
        assert tab.selection is not None and "Alfa" in tab.selection[1] and "Gama" in tab.selection[1]
        assert tab._selection_is_full_page is False

        # Double-click selects single word
        lbl0._fixed_select("word", s)
        assert tab.selection is not None and tab.selection[1].strip() == "Alfa"
        assert lbl0._external_rects == []

        # Triple-click selects paragraph
        lbl0._fixed_select("paragraph", s)
        assert tab.selection is not None and "Ikinci" in tab.selection[1]

        # Shift+Click extends to page 1
        e1 = ((w1[2][0] + w1[2][2]) / 2, (w1[2][1] + w1[2][3]) / 2)
        g_e1 = QPointF(lbl1.mapToGlobal(QPoint(int(e1[0] * z), int(e1[1] * z))))
        tab._on_page_drag_started(1, e1[0], e1[1], True)
        tab._on_page_drag_finished(1, g_e1)
        assert set(tab.selection_pages.keys()) == {0, 1}
        assert "hedef" in tab.selection[1]

        # Escape clears everything
        esc = QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier)
        tab.keyPressEvent(esc)
        assert tab.selection is None
        assert tab.selection_pages == {}
        assert all(not l._fixed_rects and not l._external_rects for l in tab.page_labels)

        # Ctrl+A selects all on current page and Escape clears it again
        assert tab.select_all_on_page(0) is True
        assert tab._selection_is_full_page is True
        assert len(lbl0._fixed_rects) == len(w0)
        esc2 = QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier)
        tab.keyPressEvent(esc2)
        assert tab.selection is None
        assert lbl0._fixed_rects == []
    finally:
        tab.close()
        tab.deleteLater()
        QApplication.processEvents()
