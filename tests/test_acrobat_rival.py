"""Comprehensive test suite for Quantoria PDF Studio Pro upgrades & stability fixes."""
from __future__ import annotations

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from datetime import datetime, timedelta, timezone
from pathlib import Path
import xml.etree.ElementTree as ET

import fitz
from PIL import Image, ImageDraw
import pytest
from PySide6.QtWidgets import QApplication


def _valid_tckn(prefix9: str = "100000001") -> str:
    d = [int(c) for c in prefix9]
    d10 = ((sum(d[0:9:2]) * 7) - sum(d[1:8:2])) % 10
    d.append(d10)
    d11 = sum(d) % 10
    d.append(d11)
    return "".join(str(x) for x in d)


def _make_pdf(path: Path, pages_text: list[str]) -> Path:
    doc = fitz.open()
    font_file = Path(__file__).resolve().parent.parent / "assets" / "DejaVuSans.ttf"
    for txt in pages_text:
        page = doc.new_page(width=595, height=842)
        if font_file.is_file():
            page.insert_font(fontname="QntTest", fontfile=str(font_file))
            page.insert_textbox(fitz.Rect(50, 60, 540, 780), txt, fontsize=12, fontname="QntTest")
        else:
            page.insert_textbox(fitz.Rect(50, 60, 540, 780), txt, fontsize=12)
    doc.save(str(path))
    doc.close()
    return path


def test_crash_fixes_tab_menu_thumbs_and_split_handle_release(tmp_path: Path):
    from main import MainWindow
    from content_editor import auto_generate_bookmarks

    app = QApplication.instance() or QApplication([])
    pdf_path = tmp_path / "doc.pdf"
    with fitz.open() as d:
        p1 = d.new_page()
        p1.insert_text((50, 80), "Başlık Bir", fontsize=22)
        p1.insert_text((50, 120), "Gövde metni burada yer alır.", fontsize=11)
        p2 = d.new_page()
        p2.insert_text((50, 80), "İkinci sayfa içeriği.", fontsize=11)
        d.save(str(pdf_path))

    window = MainWindow()
    try:
        window.open_path(str(pdf_path))
        tab = window.current()
        assert tab is not None
        assert tab.owner is window

        # Thumbnail icon & context menu & speech highlight used to crash before Step 1 fixes
        tab._selected_thumb(0)
        assert not tab.thumbs.item(0).icon().isNull()
        menu = tab.page_labels[0]._context_menu()
        assert menu.actions()
        menu.deleteLater()
        tab.set_speech_highlight(1, [(45.0, 70.0, 140.0, 95.0)])
        assert tab.index == 1

        # Open and close split view -> must release pdfium handle so in-place commit succeeds
        window.toggle_split_view()
        assert window.split_pane is not None
        window.toggle_split_view()
        assert window.split_pane is None

        # In-place bookmark generation via _edit_output + _commit_result + Undo
        out_tmp = window._edit_output(tab.path)
        assert out_tmp
        saved, count = auto_generate_bookmarks(tab.path, out_tmp, password=tab.password)
        assert count >= 1
        window._commit_result(saved, tab.password, "Otomatik yer imleri")
        assert not Path(out_tmp).exists()
        assert window.undo_history.available(tab.path)

        window.undo_edit()
        with fitz.open(str(pdf_path)) as check:
            assert check.get_toc() == []
    finally:
        window.close()


def test_pdf_compressor_space_audit_and_shrinks_image_pdf(tmp_path: Path):
    from pdf_compressor import analyze_pdf_size, compress_pdf

    raw_img = tmp_path / "big.png"
    im = Image.new("RGB", (1800, 1400), (240, 245, 250))
    draw = ImageDraw.Draw(im)
    for i in range(0, 1800, 12):
        draw.line([(i, 0), (1800 - i, 1400)], fill=(30 + (i % 150), 70, 160), width=3)
    im.save(raw_img, format="PNG")

    src = tmp_path / "heavy.pdf"
    with fitz.open() as doc:
        p = doc.new_page(width=595, height=842)
        p.insert_image(fitz.Rect(40, 40, 555, 780), filename=str(raw_img))
        doc.set_metadata({"author": "Test", "title": "Heavy"})
        doc.save(str(src))

    audit = analyze_pdf_size(str(src))
    assert audit["image_count"] == 1
    assert audit["images_bytes"] > 10_000

    out = tmp_path / "compressed.pdf"
    res = compress_pdf(str(src), str(out), profile="web")
    assert out.is_file()
    assert res["after_bytes"] < res["before_bytes"]
    assert res["saved_percent"] > 15.0
    assert res["images_recompressed"] >= 1


