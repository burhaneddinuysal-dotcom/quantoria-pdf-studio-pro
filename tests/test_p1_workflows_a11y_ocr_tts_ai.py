"""P1 workflows: page ops preservation, forms/signatures, cross-reader, simplified ribbon, WCAG contrast, OCR confidence/correction, TTS & AI grounding."""
from __future__ import annotations

import os
from pathlib import Path
import sys

import fitz
from PIL import Image, ImageDraw, ImageFont
import pypdfium2 as pdfium
from pypdf import PdfReader
from PySide6.QtWidgets import QApplication, QToolButton
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from advanced_pdf_tools import add_image_signature, create_form_field
from ai_assistant import answer_question_structured_offline, describe_ai_processing
from certificate_tools import inspect_signed_status, sign_certificate
from ocr_tools import OcrResult, apply_manual_ocr_correction, estimate_ocr_page_confidence, installed_languages, ocr_steps
from page_tools import (
    add_blank_pages,
    analyze_page_op_impact,
    apply_page_plan,
    duplicate_pages,
    insert_pdf_pages,
    move_pages,
)
from pdf_core import delete_pages
from speech_studio_ui import SpeechStudioBar
from ui_theme import contrast_ratio
import main as main_mod


def _app():
    return QApplication.instance() or QApplication(sys.argv)


def _make_rich_pdf(path: Path) -> Path:
    doc = fitz.open()
    try:
        for i in range(3):
            p = doc.new_page(width=595, height=842)
            p.insert_text((72, 100), f"Bolum {i + 1} icerik metni", fontsize=14)
            # Internal URI link on page 1
            if i == 0:
                p.insert_link({"kind": fitz.LINK_URI, "from": fitz.Rect(72, 130, 260, 150), "uri": "https://example.org"})
            # Form widget on page 2
            if i == 1:
                w = fitz.Widget()
                w.field_type = fitz.PDF_WIDGET_TYPE_TEXT
                w.field_name = "ad_soyad"
                w.field_value = "Ayse Yilmaz"
                w.rect = fitz.Rect(72, 180, 280, 205)
                p.add_widget(w)
        doc.set_toc([
            [1, "Giris", 1],
            [1, "Form Sayfasi", 2],
            [1, "Sonuc", 3],
        ])
        doc.save(str(path))
    finally:
        doc.close()
    return path


def _make_scan_pdf(path: Path, text: str = "Merhaba İstanbul English Test") -> Path:
    img = Image.new("RGB", (1200, 320), "white")
    draw = ImageDraw.Draw(img)
    font_path = Path(__file__).resolve().parent.parent / "assets" / "DejaVuSans.ttf"
    font = ImageFont.truetype(str(font_path), 44) if font_path.is_file() else ImageFont.load_default()
    draw.text((40, 120), text, fill="black", font=font)
    img_path = path.with_suffix(".png")
    img.save(img_path)
    doc = fitz.open()
    try:
        page = doc.new_page(width=595, height=200)
        page.insert_image(page.rect, filename=str(img_path))
        doc.save(str(path))
    finally:
        doc.close()
    img_path.unlink(missing_ok=True)
    return path


