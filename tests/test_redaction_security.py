"""Comprehensive P0 security and boundary tests for KOMUT 01 redaction."""
from __future__ import annotations

import hashlib
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path

import fitz
import pytest
from PIL import Image
from PySide6.QtWidgets import QApplication, QDialog

from pdf_core import selected_word_range, words_on_page
from pro_tools import (
    compute_safe_redaction_rects,
    redact_area,
    redact_areas,
    verify_redaction_output,
)
from selection_gestures import select_line_at


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _dejavu_path() -> str:
    return str((Path(__file__).resolve().parents[1] / "assets" / "DejaVuSans.ttf").resolve())


@pytest.mark.parametrize(
    "label,fontname,use_dejavu,fontsize,leading,rot,rotate_after",
    [
        ("helv_12_lead12", "helv", False, 12, 12.0, 0, False),
        ("helv_12_lead13", "helv", False, 12, 13.0, 0, False),
        ("helv_12_lead14", "helv", False, 12, 14.0, 0, False),
        ("tiro_12_lead13", "tiro", False, 12, 13.0, 0, False),
        ("cour_12_lead125", "cour", False, 12, 12.5, 0, False),
        ("small_8_lead9", "helv", False, 8, 9.0, 0, False),
        ("large_18_lead20", "helv", False, 18, 20.0, 0, False),
        ("dejavu_tr_11_lead13", "djv", True, 11, 13.0, 0, False),
        ("rot90_before", "helv", False, 12, 13.0, 90, False),
        ("rot180_before", "helv", False, 12, 13.0, 180, False),
        ("rot270_before", "helv", False, 12, 13.0, 270, False),
        ("rot90_after", "helv", False, 12, 13.0, 90, True),
        ("rot270_after", "helv", False, 12, 13.0, 270, True),
    ],
)
def test_redaction_preserves_neighbor_line_across_fonts_leadings_and_rotations(
    tmp_path: Path,
    label: str,
    fontname: str,
    use_dejavu: bool,
    fontsize: int,
    leading: float,
    rot: int,
    rotate_after: bool,
):
    src = tmp_path / f"{label}.pdf"
    out = tmp_path / f"{label}_redacted.pdf"
    l1 = "GIZLI_BIRINCI Şğüİöç SATIR" if use_dejavu else "GIZLI_BIRINCI SATIR ICERIGI"
    l2 = "KORUNACAK_IKINCI Şğüİöç BASLANGICI DEVAMI" if use_dejavu else "KORUNACAK_IKINCI BASLANGICI DEVAMI"

    with fitz.open() as doc:
        page = doc.new_page(width=595, height=842)
        if not rotate_after and rot:
            page.set_rotation(rot)
        kw = {"fontsize": fontsize, "fontname": fontname}
        if use_dejavu:
            kw["fontfile"] = _dejavu_path()
        page.insert_text((72, 140), l1, **kw)
        page.insert_text((72, 140 + leading), l2, **kw)
        if rotate_after and rot:
            page.set_rotation(rot)
        doc.save(str(src))

    orig_hash = _sha256(src)
    words = words_on_page(str(src), 0)
    target_word = next(w for w in words if "GIZLI_BIRINCI" in w[4])
    _txt, line1_rects, _box = select_line_at(
        words, ((target_word[0] + target_word[2]) * 0.5, (target_word[1] + target_word[3]) * 0.5)
    )
    assert line1_rects

    redact_areas(str(src), str(out), {0: line1_rects}, preserve_neighbors=True, scrub_metadata=True)
    assert _sha256(src) == orig_hash

    report = verify_redaction_output(
        str(out),
        {0: line1_rects},
        removed_terms=("GIZLI_BIRINCI",),
        preserved_terms=("KORUNACAK_IKINCI", "BASLANGICI", "DEVAMI"),
        expect_scrubbed_metadata=True,
    )
    assert report["ok"], f"{label} failed verification: {report}"


