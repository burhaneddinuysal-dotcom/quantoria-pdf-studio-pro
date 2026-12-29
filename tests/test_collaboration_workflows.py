"""KOMUT 16 verification: threaded replies, review status, history, conflicts, merge & cross-reader parity."""
from __future__ import annotations

import csv
import hashlib
import json
import os
import shutil
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import fitz
import pypdfium2 as pdfium
from pypdf import PdfReader
from PySide6.QtWidgets import QApplication, QDialog

from annotation_manager import (
    REVIEW_STATES,
    add_annotation_reply,
    delete_annotation,
    detect_external_conflict,
    export_annotations_summary,
    list_annotations,
    merge_annotations_from_pdf,
    set_annotation_review_status,
    update_annotation_text,
)
from content_editor import add_vector_annotation
import main as main_mod
from pdf_core import add_note
from pro_tools import annotate_selection
from undo_history import PdfUndoHistory
import ui_document_tab


def _app():
    return QApplication.instance() or QApplication([])


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _make_base_pdf(path: Path) -> Path:
    with fitz.open() as doc:
        page = doc.new_page(width=595, height=842)
        page.insert_text((72, 90), "Isbirligi denetim belgesi satir bir.", fontsize=13)
        page.insert_text((72, 125), "Vurgu alti cizili ve ustu cizili metin kontrolu.", fontsize=13)
        page.insert_text((72, 160), "Coklu okuyucu yorum koruma testi.", fontsize=13)
        doc.save(path)
    return path


def test_comment_replies_review_status_revision_history_and_cascade_delete(tmp_path: Path):
    base = _make_base_pdf(tmp_path / "base.pdf")
    s1 = tmp_path / "s1_note.pdf"
    add_note(str(base), 0, "Ilk not icerigi", str(s1), author="Ayse")

    s2 = tmp_path / "s2_hl.pdf"
    with fitz.open(s1) as d:
        hl_rects = [tuple(r) for r in d[0].search_for("Vurgu")]
    annotate_selection(str(s1), str(s2), 0, hl_rects, "highlight", author="Mehmet")

    roots0 = list_annotations(str(s2))
    assert len(roots0) == 2
    assert all(r["nm"].startswith("quantoria-") for r in roots0)
    assert all(r["created"] and r["modified"] for r in roots0)
    note_xref = next(r["xref"] for r in roots0 if r["type_id"] == fitz.PDF_ANNOT_TEXT)

    # 2 threaded replies
    s3 = tmp_path / "s3_rep1.pdf"
    add_annotation_reply(str(s2), str(s3), 0, note_xref, "Birinci yanit: kontrol ediyorum.", author="Burhan")
    s4 = tmp_path / "s4_rep2.pdf"
    note_xref = next(r["xref"] for r in list_annotations(str(s3)) if r["type_id"] == fitz.PDF_ANNOT_TEXT)
    add_annotation_reply(str(s3), str(s4), 0, note_xref, "Ikinci yanit: duzeltme hazir.", author="Zeynep")

    # 2 text edits -> revision history preserves previous contents
    s5 = tmp_path / "s5_edit1.pdf"
    note_xref = next(r["xref"] for r in list_annotations(str(s4)) if r["type_id"] == fitz.PDF_ANNOT_TEXT)
    update_annotation_text(str(s4), str(s5), 0, note_xref, "Duzenlenmis not v2", author="Ayse")
    s6 = tmp_path / "s6_edit2.pdf"
    note_xref = next(r["xref"] for r in list_annotations(str(s5)) if r["type_id"] == fitz.PDF_ANNOT_TEXT)
    update_annotation_text(str(s5), str(s6), 0, note_xref, "Duzenlenmis not v3", author="Ayse")

    # Status transitions: None -> Accepted -> Completed
    s7 = tmp_path / "s7_acc.pdf"
    note_xref = next(r["xref"] for r in list_annotations(str(s6)) if r["type_id"] == fitz.PDF_ANNOT_TEXT)
    set_annotation_review_status(str(s6), str(s7), 0, note_xref, "Accepted", author="Denetci")
    s8 = tmp_path / "s8_done.pdf"
    note_xref = next(r["xref"] for r in list_annotations(str(s7)) if r["type_id"] == fitz.PDF_ANNOT_TEXT)
    set_annotation_review_status(str(s7), str(s8), 0, note_xref, "Completed", author="Denetci")

    # Zero ghost reply/state items in threaded view!
    roots = list_annotations(str(s8))
    assert len(roots) == 2
    note = next(r for r in roots if r["type_id"] == fitz.PDF_ANNOT_TEXT)
    assert note["content"] == "Duzenlenmis not v3"
    assert note["review_status"] == "Completed"
    assert note["reply_count"] == 2
    assert [r["content"] for r in note["replies"]] == [
        "Birinci yanit: kontrol ediyorum.",
        "Ikinci yanit: duzeltme hazir.",
    ]
    prev_edits = [h.get("previous_content") for h in note["history"] if h.get("action") == "edit"]
    assert prev_edits == ["Ilk not icerigi", "Duzenlenmis not v2"]
    statuses = [h.get("status") for h in note["history"] if h.get("action") == "status"]
    assert statuses == ["Accepted", "Completed"]

    # Export summary parity across md / txt / csv / json
    for fmt in ("md", "txt", "csv", "json"):
        out = tmp_path / f"summary.{fmt}"
        export_annotations_summary(str(s8), str(out), fmt=fmt)
        raw = out.read_text(encoding="utf-8-sig" if fmt == "csv" else "utf-8")
        assert "Duzenlenmis not v3" in raw
        if fmt == "csv":
            rows = list(csv.DictReader(raw.splitlines()))
            note_row = next(row for row in rows if row["content"] == "Duzenlenmis not v3")
            assert note_row["status"] == "Completed"
            assert note_row["reply_count"] == "2"
        elif fmt == "json":
            parsed = json.loads(raw)
            assert parsed["count"] == 2
            assert any(a["review_status"] == "Completed" and a["reply_count"] == 2 for a in parsed["annotations"])
        else:
            assert "Birinci yanit: kontrol ediyorum." in raw
            assert "Tamamlandı" in raw

    # Cascade delete removes parent AND all /IRT reply & status descendants
    s9 = tmp_path / "s9_deleted.pdf"
    delete_annotation(str(s8), str(s9), 0, note["xref"])
    remaining_raw = list_annotations(str(s9), include_raw_children=True)
    assert len(remaining_raw) == 1
    assert remaining_raw[0]["type_id"] == fitz.PDF_ANNOT_HIGHLIGHT
    assert remaining_raw[0]["irt_xref"] is None


