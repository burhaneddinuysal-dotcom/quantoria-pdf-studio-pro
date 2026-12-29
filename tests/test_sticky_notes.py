"""KOMUT 05 — Sticky note icon interaction, comments panel sync, edit/delete lifecycle & cross-reader parity."""
from __future__ import annotations

import hashlib
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path

import fitz
from pypdf import PdfReader
from PySide6.QtCore import QPoint, QPointF
from PySide6.QtWidgets import QApplication, QDialog, QInputDialog, QMessageBox

import main as main_mod
import safe_save_dialog
import ui_document_tab


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _mock_save_target(monkeypatch, *, mode: str = "new_copy", copy_path: str = ""):
    class _FakeSaveDlg:
        def __init__(self, source, op_title, suffix="_kopya", parent=None):
            self.source = source
            self.suffix = suffix

        def exec(self):
            return QDialog.DialogCode.Accepted

        def save_mode(self):
            return mode

        def copy_path(self):
            return copy_path or safe_save_dialog.default_copy_path(self.source, self.suffix)

        def deleteLater(self):
            pass

    monkeypatch.setattr(safe_save_dialog, "SaveTargetDialog", _FakeSaveDlg)


def test_sticky_note_full_lifecycle_icon_click_panel_edit_delete_and_readers(tmp_path: Path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    src = tmp_path / "notes_src.pdf"
    noted = tmp_path / "notes_step1.pdf"
    edited = tmp_path / "notes_step2.pdf"
    deleted = tmp_path / "notes_step3.pdf"

    with fitz.open() as d:
        p = d.new_page(width=595, height=842)
        p.insert_text((72, 100), "Yapiskan not test belgesi", fontsize=13)
        d.save(str(src))
    orig_hash = _sha256(src)

    win = main_mod.MainWindow()
    monkeypatch.setattr(win, "ensure_pro", lambda: True)
    try:
        # 1) Add sticky note to safe copy (source stays untouched)
        win.open_path(str(src))
        _mock_save_target(monkeypatch, mode="new_copy", copy_path=str(noted))
        monkeypatch.setattr(QInputDialog, "getMultiLineText", lambda *a, **kw: ("Ilk yapiskan not icerigi", True))
        win.insert_note()
        assert _sha256(src) == orig_hash
        assert noted.is_file()

        # 2) Close tab and reopen noted PDF
        win.close_all_document_tabs()
        tab = win.open_path(str(noted))
        tab.resize(820, 900)
        tab.show()
        tab.stack.layout().activate()
        app.processEvents()

        # Note must appear in Yorumlar panel and page_annotations
        assert tab.comments_list.count() == 1
        item_text = tab.comments_list.item(0).text()
        assert "Yapışkan Not" in item_text
        assert "Ilk yapiskan not icerigi" in item_text
        annots = tab.page_annotations(0)
        assert len(annots) == 1
        note = annots[0]
        assert note["content"] == "Ilk yapiskan not icerigi"

        # 3) Hit-test & click directly on sticky note icon -> opens StickyNoteDialog and saves edit
        r = note["rect"]
        cx, cy = (r[0] + r[2]) * 0.5, (r[1] + r[3]) * 0.5
        hit = tab.page_labels[0]._annot_at((cx, cy))
        assert hit is not None and hit["xref"] == note["xref"]

        opened_dialogs = []
        class _FakeEditNoteDialog:
            def __init__(self, annot, *, dark_mode=False, parent=None):
                opened_dialogs.append(annot)
                self.action_taken = "save"

            def exec(self):
                return QDialog.DialogCode.Accepted

            def updated_text(self):
                return "Guncellenmis not icerigi"

            def deleteLater(self):
                pass

        monkeypatch.setattr(ui_document_tab, "StickyNoteDialog", _FakeEditNoteDialog)
        _mock_save_target(monkeypatch, mode="new_copy", copy_path=str(edited))

        lbl = tab.page_labels[0]
        g_click = QPointF(lbl.mapToGlobal(QPoint(int(cx * lbl.zoom), int(cy * lbl.zoom))))
        tab._on_page_drag_started(0, cx, cy, False)
        tab._on_page_drag_finished(0, g_click)

        assert len(opened_dialogs) == 1
        assert opened_dialogs[0]["content"] == "Ilk yapiskan not icerigi"
        assert lbl.active_annot_rect == note["rect"]
        assert edited.is_file()

        # 4) Close & reopen edited PDF -> verify in Quantoria AND independent readers (PyMuPDF, pypdf)
        win.close_all_document_tabs()
        tab2 = win.open_path(str(edited))
        assert tab2.comments_list.count() == 1
        assert "Guncellenmis not icerigi" in tab2.comments_list.item(0).text()

        with fitz.open(str(edited)) as d:
            f_annots = list(d[0].annots() or ())
            assert len(f_annots) == 1
            assert f_annots[0].info.get("content") == "Guncellenmis not icerigi"
        r_pdf = PdfReader(str(edited))
        raw_annots = [o.get_object() for o in r_pdf.pages[0]["/Annots"]]
        assert any(a.get("/Subtype") == "/Text" and a.get("/Contents") == "Guncellenmis not icerigi" for a in raw_annots)

        # 5) Delete note via StickyNoteDialog popup -> close & reopen -> verify removed everywhere
        class _FakeDeleteNoteDialog:
            def __init__(self, annot, *, dark_mode=False, parent=None):
                self.action_taken = "delete"

            def exec(self):
                return QDialog.DialogCode.Accepted

            def updated_text(self):
                return ""

            def deleteLater(self):
                pass

        monkeypatch.setattr(ui_document_tab, "StickyNoteDialog", _FakeDeleteNoteDialog)
        monkeypatch.setattr(QMessageBox, "question", lambda *a, **kw: QMessageBox.StandardButton.Yes)
        _mock_save_target(monkeypatch, mode="new_copy", copy_path=str(deleted))

        edited_note = tab2.page_annotations(0)[0]
        tab2._open_annotation_popup(edited_note)
        assert deleted.is_file()

        win.close_all_document_tabs()
        tab3 = win.open_path(str(deleted))
        assert tab3.page_annotations(0) == []
        with fitz.open(str(deleted)) as d:
            assert list(d[0].annots() or ()) == []
        r_del = PdfReader(str(deleted))
        assert not r_del.pages[0].get("/Annots")
    finally:
        win.close()


def test_sticky_note_dialog_save_button_tracks_changes():
    app = QApplication.instance() or QApplication([])
    dlg = ui_document_tab.StickyNoteDialog(
        {"page": 0, "xref": 1, "type_label": "Yapışkan Not", "author": "Ali", "content": "Ilk metin"}
    )
    try:
        assert not dlg.save_btn.isEnabled()
        assert dlg.editor.toPlainText() == "Ilk metin"
        dlg.editor.setPlainText("Yeni metin")
        assert dlg.save_btn.isEnabled()
        assert dlg.updated_text() == "Yeni metin"
        dlg.editor.setPlainText("   ")
        assert not dlg.save_btn.isEnabled()
    finally:
        dlg.close()
        dlg.deleteLater()
