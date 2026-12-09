"""Automated tests for Quantoria PDF Studio Pro core engine upgrade."""
from __future__ import annotations

import csv
import json
from pathlib import Path

import fitz
import pytest

from content_editor import (
    add_vector_annotation,
    auto_generate_bookmarks,
    get_bookmarks,
    list_text_blocks,
    replace_text_block,
    set_bookmarks,
)
from enterprise_tools import (
    apply_bates_numbering,
    apply_headers_footers,
    auto_redact_pii,
    convert_to_pdfa,
    run_preflight,
)
from form_engine import (
    batch_fill_forms,
    create_advanced_field,
    export_form_data,
    flatten_forms,
    import_form_data,
)
from page_engineering import crop_pages, impose_booklet, impose_nup, resize_pages
from visual_diff import compare_visual, export_visual_diff_html, export_visual_diff_pdf


def _make_pdf(path: Path, pages_text: list[str]) -> Path:
    doc = fitz.open()
    for txt in pages_text:
        page = doc.new_page(width=595, height=842)
        page.insert_textbox(fitz.Rect(50, 60, 540, 780), txt, fontsize=12)
    doc.save(str(path))
    doc.close()
    return path


def test_step1_content_and_page_engineering(tmp_path: Path):
    src = _make_pdf(tmp_path / "src.pdf", ["Merhaba dünya\nİkinci satır", "Sayfa iki"])
    blocks = list_text_blocks(str(src), 0)
    assert len(blocks) >= 1

    edited = tmp_path / "edited.pdf"
    replace_text_block(
        str(src),
        str(edited),
        0,
        blocks[0]["bbox"],
        "Yeni çok satırlı Türkçe metin\nŞğüöçı",
        font_name="DejaVuSans",
        font_size=11,
        color=(0.1, 0.2, 0.5),
        align=1,
    )
    with fitz.open(str(edited)) as doc:
        txt = doc[0].get_text("text")
        assert "Yeni çok satırlı" in txt
        assert "Merhaba" not in txt

    vec = tmp_path / "vec.pdf"
    add_vector_annotation(str(edited), str(vec), 0, "arrow", ((60, 200), (220, 260)), width=2.5)
    add_vector_annotation(str(vec), str(tmp_path / "vec2.pdf"), 0, "ink", [[(50, 300), (90, 320), (130, 310)]])
    with fitz.open(str(tmp_path / "vec2.pdf")) as doc:
        assert len(list(doc[0].annots())) >= 2

    # Bookmarks manual + auto
    bm = tmp_path / "bm.pdf"
    set_bookmarks(str(src), str(bm), [[1, "Bölüm 1", 1], [2, "Alt Başlık", 2]])
    assert get_bookmarks(str(bm)) == [[1, "Bölüm 1", 1], [2, "Alt Başlık", 2]]

    heading_pdf = tmp_path / "headings.pdf"
    d = fitz.open()
    p1 = d.new_page()
    p1.insert_text((50, 80), "Ana Başlık", fontsize=22)
    p1.insert_text((50, 120), "Normal gövde metni burada yer alır.", fontsize=10)
    d.save(str(heading_pdf))
    d.close()
    auto_bm = tmp_path / "auto_bm.pdf"
    _, count = auto_generate_bookmarks(str(heading_pdf), str(auto_bm))
    assert count >= 1

    # Crop, resize, N-up, booklet
    cropped = tmp_path / "cropped.pdf"
    crop_pages(str(src), str(cropped), [0], (10, 10, 10, 10))
    with fitz.open(str(cropped)) as doc:
        assert doc[0].cropbox.width < 595

    resized = tmp_path / "resized.pdf"
    resize_pages(str(src), str(resized), None, target_size="Letter", landscape=True)
    with fitz.open(str(resized)) as doc:
        assert round(doc[0].rect.width) == 792

    nup = tmp_path / "nup.pdf"
    impose_nup(str(src), str(nup), n_up=2)
    with fitz.open(str(nup)) as doc:
        assert len(doc) == 1

    five = _make_pdf(tmp_path / "five.pdf", [f"S{i}" for i in range(1, 6)])
    booklet = tmp_path / "booklet.pdf"
    impose_booklet(str(five), str(booklet))
    with fitz.open(str(booklet)) as doc:
        assert len(doc) == 4  # 5 pages padded to 8 -> 4 half-sheets


