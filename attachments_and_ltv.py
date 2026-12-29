"""Embedded PDF attachments manager and PAdES/RFC 3161 signature inspector."""
from __future__ import annotations

from pathlib import Path

from pro_tools import _document, _write


def list_attachments(source: str, password: str | None = None) -> list[dict]:
    """List all embedded files in a PDF with size and description."""
    doc = _document(source, password)
    try:
        items = []
        for name in doc.embfile_names():
            info = doc.embfile_info(name)
            items.append({
                "name": name,
                "filename": info.get("filename", name),
                "size": int(info.get("size", 0)),
                "desc": info.get("desc", ""),
            })
        return items
    finally:
        doc.close()


def extract_attachment(source: str, name: str, output_file: str, password: str | None = None) -> Path:
    """Extract an embedded file from a PDF to disk."""
    doc = _document(source, password)
    try:
        if name not in doc.embfile_names():
            raise ValueError(f"Ek dosya bulunamadı: {name}")
        data = doc.embfile_get(name)
        target = Path(output_file).expanduser().resolve()
        if not target.parent.is_dir():
            raise FileNotFoundError("Hedef klasör bulunamadı.")
        target.write_bytes(data)
        return target
    finally:
        doc.close()


def add_attachment(source: str, output: str, file_to_embed: str, desc: str = "", password: str | None = None) -> Path:
    """Embed a local file into a PDF copy."""
    embed_path = Path(file_to_embed).expanduser().resolve()
    if not embed_path.is_file():
        raise FileNotFoundError("Eklenecek dosya bulunamadı.")
    doc = _document(source, password)
    try:
        name = embed_path.name
        if name in doc.embfile_names():
            raise ValueError(f"Bu adda bir ek zaten mevcut: {name}")
        doc.embfile_add(name, embed_path.read_bytes(), filename=name, desc=desc or name)
        return _write(doc, source, output)
    finally:
        doc.close()


def remove_attachment(source: str, output: str, name: str, password: str | None = None) -> Path:
    """Remove an embedded file from a PDF copy."""
    doc = _document(source, password)
    try:
        if name not in doc.embfile_names():
            raise ValueError(f"Ek dosya bulunamadı: {name}")
        doc.embfile_del(name)
        return _write(doc, source, output)
    finally:
        doc.close()


def inspect_pdf_signatures(
    source: str,
    roots: tuple[str, ...] | list[str] = (),
    crls: tuple[str, ...] | list[str] = (),
) -> list[dict]:
    """Inspect embedded PDF digital signatures, PAdES subfilter, RFC 3161 timestamps, and LTV/DSS status offline."""
    from certificate_tools import verify_signatures

    reports = verify_signatures(source, roots=roots, crls=crls)
    return [
        {
            "field": r.field,
            "signer": r.subject or "Bilinmeyen İmzacı",
            "fingerprint": r.fingerprint,
            "subfilter": r.subfilter,
            "intact": r.intact,
            "valid_crypto": r.valid,
            "trusted": r.trusted,
            "trust_status": r.trust_status,
            "revoked": r.revoked,
            "revocation_status": r.revocation_status,
            "has_timestamp": r.has_timestamp,
            "timestamp_time": r.timestamp_time,
            "timestamp_trusted": r.timestamp_trusted,
            "ltv_dss_present": r.ltv_dss_present,
            "dss_summary": r.dss_summary,
            "docmdp_ok": r.docmdp_ok,
            "modification_status": r.modification_status,
            "coverage": r.coverage,
            "modification": r.modification,
            "summary": r.details,
        }
        for r in reports
    ]
