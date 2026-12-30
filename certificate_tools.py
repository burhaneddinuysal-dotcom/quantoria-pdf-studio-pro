"""Offline certificate signing and verification using pyHanko."""
from dataclasses import dataclass
import json
import os
from pathlib import Path
import tempfile
import uuid


@dataclass(frozen=True)
class SignatureReport:
    field: str
    subject: str
    fingerprint: str
    intact: bool
    valid: bool
    trusted: bool
    coverage: str
    modification: str
    details: str
    subfilter: str = ""
    has_timestamp: bool = False
    timestamp_time: str = ""
    ltv_dss_present: bool = False
    dss_summary: str = ""
    docmdp_ok: bool | None = None
    revoked: bool = False
    revocation_status: str = "not_checked_offline"
    trust_status: str = "unverifiable_no_roots"
    timestamp_trusted: bool | None = None
    modification_status: str = "none"

    def to_dict(self) -> dict:
        return {
            "field": self.field,
            "subject": self.subject,
            "fingerprint": self.fingerprint,
            "intact": self.intact,
            "valid": self.valid,
            "trusted": self.trusted,
            "trust_status": self.trust_status,
            "revoked": self.revoked,
            "revocation_status": self.revocation_status,
            "coverage": self.coverage,
            "modification": self.modification,
            "modification_status": self.modification_status,
            "subfilter": self.subfilter,
            "has_timestamp": self.has_timestamp,
            "timestamp_time": self.timestamp_time,
            "timestamp_trusted": self.timestamp_trusted,
            "ltv_dss_present": self.ltv_dss_present,
            "dss_summary": self.dss_summary,
            "docmdp_ok": self.docmdp_ok,
            "details": self.details,
        }


def _inspect_dss(reader) -> tuple[bool, str]:
    dss_entry = reader.root.get("/DSS")
    if dss_entry is None:
        return False, "DSS yok (LTV verisi gömülü değil)"
    try:
        dss_obj = dss_entry.get_object() if hasattr(dss_entry, "get_object") else dss_entry
        if not hasattr(dss_obj, "get"):
            return True, "DSS mevcut"
        counts = []
        for key, label in (("/Certs", "sertifika"), ("/OCSPs", "OCSP"), ("/CRLs", "CRL")):
            raw = dss_obj.get(key)
            val = raw.get_object() if hasattr(raw, "get_object") else (raw or [])
            counts.append(f"{len(val) if hasattr(val, '__len__') else 0} {label}")
        return True, f"DSS mevcut ({', '.join(counts)})"
    except Exception:
        return True, "DSS mevcut"


def _load_crls_from_paths(paths) -> list:
    from asn1crypto import crl as asn1_crl
    from asn1crypto import pem as asn1_pem
    loaded: list = []
    for raw_path in paths or ():
        path = Path(raw_path)
        try:
            data = path.read_bytes()
            if asn1_pem.detect(data):
                for _type_name, _headers, der_bytes in asn1_pem.unarmor(data, multiple=True):
                    loaded.append(asn1_crl.CertificateList.load(der_bytes))
            else:
                loaded.append(asn1_crl.CertificateList.load(data))
        except Exception as exc:
            raise ValueError(f"CRL dosyası okunamadı ({path.name}): {exc}") from exc
    return loaded


def _extract_dss_objects(reader) -> tuple[list, list, list]:
    from asn1crypto import crl as asn1_crl
    from asn1crypto import ocsp as asn1_ocsp
    from asn1crypto import x509 as asn1_x509
    certs: list = []
    crls: list = []
    ocsps: list = []
    dss_entry = reader.root.get("/DSS")
    if dss_entry is None:
        return certs, crls, ocsps
    try:
        dss_obj = dss_entry.get_object() if hasattr(dss_entry, "get_object") else dss_entry
        if not hasattr(dss_obj, "get"):
            return certs, crls, ocsps
    except Exception:
        return certs, crls, ocsps

    def _stream_bytes(item) -> bytes | None:
        try:
            obj = item.get_object() if hasattr(item, "get_object") else item
            if hasattr(obj, "data"):
                return bytes(obj.data)
            if isinstance(obj, (bytes, bytearray)):
                return bytes(obj)
        except Exception:
            return None
        return None

    for key, loader, bucket in (
        ("/Certs", asn1_x509.Certificate.load, certs),
        ("/CRLs", asn1_crl.CertificateList.load, crls),
        ("/OCSPs", asn1_ocsp.OCSPResponse.load, ocsps),
    ):
        raw_arr = dss_obj.get(key)
        try:
            arr = raw_arr.get_object() if hasattr(raw_arr, "get_object") else (raw_arr or ())
        except Exception:
            continue
        for item in arr:
            raw = _stream_bytes(item)
            if not raw:
                continue
            try:
                bucket.append(loader(raw))
            except Exception:
                continue
    return certs, crls, ocsps