def test_page_organizer_plan_and_dialog(tmp_path: Path):
    from organize_pages_dialog import OrganizePagesDialog
    from page_tools import apply_page_plan

    app = QApplication.instance() or QApplication([])
    src = _make_pdf(tmp_path / "src.pdf", ["Sayfa 1", "Sayfa 2", "Sayfa 3"])
    ext = _make_pdf(tmp_path / "ext.pdf", ["Harici 1"])
    out = tmp_path / "organized.pdf"

    plan = [
        {"kind": "source", "page": 2, "rotate": 90},
        {"kind": "blank", "width": 595.28, "height": 841.89},
        {"kind": "source", "page": 0, "rotate": 180},
        {"kind": "source", "page": 0, "rotate": 0},
        {"kind": "external", "path": str(ext), "page": 0, "rotate": 0},
    ]
    apply_page_plan(str(src), str(out), plan)
    with fitz.open(str(out)) as doc:
        assert len(doc) == 5
        assert doc[0].rotation == 90
        assert "Sayfa 3" in doc[0].get_text()
        assert not doc[1].get_text().strip()
        assert doc[2].rotation == 180
        assert doc[3].rotation == 0
        assert "Harici 1" in doc[4].get_text()

    dlg = OrganizePagesDialog(str(src))
    try:
        assert dlg.list_widget.count() == 3
        dlg.select_odd()
        dlg.rotate_selected(90)
        dlg.duplicate_selected()
        assert dlg.list_widget.count() == 5
        dlg.reverse_order()
        p = dlg.page_plan()
        assert len(p) == 5 and p[-1]["rotate"] == 90
    finally:
        dlg.close()


def test_annotation_manager_and_attachments(tmp_path: Path):
    from annotation_manager import (
        add_attachment, delete_annotation, delete_attachment,
        export_annotations_summary, extract_attachment, list_annotations,
        list_attachments, update_annotation_text,
    )
    from pdf_core import add_note

    src = _make_pdf(tmp_path / "base.pdf", ["Metin sayfası"])
    noted = tmp_path / "noted.pdf"
    add_note(str(src), 0, "İlk yorum", str(noted), author="Editör")

    annots = list_annotations(str(noted))
    assert len(annots) == 1 and annots[0]["content"] == "İlk yorum"

    updated = tmp_path / "updated.pdf"
    update_annotation_text(str(noted), str(updated), 0, annots[0]["xref"], "Güncel yorum")
    assert list_annotations(str(updated))[0]["content"] == "Güncel yorum"

    md_path = tmp_path / "comments.md"
    csv_path = tmp_path / "comments.csv"
    export_annotations_summary(str(updated), str(md_path), fmt="md")
    export_annotations_summary(str(updated), str(csv_path), fmt="csv")
    assert "Güncel yorum" in md_path.read_text(encoding="utf-8")
    assert "Güncel yorum" in csv_path.read_text(encoding="utf-8")

    deleted = tmp_path / "deleted.pdf"
    delete_annotation(str(updated), str(deleted), 0, annots[0]["xref"])
    assert list_annotations(str(deleted)) == []

    sample_file = tmp_path / "ek_dosya.txt"
    sample_file.write_text("Gizli olmayan ek içerik ğüşiöç", encoding="utf-8")
    with_att = tmp_path / "with_att.pdf"
    add_attachment(str(src), str(with_att), str(sample_file), desc="Açıklama")
    atts = list_attachments(str(with_att))
    assert len(atts) == 1 and atts[0]["filename"] == "ek_dosya.txt"

    extracted = tmp_path / "out_ek.txt"
    extract_attachment(str(with_att), atts[0]["name"], str(extracted))
    assert extracted.read_text(encoding="utf-8") == sample_file.read_text(encoding="utf-8")

    no_att = tmp_path / "no_att.pdf"
    delete_attachment(str(with_att), str(no_att), atts[0]["name"])
    assert list_attachments(str(no_att)) == []


