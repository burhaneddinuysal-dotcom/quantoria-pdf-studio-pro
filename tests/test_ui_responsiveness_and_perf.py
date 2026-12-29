"""Verification tests for KOMUT 06 (operation progress & responsive UI)."""
from __future__ import annotations

import hashlib
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import statistics
import threading
import time
from pathlib import Path

import fitz
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

import main as main_mod
from content_editor import set_bookmarks
from pdf_core import rotate


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _make_text_pdf(path: Path, pages: int) -> Path:
    with fitz.open() as doc:
        for i in range(pages):
            page = doc.new_page(width=595, height=842)
            page.insert_text((72, 90), f"Bolum {i + 1} — Baslik", fontsize=16, fontname="helv")
            page.insert_text((72, 130), "Ornek metin satiri. " * 6, fontsize=11, fontname="helv")
        doc.save(str(path))
    return path


def _make_large_image_pdf(path: Path, pages: int = 20, min_bytes: int = 1_050_000) -> Path:
    """Create a deterministic >1 MB PDF with embedded pseudo-noise RGB rasters."""
    w, h = 256, 256
    with fitz.open() as doc:
        for i in range(pages):
            # Deterministic non-compressible bytes so compressed PDF stays >1 MB
            seed = hashlib.sha256(f"quantoria-img-{i}".encode("utf-8")).digest()
            raw = bytearray()
            block = seed
            target_len = w * h * 3
            while len(raw) < target_len:
                block = hashlib.sha256(block + bytes([len(raw) & 0xFF])).digest()
                raw.extend(block)
            pix = fitz.Pixmap(fitz.csRGB, w, h, bytes(raw[:target_len]), False)
            page = doc.new_page(width=595, height=842)
            page.insert_text((72, 70), f"Gorselli Sayfa {i + 1}", fontsize=14, fontname="helv")
            page.insert_image(fitz.Rect(72, 100, 420, 448), pixmap=pix)
        doc.save(str(path), deflate=True)
    assert path.stat().st_size >= min_bytes, (
        f"Expected >= {min_bytes} bytes, got {path.stat().st_size}"
    )
    return path


def _new_window(monkeypatch):
    app = QApplication.instance() or QApplication([])
    win = main_mod.MainWindow()
    monkeypatch.setattr(win, "ensure_pro", lambda: True)
    monkeypatch.setattr(win, "notify", lambda *a, **kw: None)
    return app, win


def _close_window(win):
    for idx in range(win.tabs.count() - 1, 0, -1):
        win.close_tab(idx)
    win.close()
    win.deleteLater()
    QApplication.processEvents()


def test_run_op_keeps_event_loop_responsive_and_toggles_progress(tmp_path: Path, monkeypatch):
    app, win = _new_window(monkeypatch)
    src = _make_text_pdf(tmp_path / "kaynak.pdf", 3)
    out = tmp_path / "cikti.pdf"
    ticks = 0
    saw_progress_visible = False
    saw_busy_flag = False
    saw_wait_cursor = False

    def _on_tick():
        nonlocal ticks, saw_progress_visible, saw_busy_flag, saw_wait_cursor
        ticks += 1
        if win._op_busy:
            saw_busy_flag = True
        if not win.op_progress.isHidden():
            saw_progress_visible = True
        if QApplication.overrideCursor() is not None:
            saw_wait_cursor = True

    timer = QTimer(win)
    timer.setInterval(20)
    timer.timeout.connect(_on_tick)

    def _slow_copy(src_p: str, out_p: str) -> str:
        time.sleep(0.24)
        Path(out_p).write_bytes(Path(src_p).read_bytes())
        return out_p

    try:
        win.open_path(str(src))
        # Flush initial document-open deferred work (page/thumbnail setup) before timing the op
        QApplication.processEvents()
        timer.start()
        win._run_op("Uzun test işlemi", _slow_copy, str(src), str(out))
        timer.stop()

        assert ticks >= 3, f"Event loop froze during worker op (ticks={ticks})"
        assert saw_busy_flag is True
        assert saw_progress_visible is True
        assert saw_wait_cursor is True
        assert win._op_busy is False
        assert win.op_progress.isHidden() is True
        assert QApplication.overrideCursor() is None
        assert win._last_op_metrics is not None
        assert win._last_op_metrics["ok"] is True
        assert win._last_op_metrics["elapsed_ms"] >= 200.0
        assert out.is_file()
    finally:
        timer.stop()
        while QApplication.overrideCursor() is not None:
            QApplication.restoreOverrideCursor()
        _close_window(win)