def _check_direct_crls(signer_cert, issuer_candidates, crls) -> str | None:
    if not crls or not issuer_candidates:
        return None
    from cryptography import x509 as crypto_x509
    try:
        signer_x = crypto_x509.load_der_x509_certificate(signer_cert.dump())
    except Exception:
        return None
    issuers_x = []
    for cand in issuer_candidates:
        try:
            issuers_x.append(crypto_x509.load_der_x509_certificate(cand.dump()))
        except Exception:
            continue
    if not issuers_x:
        return None
    checked_good = False
    for crl_asn1 in crls:
        try:
            crl_x = crypto_x509.load_der_x509_crl(crl_asn1.dump())
        except Exception:
            continue
        if crl_x.issuer != signer_x.issuer:
            continue
        verified_issuer = False
        for cand_x in issuers_x:
            if cand_x.subject != crl_x.issuer:
                continue
            try:
                if crl_x.is_signature_valid(cand_x.public_key()):
                    verified_issuer = True
                    break
            except Exception:
                continue
        if not verified_issuer:
            continue
        try:
            if crl_x.get_revoked_certificate_by_serial_number(signer_x.serial_number) is not None:
                return "revoked"
            checked_good = True
        except Exception:
            continue
    return "checked_good" if checked_good else None


def verify_signatures(source, roots=(), crls=()):
    from pyhanko.keys import load_certs_from_pemder
    from pyhanko.pdf_utils.reader import PdfFileReader
    from pyhanko.sign.validation import validate_pdf_signature
    from pyhanko_certvalidator import ValidationContext
    certificates = list(load_certs_from_pemder([str(p) for p in roots])) if roots else []
    local_crls = _load_crls_from_paths(crls) if crls else []
    result = []
    with open(source, "rb") as stream:
        reader = PdfFileReader(stream)
        if reader.encrypted:
            raise ValueError("Doğrulama için parolasız bir PDF seçin.")
        ltv_dss_present, dss_summary = _inspect_dss(reader)
        dss_certs, dss_crls, dss_ocsps = _extract_dss_objects(reader)
        all_crls = [*local_crls, *dss_crls]
        for signature in reader.embedded_signatures:
            context = ValidationContext(
                trust_roots=certificates,
                other_certs=dss_certs or None,
                crls=all_crls or None,
                ocsps=dss_ocsps or None,
                allow_fetching=False,
                revocation_mode="soft-fail",
            )
            status = validate_pdf_signature(signature, context)
            cert = signature.signer_cert
            subfilter = str(signature.sig_object.get("/SubFilter", ""))
            ts = getattr(status, "timestamp_validity", None)
            has_timestamp = ts is not None
            ts_dt = getattr(ts, "timestamp", None) if ts is not None else None
            timestamp_time = (
                ts_dt.isoformat() if ts_dt is not None and hasattr(ts_dt, "isoformat")
                else (str(ts_dt) if ts_dt else "")
            )
            timestamp_trusted = bool(getattr(ts, "trusted", False)) if has_timestamp else None
            docmdp_ok = getattr(status, "docmdp_ok", None)

            revoked = bool(getattr(status, "revoked", False))
            issuer_candidates = [
                *certificates,
                *dss_certs,
                *list(getattr(signature, "other_embedded_certs", ()) or ()),
            ]
            direct_crl = _check_direct_crls(cert, issuer_candidates, all_crls)
            if revoked or direct_crl == "revoked":
                revoked = True
                revocation_status = "revoked"
            elif direct_crl == "checked_good" or (bool(dss_ocsps) and bool(status.trusted)):
                revocation_status = "checked_good"
            else:
                revocation_status = "not_checked_offline"

            effective_trusted = bool(status.trusted) and not revoked
            if revoked:
                trust_status = "revoked"
            elif effective_trusted:
                trust_status = "trusted"
            elif not certificates:
                trust_status = "unverifiable_no_roots"
            else:
                trust_status = "untrusted"

            mod_str = str(status.modification_level)
            if not status.intact:
                modification_status = "tampered"
            elif docmdp_ok is False or mod_str == "ModificationLevel.OTHER":
                modification_status = "disallowed_changes"
            elif mod_str != "ModificationLevel.NONE":
                modification_status = "allowed_changes"
            else:
                modification_status = "none"

            result.append(SignatureReport(
                signature.field_name, cert.subject.human_friendly,
                cert.sha256.hex().upper(), bool(status.intact), bool(status.valid),
                effective_trusted, str(status.coverage),
                mod_str, status.pretty_print_details(),
                subfilter=subfilter,
                has_timestamp=has_timestamp,
                timestamp_time=timestamp_time,
                ltv_dss_present=ltv_dss_present,
                dss_summary=dss_summary,
                docmdp_ok=docmdp_ok,
                revoked=revoked,
                revocation_status=revocation_status,
                trust_status=trust_status,
                timestamp_trusted=timestamp_trusted,
                modification_status=modification_status,
            ))
    return result