def test_security_tools_permissions_and_remove(tmp_path: Path):
    from security_tools import encrypt_with_permissions, inspect_security, remove_security

    src = _make_pdf(tmp_path / "plain.pdf", ["Gizli Sözleşme"])
    enc = tmp_path / "enc.pdf"
    encrypt_with_permissions(
        str(src),
        str(enc),
        user_password="user123",
        owner_password="owner456",
        allow_print="none",
        allow_copy=False,
        allow_modify=False,
        allow_annotate=False,
    )
    sec = inspect_security(str(enc), password="user123")
    assert sec["encrypted"] is True
    assert sec["permissions"]["print"] is False
    assert sec["permissions"]["copy"] is False
    assert sec["permissions"]["modify"] is False

    dec = tmp_path / "dec.pdf"
    remove_security(str(enc), str(dec), password="owner456")
    sec2 = inspect_security(str(dec))
    assert sec2["encrypted"] is False


def test_visible_pades_signing_and_certification(tmp_path: Path):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.hazmat.primitives.serialization import pkcs12
    from cryptography.x509.oid import NameOID
    from certificate_tools import verify_signatures
    from pades_timestamp import sign_pades

    src = _make_pdf(tmp_path / "contract.pdf", ["Resmi Sözleşme"])
    sig_img = tmp_path / "sig.png"
    Image.new("RGBA", (140, 60), (20, 40, 120, 220)).save(sig_img)

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Ahmet Yılmaz")])
    now = datetime.now(timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + timedelta(days=30))
        .sign(key, hashes.SHA256())
    )
    pfx = tmp_path / "signer.pfx"
    pfx.write_bytes(
        pkcs12.serialize_key_and_certificates(
            b"s", key, cert, None, serialization.BestAvailableEncryption(b"pass123")
        )
    )
    root_pem = tmp_path / "root.pem"
    root_pem.write_bytes(cert.public_bytes(serialization.Encoding.PEM))

    signed = tmp_path / "signed_visible.pdf"
    res = sign_pades(
        str(src),
        str(signed),
        str(pfx),
        "pass123",
        reason="Sözleşme Onayı",
        location="İstanbul",
        visible=True,
        stamp_image=str(sig_img),
        certify_level="no_changes",
    )
    assert res["visible"] is True
    assert res["certify_level"] == "no_changes"
    reps = verify_signatures(str(signed), [str(root_pem)])
    assert len(reps) == 1 and reps[0].intact and reps[0].valid and reps[0].trusted


