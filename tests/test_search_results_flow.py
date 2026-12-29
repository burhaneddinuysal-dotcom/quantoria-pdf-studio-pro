"""KOMUT 13 — Search progress, result counts, non-blocking zero-result notice, and OCR hint accuracy."""
from __future__ import annotations

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path

import fitz
from PySide6.QtWidgets import QApplication, QMessageBox

import main as main_mod
from search_engine import search_document, search_document_detailed


def _app() -> QApplication:
    return QApplication.instance() or QApplication([])


def _new_window(monkeypatch):
    _app()
    win = main_mod.MainWindow()
    monkeypatch.setattr(win, "ensure_pro", lambda: True)
    win.interface_languages.set_language("tr")
    return win


def _close_window(win):
    try:
        win.interface_languages.set_language("tr")
    except Exception:
        pass
    for idx in range(win.tabs.count() - 1, 0, -1):
        win.close_tab(idx)
    win.close()
    win.deleteLater()
    QApplication.processEvents()


def _make_text_pdf(path: Path, pages: int = 10) -> Path:
    with fitz.open() as d:
        for i in range(pages):
            p = d.new_page(width=595, height=842)
            p.insert_text((72, 100), f"Sayfa {i + 1} genel icerik", fontsize=13, fontname="helv")
            if i in (1, 4, 7):
                p.insert_text((72, 140), "Quantoria arama testi hedef kelime", fontsize=13, fontname="helv")
        d.save(str(path))
    return path


def _make_scanned_pdf(path: Path, *, with_text_page: bool = False) -> Path:
    with fitz.open() as d:
        if with_text_page:
            p0 = d.new_page(width=595, height=842)
            p0.insert_text((72, 100), "Dijital metin katmani olan sayfa", fontsize=13, fontname="helv")
        p_img = d.new_page(width=595, height=842)
        # Solid white raster image simulates a scanned page without a text layer
        pix = fitz.Pixmap(fitz.csRGB, 100, 100, b"\xff" * (100 * 100 * 3), False)
        p_img.insert_image(fitz.Rect(72, 72, 300, 300), pixmap=pix)
        d.save(str(path))
    return path


def test_search_matching_pdf_reports_progress_and_counts(tmp_path: Path, monkeypatch):
    pdf = _make_text_pdf(tmp_path / "text10.pdf", pages=10)
    progress_log = []
    meta = search_document_detailed(
        str(pdf),
        "Quantoria",
        progress_cb=lambda done, total, hits: progress_log.append((done, total, hits)),
    )
    assert len(progress_log) == 10
    assert progress_log[-1] == (10, 10, 3)
    assert meta["total_pages"] == 10
    assert meta["text_pages"] == 10
    assert meta["textless_pages"] == 0
    assert meta["needs_ocr_hint"] is False
    assert meta["is_fully_scanned"] is False
    assert search_document(str(pdf), "Quantoria") == meta["matches"]

    win = _new_window(monkeypatch)
    modals = []
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **kw: modals.append(a))
    try:
        win.open_path(str(pdf))
        win.search_box.setText("Quantoria")
        win.find_text()
        assert modals == []
        assert win.search_count_label.text() == "1/3"
        assert "Eşleşme 1/3" in win.statusBar().currentMessage()
        assert "taranmış" not in win.statusBar().currentMessage()

        win.next_match()
        assert win.search_count_label.text() == "2/3"
        win.next_match()
        assert win.search_count_label.text() == "3/3"
        win.next_match()
        assert win.search_count_label.text() == "1/3"
        win.prev_match()
        assert win.search_count_label.text() == "3/3"
    finally:
        _close_window(win)


def test_search_zero_results_text_pdf_non_blocking_without_ocr_hint(tmp_path: Path, monkeypatch):
    pdf = _make_text_pdf(tmp_path / "digital.pdf", pages=4)
    win = _new_window(monkeypatch)
    modals = []
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **kw: modals.append(a))
    try:
        win.open_path(str(pdf))
        win.search_box.setText("OLMAYAN_KELIME_XYZ")
        win.find_text()
        assert modals == [], "Zero-result search must not block with QMessageBox"
        assert win.search_count_label.text() == "0/0"
        status = win.statusBar().currentMessage()
        assert "sonuç bulunamadı" in status
        assert "OCR" not in status
        assert len(win.toasts.cards) >= 1
        toast_msg = win.toasts.cards[-1].message_lbl.text()
        assert "OCR" not in toast_msg
        assert win.toasts.cards[-1].action_buttons == []
    finally:
        _close_window(win)


def test_search_zero_results_scanned_and_partial_pdfs_suggest_ocr_non_blocking(tmp_path: Path, monkeypatch):
    scanned = _make_scanned_pdf(tmp_path / "scanned.pdf", with_text_page=False)
    partial = _make_scanned_pdf(tmp_path / "partial.pdf", with_text_page=True)
    win = _new_window(monkeypatch)
    modals = []
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **kw: modals.append(a))
    try:
        # Fully scanned PDF
        win.open_path(str(scanned))
        win.search_box.setText("Fatura")
        win.find_text()
        assert modals == []
        assert win.search_count_label.text() == "0/0"
        assert "OCR" in win.statusBar().currentMessage()
        assert "taranmış görünüyor" in win.statusBar().currentMessage()
        assert any("OCR" in btn.text() for btn in win.toasts.cards[-1].action_buttons)

        win.close_tab(1)
        win.toasts.clear()

        # Partially scanned PDF (1/2 pages textless)
        win.open_path(str(partial))
        win.search_box.setText("Fatura")
        win.find_text()
        assert modals == []
        assert win.search_count_label.text() == "0/0"
        assert "1/2" in win.statusBar().currentMessage()
        assert "OCR" in win.statusBar().currentMessage()
        assert any("OCR" in btn.text() for btn in win.toasts.cards[-1].action_buttons)
    finally:
        _close_window(win)


def test_search_messages_localized_in_english(tmp_path: Path, monkeypatch):
    digital = _make_text_pdf(tmp_path / "en_digital.pdf", pages=5)
    scanned = _make_scanned_pdf(tmp_path / "en_scanned.pdf", with_text_page=False)
    win = _new_window(monkeypatch)
    try:
        win.interface_languages.set_language("en")
        win.open_path(str(digital))
        win.search_box.setText("Quantoria")
        win.find_text()
        assert "Match 1/2" in win.statusBar().currentMessage()
        assert "Eşleşme" not in win.statusBar().currentMessage()

        win.search_box.setText("MISSING_TERM_999")
        win.find_text()
        assert win.search_count_label.text() == "0/0"
        assert "no results found" in win.statusBar().currentMessage()
        assert "OCR" not in win.statusBar().currentMessage()

        win.close_tab(1)
        win.open_path(str(scanned))
        win.search_box.setText("Invoice")
        win.find_text()
        assert "scanned" in win.statusBar().currentMessage().lower()
        assert "OCR" in win.statusBar().currentMessage()
        assert "sonuç bulunamadı" not in win.statusBar().currentMessage()
    finally:
        _close_window(win)