def test_run_op_failure_restores_cursor_hides_progress_and_preserves_source(tmp_path: Path, monkeypatch):
    _app, win = _new_window(monkeypatch)
    src = _make_text_pdf(tmp_path / "orijinal.pdf", 2)
    out = tmp_path / "yarim.pdf"
    before_hash = _sha256(src)
    critical_calls = []
    monkeypatch.setattr(QMessageBox, "critical", lambda *a, **kw: critical_calls.append(a))

    def _failing_job(src_p: str, out_p: str) -> str:
        Path(out_p).write_bytes(b"%PDF-partial")
        time.sleep(0.12)
        raise RuntimeError("Yapay hata")

    try:
        win.open_path(str(src))
        win._run_op("Hatalı test işlemi", _failing_job, str(src), str(out))

        assert len(critical_calls) == 1
        assert "Yapay hata" in critical_calls[0][2]
        assert win._op_busy is False
        assert win.op_progress.isHidden() is True
        assert QApplication.overrideCursor() is None
        assert win._last_op_metrics is not None
        assert win._last_op_metrics["ok"] is False
        assert _sha256(src) == before_hash
        assert not out.exists()
    finally:
        while QApplication.overrideCursor() is not None:
            QApplication.restoreOverrideCursor()
        _close_window(win)


def test_repeated_rotate_and_bookmark_timings_across_sizes_and_load(tmp_path: Path):
    pdfs = {
        "small_5p": _make_text_pdf(tmp_path / "s5.pdf", 5),
        "medium_30p": _make_text_pdf(tmp_path / "m30.pdf", 30),
        "large_img_gt1mb": _make_large_image_pdf(tmp_path / "l_img.pdf", pages=10, min_bytes=1_050_000),
    }

    stop_load = threading.Event()

    def _cpu_burn():
        x = 0
        while not stop_load.is_set():
            x = (x * 1664525 + 1013904223) & 0xFFFFFFFF

    for mode in ("idle", "under_load"):
        threads = []
        if mode == "under_load":
            stop_load.clear()
            for _ in range(2):
                t = threading.Thread(target=_cpu_burn, daemon=True)
                t.start()
                threads.append(t)
        try:
            for label, src in pdfs.items():
                rot_times = []
                bm_times = []
                for trial in range(3):
                    rot_out = tmp_path / f"{label}_{mode}_rot_{trial}.pdf"
                    t0 = time.perf_counter()
                    rotate(str(src), [0], 90, str(rot_out))
                    rot_times.append((time.perf_counter() - t0) * 1000.0)
                    with fitz.open(str(rot_out)) as d:
                        assert d[0].rotation == 90

                    bm_out = tmp_path / f"{label}_{mode}_bm_{trial}.pdf"
                    t1 = time.perf_counter()
                    set_bookmarks(str(src), str(bm_out), [(1, "Kapak", 1)])
                    bm_times.append((time.perf_counter() - t1) * 1000.0)
                    with fitz.open(str(bm_out)) as d:
                        assert d.get_toc() == [[1, "Kapak", 1]]

                assert statistics.median(rot_times) > 0
                assert statistics.median(bm_times) > 0
        finally:
            if threads:
                stop_load.set()
                for t in threads:
                    t.join(timeout=2.0)