def test_step2_visual_diff_and_reports(tmp_path: Path):
    a = _make_pdf(tmp_path / "a.pdf", ["Ortak metin\nEski tutar: 100 TL"])
    b = _make_pdf(tmp_path / "b.pdf", ["Ortak metin\nYeni tutar: 250 TL"])

    same = compare_visual(str(a), str(a), dpi=72)
    assert not same["different"]
    assert same["changed_pages"] == 0

    diff = compare_visual(str(a), str(b), dpi=72)
    assert diff["different"]
    assert diff["changed_pages"] == 1
    assert diff["pages"][0]["diff_percent"] > 0
    assert "Yeni tutar" in diff["pages"][0]["text_diff"]

    pdf_rep = export_visual_diff_pdf(diff, str(tmp_path / "rep.pdf"))
    html_rep = export_visual_diff_html(diff, str(tmp_path / "rep.html"))
    assert pdf_rep.is_file() and pdf_rep.stat().st_size > 1000
    assert html_rep.is_file() and "data:image/png;base64," in html_rep.read_text(encoding="utf-8")


def test_step3_enterprise_tools(tmp_path: Path):
    p1 = _make_pdf(tmp_path / "p1.pdf", ["Belge 1\nTCKN: 12345678901\nE-posta: ali@ornek.com"])
    p2 = _make_pdf(tmp_path / "p2.pdf", ["Belge 2\nIBAN: TR330006100519786457841326"])

    b1 = tmp_path / "b1.pdf"
    b2 = tmp_path / "b2.pdf"
    res = apply_bates_numbering([(str(p1), str(b1)), (str(p2), str(b2))], prefix="LAW-", start_number=10, digits=4)
    assert res[0]["first"] == "LAW-0010"
    assert res[1]["last"] == "LAW-0011"
    with fitz.open(str(b2)) as doc:
        assert "LAW-0011" in doc[0].get_text("text")

    hf = tmp_path / "hf.pdf"
    apply_headers_footers(str(p1), str(hf), header_right="{date}", footer_center="Sayfa {page}/{pages}")
    with fitz.open(str(hf)) as doc:
        assert "Sayfa 1/1" in doc[0].get_text("text")

    redacted = tmp_path / "redacted.pdf"
    _, counts = auto_redact_pii(str(p1), str(redacted), categories=["tckn", "email"])
    assert counts["tckn"] >= 1 and counts["email"] >= 1
    with fitz.open(str(redacted)) as doc:
        txt = doc[0].get_text("text")
        assert "12345678901" not in txt
        assert "ali@ornek.com" not in txt

    preflight = run_preflight(str(p1))
    assert preflight["pages"] == 1
    pdfa = tmp_path / "pdfa.pdf"
    convert_to_pdfa(str(p1), str(pdfa))
    with fitz.open(str(pdfa)) as doc:
        assert "pdfaid:part" in (doc.get_xml_metadata() or "")


def test_step4_form_engine_and_batch(tmp_path: Path):
    from advanced_pdf_tools import create_form_field

    base = _make_pdf(tmp_path / "form_base.pdf", ["Form Şablonu"])
    f1 = tmp_path / "f1.pdf"
    f2 = tmp_path / "f2.pdf"
    create_form_field(str(base), str(f1), 0, (60, 120, 260, 150), "ad_soyad", kind="text")
    create_advanced_field(str(f1), str(f2), 0, (60, 170, 260, 210), "imza_alani", kind="signature")

    # Import JSON -> Flatten -> Batch CSV
    data_json = tmp_path / "data.json"
    data_json.write_text(json.dumps({"ad_soyad": "Ayşe Yılmaz"}), encoding="utf-8")
    filled = tmp_path / "filled.pdf"
    _, count = import_form_data(str(f2), str(data_json), str(filled))
    assert count == 1

    exported_json = tmp_path / "exported.json"
    export_form_data(str(filled), str(exported_json), fmt="json")
    assert json.loads(exported_json.read_text(encoding="utf-8"))["ad_soyad"] == "Ayşe Yılmaz"

    flat = tmp_path / "flat.pdf"
    flatten_forms(str(filled), str(flat))
    with fitz.open(str(flat)) as doc:
        assert len(list(doc[0].widgets())) == 0

    batch_csv = tmp_path / "batch.csv"
    with open(batch_csv, "w", newline="", encoding="utf-8") as handle:
        w = csv.DictWriter(handle, fieldnames=["ad_soyad"])
        w.writeheader()
        w.writerows([{"ad_soyad": "Ali Kaya"}, {"ad_soyad": "Zeynep Demir"}])

    out_dir = tmp_path / "batch_out"
    out_dir.mkdir()
    created = batch_fill_forms(str(f1), str(batch_csv), str(out_dir), filename_column="ad_soyad", flatten=True)
    assert len(created) == 2
    assert (out_dir / "Ali Kaya.pdf").is_file()
    assert (out_dir / "Zeynep Demir.pdf").is_file()


