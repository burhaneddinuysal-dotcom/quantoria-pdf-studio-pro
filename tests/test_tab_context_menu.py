"""Verify right-click context menus on the tab strip empty space and document tabs."""
from __future__ import annotations

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path
import fitz
from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QApplication


def _make_sample_pdf(path: Path, text: str) -> Path:
    with fitz.open() as doc:
        doc.new_page().insert_text((72, 72), text)
        doc.save(str(path))
    return path


def test_tab_strip_empty_and_document_tab_context_menus(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("QUANTORIA_DEVELOPMENT", "1")
    from main import MainWindow

    app = QApplication.instance() or QApplication([])
    pdf1 = _make_sample_pdf(tmp_path / "doc1.pdf", "Document One")
    pdf2 = _make_sample_pdf(tmp_path / "doc2.pdf", "Document Two")

    win = MainWindow()
    try:
        win.interface_languages.set_language("tr")
        win.resize(1280, 760)
        win.show()
        app.processEvents()

        # 1. Empty space on tab strip (with no open PDFs)
        empty_menu = win._build_tab_strip_context_menu(-1)
        empty_texts = [a.text() for a in empty_menu.actions() if not a.isSeparator()]
        for expected in (
            "Yeni PDF aç…",
            "Çoklu biçimden PDF oluştur…",
            "Görsellerden PDF oluştur…",
            "PDF birleştir…",
            "Tarama ve OCR…",
            "Son kullanılanlar",
        ):
            assert expected in empty_texts, empty_texts
        for act in empty_menu.actions():
            if not act.isSeparator():
                assert not act.icon().isNull(), f"Missing icon on {act.text()}"
        empty_menu.deleteLater()

        # 2. Open two PDFs and test PDF tab context menu
        win.open_path(str(pdf1))
        win.open_path(str(pdf2))
        app.processEvents()
        assert win.tabs.count() == 3

        tab_menu = win._build_tab_strip_context_menu(1)
        tab_texts = [a.text() for a in tab_menu.actions() if not a.isSeparator()]
        for expected in (
            "Yeni PDF aç…",
            "Dosya yolunu kopyala",
            "Dosya konumunu aç",
            "Belgeyi sabitle",
            "Bu sekmeyi kapat",
            "Diğer sekmeleri kapat",
            "Tüm PDF sekmelerini kapat",
        ):
            assert expected in tab_texts, tab_texts
        for act in tab_menu.actions():
            if not act.isSeparator():
                assert not act.icon().isNull(), f"Missing icon on {act.text()}"
        tab_menu.deleteLater()

        # 3. Copy file path helper
        win._copy_tab_path(str(pdf1))
        assert QApplication.clipboard().text() == str(pdf1.resolve())

        # 4. English translations in tab menus
        win.interface_languages.set_language("en")
        app.processEvents()
        en_empty = [a.text() for a in win._build_tab_strip_context_menu(-1).actions() if not a.isSeparator()]
        assert "Open new PDF…" in en_empty, en_empty
        assert "Yeni PDF aç…" not in en_empty
        en_tab = [a.text() for a in win._build_tab_strip_context_menu(1).actions() if not a.isSeparator()]
        for expected_en in (
            "Open new PDF…",
            "Copy file path",
            "Open file location",
            "Pin document",
            "Close this tab",
            "Close other tabs",
            "Close all PDF tabs",
        ):
            assert expected_en in en_tab, en_tab

        # 5. Strip hit-test ignores document body below tab bar
        calls = []
        monkeypatch.setattr(win, "_show_tab_strip_context_menu", lambda gpos, tab_index=-1: calls.append((gpos, tab_index)))
        win._on_tabs_widget_context_menu(QPoint(700, 10))
        assert len(calls) == 1 and calls[0][1] == -1
        win._on_tabs_widget_context_menu(QPoint(700, 350))
        assert len(calls) == 1

        # 6. Close other / close all tabs
        win.close_other_tabs(1)
        app.processEvents()
        assert win.tabs.count() == 2
        win.close_all_document_tabs()
        app.processEvents()
        assert win.tabs.count() == 1 and win.tabs.currentIndex() == 0
    finally:
        win.interface_languages.set_language("tr")
        win.close()
        win.deleteLater()
        app.processEvents()
