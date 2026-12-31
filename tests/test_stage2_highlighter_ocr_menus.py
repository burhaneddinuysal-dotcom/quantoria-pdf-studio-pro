"""Stage 2 tests: 4-color continuous highlighter mode, scanned-PDF OCR banner, and menu consolidation."""
from __future__ import annotations

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import fitz
import pytest
from PIL import Image
from PySide6.QtWidgets import QApplication

from main import MainWindow
from pro_tools import HIGHLIGHT_PALETTE, apply_colored_highlights
from ui_document_tab import DocumentTab


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


def _make_text_pdf(path):
    with fitz.open() as doc:
        p = doc.new_page()
        p.insert_text((72, 100), "First line to highlight in yellow", fontsize=12)
        p.insert_text((72, 130), "Second line to highlight in green", fontsize=12)
        p.insert_text((72, 160), "Third line to highlight in pink", fontsize=12)
        p.insert_text((72, 190), "Fourth line to highlight in blue", fontsize=12)
        doc.save(str(path))


def _make_scanned_pdf(path, img_path):
    Image.new("RGB", (400, 500), (245, 245, 245)).save(str(img_path))
    with fitz.open() as doc:
        p = doc.new_page(width=400, height=500)
        p.insert_image(fitz.Rect(0, 0, 400, 500), filename=str(img_path))
        doc.save(str(path))


def test_apply_colored_highlights_roundtrip(tmp_path):
    src = tmp_path / "src.pdf"
    out = tmp_path / "out.pdf"
    _make_text_pdf(src)

    items = {
        0: [
            {"rect": (72, 90, 250, 104), "color": "yellow"},
            {"rect": (72, 120, 250, 134), "color": "green"},
            {"rect": (72, 150, 250, 164), "color": "pink"},
            {"rect": (72, 180, 250, 194), "color": "blue"},
        ]
    }
    apply_colored_highlights(str(src), str(out), items, author="Tester")

    with fitz.open(str(out)) as doc:
        annots = list(doc[0].annots())
        assert len(annots) == 4
        colors = [tuple(round(c, 2) for c in a.colors["stroke"]) for a in annots]
        for key in ("yellow", "green", "pink", "blue"):
            expected = tuple(round(c, 2) for c in HIGHLIGHT_PALETTE[key])
            assert expected in colors


def test_continuous_highlighter_staging_undo_and_dirty(qapp, tmp_path):
    pdf_path = tmp_path / "hl.pdf"
    _make_text_pdf(pdf_path)

    win = MainWindow()
    try:
        tab = win.open_path(str(pdf_path))
        assert isinstance(tab, DocumentTab)
        assert not tab.is_dirty()

        win.toggle_highlighter_mode(True)
        assert tab.highlighter_mode
        assert not tab.is_dirty()

        tab.selection = (0, "First line", ("First line", [(72, 90, 200, 104)], None))
        tab.selection_pages = {0: tab.selection[2]}
        assert tab.stage_highlight_selection() == 1
        assert tab.pending_highlight_count() == 1
        assert tab.is_dirty()

        tab.set_highlighter_color("green")
        tab.selection = (0, "Second line", ("Second line", [(72, 120, 200, 134)], None))
        tab.selection_pages = {0: tab.selection[2]}
        assert tab.stage_highlight_selection() == 1
        assert tab.pending_highlight_count() == 2

        assert tab.undo_last_staged_highlight() is True
        assert tab.pending_highlight_count() == 1

        tab.clear_staged_highlights()
        assert tab.pending_highlight_count() == 0
        assert not tab.is_dirty()
    finally:
        win.close()
        win.deleteLater()
        qapp.processEvents()


def test_scanned_pdf_shows_ocr_banner(qapp, tmp_path):
    text_pdf = tmp_path / "text.pdf"
    scan_pdf = tmp_path / "scan.pdf"
    _make_text_pdf(text_pdf)
    _make_scanned_pdf(scan_pdf, tmp_path / "page.png")

    win = MainWindow()
    try:
        win.show()
        t_text = win.open_path(str(text_pdf))
        qapp.processEvents()
        assert not t_text.ocr_banner.isVisible()

        t_scan = win.open_path(str(scan_pdf))
        qapp.processEvents()
        assert t_scan.ocr_banner.isVisible()

        emitted = []
        t_scan.ocr_requested.disconnect(win.ocr_document)
        t_scan.ocr_requested.connect(lambda: emitted.append(True))
        t_scan.ocr_start_btn.click()
        assert emitted == [True]
    finally:
        win.close()
        win.deleteLater()
        qapp.processEvents()


def test_menu_consolidation_has_insert_menu_and_forms_submenu(qapp):
    win = MainWindow()
    try:
        top_titles = [a.text() for a in win.menuBar().actions()]
        assert "Ekle" in top_titles
        assert "Formlar ve imzalar" not in top_titles
        assert "Açıklamalar" not in top_titles
        assert len(top_titles) == 11

        insert_menu = next(a.menu() for a in win.menuBar().actions() if a.text() == "Ekle")
        sub_titles = [a.text() for a in insert_menu.actions() if a.menu() is not None]
        assert "Formlar ve imzalar" in sub_titles
    finally:
        win.close()
        win.deleteLater()
        qapp.processEvents()