def test_flagship_ai_assistant_and_pades(tmp_path: Path):
    from datetime import datetime, timedelta, timezone
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.hazmat.primitives.serialization import pkcs12
    from cryptography.x509.oid import NameOID

    from ai_assistant import answer_question_offline, summarize_document_offline
    from pades_timestamp import sign_pades
    from ui_document_tab import ClickablePage, DocumentTab
    from ui_home import HomePage

    assert HomePage and ClickablePage and DocumentTab

    doc_pdf = _make_pdf(
        tmp_path / "contract.pdf",
        [
            "Hizmet Sözleşmesi. Madde 1: Ödeme tutarı 15.000,00 TL olarak belirlenmiştir. Son tarih 30.11.2026.",
            "Madde 2: Gizlilik yükümlülüğü taraflar için zorunludur ve fesih halinde de devam eder.",
        ],
    )
    summary = summarize_document_offline(str(doc_pdf))
    assert summary["pages"] == 2
    assert any("15.000,00 TL" in a for a in summary["amounts"])
    assert "30.11.2026" in summary["dates"]
    assert len(summary["summary"]) >= 1

    hits = answer_question_offline(str(doc_pdf), "gizlilik fesih")
    assert hits and hits[0]["page"] == 2

    # Generate temporary PFX and sign with PAdES-B
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Quantoria Test Signer")])
    now = datetime.now(timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + timedelta(days=30))
        .sign(key, hashes.SHA256())
    )
    pfx_bytes = pkcs12.serialize_key_and_certificates(
        b"test", key, cert, None, serialization.BestAvailableEncryption(b"1234")
    )
    pfx_path = tmp_path / "signer.pfx"
    pfx_path.write_bytes(pfx_bytes)

    signed_pdf = tmp_path / "signed_pades.pdf"
    res = sign_pades(str(doc_pdf), str(signed_pdf), str(pfx_path), "1234", reason="Onay")
    assert res["profile"] == "PAdES-B"
    assert signed_pdf.is_file()
    with fitz.open(str(signed_pdf)) as doc:
        assert any(w.field_name == "QuantoriaPAdES" for w in (doc[0].widgets() or ()))


def test_auto_detect_forms_and_area_perimeter(tmp_path: Path):
    from form_engine import auto_detect_form_fields
    from page_engineering import add_area_perimeter_measurement, compute_polygon_metrics

    # Build a flat PDF with underscore blanks, checkbox glyph, and vector box
    raw_pdf = tmp_path / "flat_form.pdf"
    d = fitz.open()
    p = d.new_page(width=595, height=842)
    p.insert_text((50, 80), "Ad Soyad: ______________")
    p.insert_text((50, 120), "[ ] Kabul ediyorum")
    p.draw_rect(fitz.Rect(150, 150, 320, 174))
    p.insert_text((50, 166), "İmza:")
    d.save(str(raw_pdf))
    d.close()

    detected_pdf = tmp_path / "detected_form.pdf"
    _, count = auto_detect_form_fields(str(raw_pdf), str(detected_pdf))
    assert count >= 3
    with fitz.open(str(detected_pdf)) as doc:
        widgets = list(doc[0].widgets())
        assert len(widgets) >= 3

    # Area & perimeter: 72x72 pt square with scale 1 pt = 1 cm -> area 5184, perimeter 288
    area, perim = compute_polygon_metrics([(0, 0), (72, 0), (72, 72), (0, 72)], unit="cm", scale_per_pt=1.0)
    assert area == 5184.0 and perim == 288.0

    measured_pdf = tmp_path / "measured.pdf"
    _, a2, p2 = add_area_perimeter_measurement(
        str(raw_pdf), str(measured_pdf), 0, [(50, 200), (150, 200), (150, 300), (50, 300)],
        unit="cm", scale_per_pt=0.1,
    )
    assert a2 == 100.0 and p2 == 40.0
    with fitz.open(str(measured_pdf)) as doc:
        annots = list(doc[0].annots())
        assert len(annots) == 1
        assert "100.0 cm²" in annots[0].info.get("content", "")


