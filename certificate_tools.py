"""Offline certificate signing and verification using pyHanko."""
from dataclasses import dataclass
import json
import os
from pathlib import Path
import tempfile
import uuid

from pyhanko.keys import load_certs_from_pemder
from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter
from pyhanko.pdf_utils.reader import PdfFileReader
from pyhanko.sign import signers
from pyhanko.sign.validation import validate_pdf_signature
from pyhanko_certvalidator import ValidationContext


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

    def to_dict(self) -> dict:
        return {
            "field": self.field,
            "subject": self.subject,
            "fingerprint": self.fingerprint,
            "intact": self.intact,
            "valid": self.valid,
            "trusted": self.trusted,
            "coverage": self.coverage,
            "modification": self.modification,
            "subfilter": self.subfilter,
            "has_timestamp": self.has_timestamp,
            "timestamp_time": self.timestamp_time,
            "ltv_dss_present": self.ltv_dss_present,
            "dss_summary": self.dss_summary,
            "docmdp_ok": self.docmdp_ok,
            "details": self.details,
        }


def _inspect_dss(reader: PdfFileReader) -> tuple[bool, str]:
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


def verify_signatures(source, roots=()):
    certificates = list(load_certs_from_pemder([str(p) for p in roots])) if roots else []
    result = []
    with open(source, "rb") as stream:
        reader = PdfFileReader(stream)
        if reader.encrypted:
            raise ValueError("Doğrulama için parolasız bir PDF seçin.")
        ltv_dss_present, dss_summary = _inspect_dss(reader)
        for signature in reader.embedded_signatures:
            context = ValidationContext(trust_roots=certificates, allow_fetching=False,
                                        revocation_mode="soft-fail")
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
            docmdp_ok = getattr(status, "docmdp_ok", None)
            result.append(SignatureReport(
                signature.field_name, cert.subject.human_friendly,
                cert.sha256.hex().upper(), bool(status.intact), bool(status.valid),
                bool(status.trusted), str(status.coverage),
                str(status.modification_level), status.pretty_print_details(),
                subfilter=subfilter,
                has_timestamp=has_timestamp,
                timestamp_time=timestamp_time,
                ltv_dss_present=ltv_dss_present,
                dss_summary=dss_summary,
                docmdp_ok=docmdp_ok,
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
                f"Zaman Damgası (RFC 3161): {ts_str}",
                f"LTV / DSS: {r.dss_summary or ('Mevcut' if r.ltv_dss_present else 'Yok')}",
                f"DocMDP: {r.docmdp_ok}",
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
