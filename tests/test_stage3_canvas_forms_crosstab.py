"""Stage 3 tests: canvas-native direct text box, inline form editing, and cross-tab page copy/move."""
from __future__ import annotations

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import fitz
import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication, QLineEdit

from advanced_pdf_tools import fill_form_fields
from main import MainWindow
from pdf_core import add_text_box
from ui_document_tab import DocumentTab, InlineTextBoxOverlay


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


def _make_form_pdf(path):
    with fitz.open() as doc:
        page = doc.new_page()
        w1 = fitz.Widget()
        w1.field_name = "first_name"
        w1.field_type = fitz.PDF_WIDGET_TYPE_TEXT
        w1.rect = fitz.Rect(72, 80, 260, 104)
        w1.field_value = ""
        page.add_widget(w1)

        w2 = fitz.Widget()
        w2.field_name = "last_name"
        w2.field_type = fitz.PDF_WIDGET_TYPE_TEXT
        w2.rect = fitz.Rect(72, 120, 260, 144)
        w2.field_value = ""
        page.add_widget(w2)

        cb = fitz.Widget()
        cb.field_name = "agree"
        cb.field_type = fitz.PDF_WIDGET_TYPE_CHECKBOX
        cb.rect = fitz.Rect(72, 160, 92, 180)
        cb.field_value = "Off"
        page.add_widget(cb)
        doc.save(str(path))


def _make_numbered_pdf(path, labels):
    with fitz.open() as doc:
        for lbl in labels:
            p = doc.new_page()
            p.insert_text((72, 100), lbl, fontsize=16)
        doc.save(str(path))


def test_direct_textbox_overlay_commits_turkish_text(qapp, tmp_path):
    src = tmp_path / "tb_src.pdf"
    out = tmp_path / "tb_out.pdf"
    _make_numbered_pdf(src, ["Base page"])

    win = MainWindow()
    try:
        tab = win.open_path(str(src))
        win.toggle_direct_textbox_mode(True)
        assert tab.direct_textbox_mode

        tab.open_inline_textbox(0, 100.0, 200.0)
        overlay = tab._active_textbox_overlay
        assert isinstance(overlay, InlineTextBoxOverlay)
        captured = []
        tab.direct_textbox_committed.disconnect()
        tab.direct_textbox_committed.connect(lambda *args: captured.append(args))
        overlay.editor.setPlainText("Türkçe metin kutusu ğüşiöç")
        overlay.commit()

        assert len(captured) == 1
        p_idx, rect, text, fontsize, rgb = captured[0]
        assert p_idx == 0
        assert "Türkçe metin kutusu" in text

        add_text_box(
            str(src),
            p_idx,
            text,
            str(out),
            rect=rect,
            fontsize=fontsize,
            color=rgb,
            bg_color=None,
            bg_opacity=0.0,
            verify=True,
        )
        with fitz.open(str(out)) as doc:
            extracted = doc[0].get_text("text")
            assert "Türkçe metin kutusu" in extracted
    finally:
        win.close()
        win.deleteLater()
        qapp.processEvents()


def test_inline_form_editing_tab_and_checkbox_persist(qapp, tmp_path):
    src = tmp_path / "form_src.pdf"
    out = tmp_path / "form_out.pdf"
    _make_form_pdf(src)

    win = MainWindow()
    try:
        tab = win.open_path(str(src))
        fields = tab.page_form_fields(0)
        assert [f["name"] for f in fields] == ["first_name", "last_name", "agree"]

        # Toggle checkbox directly
        tab._toggle_form_checkbox(0, fields[2])
        assert tab.is_dirty()
        cb_key = (0, fields[2]["xref"])
        assert tab.pending_form_updates[cb_key]["value"] is True

        # Edit first text field and press Tab to advance to second
        tab._open_inline_form_editor(0, fields[0])
        assert isinstance(tab._active_form_editor, QLineEdit)
        tab._active_form_editor.setText("Ali")
        ev = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Tab, Qt.KeyboardModifier.NoModifier)
        assert tab.eventFilter(tab._active_form_editor, ev) is True
        assert tab._active_form_meta[1]["name"] == "last_name"
        tab._active_form_editor.setText("Veli")
        tab._close_inline_form_editor(commit=True)

        updates = tab.pending_form_updates_list()
        assert len(updates) == 3

        fill_form_fields(str(src), str(out), updates)
        with fitz.open(str(out)) as doc:
            vals = {w.field_name: w.field_value for w in doc[0].widgets()}
            assert vals["first_name"] == "Ali"
            assert vals["last_name"] == "Veli"
            assert str(vals["agree"]).lower() not in ("", "off")
        tab.clear_pending_form_updates()
    finally:
        win.close()
        win.deleteLater()
        qapp.processEvents()


def test_cross_tab_page_copy_and_move(qapp, tmp_path):
    pdf_a = tmp_path / "a.pdf"
    pdf_b = tmp_path / "b.pdf"
    _make_numbered_pdf(pdf_a, ["A1", "A2", "A3"])
    _make_numbered_pdf(pdf_b, ["B1"])

    win = MainWindow()
    try:
        tab_a = win.open_path(str(pdf_a))
        tab_b = win.open_path(str(pdf_b))
        assert isinstance(tab_a, DocumentTab) and isinstance(tab_b, DocumentTab)

        # Thumbnail context menu lists cross-tab submenus
        menu = tab_a._build_thumb_context_menu(0, [0])
        sub_titles = [a.text() for a in menu.actions() if a.menu() is not None]
        assert "Başka sekmeye kopyala" in sub_titles
        assert "Başka sekmeye taşı" in sub_titles

        # Copy page 2 (index 1) from A to B
        assert win.transfer_pages_between_tabs(tab_a, tab_b, [1], move=False) is True
        with fitz.open(str(pdf_a)) as da, fitz.open(str(pdf_b)) as db:
            assert len(da) == 3
            assert len(db) == 2
            assert "A2" in db[1].get_text("text")

        # Refresh references after atomic reload and move page 3 (index 2) from A to B
        tab_a = next(
            win.tabs.widget(i)
            for i in range(1, win.tabs.count())
            if isinstance(win.tabs.widget(i), DocumentTab) and win.tabs.widget(i).path == str(pdf_a.resolve())
        )
        tab_b = next(
            win.tabs.widget(i)
            for i in range(1, win.tabs.count())
            if isinstance(win.tabs.widget(i), DocumentTab) and win.tabs.widget(i).path == str(pdf_b.resolve())
        )
        assert win.transfer_pages_between_tabs(tab_a, tab_b, [2], move=True) is True
        with fitz.open(str(pdf_a)) as da, fitz.open(str(pdf_b)) as db:
            assert len(da) == 2
            assert len(db) == 3
            assert "A3" in db[2].get_text("text")
    finally:
        win.close()
        win.deleteLater()
        qapp.processEvents()