def test_form_detection_preview_dialog_and_block_click_point(tmp_path: Path):
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication
    from form_engine import apply_detected_form_fields, detect_form_field_candidates
    from studio_pro_dialogs import BlockEditorDialog, FormDetectionPreviewDialog

    raw_pdf = tmp_path / "preview_form.pdf"
    d = fitz.open()
    p = d.new_page(width=595, height=842)
    p.insert_text((50, 80), "Ad Soyad: ______________")
    p.insert_text((50, 120), "[ ] Kabul ediyorum")
    p.draw_rect(fitz.Rect(150, 150, 320, 174))
    p.insert_text((50, 166), "Tarih:")
    d.save(str(raw_pdf))
    d.close()

    candidates = detect_form_field_candidates(str(raw_pdf))
    assert len(candidates) >= 3
    assert all({"page", "rect", "kind", "name", "label", "enabled"} <= set(c) for c in candidates)

    edited_list = [dict(c) for c in candidates]
    edited_list[0]["enabled"] = False
    edited_list[-1]["kind"] = "signature"
    edited_list[-1]["name"] = "ozel_imza"
    edited_pdf = tmp_path / "edited_form.pdf"
    _, created = apply_detected_form_fields(str(raw_pdf), str(edited_pdf), edited_list)
    assert created == len(candidates) - 1
    with fitz.open(str(edited_pdf)) as doc:
        widgets = list(doc[0].widgets())
        assert len(widgets) == len(candidates) - 1
        sig_w = next((w for w in widgets if w.field_name == "ozel_imza"), None)
        assert sig_w is not None and sig_w.field_type == fitz.PDF_WIDGET_TYPE_SIGNATURE

    app = QApplication.instance() or QApplication([])
    assert app is not None
    dlg = FormDetectionPreviewDialog(str(raw_pdf), 0)
    try:
        assert dlg.table.rowCount() == len(candidates)
        assert len(dlg.selected_fields()) == len(candidates)
        dlg.table.item(0, 0).setCheckState(Qt.CheckState.Unchecked)
        assert len(dlg.selected_fields()) == len(candidates) - 1
        kind_cb = dlg.table.cellWidget(1, 4)
        kind_cb.setCurrentIndex(kind_cb.findData("signature"))
        dlg.table.item(1, 2).setText("yeni_alan")
        chosen = dlg.selected_fields()
        assert chosen[0]["kind"] == "signature"
        assert chosen[0]["name"] == "yeni_alan"
    finally:
        dlg.close()

    # Two separated blocks to verify right-click BlockEditorDialog target selection
    blocks_pdf = tmp_path / "two_blocks.pdf"
    d2 = fitz.open()
    p2 = d2.new_page(width=595, height=842)
    p2.insert_textbox(fitz.Rect(50, 60, 400, 120), "Birinci paragraf metni burada yer alır.", fontsize=12)
    p2.insert_textbox(fitz.Rect(50, 380, 400, 440), "İkinci paragraf metni aşağıdadır.", fontsize=12)
    d2.save(str(blocks_pdf))
    d2.close()

    blocks = list_text_blocks(str(blocks_pdf), 0)
    assert len(blocks) >= 2
    x0, y0, x1, y1 = blocks[1]["bbox"]
    bdlg = BlockEditorDialog(str(blocks_pdf), 0, click_point=((x0 + x1) / 2.0, (y0 + y1) / 2.0))
    try:
        assert bdlg.block_list.currentRow() == 1
    finally:
        bdlg.close()


def test_smart_compression_and_attachments_ltv(tmp_path: Path):
    from io import BytesIO
    import numpy as np
    from PIL import Image
    from attachments_and_ltv import (
        add_attachment,
        extract_attachment,
        inspect_pdf_signatures,
        list_attachments,
        remove_attachment,
    )
    from page_engineering import compress_pdf_smart

    rng = np.random.default_rng(42)
    arr = rng.integers(0, 256, (500, 500, 3), dtype=np.uint8)
    buf = BytesIO()
    Image.fromarray(arr, mode="RGB").save(buf, format="PNG")

    img_pdf = tmp_path / "heavy_image.pdf"
    d = fitz.open()
    p = d.new_page(width=595, height=842)
    p.insert_image(fitz.Rect(50, 50, 250, 250), stream=buf.getvalue())
    d.save(str(img_pdf))
    d.close()

    compressed_pdf = tmp_path / "compressed_smart.pdf"
    saved, old_bytes, new_bytes = compress_pdf_smart(str(img_pdf), str(compressed_pdf), image_dpi=100, jpeg_quality=60)
    assert Path(saved).is_file()
    assert new_bytes < old_bytes
    with fitz.open(str(compressed_pdf)) as doc:
        assert len(doc) == 1

    att_file = tmp_path / "ek_not.txt"
    att_file.write_text("Quantoria Ek Dosya", encoding="utf-8")
    with_att = tmp_path / "with_att.pdf"
    add_attachment(str(compressed_pdf), str(with_att), str(att_file), desc="Not eki")
    listed = list_attachments(str(with_att))
    assert len(listed) == 1 and listed[0]["name"] == "ek_not.txt"

    extracted = tmp_path / "extracted.txt"
    extract_attachment(str(with_att), "ek_not.txt", str(extracted))
    assert extracted.read_text(encoding="utf-8") == "Quantoria Ek Dosya"

    no_att = tmp_path / "no_att.pdf"
    remove_attachment(str(with_att), str(no_att), "ek_not.txt")
    assert list_attachments(str(no_att)) == []
    assert inspect_pdf_signatures(str(no_att)) == []
