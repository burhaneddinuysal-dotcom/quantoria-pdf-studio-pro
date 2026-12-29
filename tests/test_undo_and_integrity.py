"""Comprehensive P1 verification tests for KOMUT 03 (Undo/Redo & multi-reader integrity)."""
from __future__ import annotations

import hashlib
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path

import fitz
import pypdfium2 as pdfium
import pytest
from PIL import Image
from pypdf import PdfReader
from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox

import main as main_mod
from advanced_pdf_tools import fill_form_fields
from context_tools import add_selection_bookmark
from pdf_core import add_note, delete_pages, reorder, rotate
from pro_tools import annotate_selection, optimize_pdf
from safe_save_dialog import create_verified_backup, find_backups_for
from undo_history import PdfUndoHistory


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _make_rich_pdf(path: Path, tmp_path: Path) -> Path:
    pic = tmp_path / "integrity_img.png"
    Image.new("RGB", (120, 80), (40, 120, 200)).save(pic)
    with fitz.open() as doc:
        p0 = doc.new_page(width=595, height=842)
        p0.insert_text((72, 90), "BIRINCI SAYFA METIN ORNEGI", fontsize=12, fontname="helv")
        p0.insert_image(fitz.Rect(72, 140, 192, 220), filename=str(pic))
        n = p0.add_text_annot((250, 90), "MEVCUT_YAPISKAN_NOT")
        n.update()
        p0.insert_link(
            {"kind": fitz.LINK_URI, "from": fitz.Rect(72, 260, 220, 280), "uri": "https://example.org/docs"}
        )
        widget = fitz.Widget()
        widget.field_name = "musteri_adi"
        widget.field_type = fitz.PDF_WIDGET_TYPE_TEXT
        widget.rect = fitz.Rect(72, 310, 260, 336)
        widget.field_value = "Eski Deger"
        p0.add_widget(widget)

        p1 = doc.new_page(width=842, height=595)
        p1.insert_text((72, 90), "YATAY IKINCI SAYFA", fontsize=12, fontname="helv")
        doc.set_toc([[1, "Giris", 1], [1, "Ekler", 2]])
        doc.embfile_add("ek_not.txt", b"Merhaba ek dosya icerigi")
        # Save uncompressed initially to prove lossless size reduction != data loss
        doc.save(str(path), deflate=False)
    return path


def inspect_pdf_integrity(path: Path, password: str | None = None) -> dict:
    """Compare PDF objects and text across PyMuPDF, pypdfium2, and pypdf."""
    with fitz.open(str(path)) as d:
        if d.needs_pass:
            assert d.authenticate(password or "")
        f_pages = len(d)
        f_sizes = [(round(p.rect.width, 1), round(p.rect.height, 1)) for p in d]
        f_rots = [p.rotation for p in d]
        f_texts = [(p.get_text("text") or "").strip() for p in d]
        f_imgs = sum(len(p.get_images(full=True)) for p in d)
        f_widgets = {w.field_name: w.field_value for p in d for w in (p.widgets() or ())}
        f_annots = [(a.type[1], (a.info.get("content") or "").strip()) for p in d for a in (p.annots() or ())]
        f_links = sorted(str(lk.get("uri")) for p in d for lk in (p.get_links() or ()) if lk.get("uri"))
        f_toc = d.get_toc()
        f_emb = {name: d.embfile_get(name) for name in sorted(d.embfile_names())}

    pd = pdfium.PdfDocument(str(path), password=password)
    try:
        i_pages = len(pd)
        i_texts = []
        for i in range(i_pages):
            pg = pd[i]
            tp = pg.get_textpage()
            try:
                i_texts.append((tp.get_text_bounded() or "").strip())
            finally:
                tp.close()
                pg.close()
    finally:
        pd.close()

    pr = PdfReader(str(path))
    if pr.is_encrypted:
        pr.decrypt(password or "")
    r_pages = len(pr.pages)
    r_texts = [(p.extract_text() or "").strip() for p in pr.pages]

    assert f_pages == i_pages == r_pages
    return {
        "bytes": path.stat().st_size,
        "pages": f_pages,
        "sizes": f_sizes,
        "rots": f_rots,
        "fitz_text": "\n".join(f_texts),
        "pdfium_text": "\n".join(i_texts),
        "pypdf_text": "\n".join(r_texts),
        "imgs": f_imgs,
        "widgets": f_widgets,
        "annots": f_annots,
        "links": f_links,
        "toc": f_toc,
        "emb": f_emb,
    }


