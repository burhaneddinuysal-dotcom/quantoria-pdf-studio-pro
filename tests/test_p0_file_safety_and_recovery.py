"""P0-3 File Safety: dirty state close/exit guard, fault injection, redaction audit, signed PDF guard."""
from __future__ import annotations

import errno
import os
from pathlib import Path
import sys

import fitz
import pypdfium2 as pdfium
from pypdf import PdfReader
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QApplication, QMessageBox
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from certificate_tools import inspect_signed_status, sign_certificate
from pro_tools import redact_areas, verify_redaction_output
from production_recovery import digest, protected_replace
import main as main_mod


def _app():
    return QApplication.instance() or QApplication(sys.argv)


def _make_pdf(path: Path, text: str = "GİZLİ_NUMARA_987654 normal içerik") -> Path:
    font_path = Path(__file__).resolve().parent.parent / "assets" / "DejaVuSans.ttf"
    doc = fitz.open()
    try:
        p = doc.new_page(width=595, height=842)
        if font_path.is_file():
            p.insert_font(fontname="DS", fontfile=str(font_path))
            p.insert_text((72, 160), text, fontsize=14, fontname="DS")
            p.insert_text((72, 220), "Kamuya açık satır — korunmalı.", fontsize=13, fontname="DS")
        else:
            p.insert_text((72, 160), text, fontsize=14)
            p.insert_text((72, 220), "Kamuya acik satir — korunmali.", fontsize=13)
        doc.set_metadata({"author": "GİZLİ_NUMARA_987654", "title": "Test"})
        doc.save(str(path))
    finally:
        doc.close()
    return path


def _make_ephemeral_pfx(tmp_path: Path) -> Path:
    import datetime
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.hazmat.primitives.serialization import pkcs12
    from cryptography.x509.oid import NameOID

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Quantoria P0 Test")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=30))
        .sign(key, hashes.SHA256())
    )
    pfx = tmp_path / "test.pfx"
    pfx.write_bytes(
        pkcs12.serialize_key_and_certificates(
            name=b"test",
            key=key,
            cert=cert,
            cas=None,
            encryption_algorithm=serialization.BestAvailableEncryption(b"pw123"),
        )
    )
    return pfx


def test_p0_dirty_state_indicator_and_close_guard(tmp_path: Path, monkeypatch):
    _app()
    src = _make_pdf(tmp_path / "dirty.pdf")
    win = main_mod.MainWindow()
    try:
        tab = win.open_path(str(src))
        assert tab.is_dirty() is False
        assert win.tabs.tabText(1) == "dirty.pdf"

        # Staging a redaction mark sets dirty flag and ● prefix
        tab.add_redaction_marks({0: [(70, 140, 220, 175)]}, {0: "Gizli"})
        assert tab.is_dirty() is True
        assert win.tabs.tabText(1).startswith("● ")

        # Cancel on dirty close aborts close_tab and closeEvent
        monkeypatch.setattr(win, "_confirm_close_dirty_tab", lambda _t: "cancel")
        assert win.close_tab(1) is False
        assert win.tabs.count() == 2

        ev = QCloseEvent()
        win.closeEvent(ev)
        assert ev.isAccepted() is False

        # Discard allows closing cleanly
        monkeypatch.setattr(win, "_confirm_close_dirty_tab", lambda _t: "discard")
        assert win.close_tab(1) is True
        assert win.tabs.count() == 1
    finally:
        win.close()


@pytest.mark.parametrize(
    "exc",
    [
        OSError(errno.ENOSPC, "No space left on device"),
        PermissionError("Permission denied"),
        OSError(13, "WinError 32 locked"),
        RuntimeError("Interrupted mid-save"),
    ],
)
def test_p0_fault_injection_preserves_source_sha256(tmp_path: Path, exc: Exception):
    src = _make_pdf(tmp_path / "fault.pdf")
    pre_hash = digest(src)

    def _boom():
        raise exc

    with pytest.raises(type(exc)):
        protected_replace(src, _boom)
    assert digest(src) == pre_hash
    # Recovery copy must exist and match original content byte-for-byte
    rec = list(tmp_path.glob(".fault.pdf.quantoria-recovery-*.pdf"))
    assert rec and digest(rec[0]) == pre_hash


def test_p0_redaction_removes_content_and_metadata_independently(tmp_path: Path):
    src = _make_pdf(tmp_path / "redact_src.pdf")
    src_hash = digest(src)
    out = tmp_path / "redact_out.pdf"
    with fitz.open(str(src)) as d:
        hits = [tuple(r) for r in d[0].search_for("GİZLİ_NUMARA_987654")]
    assert hits
    redact_areas(str(src), str(out), {0: hits}, scrub_metadata=True)

    assert digest(src) == src_hash
    check = verify_redaction_output(
        str(out),
        {0: hits},
        removed_terms=["GİZLİ_NUMARA_987654"],
        preserved_terms=["Kamuya açık"],
        expect_scrubbed_metadata=True,
    )
    assert check["ok"] is True, check

    # Verify in PDFium + pypdf + PyMuPDF metadata
    pdoc = pdfium.PdfDocument(str(out))
    try:
        tp = pdoc[0].get_textpage()
        t_pdfium = tp.get_text_range()
        tp.close()
    finally:
        pdoc.close()
    assert "GİZLİ_NUMARA_987654" not in t_pdfium
    assert "Kamuya açık" in t_pdfium
    assert "GİZLİ_NUMARA_987654" not in (PdfReader(str(out)).pages[0].extract_text() or "")
    with fitz.open(str(out)) as d:
        assert "GİZLİ_NUMARA_987654" not in str(d.metadata or {})
        assert "GİZLİ_NUMARA_987654" not in (d.get_xml_metadata() or "")


def test_p0_signed_pdf_banner_and_modification_detection(tmp_path: Path, monkeypatch):
    _app()
    src = _make_pdf(tmp_path / "unsigned.pdf", text="Sözleşme metni")
    pfx = _make_ephemeral_pfx(tmp_path)
    signed = tmp_path / "signed.pdf"
    sign_certificate(src, signed, pfx, passphrase="pw123", reason="Onay")

    st_ok = inspect_signed_status(signed)
    assert st_ok["is_signed"] is True
    assert st_ok["all_intact"] is True

    # DocumentTab displays signed status banner & guards in-place modification
    win = main_mod.MainWindow()
    try:
        tab = win.open_path(str(signed))
        assert tab.signed_status["is_signed"] is True
        assert tab.signed_banner.isHidden() is False
        assert "Dijital imza mevcut" in tab.signed_banner_label.text()

        # Declining signed overwrite warning returns None and leaves signed PDF untouched
        pre = digest(signed)
        monkeypatch.setattr(QMessageBox, "warning", lambda *a, **kw: QMessageBox.StandardButton.No)
        assert win._edit_output(str(signed)) is None
        assert digest(signed) == pre
    finally:
        win.close()

    # Modifying a copy of the signed PDF invalidates the signature
    tampered = tmp_path / "signed_tampered.pdf"
    with fitz.open(str(signed)) as d:
        d[0].insert_text((72, 300), "Sonradan eklenen yetkisiz satir", fontsize=12)
        d.save(str(tampered))
    st_bad = inspect_signed_status(tampered)
    assert st_bad["is_signed"] is True
    assert st_bad["all_intact"] is False
    assert "geçersiz" in st_bad["summary"].lower()