def export_signature_report(
    source: str,
    reports: list[SignatureReport],
    output_path: str,
    fmt: str = "json",
) -> Path:
    """Export signature verification and LTV/DSS inspection results to JSON or plain text."""
    fmt = fmt.lower().strip()
    if fmt not in {"json", "txt"}:
        raise ValueError("Rapor biçimi 'json' veya 'txt' olmalıdır.")
    target = Path(output_path).expanduser().resolve()
    if not target.parent.is_dir():
        raise FileNotFoundError("Hedef klasör bulunamadı.")

    if fmt == "json":
        payload = {
            "source": Path(source).name,
            "signature_count": len(reports),
            "signatures": [r.to_dict() for r in reports],
        }
        content = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    else:
        lines = [
            f"Quantoria PDF Studio — Dijital İmza ve LTV Raporu ({Path(source).name})",
            f"Toplam İmza: {len(reports)}",
            "",
        ]
        if not reports:
            lines.append("Belgede dijital imza bulunamadı.")
        for idx, r in enumerate(reports, start=1):
            ts_str = "Var" if r.has_timestamp else "Yok"
            if r.timestamp_time:
                ts_str += f" ({r.timestamp_time})"
            lines.extend([
                f"--- İmza #{idx}: {r.field} ---",
                f"Sertifika: {r.subject}",
                f"SHA-256: {r.fingerprint}",
                f"SubFilter: {r.subfilter or '-'}",
                f"Belge bütünlüğü: {r.intact}",
                f"Kriptografik imza: {r.valid}",
                f"Seçilen köklere güven: {r.trusted}",
                f"Güven durumu: {r.trust_status}",
                f"İptal durumu (OCSP/CRL): {r.revocation_status}",
                f"Zaman Damgası (RFC 3161): {ts_str}",
                f"Zaman damgası güveni: {r.timestamp_trusted}",
                f"LTV / DSS: {r.dss_summary or ('Mevcut' if r.ltv_dss_present else 'Yok')}",
                f"DocMDP: {r.docmdp_ok}",
                f"İmza sonrası değişiklik: {r.modification_status}",
                f"Kapsama: {r.coverage}",
                f"Değişiklik: {r.modification}",
                "",
                r.details,
                "",
            ])
        content = "\n".join(lines)

    tmp: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            prefix=".quantoria-sigreport-",
            dir=target.parent,
            delete=False,
        ) as handle:
            tmp = Path(handle.name)
            handle.write(content)
        os.replace(tmp, target)
        return target
    finally:
        if tmp is not None and tmp.exists():
            tmp.unlink(missing_ok=True)


