"""P0-1 (Add Text transparent, verified, CRUD, rotated) & P0-2 (Delete Pages flow, safe copy, localization)."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys

import fitz
import pypdfium2 as pdfium
from pypdf import PdfReader
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QDialog, QInputDialog, QMessageBox
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pdf_core import (
    add_text_box,
    delete_pages,
    delete_text_box,
    list_text_boxes,
    update_text_box,
    verify_text_box_output,
)
from production_recovery import digest
from safe_save_dialog import create_verified_backup, find_backups_for
from text_box_dialog import TextBoxStudioDialog
from ui_languages import install_languages, tr
from undo_history import PdfUndoHistory
import main as main_mod


def _app():
    return QApplication.instance() or QApplication(sys.argv)


def _make_3p_pdf(path: Path, *, rotation: int = 0) -> Path:
    doc = fitz.open()
    try:
        for i in range(3):
            page = doc.new_page(width=595, height=842)
            page.insert_text(
                (72, 120),
                f"Sayfa {i + 1} mevcut icerik — alt satir korunmali.",
                fontsize=14,
            )
            page.insert_text(
                (72, 260),
                f"Orijinal metin blogu {i + 1}: 123456",
                fontsize=13,
            )
            if rotation:
                page.set_rotation(rotation)
        doc.save(str(path))
    finally:
        doc.close()
    return path


def _has_opaque_yellow_cover(pdf_path: Path, page_idx: int, rect: tuple[float, float, float, float]) -> bool:
    pdoc = pdfium.PdfDocument(str(pdf_path))
    try:
        bm = pdoc[page_idx].render(scale=1.5)
        try:
            img = bm.to_pil().convert("RGB")
        finally:
            bm.close()
    finally:
        pdoc.close()
    x0, y0, x1, y1 = rect
    crop = img.crop((int(x0 * 1.5), int(y0 * 1.5), int(x1 * 1.5), int(y1 * 1.5)))
    px = list(crop.get_flattened_data() if hasattr(crop, "get_flattened_data") else crop.getdata())
    yellow = sum(1 for r, g, b in px if r > 245 and g > 235 and 195 <= b <= 230)
    return (yellow / max(1, len(px))) > 0.35


def test_p0_add_text_transparent_turkish_multiline_and_three_readers(tmp_path: Path):
    src = _make_3p_pdf(tmp_path / "sample_3p.pdf")
    src_hash = digest(src)
    out = tmp_path / "sample_3p_text.pdf"
    rect = (70.0, 290.0, 420.0, 390.0)
    text = "Türkçe test metni: Şğüöçıİ\nİkinci satır — şeffaf zemin."

    add_text_box(str(src), 0, text, str(out), rect=rect, fontsize=13.0, verify=True)

    # Source file completely preserved
    assert digest(src) == src_hash

    # Independent verification in PyMuPDF + PDFium + pypdf
    v = verify_text_box_output(out, 0, text, rect, expect_transparent=True)
    assert v["ok"] is True, v
    assert v["fitz_text_ok"] is True
    assert v["pdfium_text_ok"] is True
    assert v["ink_pixels"] > 0
    assert v["has_yellow_box"] is False
    assert _has_opaque_yellow_cover(out, 0, rect) is False

    # Existing underlying text preserved in all 3 readers
    with fitz.open(str(out)) as d:
        t_fitz = d[0].get_text("text")
        assert "Orijinal metin blogu 1" in t_fitz
        assert "Şğüöçıİ" in t_fitz
        assert "İkinci satır" in t_fitz
    pdoc = pdfium.PdfDocument(str(out))
    try:
        tp = pdoc[0].get_textpage()
        t_pdfium = tp.get_text_range()
        tp.close()
    finally:
        pdoc.close()
    assert "Orijinal metin blogu 1" in t_pdfium
    assert "Türkçe test metni" in t_pdfium
    pypdf_text = PdfReader(str(out)).pages[0].extract_text() or ""
    assert "Orijinal metin blogu 1" in pypdf_text
    assert "Türkçe test metni" in pypdf_text

    # Optional headless Edge visual render check (if installed)
    edge = next(
        (p for p in (
            Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
            Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
        ) if p.is_file()),
        None,
    )
    if edge is not None:
        png = tmp_path / "edge_check.png"
        prof = tmp_path / "edge_prof"
        prof.mkdir(exist_ok=True)
        subprocess.run(
            [
                str(edge), "--headless=new", "--disable-gpu", "--no-first-run",
                f"--user-data-dir={prof}", "--window-size=900,1100",
                f"--screenshot={png}", out.resolve().as_uri(),
            ],
            timeout=25,
            check=False,
        )
        assert png.is_file() and png.stat().st_size > 1000


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
def test_p0_add_text_respects_page_rotation_and_crud(tmp_path: Path, rotation: int):
    src = _make_3p_pdf(tmp_path / f"rot_{rotation}.pdf", rotation=rotation)
    out1 = tmp_path / f"rot_{rotation}_add.pdf"
    out2 = tmp_path / f"rot_{rotation}_upd.pdf"
    out3 = tmp_path / f"rot_{rotation}_del.pdf"

    add_text_box(str(src), 0, f"Dönüş {rotation} Türkçe", str(out1), rect=(60, 60, 320, 150), verify=True)
    boxes = list_text_boxes(str(out1), 0)
    assert len(boxes) == 1
    bid = boxes[0]["id"]

    # Update & move text box
    update_text_box(
        str(out1), 0, bid, str(out2),
        text=f"Güncel {rotation} ÇĞIÖŞÜ",
        rect=(80, 150, 350, 240),
        fontsize=14.0,
        verify=True,
    )
    boxes2 = list_text_boxes(str(out2), 0)
    assert len(boxes2) == 1 and "Güncel" in boxes2[0]["text"]
    with fitz.open(str(out2)) as d:
        txt = d[0].get_text("text")
        assert f"Dönüş {rotation}" not in txt
        assert "Güncel" in txt
        assert "Sayfa 1 mevcut icerik" in txt

    # Delete text box — underlying text intact
    delete_text_box(str(out2), 0, bid, str(out3))
    assert list_text_boxes(str(out3), 0) == []
    with fitz.open(str(out3)) as d:
        txt = d[0].get_text("text")
        assert "Güncel" not in txt
        assert "Sayfa 1 mevcut icerik" in txt


def test_p0_text_box_verification_failure_preserves_source(tmp_path: Path, monkeypatch):
    import pdf_core
    src = _make_3p_pdf(tmp_path / "ver_src.pdf")
    src_hash = digest(src)
    out = tmp_path / "ver_out.pdf"
    monkeypatch.setattr(
        pdf_core,
        "verify_text_box_output",
        lambda *a, **kw: {"ok": False, "fitz_text_ok": True, "pdfium_text_ok": False, "ink_pixels": 0, "yellow_cover_ratio": 0.9},
    )
    with pytest.raises(RuntimeError, match="doğrulanamadı"):
        add_text_box(str(src), 0, "Kötü test", str(out), verify=True)
    assert digest(src) == src_hash
    assert not out.exists()


def test_p0_text_box_dialog_preview_and_zoom(tmp_path: Path):
    _app()
    src = _make_3p_pdf(tmp_path / "dlg.pdf")
    dlg = TextBoxStudioDialog(str(src), 0)
    try:
        assert dlg.chk_transparent.isChecked() is True
        dlg.text_edit.setPlainText("Canlı önizleme Şğüöçı")
        dlg.canvas.set_zoom(1.5)
        assert dlg.canvas.zoom == pytest.approx(1.5)
        dlg._on_apply()
        res = dlg.result_payload()
        assert res is not None
        assert res["action"] == "add"
        assert res["bg_color"] is None
        assert res["bg_opacity"] == 0.0
    finally:
        dlg.deleteLater()


def test_p0_delete_pages_selection_first_warning_details_and_safe_copy(tmp_path: Path, monkeypatch):
    _app()
    lang_svc = install_languages()
    lang_svc.set_language("tr")
    assert tr("&Yes") == "Evet"
    assert tr("&No") == "Hayır"
    assert tr("Cancel") == "İptal"
    assert tr("OK") == "Tamam"

    src = _make_3p_pdf(tmp_path / "sil_test.pdf")
    src_hash = digest(src)
    copy_out = tmp_path / "sil_test_silinmis.pdf"
    win = main_mod.MainWindow()
    monkeypatch.setattr(win, "ensure_pro", lambda: True)
    try:
        tab = win.open_path(str(src))
        events: list[str] = []
        captured_prompts: list[str] = []

        def fake_get_text(*_a, **_kw):
            events.append("select")
            return ("2", True)

        def fake_question(_parent, _title, text, *_a, **_kw):
            events.append("confirm")
            captured_prompts.append(text)
            return QMessageBox.StandardButton.Yes

        def fake_safe_save(_title, _suffix):
            events.append("save_target")
            return str(copy_out)

        monkeypatch.setattr(QInputDialog, "getText", fake_get_text)
        monkeypatch.setattr(QMessageBox, "question", fake_question)
        monkeypatch.setattr(win, "_prepare_safe_save", fake_safe_save)

        win.delete_selected()

        # Exact order: Select pages FIRST -> Confirm with filename/pages/impact -> Safe copy target
        assert events == ["select", "confirm", "save_target"]
        assert "sil_test.pdf" in captured_prompts[0]
        assert "2" in captured_prompts[0]
        assert "3 → 2" in captured_prompts[0]

        # Safe new copy created; source untouched!
        assert digest(src) == src_hash
        assert copy_out.is_file()
        assert len(PdfReader(str(copy_out)).pages) == 2
        with fitz.open(str(copy_out)) as d:
            assert "Sayfa 1 mevcut" in d[0].get_text("text")
            assert "Sayfa 3 mevcut" in d[1].get_text("text")
            assert "Sayfa 2 mevcut" not in d[0].get_text("text") and "Sayfa 2 mevcut" not in d[1].get_text("text")

        # Cancel at confirmation leaves everything untouched
        events.clear()
        monkeypatch.setattr(QMessageBox, "question", lambda *a, **kw: (events.append("cancel"), QMessageBox.StandardButton.No)[1])
        win.delete_selected()
        assert events == ["select", "cancel"]
        assert digest(src) == src_hash
    finally:
        win.close()


def test_p0_delete_pages_undo_redo_and_post_session_backup_recovery(tmp_path: Path, monkeypatch):
    _app()
    src = _make_3p_pdf(tmp_path / "undo_del.pdf")
    backup = create_verified_backup(str(src))
    win = main_mod.MainWindow()
    monkeypatch.setattr(win, "ensure_pro", lambda: True)
    try:
        win.open_path(str(src))
        # In-place delete of page 2 -> 2 pages
        out = win._edit_output(str(src))
        win._run_op("Sayfa silme", delete_pages, str(src), [1], out)
        assert len(PdfReader(str(src)).pages) == 2

        # Undo -> 3 pages restored with original page 2
        win.undo_edit()
        assert len(PdfReader(str(src)).pages) == 3
        with fitz.open(str(src)) as d:
            assert "Sayfa 2 mevcut" in d[1].get_text("text")

        # Redo -> 2 pages again
        win.redo_edit()
        assert len(PdfReader(str(src)).pages) == 2
    finally:
        win.close()

    # New session has NO undo stack, while verified backup recovers original 3 pages
    fresh_hist = PdfUndoHistory(limit=10)
    try:
        assert fresh_hist.peek(str(src), reverse=False) is None
        backups = find_backups_for(str(src))
        assert backup.resolve() in [b.resolve() for b in backups]
        assert len(PdfReader(str(backup)).pages) == 3
    finally:
        fresh_hist.close()