def test_p1_page_ops_preserve_bookmarks_links_and_forms(tmp_path: Path):
    src = _make_rich_pdf(tmp_path / "rich.pdf")
    extra = _make_rich_pdf(tmp_path / "extra.pdf")

    # 1. Insert blank page at start -> TOC shifts +1, link on old p0 -> p1, form on old p1 -> p2
    out_blank = tmp_path / "with_blank.pdf"
    add_blank_pages(src, 0, 1, out_blank)
    with fitz.open(str(out_blank)) as d:
        assert len(d) == 4
        assert [(e[1], e[2]) for e in d.get_toc()] == [("Giris", 2), ("Form Sayfasi", 3), ("Sonuc", 4)]
        assert any(lnk.get("uri") == "https://example.org" for lnk in d[1].get_links())
        assert any(w.field_name == "ad_soyad" and w.field_value == "Ayse Yilmaz" for w in d[2].widgets())

    # 2. Insert external PDF page at position 1 -> TOC shifts accordingly, link & form preserved
    out_ins = tmp_path / "with_ins.pdf"
    insert_pdf_pages(src, extra, [0], 1, out_ins)
    with fitz.open(str(out_ins)) as d:
        assert len(d) == 4
        assert [(e[1], e[2]) for e in d.get_toc()] == [("Giris", 1), ("Form Sayfasi", 3), ("Sonuc", 4)]
        assert any(lnk.get("uri") == "https://example.org" for lnk in d[0].get_links())
        assert any(w.field_name == "ad_soyad" for w in d[2].widgets())

    # 3. Duplicate page 0 at position 0
    out_dup = tmp_path / "with_dup.pdf"
    duplicate_pages(src, [0], 0, out_dup)
    with fitz.open(str(out_dup)) as d:
        assert len(d) == 4
        assert [(e[1], e[2]) for e in d.get_toc()] == [("Giris", 2), ("Form Sayfasi", 3), ("Sonuc", 4)]

    # 4. Move page 2 (Sonuc) to position 0 -> Sonuc=1, Giris=2, Form Sayfasi=3
    out_move = tmp_path / "moved.pdf"
    move_pages(src, [2], 0, out_move)
    with fitz.open(str(out_move)) as d:
        assert [(e[1], e[2]) for e in d.get_toc()] == [("Giris", 2), ("Form Sayfasi", 3), ("Sonuc", 1)]
        assert any(w.field_name == "ad_soyad" for w in d[2].widgets())

    # 5. Visual plan preserving forms & bookmarks
    out_plan = tmp_path / "plan.pdf"
    apply_page_plan(src, out_plan, [
        {"kind": "source", "page": 1, "rotate": 0},
        {"kind": "source", "page": 0, "rotate": 90},
    ])
    with fitz.open(str(out_plan)) as d:
        assert len(d) == 2
        assert [(e[1], e[2]) for e in d.get_toc()] == [("Giris", 2), ("Form Sayfasi", 1)]
        assert any(w.field_name == "ad_soyad" for w in d[0].widgets())

    # 6. Impact analyzer reports lost bookmark & form field on deleted page 1
    impact = analyze_page_op_impact(src, [1])
    assert impact["lost_bookmarks"] == 1
    assert impact["lost_form_fields"] == 1


def test_p1_form_tab_order_and_visual_vs_digital_signature(tmp_path: Path):
    src = tmp_path / "form_base.pdf"
    d = fitz.open()
    d.new_page(width=595, height=842)
    d.save(str(src))
    d.close()

    f1 = tmp_path / "form1.pdf"
    f2 = tmp_path / "form2.pdf"
    create_form_field(str(src), str(f1), 0, (72, 100, 260, 128), "field_one", "text")
    create_form_field(str(f1), str(f2), 0, (72, 150, 260, 178), "field_two", "text")

    # Verify fields readable across PyMuPDF + pypdf
    with fitz.open(str(f2)) as doc:
        names = [w.field_name for w in doc[0].widgets()]
        assert names == ["field_one", "field_two"]
    fields = PdfReader(str(f2)).get_fields() or {}
    assert "field_one" in fields and "field_two" in fields

    # Visual image signature is NOT a cryptographic digital signature
    sig_img = tmp_path / "sig.png"
    Image.new("RGB", (180, 60), "navy").save(sig_img)
    visual_out = tmp_path / "visual_sig.pdf"
    add_image_signature(str(f2), str(visual_out), 0, (72, 240, 200, 285), str(sig_img))
    assert inspect_signed_status(visual_out)["is_signed"] is False

    # Cryptographic PFX signature IS detected as a digital signature
    import datetime
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.hazmat.primitives.serialization import pkcs12
    from cryptography.x509.oid import NameOID
    key = rsa.generate_private_key(65537, 2048)
    sub = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "P1 Signer")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(sub).issuer_name(sub).public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=30))
        .sign(key, hashes.SHA256())
    )
    pfx = tmp_path / "p1.pfx"
    pfx.write_bytes(pkcs12.serialize_key_and_certificates(b"k", key, cert, None, serialization.BestAvailableEncryption(b"pw")))
    crypto_out = tmp_path / "crypto_sig.pdf"
    sign_certificate(f2, crypto_out, pfx, passphrase="pw", reason="Onay")
    st = inspect_signed_status(crypto_out)
    assert st["is_signed"] is True and st["all_intact"] is True


