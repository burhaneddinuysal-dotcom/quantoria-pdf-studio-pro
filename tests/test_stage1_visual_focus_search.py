"""Stage 1 tests: unified dark mode, focus reading mode, and contextual search drawer."""
from __future__ import annotations

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import fitz
import pytest
from PySide6.QtWidgets import QApplication, QWidget

from audit_dialog import AuditDialog
from help_center import HelpCenter
from main import MainWindow
from ocr_dialog import OcrDialog
from search_engine import search_document_detailed
from studio_pro_dialogs import AiTraceDialog
from tool_center import ToolCenter
from ui_document_tab import DocumentTab
from ui_theme import DARK_STYLE, STYLE, dialog_stylesheet, is_dark_parent


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


def _make_sample_pdf(path, pages=("İlk sayfa merhaba dünya quantoria", "İkinci sayfa quantoria örnek metin")):
    with fitz.open() as doc:
        for text in pages:
            page = doc.new_page()
            page.insert_text((72, 100), text, fontsize=12)
        doc.save(str(path))


def test_dialog_stylesheet_tracks_parent_theme(qapp):
    light_parent = QWidget()
    light_parent.dark_mode = False
    dark_parent = QWidget()
    dark_parent.dark_mode = True
    child_of_dark = QWidget(dark_parent)

    assert not is_dark_parent(light_parent)
    assert is_dark_parent(dark_parent)
    assert is_dark_parent(child_of_dark)
    assert dialog_stylesheet(light_parent) == STYLE
    assert dialog_stylesheet(dark_parent) == DARK_STYLE


def test_secondary_dialogs_adopt_dark_mode(qapp, tmp_path):
    pdf_path = tmp_path / "sample.pdf"
    _make_sample_pdf(pdf_path)

    win = MainWindow()
    try:
        win.toggle_dark_theme(True)
        assert win.styleSheet() == DARK_STYLE

        tc = ToolCenter(win, win.preference_store.settings)
        assert DARK_STYLE in tc.styleSheet()
        tc.close()

        ad = AuditDialog(str(pdf_path), parent=win)
        assert DARK_STYLE in ad.styleSheet()
        ad.close()

        hc = HelpCenter(parent=win)
        assert DARK_STYLE in hc.styleSheet()
        hc.close()

        od = OcrDialog(str(pdf_path), 2, parent=win)
        assert DARK_STYLE in od.styleSheet()
        od.close()

        ai = AiTraceDialog(str(pdf_path), parent=win)
        assert DARK_STYLE in ai.styleSheet()
        ai.close()

        tab = win.open_path(str(pdf_path))
        assert isinstance(tab, DocumentTab)
        assert "#0b1220" in tab.scroll.styleSheet()

        win.toggle_dark_theme(False)
        assert win.styleSheet() == STYLE
        assert "#e5ebf3" in tab.scroll.styleSheet()
    finally:
        win.close()
        win.deleteLater()
        qapp.processEvents()


def test_focus_reading_mode_hides_and_restores_toolbars(qapp):
    win = MainWindow()
    try:
        win.show()
        qapp.processEvents()
        assert not win.focus_mode
        assert win.quick_toolbar.isVisible()
        assert win.ribbon.isVisible()
        assert win.nav_toolbar.isVisible()

        win.toggle_focus_mode(True)
        qapp.processEvents()
        assert win.focus_mode
        assert not win.quick_toolbar.isVisible()
        assert not win.ribbon.isVisible()
        assert win.nav_toolbar.isVisible()
        assert win.focus_mode_action.isChecked()

        win.toggle_focus_mode(False)
        qapp.processEvents()
        assert not win.focus_mode
        assert win.quick_toolbar.isVisible()
        assert win.ribbon.isVisible()
        assert not win.focus_mode_action.isChecked()
    finally:
        win.close()
        win.deleteLater()
        qapp.processEvents()


def test_contextual_search_results_drawer(qapp, tmp_path):
    pdf_path = tmp_path / "search.pdf"
    _make_sample_pdf(
        pdf_path,
        pages=(
            "Alpha beta gamma quantoria delta epsilon",
            "Second page with quantoria context snippet here",
        ),
    )
    meta = search_document_detailed(str(pdf_path), "quantoria")
    assert len(meta["matches"]) == 2
    assert len(meta["snippets"]) == 2
    assert all("quantoria" in s.lower() for s in meta["snippets"])

    win = MainWindow()
    try:
        win.show()
        tab = win.open_path(str(pdf_path))
        assert tab.sidebar.count() == 4
        assert not tab.search_results_panel.isVisible()

        tab.search_term = "quantoria"
        tab.matches = meta["matches"]
        tab.last_search_meta = meta
        tab.update_search_results_panel("quantoria", meta["matches"], meta["snippets"])
        qapp.processEvents()

        assert tab.sidebar.count() == 4
        assert tab.search_results_panel.isVisible()
        assert tab.search_results_list.count() == 2

        jumped = []
        tab.search_result_selected.connect(jumped.append)
        item = tab.search_results_list.item(1)
        tab._on_search_result_activated(item)
        assert jumped == [1]
        assert tab.index == 1

        win.search_box.setText("")
        win._on_search_text_changed("")
        qapp.processEvents()
        assert not tab.search_results_panel.isVisible()
    finally:
        win.close()
        win.deleteLater()
        qapp.processEvents()