def test_partial_multiline_selection_preserves_unselected_words(tmp_path: Path):
    src = tmp_path / "partial.pdf"
    out = tmp_path / "partial_redacted.pdf"
    with fitz.open() as doc:
        page = doc.new_page(width=595, height=842)
        page.insert_text((72, 100), "ACIK_BAS GIZLI_ORTA SON_GIZLI", fontsize=12, fontname="helv")
        page.insert_text((72, 114), "GIZLI_DEVAM KORUNAN_SON KELIME_KALSIN", fontsize=12, fontname="helv")
        doc.save(str(src))

    words = words_on_page(str(src), 0)
    w_start = next(w for w in words if w[4] == "GIZLI_ORTA")
    w_end = next(w for w in words if w[4] == "GIZLI_DEVAM")
    _txt, rects, _box = selected_word_range(
        words,
        ((w_start[0] + w_start[2]) * 0.5, (w_start[1] + w_start[3]) * 0.5),
        ((w_end[0] + w_end[2]) * 0.5, (w_end[1] + w_end[3]) * 0.5),
    )

    redact_areas(str(src), str(out), {0: rects}, preserve_neighbors=True)
    report = verify_redaction_output(
        str(out),
        {0: rects},
        removed_terms=("GIZLI_ORTA", "SON_GIZLI", "GIZLI_DEVAM"),
        preserved_terms=("ACIK_BAS", "KORUNAN_SON", "KELIME_KALSIN"),
    )
    assert report["ok"], report


def test_redaction_blanks_overlapping_image_and_scrubs_hidden_annots_links_and_metadata(tmp_path: Path):
    src = tmp_path / "hidden_data.pdf"
    out = tmp_path / "hidden_data_redacted.pdf"
    secret_img = tmp_path / "secret_red.png"
    safe_img = tmp_path / "safe_green.png"
    Image.new("RGB", (80, 40), (220, 20, 20)).save(secret_img)
    Image.new("RGB", (80, 40), (20, 180, 40)).save(safe_img)

    with fitz.open() as doc:
        page = doc.new_page(width=595, height=842)
        page.insert_text((72, 100), "TOP_SECRET_TOKEN_9988", fontsize=14, fontname="helv")
        page.insert_text((72, 122), "PUBLIC_TEXT_KEEP_ME", fontsize=14, fontname="helv")
        secret_rect = fitz.Rect(70, 200, 190, 260)
        safe_rect = fitz.Rect(320, 200, 440, 260)
        page.insert_image(secret_rect, filename=str(secret_img))
        page.insert_image(safe_rect, filename=str(safe_img))
        note = page.add_text_annot((80, 92), "SECRET_NOTE_HIDDEN")
        note.update()
        page.insert_link(
            {"kind": fitz.LINK_URI, "from": fitz.Rect(70, 86, 260, 106), "uri": "https://example.invalid/secret"}
        )
        doc.set_metadata({"title": "Confidential Dossier", "author": "Alice"})
        doc.save(str(src))

    orig_hash = _sha256(src)
    with fitz.open(str(src)) as doc:
        text_rect = tuple(doc[0].search_for("TOP_SECRET_TOKEN_9988")[0])

    safe_map = compute_safe_redaction_rects(str(src), {0: [text_rect, (70, 200, 190, 260)]})
    redact_area_res = redact_areas(
        str(src),
        str(out),
        safe_map,
        preserve_neighbors=True,
        remove_intersecting_annots=True,
        scrub_metadata=True,
    )
    assert redact_area_res == out
    assert _sha256(src) == orig_hash

    report = verify_redaction_output(
        str(out),
        safe_map,
        removed_terms=("TOP_SECRET_TOKEN_9988", "SECRET_NOTE_HIDDEN", "example.invalid/secret"),
        preserved_terms=("PUBLIC_TEXT_KEEP_ME",),
        expect_scrubbed_metadata=True,
    )
    assert report["ok"], report

    # Visually verify secret image region is blacked out and safe green image remains green
    with fitz.open(str(out)) as doc:
        pix = doc[0].get_pixmap(dpi=72, alpha=False)
        sr, sg, sb = pix.pixel(130, 230)
        gr, gg, gb = pix.pixel(380, 230)
        assert (sr, sg, sb) == (0, 0, 0) or (sr < 30 and sg < 30 and sb < 30)
        assert gg > gr + 60 and gg > gb + 60