def test_p1_toolbar_simplified_wcag_contrast_and_narrow_window():
    _app()
    # WCAG AA contrast checks (>= 4.5:1)
    assert contrast_ratio("#23324b", "#f3f5fa") >= 4.5
    assert contrast_ratio("#3f4f68", "#ffffff") >= 4.5
    assert contrast_ratio("#3f4f68", "#f3f6fb") >= 4.5
    assert contrast_ratio("#cbd5e1", "#0f172a") >= 4.5
    assert contrast_ratio("#f1f5f9", "#162033") >= 4.5

    win = main_mod.MainWindow()
    try:
        defaults = win._ribbon_defaults()
        secondary = win._ribbon_secondary_defaults()
        for grp, prim_keys in defaults.items():
            assert len(prim_keys) <= 6, f"{grp} ribbon has too many primary items: {prim_keys}"
            win._show_workspace(grp)
            more_btn = win.ribbon.findChild(QToolButton, "ribbonMoreBtn")
            assert more_btn is not None, f"{grp} missing 'Diğer' dropdown"
            assert more_btn.accessibleName()
            menu_keys = {a.data() for a in more_btn.menu().actions()}
            assert set(secondary[grp]).issubset(menu_keys)
        # Narrow window sanity check
        win.resize(960, 700)
        assert win.width() >= 900 and win.height() >= 650
    finally:
        win.close()


def test_p1_ocr_confidence_and_manual_correction(tmp_path: Path):
    assert estimate_ocr_page_confidence("Merhaba İstanbul English test.") > 75.0
    assert estimate_ocr_page_confidence("@@@### $$$ *** ???") < 40.0
    assert estimate_ocr_page_confidence("") == 0.0

    if not all(c in installed_languages() for c in ("tur", "eng")):
        pytest.skip("tur+eng tessdata not installed")

    scan = _make_scan_pdf(tmp_path / "scan.pdf")
    ocr_out = tmp_path / "scan_ocr.pdf"
    res = None
    for item in ocr_steps(scan, ocr_out, language="tur+eng", dpi=200):
        if isinstance(item, OcrResult):
            res = item
    assert res is not None and res.recognized == 1
    assert res.mean_confidence > 0.0
    assert len(res.page_texts) == 1

    # Apply manual OCR correction to a new searchable copy (source preserved)
    fixed_out = tmp_path / "scan_corrected.pdf"
    apply_manual_ocr_correction(ocr_out, fixed_out, 0, "Düzeltilmiş özel terim: QUANTORIA_OCR_OK")
    with fitz.open(str(fixed_out)) as d:
        assert "QUANTORIA_OCR_OK" in d[0].get_text("text")
    pdoc = pdfium.PdfDocument(str(fixed_out))
    try:
        tp = pdoc[0].get_textpage()
        assert "QUANTORIA_OCR_OK" in tp.get_text_range()
        tp.close()
    finally:
        pdoc.close()


def test_p1_tts_controls_and_ai_grounding_transparency(tmp_path: Path):
    _app()
    bar = SpeechStudioBar()
    try:
        assert bar.engine_combo.findData("local") >= 0
        assert bar.engine_combo.findData("neural") >= 0
        assert bar.speed_combo.count() >= 5
        assert bar.btn_play_pause is not None
        assert bar.btn_prev is not None and bar.btn_next is not None
    finally:
        bar.deleteLater()

    # AI grounding cites pages and clearly reports local/offline vs cloud destination
    pdf = _make_rich_pdf(tmp_path / "ai_src.pdf")
    ans = answer_question_structured_offline(str(pdf), "tamamen_yok_bir_kelime_xyz")
    assert isinstance(ans, dict)
    info_local = describe_ai_processing(mode="local_offline")
    assert info_local["is_local"] is True
    assert info_local["sent_to_cloud"] is False
    assert "yerel" in info_local["label"].lower() or "çevrimdışı" in info_local["label"].lower()