def sign_certificate(source, output, pfx, passphrase="", reason=""):
    from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter
    from pyhanko.pdf_utils.reader import PdfFileReader
    from pyhanko.sign import signers
    from pyhanko.sign.validation import validate_pdf_signature
    from pyhanko_certvalidator import ValidationContext
    source, output = Path(source).resolve(strict=True), Path(output).resolve()
    if source == output or (output.exists() and source.samefile(output)):
        raise ValueError("Kaynak PDF üzerine yazılamaz.")
    if output.exists():
        raise FileExistsError("Yeni bir çıktı dosyası seçin.")
    fingerprint = source.stat()
    signer = signers.SimpleSigner.load_pkcs12(
        str(pfx), passphrase=passphrase.encode("utf-8") if passphrase else None)
    if signer is None:
        raise ValueError("Sertifika açılamadı; dosyayı ve parolayı kontrol edin.")
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=output.parent, suffix=".pdf",
                                         prefix=".quantoria-sign-", delete=False) as target:
            temporary = Path(target.name)
            with source.open("rb") as stream:
                writer = IncrementalPdfFileWriter(stream)
                if writer.prev.encrypted:
                    raise ValueError("İmzalamak için parolasız bir PDF seçin.")
                metadata = signers.PdfSignatureMetadata(
                    field_name="QuantoriaSignature_" + uuid.uuid4().hex,
                    md_algorithm="sha256", reason=reason.strip()[:500] or None)
                signers.PdfSigner(metadata, signer=signer).sign_pdf(writer, output=target)
        # Verify cryptography with the selected certificate as an explicit root
        # only for this internal integrity check; this does not establish public trust.
        with temporary.open("rb") as stream:
            signature = PdfFileReader(stream).embedded_signatures[-1]
            status = validate_pdf_signature(signature, ValidationContext(
                trust_roots=[signer.signing_cert], allow_fetching=False,
                revocation_mode="soft-fail"))
            if not status.intact or not status.valid:
                raise ValueError("Oluşturulan imza bütünlüğü doğrulanamadı.")
        current = source.stat()
        if (fingerprint.st_size, fingerprint.st_mtime_ns) != (current.st_size, current.st_mtime_ns):
            raise ValueError("Kaynak belge işlem sırasında değişti.")
        from export_formats import _publish
        _publish([temporary], [output], False)
        return output
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)


def inspect_signed_status(path: str | Path, password: str | None = None) -> dict:
    """Fast signed-PDF detector and integrity summary (near-zero cost on unsigned PDFs)."""
    p = Path(path)
    if not p.is_file():
        return {"is_signed": False, "count": 0, "all_intact": True, "any_modified": False, "all_trusted": False, "summary": "", "reports": []}
    has_sig_field = False
    try:
        import fitz
        with fitz.open(str(p)) as doc:
            if doc.needs_pass and not doc.authenticate(password or ""):
                return {"is_signed": False, "count": 0, "all_intact": True, "any_modified": False, "all_trusted": False, "summary": "", "reports": []}
            for page in doc:
                for w in (page.widgets() or []):
                    if getattr(w, "field_type", None) == fitz.PDF_WIDGET_TYPE_SIGNATURE:
                        vkey = doc.xref_get_key(w.xref, "V")
                        if vkey and vkey[0] != "null":
                            has_sig_field = True
                            break
                if has_sig_field:
                    break
            if not has_sig_field:
                # Also check AcroForm /Fields in case signature widget is not bound to a page
                cat = doc.pdf_catalog()
                af = doc.xref_get_key(cat, "AcroForm")
                if af and af[0] != "null":
                    txt = doc.xref_object(cat, compressed=False)
                    if "/SigFlags" in txt or "/ByteRange" in txt:
                        has_sig_field = True
    except Exception:
        return {"is_signed": False, "count": 0, "all_intact": True, "any_modified": False, "all_trusted": False, "summary": "", "reports": []}
    if not has_sig_field:
        return {"is_signed": False, "count": 0, "all_intact": True, "any_modified": False, "all_trusted": False, "summary": "", "reports": []}
    try:
        reports = verify_signatures(str(p))
    except Exception as exc:
        return {
            "is_signed": True,
            "count": 0,
            "all_intact": False,
            "any_modified": True,
            "all_trusted": False,
            "summary": f"İmza doğrulaması tamamlanamadı: {exc}",
            "reports": [],
        }
    if not reports:
        return {"is_signed": False, "count": 0, "all_intact": True, "any_modified": False, "all_trusted": False, "summary": "", "reports": []}
    all_intact = all(r.intact and r.valid for r in reports)
    any_modified = any(
        (not r.intact) or (not r.valid) or r.modification_status in {"disallowed", "modified", "unknown"}
        for r in reports
    )
    all_trusted = all(r.trusted for r in reports)
    if not all_intact or any_modified:
        summary = "İmzalı belge sonradan değiştirilmiş — dijital imza geçersiz!"
    else:
        trust_note = "güvenilir kök" if all_trusted else "kök sertifika çevrimdışı doğrulanamadı"
        summary = f"Dijital imza mevcut ({len(reports)} imza) — bütünlük sağlam ({trust_note}); belge değiştirilirse imza geçersiz olur."
    return {
        "is_signed": True,
        "count": len(reports),
        "all_intact": all_intact,
        "any_modified": any_modified,
        "all_trusted": all_trusted,
        "summary": summary,
        "reports": [r.to_dict() for r in reports],
    }
