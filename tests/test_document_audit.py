import hashlib
import json
from pathlib import Path

import fitz
import pytest

from document_audit import (AuditReport, audit_document, audit_steps, export_audit,
                            valid_tckn, valid_tr_iban)


def make_pdf(path, text="PUBLIC DOCUMENT"):
    with fitz.open() as doc:
        page = doc.new_page()
        if text:
            page.insert_text((50, 70), text)
        doc.save(path)
    return str(path)


def test_checksum_validation():
    assert valid_tckn("10000000146")
    assert not valid_tckn("10000000147")
    assert not valid_tckn("00000000000")
    assert valid_tr_iban("TR33 0006 1005 1978 6457 8413 26")
    assert not valid_tr_iban("TR33 0006 1005 1978 6457 8413 27")


def test_sensitive_candidates_masked_export_and_original_untouched(tmp_path):
    source = make_pdf(tmp_path / "input.pdf",
                      "private@example.com 10000000146\nTR33 0006 1005 1978 6457 8413 26")
    before = hashlib.sha256(Path(source).read_bytes()).digest()
    report = audit_document(source)
    assert {f.code for f in report.findings} >= {"email", "tckn", "iban"}
    assert all(f.page == 1 for f in report.findings if f.code in {"email", "tckn", "iban"})
    target = tmp_path / "report.json"
    export_audit(report, str(target), source=source)
    content = target.read_text(encoding="utf-8")
    assert "private@example.com" not in content
    assert "10000000146" not in content
    assert "6457 8413" not in content
    assert json.loads(content)["scanned_pages"] == 1
    assert hashlib.sha256(Path(source).read_bytes()).digest() == before


def test_inventory_and_pending_redactions(tmp_path):
    source = tmp_path / "inventory.pdf"
    with fitz.open() as doc:
        page = doc.new_page()
        page.insert_text((50, 70), "KEEP PRIVATE")
        doc.set_metadata({"author": "Secret Person"})
        doc.embfile_add("secret.txt", b"Secret attachment")
        page.add_text_annot((100, 100), "Secret comment")
        page.add_redact_annot(fitz.Rect(40, 50, 180, 80))
        widget = fitz.Widget()
        widget.field_name = "customer"
        widget.field_type = fitz.PDF_WIDGET_TYPE_TEXT
        widget.field_value = "Secret field value"
        widget.rect = fitz.Rect(50, 150, 200, 170)
        page.add_widget(widget)
        page.insert_link({"kind": fitz.LINK_URI, "from": fitz.Rect(50, 200, 200, 220),
                          "uri": "https://example.com/private"})
        doc.new_page()
        doc.save(source)
    report = audit_document(str(source))
    codes = {f.code for f in report.findings}
    assert codes >= {"metadata", "attachments", "annotations", "pending_redaction",
                     "form_values", "external_link", "no_text"}
    assert next(f for f in report.findings if f.code == "no_text").page == 2
    assert "Secret" not in str(report)
    assert next(f for f in report.findings if f.code == "pending_redaction").severity == "high"
    with fitz.open(source) as doc:
        assert "KEEP PRIVATE" in doc[0].get_text()


def test_invalid_checksum_not_flagged(tmp_path):
    source = make_pdf(tmp_path / "invalid.pdf",
                      "10000000147 TR33 0006 1005 1978 6457 8413 27")
    assert not {"tckn", "iban"} & {f.code for f in audit_document(source).findings}


def test_password_and_no_password_disclosure(tmp_path):
    source = tmp_path / "locked.pdf"
    with fitz.open() as doc:
        page = doc.new_page()
        page.insert_text((50, 70), "PUBLIC")
        doc.save(source, encryption=fitz.PDF_ENCRYPT_AES_256,
                 owner_pw="owner", user_pw="secret-password")
    with pytest.raises(ValueError, match="parolası"):
        audit_document(str(source))
    report = audit_document(str(source), "secret-password")
    assert report.pages == 1
    assert "secret-password" not in str(report)


def test_limit_and_cancel(tmp_path):
    source = make_pdf(tmp_path / "limited.pdf", "private@example.com 10000000146")
    report = audit_document(source, max_findings=1)
    assert report.truncated
    assert len(report.findings) == 1
    steps = audit_steps(source)
    assert next(steps)["page"] == 0
    steps.close()
    # Generator cancellation releases the file handle on Windows.
    renamed = Path(source).with_name("renamed.pdf")
    Path(source).rename(renamed)
    assert renamed.exists()


def test_export_never_overwrites_source(tmp_path):
    source = make_pdf(tmp_path / "source.pdf")
    report = audit_document(source)
    original = Path(source).read_bytes()
    with pytest.raises(ValueError):
        export_audit(report, source, source=source)
    assert Path(source).read_bytes() == original


def test_scan_rejects_external_changes(tmp_path):
    source = make_pdf(tmp_path / "changed.pdf")
    steps = audit_steps(source)
    next(steps)
    next(steps)
    with open(source, "ab") as handle:
        handle.write(b"\n")
    with pytest.raises(ValueError, match="değişti"):
        next(steps)
