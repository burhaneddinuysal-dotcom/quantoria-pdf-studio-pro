"""KOMUT 09 — Offline certificate trust chains, CRL/DSS revocation, RFC 3161 timestamps, and DocMDP checks."""
from __future__ import annotations

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from datetime import datetime, timedelta, timezone
from pathlib import Path

import fitz
import pypdf
import pytest
from asn1crypto import keys as asn1_keys
from asn1crypto import x509 as asn1_x509
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
from PIL import Image
from pyhanko.pdf_utils import generic
from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter
from pyhanko.sign import fields, signers, timestamps
from PySide6.QtWidgets import QApplication

from advanced_pdf_tools import add_image_signature
from attachments_and_ltv import inspect_pdf_signatures
from certificate_dialog import CertificateDialog
from certificate_tools import verify_signatures
from pades_timestamp import sign_pades


def _make_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def _make_ca(cn: str):
    now = datetime.now(timezone.utc)
    key = _make_key()
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)])
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=5))
        .not_valid_after(now + timedelta(days=365))
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=False,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=True,
                crl_sign=True,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
        .sign(key, hashes.SHA256())
    )
    return key, cert


def _make_leaf(ca_key, ca_cert, cn: str, *, eku=None, cdp_url: str | None = None):
    now = datetime.now(timezone.utc)
    key = _make_key()
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)])
    builder = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(ca_cert.subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=30))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=True,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=False,
                crl_sign=False,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), critical=False)
    )
    if eku:
        builder = builder.add_extension(x509.ExtendedKeyUsage(eku), critical=True)
    if cdp_url:
        builder = builder.add_extension(
            x509.CRLDistributionPoints(
                [
                    x509.DistributionPoint(
                        full_name=[x509.UniformResourceIdentifier(cdp_url)],
                        relative_name=None,
                        reasons=None,
                        crl_issuer=None,
                    )
                ]
            ),
            critical=False,
        )
    return key, builder.sign(ca_key, hashes.SHA256())


def _write_pfx(path: Path, key, cert, ca_cert, pw: bytes = b"pw") -> Path:
    path.write_bytes(
        pkcs12.serialize_key_and_certificates(
            b"k", key, cert, [ca_cert], serialization.BestAvailableEncryption(pw)
        )
    )
    return path


def _write_crl(path: Path, ca_key, ca_cert, revoked_certs) -> bytes:
    now = datetime.now(timezone.utc)
    builder = (
        x509.CertificateRevocationListBuilder()
        .issuer_name(ca_cert.subject)
        .last_update(now - timedelta(hours=1))
        .next_update(now + timedelta(days=7))
    )
    for cert in revoked_certs:
        builder = builder.add_revoked_certificate(
            x509.RevokedCertificateBuilder()
            .serial_number(cert.serial_number)
            .revocation_date(now - timedelta(minutes=30))
            .build()
        )
    der = builder.sign(ca_key, hashes.SHA256()).public_bytes(serialization.Encoding.DER)
    path.write_bytes(der)
    return der


def _make_sample_pdf(path: Path) -> Path:
    with fitz.open() as d:
        p = d.new_page(width=595, height=842)
        p.insert_text((72, 72), "Imza Guven Denetim Belgesi", fontsize=14, fontname="helv")
        d.set_metadata({"subject": "ORIGINAL_SUBJECT"})
        d.save(str(path))
    return path