def test_cross_reader_annotation_preservation_pymupdf_pypdf_pdfium_and_edge(tmp_path: Path):
    base = _make_base_pdf(tmp_path / "xr_base.pdf")
    s1 = tmp_path / "xr_1.pdf"
    add_note(str(base), 0, "Coklu okuyucu yapiskan not", str(s1), author="Ayse")

    with fitz.open(s1) as d:
        r_hl = [tuple(r) for r in d[0].search_for("Vurgu")]
        r_ul = [tuple(r) for r in d[0].search_for("alti")]
        r_so = [tuple(r) for r in d[0].search_for("ustu")]

    s2 = tmp_path / "xr_2.pdf"
    annotate_selection(str(s1), str(s2), 0, r_hl, "highlight", author="Mehmet")
    s3 = tmp_path / "xr_3.pdf"
    annotate_selection(str(s2), str(s3), 0, r_ul, "underline", author="Mehmet")
    s4 = tmp_path / "xr_4.pdf"
    annotate_selection(str(s3), str(s4), 0, r_so, "strikeout", author="Mehmet")
    s5 = tmp_path / "xr_5.pdf"
    add_vector_annotation(str(s4), str(s5), 0, "rect", (68, 146, 300, 170), author="Zeynep")

    note_xref = next(r["xref"] for r in list_annotations(str(s5)) if r["type_id"] == fitz.PDF_ANNOT_TEXT)
    s6 = tmp_path / "xr_6.pdf"
    add_annotation_reply(str(s5), str(s6), 0, note_xref, "Okuyucu uyumluluk yaniti", author="Ali")
    note_xref = next(r["xref"] for r in list_annotations(str(s6)) if r["type_id"] == fitz.PDF_ANNOT_TEXT)
    final = tmp_path / "xr_final.pdf"
    set_annotation_review_status(str(s6), str(final), 0, note_xref, "Accepted", author="Denetci")

    # 1) PyMuPDF structured read
    roots = list_annotations(str(final))
    assert len(roots) == 5
    root_note = next(r for r in roots if r["type_id"] == fitz.PDF_ANNOT_TEXT)
    assert root_note["review_status"] == "Accepted"
    assert root_note["reply_count"] == 1

    # 2) pypdf raw PDF dictionary check
    reader = PdfReader(str(final))
    raw_annots = [ref.get_object() for ref in reader.pages[0]["/Annots"]]
    subtypes = {str(a.get("/Subtype")) for a in raw_annots}
    assert {"/Text", "/Highlight", "/Underline", "/StrikeOut", "/Square"}.issubset(subtypes)
    assert any("/IRT" in a and str(a.get("/Contents")) == "Okuyucu uyumluluk yaniti" for a in raw_annots)
    assert any("/IRT" in a and str(a.get("/State")) == "Accepted" for a in raw_annots)

    # 3) PDFium visual rendering pixel diff vs base
    pb = pdfium.PdfDocument(str(base))
    pa = pdfium.PdfDocument(str(final))
    try:
        ib = pb[0].render(scale=1.5, fill_color=(255, 255, 255, 255)).to_pil().convert("RGB")
        ia = pa[0].render(scale=1.5, fill_color=(255, 255, 255, 255)).to_pil().convert("RGB")
        b_bytes, a_bytes = ib.tobytes(), ia.tobytes()
        diff_px = sum(1 for i in range(0, len(b_bytes), 3) if b_bytes[i:i + 3] != a_bytes[i:i + 3])
        assert diff_px > 2000, f"Expected visible annotations in PDFium, got {diff_px} diff px"
    finally:
        pb.close()
        pa.close()

    # 4) Real Microsoft Edge headless CDP visual check (if installed)
    from tests.test_encrypted_forms_compat import _capture_edge_pdf, _find_edge

    edge = _find_edge()
    if edge is not None:
        im_base = _capture_edge_pdf(edge, base, tmp_path / "edge_base").convert("RGB")
        im_ann = _capture_edge_pdf(edge, final, tmp_path / "edge_ann").convert("RGB")
        assert im_base.size == im_ann.size
        eb, ea = im_base.tobytes(), im_ann.tobytes()
        edge_diff = sum(1 for i in range(0, len(eb), 3) if eb[i:i + 3] != ea[i:i + 3])
        assert edge_diff > 1000, f"Expected visible annotations in Edge v159, got {edge_diff} diff px"


