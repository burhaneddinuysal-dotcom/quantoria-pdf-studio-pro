"""KOMUT 14 — Progressive background thumbnails, loading indicator, responsiveness, and handle cleanup."""
from __future__ import annotations

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import time
from pathlib import Path

import fitz
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from ui_document_tab import DocumentTab


def _app() -> QApplication:
    return QApplication.instance() or QApplication([])


def _make_pdf(path: Path, pages: int, *, password: str | None = None) -> Path:
    with fitz.open() as d:
        for i in range(pages):
            p = d.new_page(width=595, height=842)
            p.insert_text((72, 90), f"Sayfa {i + 1} Kucuk Resim Testi", fontsize=16, fontname="helv")
            p.insert_text((72, 130), "Ornek metin satiri. " * 6, fontsize=11, fontname="helv")
        if password:
            d.save(
                str(path),
                encryption=fitz.PDF_ENCRYPT_AES_256,
                user_pw=password,
                owner_pw=password,
            )
        else:
            d.save(str(path))
    return path


def _wait_thumbs_done(tab: DocumentTab, timeout_s: float = 10.0) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        QApplication.processEvents()
        with tab._thumb_lock:
            q_empty = not tab._thumb_ready_queue
        if tab._thumb_worker_done and q_empty:
            tab._drain_ready_thumbs()
            break
        time.sleep(0.015)


def test_thumbnails_load_progressively_in_background_with_status_indicator(tmp_path: Path):
    _app()
    pdf = _make_pdf(tmp_path / "thumbs20.pdf", 20)
    t0 = time.perf_counter()
    tab = DocumentTab(str(pdf))
    open_ms = (time.perf_counter() - t0) * 1000.0
    try:
        assert open_ms < 1000.0, f"Document open blocked too long: {open_ms:.1f}ms"
        assert tab.thumbs.count() == 20
        assert all(not tab.thumbs.item(i).icon().isNull() for i in range(20))
        assert not tab.thumb_status_label.isHidden()

        _wait_thumbs_done(tab)
        assert len(tab._thumbs_loaded) == 20
        assert tab.thumb_status_label.isHidden()
    finally:
        tab.close()
        tab.deleteLater()
        QApplication.processEvents()


def test_long_document_navigation_stays_responsive_during_thumbnail_generation(tmp_path: Path):
    _app()
    pdf = _make_pdf(tmp_path / "long150.pdf", 150)
    tab = DocumentTab(str(pdf))
    ticks = 0

    def _tick():
        nonlocal ticks
        ticks += 1

    timer = QTimer(tab)
    timer.setInterval(20)
    timer.timeout.connect(_tick)
    try:
        timer.start()
        nav_times = []
        for idx in range(0, 150, 5):
            t1 = time.perf_counter()
            tab.goto(idx)
            QApplication.processEvents()
            nav_times.append((time.perf_counter() - t1) * 1000.0)
        timer.stop()
        assert max(nav_times) < 250.0, f"Navigation stalled: max={max(nav_times):.1f}ms"
        assert sum(nav_times) < 2000.0
        # Prioritized pages must appear in the priority queue / loaded set
        assert any(idx in tab._thumbs_loaded for idx in (0, 5, 10))
    finally:
        timer.stop()
        tab.close()
        tab.deleteLater()
        QApplication.processEvents()

    # Closing DocumentTab must release the background worker file handle cleanly on Windows
    renamed = tmp_path / "long150_renamed.pdf"
    pdf.rename(renamed)
    assert renamed.is_file()


def test_encrypted_pdf_background_thumbnails_and_reordering_preservation(tmp_path: Path):
    _app()
    pdf = _make_pdf(tmp_path / "enc6.pdf", 6, password="ThumbPass!")
    tab = DocumentTab(str(pdf), password="ThumbPass!")
    try:
        # Reorder item 0 to end while thumbnails are loading
        item0 = tab.thumbs.takeItem(0)
        tab.thumbs.addItem(item0)
        _wait_thumbs_done(tab)
        assert len(tab._thumbs_loaded) == 6
        assert tab.thumbs.item(tab.row_for_page(0)) is item0
        assert not item0.icon().isNull()
        assert tab.thumb_status_label.isHidden()
    finally:
        tab.close()
        tab.deleteLater()
        QApplication.processEvents()
