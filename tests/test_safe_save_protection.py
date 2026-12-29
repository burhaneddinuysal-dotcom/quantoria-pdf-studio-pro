"""Comprehensive P1 verification tests for KOMUT 02 (safe save & source protection)."""
from __future__ import annotations

import hashlib
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path

import fitz
import pytest
from PySide6.QtWidgets import QApplication, QDialog, QInputDialog, QMessageBox

import form_dialog
import main as main_mod
import production_recovery
import safe_save_dialog
from safe_save_dialog import SaveTargetDialog, create_verified_backup, default_copy_path


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _make_source_pdf(path: Path, *, with_form: bool = False) -> Path:
    with fitz.open() as doc:
        page = doc.new_page(width=595, height=842)
        page.insert_text((72, 100), "KAYNAK PDF ORNEK METIN", fontsize=13, fontname="helv")
        if with_form:
            widget = fitz.Widget()
            widget.field_name = "ad_soyad"
            widget.field_type = fitz.PDF_WIDGET_TYPE_TEXT
            widget.rect = fitz.Rect(72, 140, 280, 168)
            widget.field_value = "BOS"
            page.add_widget(widget)
        doc.new_page(width=595, height=842).insert_text((72, 100), "IKINCI SAYFA", fontsize=13)
        doc.save(str(path))
    return path


def _mock_save_dialog(monkeypatch, *, accepted: bool = True, mode: str = "new_copy", copy_path: str = ""):
    class _FakeSaveDialog:
        def __init__(self, source, op_title, suffix="_kopya", parent=None):
            self.source = source
            self.op_title = op_title
            self.suffix = suffix

        def exec(self):
            return QDialog.DialogCode.Accepted if accepted else QDialog.DialogCode.Rejected

        def save_mode(self):
            return mode

        def copy_path(self):
            return copy_path or default_copy_path(self.source, self.suffix)

        def deleteLater(self):
            pass

    monkeypatch.setattr(safe_save_dialog, "SaveTargetDialog", _FakeSaveDialog)


