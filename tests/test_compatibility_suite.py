"""KOMUT 04 (P1) — 7-category multi-engine PDF compatibility & encryption-preservation suite."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import shutil
import subprocess

import fitz
import pypdfium2 as pdfium
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import NameOID
from PIL import Image
from pypdf import PdfReader

from advanced_pdf_tools import fill_form_fields
from certificate_tools import sign_certificate, verify_signatures
from context_tools import add_selection_bookmark
from enterprise_tools import convert_to_pdfa, run_preflight
from pdf_core import add_note, encrypt, rotate
from pro_tools import annotate_selection
from security_tools import encrypt_with_permissions


def _dejavu_font() -> str:
    return str((Path(__file__).resolve().parents[1] / "assets" / "DejaVuSans.ttf").resolve())


def _find_edge() -> str | None:
    found = shutil.which("msedge.exe")
    if found:
        return found
    for cand in (
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ):
        if Path(cand).is_file():
            return cand
    return None


def _extract_three_engines(path: Path, password: str | None = None) -> dict:
    with fitz.open(str(path)) as d:
        f_enc = bool(d.is_encrypted)
        if d.needs_pass:
            assert d.authenticate(password or ""), f"PyMuPDF auth failed for {path.name}"
        f_pages = len(d)
        f_text = "\n".join((p.get_text("text") or "").strip() for p in d)
        f_rots = [p.rotation for p in d]
        f_annots = [(a.type[1], (a.info.get("content") or "").strip()) for p in d for a in (p.annots() or ())]
        f_links = sorted(str(lk.get("uri")) for p in d for lk in (p.get_links() or ()) if lk.get("uri"))
        f_toc = d.get_toc()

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
        assert pr.decrypt(password or "") != 0, f"pypdf decrypt failed for {path.name}"
    r_pages = len(pr.pages)
    r_text = "\n".join((p.extract_text() or "").strip() for p in pr.pages)

    assert f_pages == i_pages == r_pages
    return {
        "pages": f_pages,
        "rots": f_rots,
        "annots": f_annots,
        "links": f_links,
        "toc": f_toc,
        "encrypted": f_enc,
        "fitz_text": f_text,
        "pdfium_text": "\n".join(i_texts),
        "pypdf_text": r_text,
    }


def _assert_edge_renders(pdf_path: Path, shot_path: Path) -> None:
    edge = _find_edge()
    if not edge:
        return
    proc = subprocess.run(
        [
            edge,
            "--headless=new",
            "--disable-gpu",
            "--no-first-run",
            "--window-size=800,1000",
            f"--screenshot={shot_path}",
            pdf_path.resolve().as_uri(),
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 0, proc.stderr
    assert shot_path.is_file() and shot_path.stat().st_size > 1000


def test_01_mixed_fonts_and_turkish_roundtrip(tmp_path: Path):
    src = tmp_path / "01_fonts.pdf"
    out = tmp_path / "01_fonts_edited.pdf"
    with fitz.open() as d:
        p = d.new_page(width=595, height=842)
        p.insert_text((60, 80), "Helvetica Regular 12pt", fontsize=12, fontname="helv")
        p.insert_text((60, 110), "Times Roman 14pt", fontsize=14, fontname="tiro")
        p.insert_text((60, 140), "Courier Mono 11pt", fontsize=11, fontname="cour")
        p.insert_text((60, 175), "Türkçe DejaVu: Şğüİöç ĞÜİŞÖÇ", fontsize=12, fontname="djv", fontfile=_dejavu_font())
        d.save(str(src))

    add_note(str(src), 0, "Font kontrol notu", str(out))
    info = _extract_three_engines(out)
    for k in ("fitz_text", "pdfium_text", "pypdf_text"):
        assert "Helvetica Regular" in info[k]
        assert "Times Roman" in info[k]
        assert "Courier Mono" in info[k]
        assert "Şğüİöç" in info[k]
    assert any("Font kontrol notu" in c for _t, c in info["annots"])
    _assert_edge_renders(out, tmp_path / "01_fonts_edge.png")


def test_02_multicolumn_highlight_and_bookmark_roundtrip(tmp_path: Path):
    src = tmp_path / "02_cols.pdf"
    mid = tmp_path / "02_cols_hl.pdf"
    out = tmp_path / "02_cols_bm.pdf"
    with fitz.open() as d:
        p = d.new_page(width=595, height=842)
        p.insert_textbox(fitz.Rect(50, 70, 270, 350), "SOL_SUTUN_BASLIK\nBirinci sutun metni burada yer alir.", fontsize=11)
        p.insert_textbox(fitz.Rect(310, 70, 540, 350), "SAG_SUTUN_BASLIK\nIkinci sutun metni bagimsiz okunur.", fontsize=11)
        d.save(str(src))

    with fitz.open(str(src)) as d:
        hl_rect = tuple(d[0].search_for("SOL_SUTUN_BASLIK")[0])
    annotate_selection(str(src), str(mid), 0, [hl_rect], "highlight")
    add_selection_bookmark(str(mid), str(out), 0, "Sutunlu Sayfa")

    info = _extract_three_engines(out)
    for k in ("fitz_text", "pdfium_text", "pypdf_text"):
        assert "SOL_SUTUN_BASLIK" in info[k]
        assert "SAG_SUTUN_BASLIK" in info[k]
    assert any(t == "Highlight" for t, _c in info["annots"])
    assert info["toc"] == [[1, "Sutunlu Sayfa", 1]]
    _assert_edge_renders(out, tmp_path / "02_cols_edge.png")


@pytest.mark.parametrize("enc_mode", ["pdf_core", "security_tools"])
def test_03_encrypted_pdf_edits_preserve_password_protection(tmp_path: Path, enc_mode: str):
    plain = tmp_path / f"03_plain_{enc_mode}.pdf"
    enc = tmp_path / f"03_enc_{enc_mode}.pdf"
    with fitz.open() as d:
        p = d.new_page(width=595, height=842)
        p.insert_text((60, 80), "SIFRELI_BELGE_ICERIGI", fontsize=13)
        w = fitz.Widget()
        w.field_name = "alan_1"
        w.field_type = fitz.PDF_WIDGET_TYPE_TEXT
        w.rect = fitz.Rect(60, 120, 260, 148)
        w.field_value = "ESKI"
        p.add_widget(w)
        d.save(str(plain))

    pw = "Gizli2026!"
    if enc_mode == "pdf_core":
        encrypt(str(plain), str(enc), pw)
    else:
        encrypt_with_permissions(str(plain), str(enc), user_password=pw, owner_password="Owner2026!")

    with fitz.open(str(enc)) as d:
        assert d.authenticate(pw)
        sel_rect = tuple(d[0].search_for("SIFRELI_BELGE_ICERIGI")[0])
        wx = next(w.xref for w in d[0].widgets() if w.field_name == "alan_1")

    edited = {
        "rotate": tmp_path / f"03_{enc_mode}_rot.pdf",
        "note": tmp_path / f"03_{enc_mode}_note.pdf",
        "highlight": tmp_path / f"03_{enc_mode}_hl.pdf",
        "bookmark": tmp_path / f"03_{enc_mode}_bm.pdf",
        "form": tmp_path / f"03_{enc_mode}_form.pdf",
    }
    rotate(str(enc), [0], 90, str(edited["rotate"]), password=pw)
    add_note(str(enc), 0, "Gizli not", str(edited["note"]), password=pw)
    annotate_selection(str(enc), str(edited["highlight"]), 0, [sel_rect], "highlight", password=pw)
    add_selection_bookmark(str(enc), str(edited["bookmark"]), 0, "Gizli Bolum", password=pw)
    fill_form_fields(str(enc), str(edited["form"]), [{"page": 0, "xref": wx, "name": "alan_1", "value": "YENI"}], password=pw)

    for label, pth in edited.items():
        # Must remain encrypted: wrong password must fail
        with fitz.open(str(pth)) as check:
            assert check.is_encrypted, f"{enc_mode}/{label} lost encryption!"
            assert check.needs_pass, f"{enc_mode}/{label} stopped requiring password!"
            assert not check.authenticate("YANLIS_PAROLA"), f"{enc_mode}/{label} accepted wrong password!"
            assert check.authenticate(pw)
        info = _extract_three_engines(pth, password=pw)
        assert info["encrypted"] is True
        for k in ("fitz_text", "pdfium_text", "pypdf_text"):
            assert "SIFRELI_BELGE_ICERIGI" in info[k], (enc_mode, label, k)
        if label == "rotate":
            assert info["rots"] == [90]
        elif label == "note":
            assert any("Gizli not" in c for _t, c in info["annots"])
        elif label == "highlight":
            assert any(t == "Highlight" for t, _c in info["annots"])
        elif label == "bookmark":
            assert info["toc"] == [[1, "Gizli Bolum", 1]]
        elif label == "form":
            with fitz.open(str(pth)) as d:
                assert d.authenticate(pw)
                assert next(w.field_value for w in d[0].widgets() if w.field_name == "alan_1") == "YENI"


def test_04_forms_have_appearance_streams_visible_in_fitz_and_pdfium(tmp_path: Path):
    src = tmp_path / "04_form.pdf"
    out = tmp_path / "04_form_filled.pdf"
    with fitz.open() as d:
        p = d.new_page(width=595, height=842)
        w = fitz.Widget()
        w.field_name = "ad_soyad"
        w.field_type = fitz.PDF_WIDGET_TYPE_TEXT
        w.rect = fitz.Rect(60, 100, 260, 128)
        w.field_value = "BOS"
        p.add_widget(w)
        cb = fitz.Widget()
        cb.field_name = "onay"
        cb.field_type = fitz.PDF_WIDGET_TYPE_CHECKBOX
        cb.rect = fitz.Rect(60, 150, 78, 168)
        cb.field_value = False
        p.add_widget(cb)
        d.save(str(src))

    with fitz.open(str(src)) as d:
        ws = {w.field_name: w.xref for w in d[0].widgets()}
    fill_form_fields(
        str(src),
        str(out),
        [
            {"page": 0, "xref": ws["ad_soyad"], "name": "ad_soyad", "value": "Burhanettin Uysal"},
            {"page": 0, "xref": ws["onay"], "name": "onay", "value": True},
        ],
    )

    with fitz.open(str(out)) as d:
        vals = {w.field_name: (w.field_value, d.xref_get_key(w.xref, "AP/N")[0]) for w in d[0].widgets()}
        assert vals["ad_soyad"] == ("Burhanettin Uysal", "xref")
        assert vals["onay"][0] == "Yes"
        pix = d[0].get_pixmap(dpi=108, alpha=False)
        f_im = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)

    pd = pdfium.PdfDocument(str(out))
    try:
        pd.init_forms()
        pg = pd[0]
        i_im = pg.render(scale=1.5, may_draw_forms=True).to_pil().convert("RGB")
        pg.close()
    finally:
        pd.close()

    def _dark_pixels(im: Image.Image) -> int:
        crop = im.crop((92, 152, 385, 190))
        return sum(1 for r, g, b in crop.get_flattened_data() if r < 180 or g < 180 or b < 180)

    assert _dark_pixels(f_im) > 200
    assert _dark_pixels(i_im) > 200


def test_05_annotations_and_links_survive_edits(tmp_path: Path):
    src = tmp_path / "05_annots.pdf"
    mid = tmp_path / "05_annots_rot.pdf"
    out = tmp_path / "05_annots_note.pdf"
    with fitz.open() as d:
        p = d.new_page(width=595, height=842)
        p.insert_text((60, 80), "Vurgulanacak ve cizilecek metin", fontsize=12)
        r = p.search_for("Vurgulanacak")[0]
        p.add_highlight_annot(r).update()
        p.add_underline_annot(p.search_for("cizilecek")[0]).update()
        p.add_strikeout_annot(p.search_for("metin")[0]).update()
        p.add_text_annot((250, 80), "Mevcut not").update()
        p.insert_link({"kind": fitz.LINK_URI, "from": fitz.Rect(60, 120, 220, 140), "uri": "https://example.org/ref"})
        d.save(str(src))

    rotate(str(src), [0], 180, str(mid))
    add_note(str(mid), 0, "Eklenen ikinci not", str(out))
    info = _extract_three_engines(out)
    types = [t for t, _c in info["annots"]]
    assert info["rots"] == [180]
    assert "Highlight" in types and "Underline" in types and "StrikeOut" in types
    assert types.count("Text") == 2
    assert info["links"] == ["https://example.org/ref"]


def test_06_signature_validity_and_modification_detection(tmp_path: Path):
    src = tmp_path / "06_plain.pdf"
    signed = tmp_path / "06_signed.pdf"
    modified = tmp_path / "06_signed_modified.pdf"
    with fitz.open() as d:
        d.new_page().insert_text((60, 80), "Imzali Sozlesme Metni", fontsize=13)
        d.save(str(src))

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "KOMUT04 Test Signer")])
    now = datetime.now(timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=30))
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True, content_commitment=True, key_encipherment=False,
                data_encipherment=False, key_agreement=False, key_cert_sign=True,
                crl_sign=True, encipher_only=False, decipher_only=False,
            ),
            critical=True,
        )
        .sign(key, hashes.SHA256())
    )
    pfx = tmp_path / "signer.pfx"
    pfx.write_bytes(pkcs12.serialize_key_and_certificates(b"k", key, cert, None, serialization.BestAvailableEncryption(b"pw")))
    root = tmp_path / "signer.pem"
    root.write_bytes(cert.public_bytes(serialization.Encoding.PEM))

    sign_certificate(src, signed, pfx, "pw", "KOMUT04")
    rep_signed = verify_signatures(signed, [root])[0]
    assert rep_signed.intact and rep_signed.valid and rep_signed.trusted

    # Non-incremental edit breaks signature cryptographically (expected) while preserving text
    add_note(str(signed), 0, "Imza sonrasi not", str(modified))
    assert "Imzali Sozlesme Metni" in _extract_three_engines(modified)["fitz_text"]
    assert verify_signatures(modified, [root]) == [] or not verify_signatures(modified, [root])[0].intact


def test_07_pdfa_2b_survives_rotate_and_bookmark_and_renders_in_edge(tmp_path: Path):
    src = tmp_path / "07_src.pdf"
    pdfa = tmp_path / "07_pdfa.pdf"
    rot = tmp_path / "07_pdfa_rot.pdf"
    bm = tmp_path / "07_pdfa_bm.pdf"
    with fitz.open() as d:
        d.new_page().insert_text((60, 80), "PDFA-2b Arşiv Belgesi", fontsize=12, fontname="djv", fontfile=_dejavu_font())
        d.save(str(src))

    convert_to_pdfa(str(src), str(pdfa))
    rotate(str(pdfa), [0], 90, str(rot))
    add_selection_bookmark(str(rot), str(bm), 0, "Arsiv Baslik")

    for pth in (pdfa, rot, bm):
        pf = run_preflight(str(pth))
        assert pf["pdfa_ready"] is True, (pth.name, pf)
        with fitz.open(str(pth)) as d:
            xmp = d.get_xml_metadata() or ""
            assert "pdfaid:part" in xmp and "2" in xmp
            assert "pdfaid:conformance" in xmp and "B" in xmp
    _assert_edge_renders(bm, tmp_path / "07_pdfa_edge.png")