def test_concurrent_multicopy_annotation_merge_and_edit_conflict_preservation(tmp_path: Path):
    base = _make_base_pdf(tmp_path / "m_base.pdf")
    shared = tmp_path / "m_shared.pdf"
    add_note(str(base), 0, "Ortak baslangic notu", str(shared), author="Lider")

    # Fork into User A and User B copies
    a1 = tmp_path / "a1.pdf"
    shared_xref = list_annotations(str(shared))[0]["xref"]
    update_annotation_text(str(shared), str(a1), 0, shared_xref, "A kullanicisinin duzenlemesi", author="Kullanici A")
    a2 = tmp_path / "a2.pdf"
    a_xref = list_annotations(str(a1))[0]["xref"]
    add_annotation_reply(str(a1), str(a2), 0, a_xref, "A yaniti", author="Kullanici A")
    a_final = tmp_path / "a_final.pdf"
    add_note(str(a2), 0, "Sadece A notu", str(a_final), x_fraction=0.65, y_fraction=0.65, author="Kullanici A")

    b1 = tmp_path / "b1.pdf"
    b_xref = list_annotations(str(shared))[0]["xref"]
    update_annotation_text(str(shared), str(b1), 0, b_xref, "B kullanicisinin catisan duzenlemesi", author="Kullanici B")
    b2 = tmp_path / "b2.pdf"
    b_xref = list_annotations(str(b1))[0]["xref"]
    add_annotation_reply(str(b1), str(b2), 0, b_xref, "B yaniti", author="Kullanici B")
    b3 = tmp_path / "b3.pdf"
    b_xref = list_annotations(str(b2))[0]["xref"]
    set_annotation_review_status(str(b2), str(b3), 0, b_xref, "Accepted", author="Kullanici B")
    b_final = tmp_path / "b_final.pdf"
    add_note(str(b3), 0, "Sadece B notu", str(b_final), x_fraction=0.35, y_fraction=0.45, author="Kullanici B")

    merged = tmp_path / "merged.pdf"
    report = merge_annotations_from_pdf(str(a_final), str(b_final), str(merged))
    assert report["added_roots"] == 1
    assert report["updated_statuses"] == 1
    assert len(report["conflicts"]) == 1

    items = list_annotations(str(merged))
    assert len(items) == 3  # shared + A-only + B-only
    contents = {it["content"] for it in items}
    assert "A kullanicisinin duzenlemesi" in contents
    assert "Sadece A notu" in contents
    assert "Sadece B notu" in contents

    shared_merged = next(it for it in items if it["content"] == "A kullanicisinin duzenlemesi")
    assert shared_merged["review_status"] == "Accepted"
    rep_texts = [r["content"] for r in shared_merged["replies"]]
    assert "A yaniti" in rep_texts
    assert "B yaniti" in rep_texts
    assert any("Çatışan düzenleme" in t and "B kullanicisinin catisan duzenlemesi" in t for t in rep_texts)
    assert any(h.get("action") == "conflict" for h in shared_merged["history"])

    # Re-merge must be idempotent
    merged_twice = tmp_path / "merged_twice.pdf"
    rep2 = merge_annotations_from_pdf(str(merged), str(b_final), str(merged_twice))
    assert rep2["added_roots"] == 0
    assert rep2["added_replies"] == 0
    assert rep2["conflicts"] == []


