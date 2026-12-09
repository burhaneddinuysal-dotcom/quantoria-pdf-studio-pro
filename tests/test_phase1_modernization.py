"""Tests for Phase 1 Modernization: target-size compression, floating selection bar, and docked studio inspector."""
from __future__ import annotations

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from io import BytesIO
from pathlib import Path

import fitz
from PIL import Image
import pytest
from PySide6.QtWidgets import QApplication, QToolButton

from pdf_compressor import compress_pdf_to_target_size
from pro_workspace_dialogs import CompressPdfDialog
from ui_document_tab import DocumentTab


def _make_photo_pdf(path: Path) -> None:
    rng = __import__("random").Random(42)
    img = Image.new("RGB", (900, 900))
    px = img.load()
    for y in range(0, 900, 3):
        for x in range(0, 900, 3):
            c = (rng.randint(20, 235), rng.randint(20, 235), rng.randint(20, 235))
            for dy in range(3):
                for dx in range(3):
                    px[x + dx, y + dy] = c
    buf = BytesIO()
    img.save(buf, format="PNG")

    with fitz.open() as doc:
        p = doc.new_page(width=595, height=842)
        p.insert_text((50, 50), "Yuksek cozunurluklu tarama ornegi.")
        p.insert_image(fitz.Rect(50, 80, 545, 575), stream=buf.getvalue())
        doc.save(str(path))


def test_compress_pdf_to_target_size_reaches_target_and_validates(tmp_path: Path):
    src = tmp_path / "heavy.pdf"
    _make_photo_pdf(src)
    orig_bytes = src.read_bytes()
    assert len(orig_bytes) > 150_000

    with pytest.raises(ValueError):
        compress_pdf_to_target_size(str(src), str(tmp_path / "too_small.pdf"), 500)

    out_ok = tmp_path / "under_90k.pdf"
    res = compress_pdf_to_target_size(str(src), str(out_ok), 90_000)
    assert res["target_met"] is True
    assert res["after_bytes"] <= 90_000
    assert res["attempts"] <= 6
    assert src.read_bytes() == orig_bytes
    with fitz.open(out_ok) as check:
        assert len(check) == 1

    out_tiny = tmp_path / "under_12k.pdf"
    res_tiny = compress_pdf_to_target_size(str(src), str(out_tiny), 12_000)
    assert out_tiny.is_file()
    assert res_tiny["target_met"] is False
    assert res_tiny["after_bytes"] < res["before_bytes"]


def test_compress_dialog_target_size_options(tmp_path: Path):
    _ = QApplication.instance() or QApplication([])
    pdf = tmp_path / "sample.pdf"
    with fitz.open() as doc:
        doc.new_page().insert_text((72, 72), "Sample page")
        doc.save(str(pdf))

    dlg = CompressPdfDialog(str(pdf))
    try:
        assert dlg.options()["target_mb"] is None
        assert dlg.dpi_spin.isEnabled() is True
        dlg.target_size_chk.setChecked(True)
        dlg.target_mb_spin.setValue(5.0)
        assert dlg.dpi_spin.isEnabled() is False
        assert dlg.options()["target_mb"] == 5.0
    finally:
        dlg.close()


def test_floating_selection_bar_shows_and_emits_context_action(tmp_path: Path):
    app = QApplication.instance() or QApplication([])
    pdf = tmp_path / "sel.pdf"
    with fitz.open() as doc:
        doc.new_page().insert_text((72, 120), "Ornek secilebilir metin satiri.")
        doc.save(str(pdf))

    tab = DocumentTab(str(pdf))
    try:
        tab.resize(800, 600)
        tab.show()
        app.processEvents()
        captured: list[tuple[str, int, float, float]] = []
        tab.context_requested.connect(lambda k, p, x, y: captured.append((k, p, x, y)))

        rects = [(72.0, 108.0, 220.0, 124.0)]
        tab._set_selection(0, "Ornek secilebilir", ((72.0, 108.0, 220.0, 124.0), rects))
        tab._show_floating_bar_for_page(0)
        assert tab.floating_bar.isHidden() is False

        redact_btn = next(
            b for b in tab.floating_bar.findChildren(QToolButton) if b.text() == "Karart"
        )
        redact_btn.click()
        assert len(captured) == 1
        assert captured[0][0] == "redact"
        assert captured[0][1] == 0
        assert tab.floating_bar.isHidden() is True

        tab._show_floating_bar_for_page(0)
        assert tab.floating_bar.isHidden() is False
        tab.hide_floating_bar()
        assert tab.floating_bar.isHidden() is True
    finally:
        tab.close()


def test_studio_inspector_panel_scans_and_jumps_pages(tmp_path: Path):
    from main import MainWindow

    app = QApplication.instance() or QApplication([])
    pdf = tmp_path / "inspector_test.pdf"
    with fitz.open() as doc:
        doc.new_page().insert_text((60, 72), "Giris sayfasi ve taraflar arasi mutabakat metni.")
        p2 = doc.new_page()
        p2.insert_text(
            (60, 72),
            "Madde 7: Yuklenici gecikme halinde yuzde 10 cezai sart odemeyi ve tek tarafli fesih hakkini kabul eder.\n"
            "Bu belge ayrica sonuclarin genel cercevesini tutarli bicimde ortaya koymaktadir.",
        )
        doc.save(str(pdf))

    win = MainWindow()
    try:
        win.resize(1280, 820)
        win.show()
        win.open_path(str(pdf))
        app.processEvents()

        assert win.inspector_panel.isVisible() is False
        win.toggle_inspector_panel()
        app.processEvents()
        assert win.inspector_panel.isVisible() is True
        assert "inspector_test.pdf" in win.inspector_panel.doc_lbl.text()

        win.inspector_panel.scan_summary_and_risks()
        assert len(win.inspector_panel.summary_text.toPlainText().strip()) > 0
        assert win.inspector_panel.risk_list.count() >= 1

        first_item = win.inspector_panel.risk_list.item(0)
        win.inspector_panel.risk_list.itemClicked.emit(first_item)
        app.processEvents()
        assert win.current().index == 1

        win.inspector_panel.scan_ai_traces()
        assert "%" in win.inspector_panel.ai_badge.text()

        win.inspector_panel.refresh_doc_stats()
        assert "2" in win.inspector_panel.doc_stats_lbl.text()

        # Verify split view coexists cleanly with docked inspector
        win.toggle_split_view()
        assert win.split_pane is not None
        assert win.inspector_panel.isVisible() is True
        win.toggle_split_view()
        assert win.split_pane is None
    finally:
        win.close()
