"""KOMUT 10 (P2) — Accessibility & PDF/UA read-only preflight, screen-reader UI names, and tag preservation."""
from __future__ import annotations

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path

import fitz
from PySide6.QtWidgets import QApplication, QPlainTextEdit

from enterprise_tools import convert_to_pdfa, inspect_accessibility, run_preflight
from pdf_core import add_note, rotate
from studio_pro_dialogs import PreflightPdfADialog
from ui_document_tab import DocumentTab


def _app() -> QApplication:
    return QApplication.instance() or QApplication([])


def _build_untagged_pdf(path: Path) -> Path:
    with fitz.open() as d:
        p = d.new_page(width=595, height=842)
        p.insert_text((72, 72), "Etiketsiz Ornek Belge", fontsize=14, fontname="helv")
        d.save(str(path))
    return path


def _build_tagged_pdf(path: Path, *, missing_alt: bool = False) -> Path:
    with fitz.open() as d:
        p = d.new_page(width=595, height=842)
        p.insert_text((72, 72), "Birinci Baslik", fontsize=16, fontname="helv")
        p.insert_text((72, 120), "Ikinci paragraf metni.", fontsize=12, fontname="helv")
        d.set_metadata({"title": "Erisilebilir Rapor"})
        xmp = (
            '<?xpacket begin="\ufeff" id="W5M0MpCehiHzreSzNTczkc9d"?>'
            '<x:xmpmeta xmlns:x="adobe:ns:meta/">'
            '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
            '<rdf:Description rdf:about="" xmlns:pdfuaid="http://www.aiim.org/pdfua/ns/id/">'
            '<pdfuaid:part>1</pdfuaid:part>'
            '</rdf:Description>'
            '<rdf:Description rdf:about="" xmlns:dc="http://purl.org/dc/elements/1.1/">'
            '<dc:title><rdf:Alt><rdf:li xml:lang="x-default">Erisilebilir Rapor</rdf:li></rdf:Alt></dc:title>'
            '</rdf:Description>'
            '</rdf:RDF></x:xmpmeta><?xpacket end="w"?>'
        )
        d.set_xml_metadata(xmp)

        h1 = d.get_new_xref()
        d.update_object(h1, "<</Type/StructElem/S/H1>>")
        para = d.get_new_xref()
        d.update_object(para, "<</Type/StructElem/S/P>>")
        fig1 = d.get_new_xref()
        d.update_object(fig1, "<</Type/StructElem/S/Figure/Alt(Sirket logosu)>>")
        fig2 = d.get_new_xref()
        d.update_object(
            fig2,
            "<</Type/StructElem/S/Figure>>"
            if missing_alt
            else "<</Type/StructElem/S/Figure/Alt(Grafik aciklamasi)>>",
        )
        st_root = d.get_new_xref()
        d.update_object(st_root, f"<</Type/StructTreeRoot/K[{h1} 0 R {para} 0 R {fig1} 0 R {fig2} 0 R]>>")
        cat = d.pdf_catalog()
        d.xref_set_key(cat, "StructTreeRoot", f"{st_root} 0 R")
        d.xref_set_key(cat, "MarkInfo", "<</Marked true>>")
        d.xref_set_key(cat, "Lang", "(tr-TR)")
        d.xref_set_key(cat, "ViewerPreferences", "<</DisplayDocTitle true>>")
        d.save(str(path))
    return path