def test_pii_validation_preview_pdfa_and_sanitize(tmp_path: Path):
    from enterprise_tools import (
        auto_redact_pii, convert_to_pdfa, preview_pii_matches, sanitize_document,
    )

    real_tckn = _valid_tckn("100000001")
    fake_tckn = "12345678901"  # fails TCKN checksum

    src = tmp_path / "sensitive.pdf"
    with fitz.open() as doc:
        p = doc.new_page(width=595, height=842)
        p.insert_text((50, 80), f"Geçerli TCKN: {real_tckn}")
        p.insert_text((50, 110), f"Sahte Sayı: {fake_tckn}")
        p.insert_text((50, 140), "E-posta: gizli@quantoria.test")
        p.add_redact_annot(fitz.Rect(45, 160, 220, 185), fill=(0, 0, 0))
        p.insert_text((50, 175), "BEKLEYEN SIR")
        doc.set_metadata({"title": "Rapor & Analiz <v1>", "author": "Gizli Yazar"})
        doc.embfile_add("secret.txt", b"hidden payload")
        doc.save(str(src))

    prev = preview_pii_matches(str(src), categories=["tckn", "email"], validate_checksums=True)
    assert prev["by_category"]["tckn"] == 1
    assert prev["by_category"]["email"] == 1

    redacted = tmp_path / "redacted_val.pdf"
    _, counts = auto_redact_pii(str(src), str(redacted), categories=["tckn"], validate_checksums=True)
    assert counts["tckn"] == 1
    with fitz.open(str(redacted)) as doc:
        txt = doc[0].get_text()
        assert real_tckn not in txt
        assert fake_tckn in txt

    pdfa = tmp_path / "archival.pdf"
    convert_to_pdfa(str(src), str(pdfa))
    with fitz.open(str(pdfa)) as doc:
        xmp = doc.get_xml_metadata()
        assert "pdfaid:part" in xmp
        ET.fromstring(xmp)  # Must be strictly valid XML despite '&' and '<' in title
        oi = doc.xref_get_key(doc.pdf_catalog(), "OutputIntents")
        assert oi[0] == "array"

    ship = tmp_path / "sanitized.pdf"
    rep = sanitize_document(str(src), str(ship), compress_profile="balanced")
    assert Path(rep["output"]).is_file()
    assert rep["attachments_removed"] >= 1
    assert rep["pending_redactions_applied"] >= 1
    assert rep["metadata_cleaned"] is True
    with fitz.open(str(ship)) as doc:
        assert doc.embfile_count() == 0
        assert not (doc.metadata or {}).get("author")
        txt = doc[0].get_text()
        assert real_tckn not in txt
        assert "gizli@quantoria.test" not in txt
        assert "BEKLEYEN SIR" not in txt


def test_content_editor_bg_sampling_and_system_fonts(tmp_path: Path):
    from content_editor import discover_system_fonts, replace_text_block, sample_background_color

    fonts = discover_system_fonts()
    assert "DejaVuSans" in fonts and fonts["DejaVuSans"] is not None

    src = tmp_path / "colored.pdf"
    with fitz.open() as doc:
        p = doc.new_page(width=595, height=842)
        p.draw_rect(fitz.Rect(40, 50, 400, 130), color=(0.8, 0.9, 0.96), fill=(0.8, 0.9, 0.96))
        p.insert_textbox(fitz.Rect(50, 65, 380, 115), "Eski metin burada", fontsize=12)
        doc.save(str(src))

    with fitz.open(str(src)) as doc:
        sampled = sample_background_color(doc[0], fitz.Rect(50, 65, 220, 95))
        assert sampled[2] > sampled[0]  # bluish tint preserved, not pure white

    out = tmp_path / "recolored.pdf"
    replace_text_block(str(src), str(out), 0, (50, 65, 380, 115), "Güncel metin", bg_color="auto")
    with fitz.open(str(out)) as doc:
        txt = doc[0].get_text()
        assert "Güncel metin" in txt and "Eski metin" not in txt


def test_radio_form_fields_and_pdf_creator(tmp_path: Path):
    from advanced_pdf_tools import fill_form_fields, form_fields
    from form_engine import create_advanced_field
    from pdf_creator import (
        create_blank_template_pdf, create_pdf_from_docx,
        create_pdf_from_html_file, create_pdf_from_text,
    )
    from docx import Document

    base = _make_pdf(tmp_path / "form.pdf", ["Seçim Formu"])
    r1 = tmp_path / "r1.pdf"
    create_advanced_field(str(base), str(r1), 0, (60, 120, 80, 140), "secim_grubu", kind="radio", group_value="Evet")
    fields_list = form_fields(str(r1))
    assert any(f["name"] == "secim_grubu" and f["type"] == fitz.PDF_WIDGET_TYPE_RADIOBUTTON for f in fields_list)
    r2 = tmp_path / "r2.pdf"
    fill_form_fields(str(r1), str(r2), [{**fields_list[0], "value": True}])
    assert form_fields(str(r2))[0]["value"] not in (None, "", "Off", False)

    # Markdown / Text -> PDF
    md_pdf = tmp_path / "md.pdf"
    create_pdf_from_text("# Başlık\n\nTürkçe içerik **kalın** ve:\n- Madde 1\n- Şğüöçı", str(md_pdf), title="Deneme", is_markdown=True)
    with fitz.open(str(md_pdf)) as doc:
        assert "Türkçe içerik" in doc[0].get_text()

    # HTML -> PDF
    html_file = tmp_path / "page.html"
    html_file.write_text("<html><body><h1>Merhaba HTML</h1><p>İçerik ğüşiöç</p></body></html>", encoding="utf-8")
    html_pdf = tmp_path / "html.pdf"
    create_pdf_from_html_file(str(html_file), str(html_pdf))
    with fitz.open(str(html_pdf)) as doc:
        assert "Merhaba HTML" in doc[0].get_text()

    # DOCX -> PDF
    docx_file = tmp_path / "word.docx"
    wdoc = Document()
    wdoc.add_heading("Word Başlık", level=1)
    wdoc.add_paragraph("Paragraf metni şğüöçı")
    tbl = wdoc.add_table(rows=2, cols=2)
    tbl.cell(0, 0).text = "Sütun A"
    tbl.cell(1, 0).text = "Değer 1"
    wdoc.save(str(docx_file))
    docx_pdf = tmp_path / "docx.pdf"
    create_pdf_from_docx(str(docx_file), str(docx_pdf))
    with fitz.open(str(docx_pdf)) as doc:
        txt = doc[0].get_text()
        assert "Word Başlık" in txt and "Sütun A" in txt

    # Template PDF
    tpl_pdf = tmp_path / "grid.pdf"
    create_blank_template_pdf(str(tpl_pdf), page_size="A4", pages=2, template="grid")
    with fitz.open(str(tpl_pdf)) as doc:
        assert len(doc) == 2