def test_write_operations_preserve_all_pdf_objects_across_three_readers(tmp_path: Path):
    src = _make_rich_pdf(tmp_path / "rich.pdf", tmp_path)
    base = inspect_pdf_integrity(src)
    with fitz.open(str(src)) as d:
        w_xref = next(w.xref for w in d[0].widgets() if w.field_name == "musteri_adi")
        sel_rect = tuple(d[0].search_for("BIRINCI")[0])

    ops = [
        ("add_note", lambda out: add_note(str(src), 0, "YENI_NOT", str(out))),
        ("rotate", lambda out: rotate(str(src), [0], 90, str(out))),
        ("reorder", lambda out: reorder(str(src), [1, 0], str(out))),
        ("bookmark", lambda out: add_selection_bookmark(str(src), str(out), 1, "Yeni Yer Imi")),
        (
            "fill_form",
            lambda out: fill_form_fields(
                str(src), str(out), [{"page": 0, "xref": w_xref, "name": "musteri_adi", "value": "Yeni Deger"}]
            ),
        ),
        ("highlight", lambda out: annotate_selection(str(src), str(out), 0, [sel_rect], "highlight")),
        ("optimize", lambda out: optimize_pdf(str(src), str(out))),
    ]

    for name, fn in ops:
        out = tmp_path / f"out_{name}.pdf"
        fn(out)
        after = inspect_pdf_integrity(out)
        assert after["pages"] == base["pages"], name
        assert after["imgs"] == base["imgs"], name
        assert after["links"] == base["links"], name
        assert after["emb"] == base["emb"], f"{name} lost embedded attachments!"
        for reader_key in ("fitz_text", "pdfium_text", "pypdf_text"):
            assert "BIRINCI SAYFA" in after[reader_key], (name, reader_key)
            assert "YATAY IKINCI" in after[reader_key], (name, reader_key)
        if name != "fill_form":
            assert after["widgets"] == base["widgets"], name
        else:
            assert after["widgets"] == {"musteri_adi": "Yeni Deger"}
        if name not in ("add_note", "highlight"):
            assert after["annots"] == base["annots"], name
        else:
            assert base["annots"][0] in after["annots"]
            assert len(after["annots"]) == len(base["annots"]) + 1
        if name not in ("bookmark", "reorder"):
            assert after["toc"] == base["toc"], f"{name} lost bookmarks!"
        elif name == "bookmark":
            assert after["toc"][:2] == base["toc"]
            assert after["toc"][2][1] == "Yeni Yer Imi"
        elif name == "reorder":
            assert after["rots"] == [base["rots"][1], base["rots"][0]]
            assert len(after["toc"]) == len(base["toc"])
        if name == "rotate":
            assert after["rots"] == [90, 0]
        if name == "optimize":
            # Lossless deflate shrinks uncompressed PDF by >50% with ZERO object loss
            assert after["bytes"] < base["bytes"] * 0.5

    # Also test delete_pages preserves attachment on remaining page
    del_out = tmp_path / "out_delete.pdf"
    delete_pages(str(src), [1], str(del_out))
    after_del = inspect_pdf_integrity(del_out)
    assert after_del["pages"] == 1
    assert after_del["emb"] == base["emb"]
    assert after_del["widgets"] == base["widgets"]
    assert after_del["imgs"] == base["imgs"]