def test_save_target_dialog_defaults_and_verified_backup(tmp_path: Path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    src = _make_source_pdf(tmp_path / "belge.pdf")
    dlg = SaveTargetDialog(str(src), "PDF notu", suffix="_notlu")
    try:
        assert dlg.rb_new_copy.isChecked() is True
        assert dlg.rb_backup_inplace.isChecked() is False
        assert dlg.rb_overwrite.isChecked() is False
        assert str(src.resolve()) in dlg.findChildren(type(dlg.layout().itemAt(0).widget()))[0].text()
        assert dlg.save_mode() == "new_copy"
        assert dlg.copy_path().endswith("_notlu.pdf")

        # Trying to target source file in new_copy mode must be blocked
        warns = []
        monkeypatch.setattr(QMessageBox, "warning", lambda *a, **kw: warns.append(a))
        dlg.path_edit.setText(str(src))
        dlg._on_accept()
        assert warns
    finally:
        dlg.close()
        dlg.deleteLater()

    backup = create_verified_backup(str(src))
    assert backup.is_file()
    assert "_yedek_" in backup.name
    assert _sha256(backup) == _sha256(src)


@pytest.mark.parametrize("op_name", ["note", "bookmark", "form", "rotate"])
def test_komut02_new_copy_and_cancel_protect_source(tmp_path: Path, monkeypatch, op_name: str):
    app = QApplication.instance() or QApplication([])
    src = _make_source_pdf(tmp_path / f"{op_name}.pdf", with_form=(op_name == "form"))
    orig_hash = _sha256(src)
    copy_out = tmp_path / f"{op_name}_guvenli.pdf"

    win = main_mod.MainWindow()
    monkeypatch.setattr(win, "ensure_pro", lambda: True)
    try:
        tab = win.open_path(str(src))
        assert tab is not None

        def _invoke():
            if op_name == "note":
                monkeypatch.setattr(QInputDialog, "getMultiLineText", lambda *a, **kw: ("Yeni test notu", True))
                win.insert_note()
            elif op_name == "bookmark":
                monkeypatch.setattr(QInputDialog, "getText", lambda *a, **kw: ("Bolum 1", True))
                win.bookmark_selection(0)
            elif op_name == "form":
                with fitz.open(str(src)) as d:
                    w = next(x for x in d[0].widgets() if x.field_name == "ad_soyad")
                    form_updates = [{"page": 0, "xref": w.xref, "name": "ad_soyad", "value": "Ahmet Yilmaz"}]

                class _FakeFillDialog:
                    def __init__(self, *_a, **_kw):
                        pass

                    def exec(self):
                        return QDialog.DialogCode.Accepted

                    def updates(self):
                        return form_updates

                monkeypatch.setattr(form_dialog, "FillFormDialog", _FakeFillDialog)
                win.fill_pdf_form()
            elif op_name == "rotate":
                win._handle_thumb_action(tab, "rotate_right", 0, [0])

        # 1) Cancel -> source untouched, copy not created
        _mock_save_dialog(monkeypatch, accepted=False, mode="new_copy", copy_path=str(copy_out))
        _invoke()
        assert _sha256(src) == orig_hash
        assert not copy_out.exists()

        # 2) New copy (default) -> source untouched, copy has change
        _mock_save_dialog(monkeypatch, accepted=True, mode="new_copy", copy_path=str(copy_out))
        _invoke()
        assert _sha256(src) == orig_hash
        assert copy_out.is_file()

        with fitz.open(str(src)) as orig_doc, fitz.open(str(copy_out)) as copy_doc:
            if op_name == "note":
                assert len(list(orig_doc[0].annots() or ())) == 0
                assert any("Yeni test notu" in (a.info.get("content") or "") for a in (copy_doc[0].annots() or ()))
            elif op_name == "bookmark":
                assert orig_doc.get_toc() == []
                assert any("Bolum 1" in item[1] for item in copy_doc.get_toc())
            elif op_name == "form":
                orig_val = next(w.field_value for w in orig_doc[0].widgets() if w.field_name == "ad_soyad")
                copy_val = next(w.field_value for w in copy_doc[0].widgets() if w.field_name == "ad_soyad")
                assert orig_val == "BOS"
                assert copy_val == "Ahmet Yilmaz"
            elif op_name == "rotate":
                assert orig_doc[0].rotation == 0
                assert copy_doc[0].rotation == 90
    finally:
        win.close()


def test_komut02_backup_inplace_creates_verified_backup_before_update(tmp_path: Path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    src = _make_source_pdf(tmp_path / "backup_rotate.pdf")
    orig_hash = _sha256(src)

    win = main_mod.MainWindow()
    monkeypatch.setattr(win, "ensure_pro", lambda: True)
    try:
        tab = win.open_path(str(src))
        _mock_save_dialog(monkeypatch, accepted=True, mode="backup_inplace")
        win._handle_thumb_action(tab, "rotate_right", 0, [0])

        backups = list(tmp_path.glob("backup_rotate_yedek_*.pdf"))
        assert len(backups) == 1
        assert _sha256(backups[0]) == orig_hash
        with fitz.open(str(src)) as updated:
            assert updated[0].rotation == 90
    finally:
        win.close()


def test_komut02_save_failure_preserves_source_and_backup_with_clear_message(tmp_path: Path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    src = _make_source_pdf(tmp_path / "fail_case.pdf")
    orig_hash = _sha256(src)
    criticals = []
    monkeypatch.setattr(QMessageBox, "critical", lambda _p, title, msg: criticals.append((title, msg)))

    win = main_mod.MainWindow()
    monkeypatch.setattr(win, "ensure_pro", lambda: True)
    try:
        tab = win.open_path(str(src))

        # A) Failure during new-copy operation removes partial draft and reports preservation
        bad_copy = tmp_path / "partial_fail.pdf"
        def _boom_copy(_src, dst, **_kw):
            Path(dst).write_bytes(b"corrupt")
            raise RuntimeError("Disk dolu simulasyonu")

        win._run_op("PDF notu", _boom_copy, str(src), str(bad_copy))
        assert _sha256(src) == orig_hash
        assert not bad_copy.exists()
        assert criticals and "korundu" in criticals[-1][1].lower()

        # B) Failure during backup+in-place replace keeps source AND backup untouched
        criticals.clear()
        _mock_save_dialog(monkeypatch, accepted=True, mode="backup_inplace")

        def _boom_replace(_src, _replace):
            raise OSError("Yazma izni reddedildi")

        monkeypatch.setattr(production_recovery, "protected_replace", _boom_replace)
        win._handle_thumb_action(tab, "rotate_right", 0, [0])

        assert _sha256(src) == orig_hash
        backups = list(tmp_path.glob("fail_case_yedek_*.pdf"))
        assert len(backups) == 1
        assert _sha256(backups[0]) == orig_hash
        assert criticals
        assert "korundu" in criticals[-1][1].lower()
        assert backups[0].name in criticals[-1][1]
    finally:
        win.close()