def test_accessibility_audit_tagged_vs_untagged_and_alt_text(tmp_path: Path):
    untagged = _build_untagged_pdf(tmp_path / "untagged.pdf")
    acc_u = inspect_accessibility(str(untagged))
    assert acc_u["tagged"] is False
    assert acc_u["lang"] == ""
    assert acc_u["has_pdfua_xmp"] is False
    assert acc_u["pdfua_basic_checks_passed"] is False
    assert acc_u["pdfua_tagging_supported"] is False
    assert len(acc_u["issues"]) >= 4

    missing_alt = _build_tagged_pdf(tmp_path / "missing_alt.pdf", missing_alt=True)
    acc_m = inspect_accessibility(str(missing_alt))
    assert acc_m["tagged"] is True
    assert acc_m["figure_count"] == 2
    assert acc_m["figures_with_alt"] == 1
    assert acc_m["figures_missing_alt"] == 1
    assert acc_m["pdfua_basic_checks_passed"] is False
    assert any("/Alt" in item for item in acc_m["issues"])

    full = _build_tagged_pdf(tmp_path / "full_tagged.pdf", missing_alt=False)
    acc_f = inspect_accessibility(str(full))
    assert acc_f["tagged"] is True
    assert acc_f["lang"] == "tr-TR"
    assert acc_f["display_doc_title"] is True
    assert acc_f["has_pdfua_xmp"] is True
    assert acc_f["heading_count"] == 1
    assert acc_f["figure_count"] == 2
    assert acc_f["figures_missing_alt"] == 0
    assert acc_f["tag_order_sample"][:3] == ["H1", "P", "Figure"]
    assert acc_f["pdfua_basic_checks_passed"] is True
    assert acc_f["pdfua_tagging_supported"] is False
    assert "ISO 14289-1" in acc_f["boundary_note"]


def test_screen_reader_accessible_names_and_reading_order_extraction(tmp_path: Path):
    _app()
    full = _build_tagged_pdf(tmp_path / "sr_tagged.pdf", missing_alt=False)
    tab = DocumentTab(str(full))
    try:
        for widget in (
            tab.sidebar,
            tab.thumbs,
            tab.bookmarks_tree,
            tab.comments_list,
            tab.attachments_list,
            tab.scroll,
        ):
            assert widget.accessibleName().strip() != "", widget
    finally:
        tab.close()
        tab.deleteLater()
        QApplication.processEvents()

    report = run_preflight(str(full))
    dlg = PreflightPdfADialog(report)
    try:
        edit = dlg.findChild(QPlainTextEdit)
        assert edit is not None
        assert edit.accessibleName().strip() != ""
        txt = edit.toPlainText()
        assert "PDF/UA" in txt
        assert "ISO 14289-1" in txt
        assert "tr-TR" in txt
    finally:
        dlg.close()
        dlg.deleteLater()
        QApplication.processEvents()

    # Logical reading order (heading before paragraph)
    with fitz.open(str(full)) as d:
        blocks = [b[4].strip() for b in sorted(d[0].get_text("blocks"), key=lambda b: (b[1], b[0])) if b[4].strip()]
    assert blocks[0] == "Birinci Baslik"
    assert blocks[1] == "Ikinci paragraf metni."


def test_tagged_pdf_structure_preserved_on_edits_and_pdfa_boundary(tmp_path: Path):
    full = _build_tagged_pdf(tmp_path / "orig_tagged.pdf", missing_alt=False)
    rot = rotate(str(full), [0], 90, str(tmp_path / "rot_tagged.pdf"))
    noted = add_note(str(rot), 0, "Erisilebilirlik notu", str(tmp_path / "noted_tagged.pdf"))

    for edited in (rot, noted):
        acc = inspect_accessibility(str(edited))
        assert acc["tagged"] is True
        assert acc["lang"] == "tr-TR"
        assert acc["display_doc_title"] is True
        assert acc["has_pdfua_xmp"] is True
        assert acc["figures_with_alt"] == 2
        assert acc["figures_missing_alt"] == 0

    untagged = _build_untagged_pdf(tmp_path / "plain.pdf")
    pdfa = convert_to_pdfa(str(untagged), str(tmp_path / "plain_pdfa.pdf"))
    pf = run_preflight(str(pdfa))
    assert "accessibility" in pf
    assert pf["accessibility"]["tagged"] is False
    assert pf["accessibility"]["has_pdfua_xmp"] is False
    assert pf["accessibility"]["pdfua_tagging_supported"] is False