def test_ui_mark_preview_apply_defaults_to_new_copy_and_protects_source(tmp_path: Path, monkeypatch):
    from main import MainWindow
    import redaction_dialog

    app = QApplication.instance() or QApplication([])
    src = tmp_path / "ui_redact.pdf"
    out_copy = tmp_path / "ui_redact_safe.pdf"
    with fitz.open() as doc:
        page = doc.new_page(width=595, height=842)
        page.insert_text((72, 100), "GIZLI_BILGI_SATIR_1", fontsize=12, fontname="helv")
        page.insert_text((72, 113), "KORUNACAK_SATIR_2_BASLANGICI", fontsize=12, fontname="helv")
        doc.set_metadata({"title": "Gizli kaynak"})
        doc.save(str(src))
    orig_hash = _sha256(src)

    win = MainWindow()
    try:
        tab = win.open_path(str(src))
        assert tab is not None
        words = tab.page_words(0)
        w0 = words[0]
        txt, rects, box = select_line_at(words, ((w0[0] + w0[2]) * 0.5, (w0[1] + w0[3]) * 0.5))
        tab._set_selection(0, txt, (box, rects))

        # 1) Mark only — source PDF must NOT change and staging bar must appear
        win.redact_selection()
        assert _sha256(src) == orig_hash
        assert tab.pending_redaction_count() >= 1
        assert not tab.redaction_bar.isHidden()

        # 2) Toggle Preview mode — source PDF still untouched
        win.toggle_redaction_preview()
        assert tab.redaction_preview_mode is True
        assert tab.page_labels[0].redaction_preview_mode is True
        assert _sha256(src) == orig_hash

        # 3) Inspect RedactionApplyDialog defaults (new copy ON, overwrite OFF, scrub ON, verify ON)
        real_dlg = redaction_dialog.RedactionApplyDialog(tab, parent=win)
        try:
            assert real_dlg.rb_new_copy.isChecked() is True
            assert real_dlg.rb_overwrite.isChecked() is False
            assert real_dlg.chk_scrub_hidden.isChecked() is True
            assert real_dlg.chk_verify_output.isChecked() is True
        finally:
            real_dlg.close()
            real_dlg.deleteLater()

        # 4) Apply with mocked accepted dialog selecting new safe copy
        class _FakeApplyDlg:
            def __init__(self, _tab, parent=None):
                pass

            def exec(self):
                return QDialog.DialogCode.Accepted

            def use_new_copy(self):
                return True

            def output_path(self):
                return str(out_copy)

            def scrub_hidden(self):
                return True

            def verify_output(self):
                return True

            def deleteLater(self):
                pass

        monkeypatch.setattr(redaction_dialog, "RedactionApplyDialog", _FakeApplyDlg)
        win.apply_staged_redactions()
        app.processEvents()

        # Source untouched, safe copy created and verified
        assert _sha256(src) == orig_hash
        assert out_copy.is_file()
        assert tab.pending_redaction_count() == 0
        report = verify_redaction_output(
            str(out_copy),
            removed_terms=("GIZLI_BILGI_SATIR_1",),
            preserved_terms=("KORUNACAK_SATIR_2_BASLANGICI",),
            expect_scrubbed_metadata=True,
        )
        assert report["ok"], report
    finally:
        win.close()


def test_redact_area_keeps_backwards_compatible_validation(tmp_path: Path):
    src = tmp_path / "compat.pdf"
    with fitz.open() as doc:
        p = doc.new_page()
        p.insert_text((72, 100), "TEST_CONTENT", fontsize=12)
        doc.save(str(src))
    with pytest.raises(ValueError):
        redact_area(str(src), str(tmp_path / "bad.pdf"), 0, (0, 0, 0, 0))
    with pytest.raises(ValueError):
        redact_area(str(src), str(tmp_path / "bad.pdf"), 9, (10, 10, 100, 100))
    with pytest.raises(ValueError):
        redact_area(str(src), str(src), 0, (70, 80, 150, 110))
