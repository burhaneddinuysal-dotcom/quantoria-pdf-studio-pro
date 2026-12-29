"""Tests for Sayfalar sidebar thumbnail right-click menu and Kaydet button."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QAbstractItemView, QApplication, QMessageBox
from pypdf import PdfReader
from reportlab.pdfgen import canvas

import main as main_mod
from language_catalog_global import CODES, translate_english
from language_catalog_extra import EN_EXTRA


def _make_sample_pdf(path: Path, pages: int = 3) -> Path:
    c = canvas.Canvas(str(path), pagesize=(595, 842))
    for i in range(1, pages + 1):
        c.setFont("Helvetica-Bold", 18)
        c.drawString(72, 740, f"Thumb Test Page {i}")
        c.showPage()
    c.save()
    return path


def _app():
    return QApplication.instance() or QApplication([])


def test_sayfalar_tab_structure_and_context_menu(tmp_path: Path):
    _app()
    pdf_path = _make_sample_pdf(tmp_path / "sample.pdf", pages=3)
    win = main_mod.MainWindow()
    try:
        tab = win.open_path(str(pdf_path))
        assert tab is not None
        assert tab.sidebar.count() == 4
        assert tab.thumbs.contextMenuPolicy() == Qt.ContextMenuPolicy.CustomContextMenu
        assert tab.thumbs.selectionMode() == QAbstractItemView.SelectionMode.ExtendedSelection
        assert hasattr(tab, "thumbs_save_btn")
        assert tab.thumbs_save_btn.text() == "Kaydet"
        assert not tab.thumbs_save_btn.icon().isNull()

        # Single-page context menu contains all expected actions
        menu = tab._build_thumb_context_menu(1, [1])
        action_keys = [a.data() for a in menu.actions() if a.data()]
        for expected in (
            "rotate_right", "rotate_left", "rotate_180",
            "insert_blank_before", "insert_blank_after", "insert_from_pdf_after",
            "duplicate", "extract", "open_in_split", "organize_pages",
            "delete", "save", "save_as",
        ):
            assert expected in action_keys
        del_act = next(a for a in menu.actions() if a.data() == "delete")
        assert del_act.isEnabled() is True

        # Selecting all pages disables delete
        menu_all = tab._build_thumb_context_menu(0, [0, 1, 2])
        del_all = next(a for a in menu_all.actions() if a.data() == "delete")
        assert del_all.isEnabled() is False

        # Empty-area menu
        menu_empty = tab._build_thumb_context_menu(None, [])
        empty_keys = [a.data() for a in menu_empty.actions() if a.data()]
        assert empty_keys == ["insert_blank", "insert_from_pdf", "organize_pages", "save", "save_as"]
    finally:
        win.close()


def test_thumb_actions_rotate_insert_duplicate_delete_and_reorder(tmp_path: Path, monkeypatch):
    _app()
    pdf_path = _make_sample_pdf(tmp_path / "ops.pdf", pages=3)
    win = main_mod.MainWindow()
    monkeypatch.setattr(win, "ensure_pro", lambda: True)
    monkeypatch.setattr(win, "_prepare_safe_save", lambda _title, _suffix="_kopya": win._edit_output(win.current().path))
    try:
        tab = win.open_path(str(pdf_path))
        assert len(tab.pdf) == 3

        # Rotate only page index 1 by 90 degrees clockwise
        win._handle_thumb_action(tab, "rotate_right", 1, [1])
        tab = win.current()
        rotations = [int(p.get("/Rotate", 0)) for p in PdfReader(str(pdf_path)).pages]
        assert rotations == [0, 90, 0]

        # Insert blank page after page index 0 -> 4 pages
        win._handle_thumb_action(tab, "insert_blank_after", 0, [0])
        tab = win.current()
        assert len(PdfReader(str(pdf_path)).pages) == 4

        # Duplicate page index 0 -> 5 pages
        win._handle_thumb_action(tab, "duplicate", 0, [0])
        tab = win.current()
        assert len(PdfReader(str(pdf_path)).pages) == 5

        # Delete all pages warns and does NOT modify document
        warned = []
        monkeypatch.setattr(QMessageBox, "warning", lambda *a, **kw: warned.append(a))
        win._handle_thumb_action(tab, "delete", 0, [0, 1, 2, 3, 4])
        assert warned
        assert len(PdfReader(str(pdf_path)).pages) == 5

        # Delete single page [1] when user confirms Yes -> 4 pages
        monkeypatch.setattr(QMessageBox, "question", lambda *a, **kw: QMessageBox.StandardButton.Yes)
        win._handle_thumb_action(tab, "delete", 1, [1])
        tab = win.current()
        assert len(PdfReader(str(pdf_path)).pages) == 4

        # Save button triggers save_as when thumbnail order is unchanged
        save_as_called = []
        monkeypatch.setattr(win, "save_as", lambda: save_as_called.append(True))
        assert tab.has_unsaved_thumb_order() is False
        tab.thumbs_save_btn.click()
        assert save_as_called == [True]

        # Reordering thumbnails switches Kaydet button to "Sıralamayı kaydet" and saves order
        item0 = tab.thumbs.takeItem(0)
        tab.thumbs.addItem(item0)
        tab._on_thumbs_reordered()
        assert tab.has_unsaved_thumb_order() is True
        assert tab.thumbs_save_btn.text() == "Sıralamayı kaydet"
        tab.thumbs_save_btn.click()
        tab = win.current()
        assert tab.has_unsaved_thumb_order() is False
        assert tab.thumbs_save_btn.text() == "Kaydet"
    finally:
        win.close()


def test_thumb_menu_translations_all_8_languages():
    tr_keys = [
        "Sıralamayı kaydet",
        "Öncesine boş sayfa ekle",
        "Sonrasına boş sayfa ekle",
        "Başka PDF’den sayfa ekle…",
        "Sayfayı çoğalt",
        "Sayfayı sil",
        "Seçili sayfaları sil",
        "Sayfa düzenleyici…",
        "Yan bölmede aç",
        "sayfa seçili",
        "Sürüklenen yeni sayfa sırasını kaydet",
        "Sayfaları kaydet (sürüklenen sırayı kaydet veya farklı kaydet)",
        "Belgedeki tüm sayfalar silinemez.",
    ]
    for tr_text in tr_keys:
        assert tr_text in EN_EXTRA, f"Missing EN mapping: {tr_text}"
        en_text = EN_EXTRA[tr_text]
        assert en_text != tr_text
        for code in CODES:
            localized = translate_english(en_text, code)
            assert localized and localized != tr_text, f"Missing {code} for {en_text}"