def test_ai_turkish_stemming_risk_radar_and_sidebar_ui(tmp_path: Path):
    from ai_assistant import analyze_contract_risks, answer_question_offline
    from main import MainWindow
    from ui_theme import DARK_STYLE, STYLE

    app = QApplication.instance() or QApplication([])
    pdf_path = _make_pdf(
        tmp_path / "sozlesme.pdf",
        [
            "Sözleşme ihlali halinde yüksek cezai şart uygulanır ve tek taraflı fesih hakkı doğar.",
            "İkinci sayfa genel hükümler.",
        ],
    )
    hits = answer_question_offline(str(pdf_path), "sözleşmenin cezası fesihler")
    assert hits and hits[0]["page"] == 1

    risks = analyze_contract_risks(str(pdf_path))
    assert risks["risk_score"] > 0 and risks["counts"]["high"] >= 1

    window = MainWindow()
    try:
        window.open_path(str(pdf_path))
        tab = window.current()
        assert tab is not None
        assert tab.sidebar.count() == 4
        tab.set_interaction_mode("hand")
        assert tab.interaction_mode == "hand"
        tab.set_facing_mode(True)
        assert tab.facing_mode is True
        tab.fit_page()
        window.toggle_dark_theme(True)
        assert window.styleSheet() == DARK_STYLE
        window.toggle_dark_theme(False)
        assert window.styleSheet() == STYLE
    finally:
        window.close()