def test_concurrent_external_disk_modification_conflict_guard_in_ui(tmp_path: Path, monkeypatch):
    _app()
    shared = _make_base_pdf(tmp_path / "shared.pdf")
    colleague_draft = tmp_path / "colleague_draft.pdf"
    win = main_mod.MainWindow()
    monkeypatch.setattr(win, "ensure_pro", lambda: True)
    try:
        tab = win.open_path(str(shared))
        assert not tab.has_external_modification()
        orig_digest = tab.opened_digest
        assert not detect_external_conflict(str(shared), orig_digest)["conflict"]

        # Simulate concurrent external direct overwrite while tab holds pypdfium2 handle open on Windows
        add_note(str(shared), 0, "Disaridan eklenen not", str(colleague_draft), author="Is Arkadasi")
        shutil.copyfile(colleague_draft, shared)
        colleague_hash = _sha256(shared)

        assert tab.has_external_modification() is True
        assert detect_external_conflict(str(shared), orig_digest)["conflict"] is True

        # Trigger _edit_output with conflict resolver picking safe new copy
        monkeypatch.setattr(win, "_resolve_external_conflict", lambda _t, _title: "new_copy")
        out_path = win._edit_output(str(shared))
        assert out_path is not None
        assert Path(out_path).resolve() != shared.resolve()
        assert "_catisma_kopyasi" in Path(out_path).name
        assert out_path not in win._pending_inplace

        # Write User A's edit to the redirected conflict copy; colleague's shared.pdf remains untouched
        add_note(str(shared), 0, "Benim catisma kopyasi notum", out_path, author="Ben")
        assert _sha256(shared) == colleague_hash
        assert Path(out_path).is_file()
    finally:
        win.close()


def test_sticky_note_dialog_and_undo_history_listing_ui(tmp_path: Path):
    _app()
    annot = {
        "page": 0,
        "xref": 7,
        "type_label": "Yapışkan Not",
        "author": "Ayse",
        "content": "Ilk metin",
        "created": "D:20261229030000+03'00'",
        "modified": "D:20261229030500+03'00'",
        "review_status": "Accepted",
        "review_status_label": "Kabul edildi",
        "replies": [{"author": "Mehmet", "content": "Onaylandi", "created": "D:20261229030600+03'00'"}],
        "history": [
            {"action": "create", "ts": "D:20261229030000+03'00'", "author": "Ayse", "content": "Eski"},
            {"action": "edit", "ts": "D:20261229030500+03'00'", "author": "Ayse", "previous_content": "Eski", "new_content": "Ilk metin"},
            {"action": "status", "ts": "D:20261229030530+03'00'", "author": "Denetci", "status": "Accepted", "status_label": "Kabul edildi"},
        ],
    }
    dlg = ui_document_tab.StickyNoteDialog(annot)
    try:
        assert not dlg.status_btn.isEnabled()
        idx_done = dlg.status_combo.findData("Completed")
        dlg.status_combo.setCurrentIndex(idx_done)
        assert dlg.status_btn.isEnabled()
        assert dlg.selected_status() == "Completed"

        assert not dlg.reply_btn.isEnabled()
        dlg.reply_edit.setText("Yeni yanit")
        assert dlg.reply_btn.isEnabled()
        assert dlg.reply_text() == "Yeni yanit"

        assert "Onaylandi" in dlg.replies_view.toPlainText()
        assert "Eski -> Ilk metin" in dlg.history_view.toPlainText()
        assert dlg.status_combo.count() == len(REVIEW_STATES)
    finally:
        dlg.close()
        dlg.deleteLater()

    # Check PdfUndoHistory.list_history()
    p1 = _make_base_pdf(tmp_path / "h1.pdf")
    p2 = tmp_path / "h2.pdf"
    add_note(str(p1), 0, "Not", str(p2), author="Ayse")
    hist = PdfUndoHistory(limit=5)
    try:
        ch = hist.stage(p1, p2, "Not ekleme")
        hist.record(p1, ch)
        listing = hist.list_history(p1)
        assert len(listing["undo"]) == 1
        assert listing["redo"] == []
        assert listing["undo"][0]["label"] == "Not ekleme"
        assert listing["undo"][0]["timestamp"]
        hist.applied(p1, reverse=False)
        listing2 = hist.list_history(p1)
        assert listing2["undo"] == []
        assert len(listing2["redo"]) == 1
    finally:
        hist.close()
