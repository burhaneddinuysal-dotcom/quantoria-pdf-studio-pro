from datetime import datetime, timedelta, timezone
import fitz
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import NameOID
from certificate_tools import sign_certificate, verify_signatures


@pytest.fixture
def sample(tmp_path):
    source = tmp_path / "source.pdf"
    with fitz.open() as doc:
        doc.new_page().insert_text((40, 60), "Test document")
        doc.set_metadata({"subject": "ORIGINAL"})
        doc.save(source)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Disposable test signer")])
    now = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
        .public_key(key.public_key()).serial_number(x509.random_serial_number())
        .not_valid_before(now-timedelta(days=1)).not_valid_after(now+timedelta(days=30))
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .add_extension(x509.KeyUsage(digital_signature=True, content_commitment=True,
            key_encipherment=False, data_encipherment=False, key_agreement=False,
            key_cert_sign=True, crl_sign=True, encipher_only=False, decipher_only=False), critical=True)
        .sign(key, hashes.SHA256()))
    pfx = tmp_path / "test.pfx"
    pfx.write_bytes(pkcs12.serialize_key_and_certificates(b"test", key, cert, None,
        serialization.BestAvailableEncryption(b"password")))
    root = tmp_path / "root.pem"
    root.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    return source, pfx, root


def test_sign_integrity_explicit_trust_and_tamper(sample, tmp_path):
    source, pfx, root = sample
    original = source.read_bytes()
    target = tmp_path / "signed.pdf"
    sign_certificate(source, target, pfx, "password", "QA")
    assert source.read_bytes() == original
    report = verify_signatures(target)[0]
    assert report.intact and report.valid and not report.trusted
    assert "Disposable test signer" in report.subject
    assert verify_signatures(target, [root])[0].trusted
    tampered = tmp_path / "tampered.pdf"
    data = target.read_bytes()
    assert b"ORIGINAL" in data
    tampered.write_bytes(data.replace(b"ORIGINAL", b"TAMPERED", 1))
    assert not verify_signatures(tampered, [root])[0].intact


def test_source_and_existing_target_protected(sample, tmp_path):
    source, pfx, root = sample
    with pytest.raises(ValueError):
        sign_certificate(source, source, pfx, "password")
    target = tmp_path / "existing.pdf"
    target.write_bytes(b"preserved")
    with pytest.raises(FileExistsError):
        sign_certificate(source, target, pfx, "password")
    assert target.read_bytes() == b"preserved"
    with pytest.raises(ValueError):
        sign_certificate(source, tmp_path / "bad.pdf", pfx, "wrong")
    assert not (tmp_path / "bad.pdf").exists()
    assert verify_signatures(source) == []


def test_signature_report_ltv_fields_and_export(sample, tmp_path):
    import json
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    from attachments_and_ltv import inspect_pdf_signatures
    from certificate_dialog import CertificateDialog
    from certificate_tools import export_signature_report
    from pades_timestamp import sign_pades

    source, pfx, root = sample
    signed = tmp_path / "pades_signed.pdf"
    sign_pades(
        str(source),
        str(signed),
        str(pfx),
        "password",
        reason="LTV Denetim",
        visible=True,
        certify_level="no_changes",
    )

    reports = verify_signatures(signed, [root])
    assert len(reports) == 1
    rep = reports[0]
    assert "ETSI.CAdES.detached" in rep.subfilter
    assert rep.has_timestamp is False
    assert rep.ltv_dss_present is False
    assert rep.dss_summary
    assert rep.docmdp_ok is True
    assert json.dumps(rep.to_dict(), ensure_ascii=False)

    inspected = inspect_pdf_signatures(str(signed), [str(root)])
    assert len(inspected) == 1
    assert inspected[0]["trusted"] is True
    assert inspected[0]["ltv_dss_present"] is False
    assert "ETSI.CAdES.detached" in inspected[0]["subfilter"]

    json_out = tmp_path / "sig_report.json"
    export_signature_report(str(signed), reports, str(json_out), fmt="json")
    parsed = json.loads(json_out.read_text(encoding="utf-8"))
    assert parsed["signature_count"] == 1
    assert parsed["signatures"][0]["field"] == rep.field
    assert "ETSI.CAdES.detached" in parsed["signatures"][0]["subfilter"]

    txt_out = tmp_path / "sig_report.txt"
    export_signature_report(str(signed), reports, str(txt_out), fmt="txt")
    txt_body = txt_out.read_text(encoding="utf-8")
    assert "ETSI.CAdES.detached" in txt_body
    assert "LTV / DSS" in txt_body

    app = QApplication.instance() or QApplication([])
    assert app is not None
    dlg = CertificateDialog(str(signed))
    try:
        assert not dlg.export_btn.isEnabled()
        dlg.verify()
        assert dlg.export_btn.isEnabled()
        report_text = dlg.report.toPlainText()
        assert "ETSI.CAdES.detached" in report_text
        assert "LTV / DSS" in report_text
    finally:
        dlg.close()