def test_undo_redo_chain_restores_exact_sha256_and_detects_tampering(tmp_path: Path):
    app = QApplication.instance() or QApplication([])
    src = _make_rich_pdf(tmp_path / "chain.pdf", tmp_path)
    hash_v0 = _sha256(src)
    base_state = inspect_pdf_integrity(src)

    win = main_mod.MainWindow()
    try:
        tab = win.open_path(str(src))
        assert tab is not None

        # Step 1: Rotate page 0 by 90 deg in-place via _edit_output + _commit_result
        t1 = win._edit_output(str(src))
        rotate(str(src), [0], 90, t1)
        win._commit_result(t1, None, "Döndürme 90")
        hash_v1 = _sha256(src)
        assert hash_v1 != hash_v0
        assert inspect_pdf_integrity(src)["rots"] == [90, 0]
        assert inspect_pdf_integrity(src)["emb"] == base_state["emb"]

        # Step 2: Add sticky note in-place
        t2 = win._edit_output(str(src))
        add_note(str(src), 0, "ZINCIR_NOT", t2)
        win._commit_result(t2, None, "PDF notu")
        hash_v2 = _sha256(src)
        assert hash_v2 != hash_v1
        assert len(inspect_pdf_integrity(src)["annots"]) == 2

        # Undo #1 -> exact hash_v1
        win.undo_edit()
        assert _sha256(src) == hash_v1
        assert inspect_pdf_integrity(src)["rots"] == [90, 0]
        assert len(inspect_pdf_integrity(src)["annots"]) == 1

        # Undo #2 -> exact hash_v0
        win.undo_edit()
        assert _sha256(src) == hash_v0
        assert inspect_pdf_integrity(src)["rots"] == [0, 0]

        # Redo #1 -> exact hash_v1
        win.redo_edit()
        assert _sha256(src) == hash_v1

        # Redo #2 -> exact hash_v2
        win.redo_edit()
        assert _sha256(src) == hash_v2
        assert len(inspect_pdf_integrity(src)["annots"]) == 2

        # Verify tampering detection in PdfUndoHistory
        hist = PdfUndoHistory(limit=5)
        try:
            b_pdf = tmp_path / "b.pdf"
            a_pdf = tmp_path / "a.pdf"
            b_pdf.write_bytes(src.read_bytes())
            a_pdf.write_bytes(src.read_bytes())
            chg = hist.stage(str(b_pdf), str(a_pdf), "test")
            chg.before.write_bytes(b"corrupted snapshot bytes")
            with pytest.raises(IOError, match="SHA-256"):
                hist.verify_change(chg, reverse=False)
        finally:
            hist.close()
    finally:
        win.close()


def test_restore_from_backup_across_new_session_and_undoable(tmp_path: Path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    src = _make_rich_pdf(tmp_path / "session_doc.pdf", tmp_path)
    orig_hash = _sha256(src)
    orig_state = inspect_pdf_integrity(src)

    backup = create_verified_backup(str(src))
    assert backup in find_backups_for(str(src))

    # Mutate source PDF externally (simulating an unwanted edit before restart)
    mutated = tmp_path / "mutated.pdf"
    rotate(str(src), [0], 180, str(mutated))
    os.replace(mutated, src)
    mutated_hash = _sha256(src)
    assert mutated_hash != orig_hash
    assert inspect_pdf_integrity(src)["rots"] == [180, 0]

    # Fresh MainWindow with EMPTY session undo stack restores from sibling backup
    win = main_mod.MainWindow()
    monkeypatch.setattr(win, "ensure_pro", lambda: True)
    monkeypatch.setattr(QInputDialog, "getItem", lambda _p, _t, _l, items, *_a, **_kw: (items[0], True))
    monkeypatch.setattr(QMessageBox, "critical", lambda *a, **kw: pytest.fail(f"Unexpected error: {a}"))
    try:
        win.open_path(str(src))
        assert not win.undo_history.available(str(src))

        win.restore_from_backup()
        assert _sha256(src) == orig_hash
        restored_state = inspect_pdf_integrity(src)
        assert restored_state["rots"] == orig_state["rots"]
        assert restored_state["toc"] == orig_state["toc"]
        assert restored_state["emb"] == orig_state["emb"]
        assert restored_state["widgets"] == orig_state["widgets"]

        # Backup restore itself is undoable back to the pre-restore state
        assert win.undo_history.available(str(src))
        win.undo_edit()
        assert _sha256(src) == mutated_hash
        assert inspect_pdf_integrity(src)["rots"] == [180, 0]
    finally:
        win.close()