@pytest.fixture
def pki(tmp_path: Path):
    ca_key, ca_cert = _make_ca("Quantoria Audit Root CA")
    other_key, other_cert = _make_ca("Unrelated Other Root CA")
    valid_key, valid_cert = _make_leaf(ca_key, ca_cert, "Valid Audit Signer")
    rev_cdp_key, rev_cdp_cert = _make_leaf(
        ca_key, ca_cert, "Revoked CDP Signer", cdp_url="http://example.invalid/audit.crl"
    )
    rev_nocdp_key, rev_nocdp_cert = _make_leaf(ca_key, ca_cert, "Revoked NoCDP Signer")
    tsa_key, tsa_cert = _make_leaf(
        ca_key, ca_cert, "Local Audit TSA", eku=[ExtendedKeyUsageOID.TIME_STAMPING]
    )

    root_pem = tmp_path / "root.pem"
    root_pem.write_bytes(ca_cert.public_bytes(serialization.Encoding.PEM))
    other_pem = tmp_path / "other_root.pem"
    other_pem.write_bytes(other_cert.public_bytes(serialization.Encoding.PEM))
    valid_pfx = _write_pfx(tmp_path / "valid.pfx", valid_key, valid_cert, ca_cert)
    rev_cdp_pfx = _write_pfx(tmp_path / "rev_cdp.pfx", rev_cdp_key, rev_cdp_cert, ca_cert)
    rev_nocdp_pfx = _write_pfx(tmp_path / "rev_nocdp.pfx", rev_nocdp_key, rev_nocdp_cert, ca_cert)
    crl_der = _write_crl(tmp_path / "audit.crl", ca_key, ca_cert, [rev_cdp_cert, rev_nocdp_cert])
    src = _make_sample_pdf(tmp_path / "src.pdf")
    return {
        "src": src,
        "ca_cert": ca_cert,
        "root_pem": root_pem,
        "other_pem": other_pem,
        "valid_pfx": valid_pfx,
        "rev_cdp_pfx": rev_cdp_pfx,
        "rev_nocdp_pfx": rev_nocdp_pfx,
        "tsa_key": tsa_key,
        "tsa_cert": tsa_cert,
        "crl_path": tmp_path / "audit.crl",
        "crl_der": crl_der,
    }


def _embed_dss_crl_incrementally(src_pdf: Path, out_pdf: Path, crl_der: bytes, ca_cert) -> Path:
    with src_pdf.open("rb") as fh:
        writer = IncrementalPdfFileWriter(fh)
        crl_ref = writer.add_object(generic.StreamObject(stream_data=crl_der))
        cert_ref = writer.add_object(
            generic.StreamObject(stream_data=ca_cert.public_bytes(serialization.Encoding.DER))
        )
        dss_dict = generic.DictionaryObject(
            {
                generic.pdf_name("/CRLs"): generic.ArrayObject([crl_ref]),
                generic.pdf_name("/Certs"): generic.ArrayObject([cert_ref]),
            }
        )
        dss_ref = writer.add_object(dss_dict)
        writer.root[generic.pdf_name("/DSS")] = dss_ref
        writer.mark_update(writer.root_ref)
        with out_pdf.open("wb") as out_fh:
            writer.write(out_fh)
    return out_pdf


def test_valid_chain_and_unverifiable_offline_separation(pki, tmp_path: Path):
    signed = tmp_path / "signed_valid.pdf"
    sign_pades(str(pki["src"]), str(signed), str(pki["valid_pfx"]), "pw", reason="Audit", visible=True, certify_level="no_changes")

    # Trusted against root CA, but revocation unverifiable offline without CRL
    rep_root = verify_signatures(signed, [pki["root_pem"]])[0]
    assert rep_root.intact is True
    assert rep_root.valid is True
    assert rep_root.trusted is True
    assert rep_root.trust_status == "trusted"
    assert rep_root.revoked is False
    assert rep_root.revocation_status == "not_checked_offline"
    assert rep_root.modification_status == "none"

    # Offline without trust roots -> explicitly unverifiable
    rep_no_roots = verify_signatures(signed, [])[0]
    assert rep_no_roots.intact is True
    assert rep_no_roots.valid is True
    assert rep_no_roots.trusted is False
    assert rep_no_roots.trust_status == "unverifiable_no_roots"
    assert rep_no_roots.revocation_status == "not_checked_offline"

    # Unrelated root -> explicitly untrusted (distinct from no-roots)
    rep_other = verify_signatures(signed, [pki["other_pem"]])[0]
    assert rep_other.trusted is False
    assert rep_other.trust_status == "untrusted"

    # Independent reader checks (pypdf + PyMuPDF)
    reader = pypdf.PdfReader(str(signed))
    sig_fields = [
        v for v in (reader.get_fields() or {}).values() if v.get("/FT") == "/Sig" and v.get("/V")
    ]
    assert len(sig_fields) == 1
    sig_val = sig_fields[0]["/V"].get_object()
    assert sig_val.get("/Type") == "/Sig"
    assert sig_val.get("/SubFilter") == "/ETSI.CAdES.detached"
    assert "/ByteRange" in sig_val

    with fitz.open(str(signed)) as doc:
        widgets = [w for w in doc[0].widgets() or () if w.field_type == fitz.PDF_WIDGET_TYPE_SIGNATURE]
        assert len(widgets) == 1
        pix = doc[0].get_pixmap(clip=widgets[0].rect, dpi=150, alpha=False)
        img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        dark_px = sum(1 for r, g, b in img.get_flattened_data() if r < 180 or g < 180 or b < 180)
        assert dark_px > 200