def test_ai_trace_detector_forensics_annotation_and_dialog(tmp_path: Path):
    from ai_detector import analyze_ai_traces, annotate_ai_traces_pdf, export_ai_trace_report
    from studio_pro_dialogs import AiAssistantDialog, AiTraceDialog

    app = QApplication.instance() or QApplication([])

    # 1. Human-style document with varied burstiness and no AI markers
    human_pdf = _make_pdf(
        tmp_path / "human.pdf",
        [
            "Kısa not. Dün akşam saat yedide depodaki üç koliyi kontrol ettik ve faturayı masaya bıraktık. "
            "Neden hâlâ imza eksik? Sabah erken saatte Ahmet Bey ile görüşüp sevkiyat listesini güncelleyeceğiz, "
            "ardından öğleden sonra Gebze şubesine uğrayıp tutanağı teslim edeceğiz."
        ],
    )
    human_res = analyze_ai_traces(str(human_pdf))
    assert human_res["overall_score"] < 38
    assert "Düşük sezgisel iz" in human_res["verdict"]
    assert human_res["calibrated"] is False

    # 2. AI-generated document with ChatGPT metadata, chat leak, markdown leak, zero-width char, and LLM clichés
    ai_pdf = tmp_path / "ai_generated.pdf"
    ai_text = (
        "Elbette, işte kurumsal dönüşüm raporu:\n\n"
        "### **Dijital Dönüşüm Stratejisi**\n\n"
        "Günümüzün hızla gelişen dünyasında yapay zeka çözümleri kritik bir rol oynamaktadır\u200b. "
        "Bununla birlikte kurumların bütüncül bir yaklaşım benimsemesi büyük önem taşımaktadır. "
        "Bu bağlamda sadece teknolojik altyapı değil, aynı zamanda insan kaynağı da köprü görevi görmektedir. "
        "Sonuç olarak kapsamlı bir şekilde yapılan yatırımlar sürdürülebilir bir gelecek için mihenk taşı niteliğindedir."
    )
    with fitz.open() as doc:
        p = doc.new_page(width=595, height=842)
        font_file = Path(__file__).resolve().parent.parent / "assets" / "DejaVuSans.ttf"
        p.insert_font(fontname="F0", fontfile=str(font_file))
        p.insert_textbox(fitz.Rect(45, 50, 550, 760), ai_text, fontsize=11, fontname="F0")
        doc.set_metadata({"creator": "ChatGPT / OpenAI ReportLab Pipeline", "producer": "ReportLab PDF Library"})
        doc.save(str(ai_pdf))

    ai_res = analyze_ai_traces(str(ai_pdf))
    assert ai_res["overall_score"] >= 75
    assert ai_res["category_scores"]["metadata"] >= 80
    assert ai_res["category_scores"]["formatting"] >= 50
    assert ai_res["category_scores"]["discourse"] >= 35
    assert ai_res["metrics"]["chat_leak_count"] >= 1
    assert ai_res["metrics"]["markdown_leak_count"] >= 1
    assert ai_res["metrics"]["zero_width_count"] >= 1
    assert ai_res["metrics"]["cliche_count"] >= 4
    assert len(ai_res["signals"]) >= 4
    assert len(ai_res["flagged_passages"]) >= 2

    # 3. Highlighting AI traces in yellow directly onto a PDF copy
    annotated_out = tmp_path / "ai_highlighted.pdf"
    ann_info = annotate_ai_traces_pdf(str(ai_pdf), str(annotated_out))
    assert Path(ann_info["output"]).is_file()
    assert ann_info["highlighted_count"] >= 4
    assert ann_info["first_page"] == 1
    with fitz.open(str(annotated_out)) as doc:
        page = doc[0]
        annots = list(page.annots() or ())
        assert len(annots) >= 4
        for annot in annots:
            assert annot.type[0] == fitz.PDF_ANNOT_HIGHLIGHT
            stroke = annot.colors.get("stroke")
            assert stroke is not None and stroke[0] >= 0.95 and stroke[1] >= 0.85 and stroke[2] <= 0.35

    # 4. Exporting forensic report in Markdown, JSON, and PDF formats
    md_out = tmp_path / "rapor.md"
    json_out = tmp_path / "rapor.json"
    pdf_out = tmp_path / "rapor.pdf"
    export_ai_trace_report(ai_res, str(md_out))
    export_ai_trace_report(ai_res, str(json_out))
    export_ai_trace_report(ai_res, str(pdf_out))
    assert md_out.is_file() and "Yapay Zeka İzi" in md_out.read_text(encoding="utf-8")
    assert json_out.is_file()
    assert pdf_out.is_file()

    # 5. UI Dialogs verification
    dlg = AiTraceDialog(str(ai_pdf))
    try:
        assert dlg.overall_bar.value() >= 75
        assert dlg.signals_list.count() >= 4
        assert dlg.pages_list.count() == 1
        assert dlg.passages_list.count() >= 4
        triggered = []
        dlg.highlight_active_requested.connect(lambda: triggered.append(True))
        dlg.paint_yellow_btn.click()
        assert triggered == [True]
    finally:
        dlg.close()
        dlg.deleteLater()
        app.processEvents()

    assist_dlg = AiAssistantDialog(str(ai_pdf))
    try:
        assert assist_dlg.trace_list.count() >= 4
        assert "%" in assist_dlg.trace_summary_lbl.text()
    finally:
        assist_dlg.close()