def test_revoked_certificate_detected_via_local_crl_and_embedded_dss(pki, tmp_path: Path):
    signed_valid = tmp_path / "valid.pdf"
    signed_rev_cdp = tmp_path / "rev_cdp.pdf"
    signed_rev_nocdp = tmp_path / "rev_nocdp.pdf"
    sign_pades(str(pki["src"]), str(signed_valid), str(pki["valid_pfx"]), "pw", certify_level="approval")
    sign_pades(str(pki["src"]), str(signed_rev_cdp), str(pki["rev_cdp_pfx"]), "pw", certify_level="approval")
    sign_pades(str(pki["src"]), str(signed_rev_nocdp), str(pki["rev_nocdp_pfx"]), "pw", certify_level="approval")

    # Without CRL: honest offline state
    no_crl = verify_signatures(signed_rev_cdp, [pki["root_pem"]])[0]
    assert no_crl.revoked is False
    assert no_crl.revocation_status == "not_checked_offline"

    # With local CRL: both CDP and no-CDP revoked certs are caught!
    for rev_pdf in (signed_rev_cdp, signed_rev_nocdp):
        rev_rep = verify_signatures(rev_pdf, [pki["root_pem"]], crls=[pki["crl_path"]])[0]
        assert rev_rep.revoked is True
        assert rev_rep.trusted is False
        assert rev_rep.trust_status == "revoked"
        assert rev_rep.revocation_status == "revoked"

    # Valid cert checked against same CRL -> checked_good
    ok_rep = verify_signatures(signed_valid, [pki["root_pem"]], crls=[pki["crl_path"]])[0]
    assert ok_rep.revoked is False
    assert ok_rep.trusted is True
    assert ok_rep.trust_status == "trusted"
    assert ok_rep.revocation_status == "checked_good"

    # Embedded /DSS/CRLs checked automatically without external CRL arg
    dss_pdf = _embed_dss_crl_incrementally(
        signed_rev_nocdp, tmp_path / "rev_with_dss.pdf", pki["crl_der"], pki["ca_cert"]
    )
    dss_rep = verify_signatures(dss_pdf, [pki["root_pem"]])[0]
    assert dss_rep.ltv_dss_present is True
    assert dss_rep.revoked is True
    assert dss_rep.trusted is False
    assert dss_rep.trust_status == "revoked"
    assert dss_rep.revocation_status == "revoked"

    inspected = inspect_pdf_signatures(str(dss_pdf), [str(pki["root_pem"])])[0]
    assert inspected["revoked"] is True
    assert inspected["revocation_status"] == "revoked"
    assert inspected["trust_status"] == "revoked"


def test_rfc3161_timestamp_verified_and_untrusted_tsa_separated(pki, tmp_path: Path):
    signed_ts = tmp_path / "signed_ts.pdf"
    signer = signers.SimpleSigner.load_pkcs12(str(pki["valid_pfx"]), passphrase=b"pw")
    tsa_cert_asn1 = asn1_x509.Certificate.load(pki["tsa_cert"].public_bytes(serialization.Encoding.DER))
    tsa_key_der = pki["tsa_key"].private_bytes(
        serialization.Encoding.DER, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )
    tsa_key_asn1 = asn1_keys.PrivateKeyInfo.load(tsa_key_der)
    ca_asn1 = asn1_x509.Certificate.load(pki["ca_cert"].public_bytes(serialization.Encoding.DER))
    dummy_ts = timestamps.DummyTimeStamper(
        tsa_cert=tsa_cert_asn1, tsa_key=tsa_key_asn1, certs_to_embed=[ca_asn1]
    )
    with signed_ts.open("wb") as out_fh, pki["src"].open("rb") as in_fh:
        w = IncrementalPdfFileWriter(in_fh)
        meta = signers.PdfSignatureMetadata(field_name="TS_Audit_Sig", subfilter=fields.SigSeedSubFilter.PADES)
        signers.PdfSigner(meta, signer=signer, timestamper=dummy_ts).sign_pdf(w, output=out_fh)

    rep_trusted = verify_signatures(signed_ts, [pki["root_pem"]])[0]
    assert rep_trusted.has_timestamp is True
    assert rep_trusted.timestamp_time != ""
    assert rep_trusted.timestamp_trusted is True

    rep_no_roots = verify_signatures(signed_ts, [])[0]
    assert rep_no_roots.has_timestamp is True
    assert rep_no_roots.timestamp_trusted is False
    assert rep_no_roots.trust_status == "unverifiable_no_roots"


def test_post_sign_modifications_docmdp_violation_vs_tamper_vs_visual_sig(pki, tmp_path: Path):
    signed = tmp_path / "cert_no_changes.pdf"
    sign_pades(str(pki["src"]), str(signed), str(pki["valid_pfx"]), "pw", certify_level="no_changes")

    # Incremental annotation edit violates no_changes DocMDP policy
    inc_mod = tmp_path / "inc_mod.pdf"
    inc_mod.write_bytes(signed.read_bytes())
    with fitz.open(str(inc_mod)) as d:
        d[0].add_text_annot((150, 200), "Imza sonrasi ek not").update()
        d.save(str(inc_mod), incremental=True, encryption=fitz.PDF_ENCRYPT_KEEP)
    rep_inc = verify_signatures(inc_mod, [pki["root_pem"]])[0]
    assert rep_inc.intact is True
    assert rep_inc.docmdp_ok is False
    assert rep_inc.modification_status == "disallowed_changes"

    # Direct byte tampering breaks signature integrity
    tampered = tmp_path / "tampered.pdf"
    raw = signed.read_bytes()
    assert b"ORIGINAL_SUBJECT" in raw
    tampered.write_bytes(raw.replace(b"ORIGINAL_SUBJECT", b"TAMPERED_SUBJECT", 1))
    rep_tamp = verify_signatures(tampered, [pki["root_pem"]])[0]
    assert rep_tamp.intact is False
    assert rep_tamp.modification_status == "tampered"

    # Visual PNG signature is NOT a cryptographic digital signature
    sig_png = tmp_path / "visual_sig.png"
    Image.new("RGB", (120, 40), (10, 20, 120)).save(str(sig_png))
    visual_pdf = tmp_path / "visual_only.pdf"
    add_image_signature(str(pki["src"]), str(visual_pdf), 0, (40, 40, 160, 80), str(sig_png))
    assert verify_signatures(visual_pdf) == []


def test_certificate_dialog_displays_unverifiable_and_revoked_states(pki, tmp_path: Path):
    app = QApplication.instance() or QApplication([])
    assert app is not None
    rev_pdf = tmp_path / "rev_ui.pdf"
    sign_pades(str(pki["src"]), str(rev_pdf), str(pki["rev_nocdp_pfx"]), "pw", certify_level="approval")

    dlg = CertificateDialog(str(rev_pdf))
    try:
        # Clear note separating visual PNG/JPEG signatures from cryptographic PAdES
        all_text = " ".join(lbl.text() for lbl in dlg.findChildren(type(dlg.root_label)))
        assert "kriptografik" in all_text.lower() or "cryptographic" in all_text.lower()

        # Without roots or CRL -> explicitly unverifiable
        dlg.verify()
        txt_offline = dlg.report.toPlainText()
        assert "Doğrulanamadı" in txt_offline or "Unverifiable" in txt_offline

        # With root CA + local CRL -> explicitly revoked
        dlg.roots = [str(pki["root_pem"])]
        dlg.crls = [str(pki["crl_path"])]
        dlg.verify()
        txt_rev = dlg.report.toPlainText()
        assert "İPTAL EDİLMİŞ" in txt_rev or "REVOKED" in txt_rev
    finally:
        dlg.close()
        dlg.deleteLater()
        QApplication.processEvents()
