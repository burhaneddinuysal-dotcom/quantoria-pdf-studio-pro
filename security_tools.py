"""Granular AES-256 PDF security, permission controls, and password removal."""
from __future__ import annotations

import os
from pathlib import Path
import secrets
import tempfile

import fitz

from pro_tools import _document


def inspect_security(source: str, password: str | None = None) -> dict:
    """Return encryption status and active PDF permission flags."""
    doc = fitz.open(source)
    try:
        was_encrypted = bool(doc.is_encrypted)
        needs_pw = bool(doc.needs_pass)
        if needs_pw and not doc.authenticate(password or ""):
            raise ValueError("PDF parolası eksik veya yanlış.")
        meta_enc = bool((doc.metadata or {}).get("encryption"))
        perms = int(doc.permissions)
        return {
            "encrypted": bool(was_encrypted or needs_pw or meta_enc),
            "needs_password": needs_pw,
            "permissions": {
                "print": bool(perms & fitz.PDF_PERM_PRINT),
                "print_hq": bool(perms & fitz.PDF_PERM_PRINT_HQ),
                "copy": bool(perms & fitz.PDF_PERM_COPY),
                "modify": bool(perms & fitz.PDF_PERM_MODIFY),
                "annotate": bool(perms & fitz.PDF_PERM_ANNOTATE),
                "form": bool(perms & fitz.PDF_PERM_FORM),
                "accessibility": bool(perms & fitz.PDF_PERM_ACCESSIBILITY),
            },
        }
    finally:
        doc.close()


def encrypt_with_permissions(
    source: str,
    output: str,
    *,
    user_password: str = "",
    owner_password: str = "",
    allow_print: str = "high",
    allow_copy: bool = True,
    allow_modify: bool = True,
    allow_annotate: bool = True,
    allow_accessibility: bool = True,
    flatten_forms: bool = False,
    source_password: str | None = None,
) -> Path:
    """Create an AES-256 encrypted PDF with granular user/owner passwords and permission flags."""
    if not user_password and not owner_password:
        raise ValueError("En az bir açılış veya sahip parolası girin.")
    if allow_print not in {"none", "low", "high"}:
        raise ValueError("Yazdırma izni 'none', 'low' veya 'high' olmalıdır.")

    src_path = Path(source).expanduser().resolve()
    dst_path = Path(output).expanduser().resolve()
    if src_path == dst_path or (dst_path.exists() and dst_path.samefile(src_path)):
        raise ValueError("Kaynak PDF üzerine yazmayın. Farklı bir çıktı adı seçin.")
    if dst_path.suffix.lower() != ".pdf":
        raise ValueError("Çıktı uzantısı .pdf olmalıdır.")
    if not dst_path.parent.is_dir():
        raise FileNotFoundError("Hedef klasör bulunamadı.")

    perms = 0
    if allow_print == "low":
        perms |= fitz.PDF_PERM_PRINT
    elif allow_print == "high":
        perms |= fitz.PDF_PERM_PRINT | fitz.PDF_PERM_PRINT_HQ
    if allow_copy:
        perms |= fitz.PDF_PERM_COPY
    if allow_modify:
        perms |= fitz.PDF_PERM_MODIFY | fitz.PDF_PERM_ASSEMBLE
    if allow_annotate:
        perms |= fitz.PDF_PERM_ANNOTATE | fitz.PDF_PERM_FORM
    if allow_accessibility:
        perms |= fitz.PDF_PERM_ACCESSIBILITY

    # If restrictions are requested without an owner password, use an independent
    # random owner password so the user password does not silently bypass permissions.
    if owner_password and user_password and owner_password == user_password and (allow_print != "high" or not all((allow_copy, allow_modify, allow_annotate, allow_accessibility))):
        raise ValueError("Kısıtlamalar için kullanıcı ve sahip parolaları farklı olmalıdır.")
    effective_owner = owner_password if owner_password else secrets.token_urlsafe(24)

    doc = _document(str(src_path), source_password)
    tmp: Path | None = None
    try:
        if flatten_forms:
            doc.bake(annots=False, widgets=True)
        with tempfile.NamedTemporaryFile(
            prefix=".quantoria-sec-", suffix=".pdf", dir=dst_path.parent, delete=False
        ) as handle:
            tmp = Path(handle.name)
        doc.save(
            str(tmp),
            garbage=4,
            deflate=True,
            encryption=fitz.PDF_ENCRYPT_AES_256,
            user_pw=user_password or None,
            owner_pw=effective_owner,
            permissions=perms,
        )
        os.replace(tmp, dst_path)
        return dst_path
    finally:
        doc.close()
        if tmp is not None and tmp.exists():
            tmp.unlink(missing_ok=True)


def remove_security(source: str, output: str, password: str) -> Path:
    """Save an unencrypted PDF copy after authenticating with the document password."""
    src_path = Path(source).expanduser().resolve()
    dst_path = Path(output).expanduser().resolve()
    if src_path == dst_path or (dst_path.exists() and dst_path.samefile(src_path)):
        raise ValueError("Kaynak PDF üzerine yazmayın. Farklı bir çıktı adı seçin.")
    if dst_path.suffix.lower() != ".pdf":
        raise ValueError("Çıktı uzantısı .pdf olmalıdır.")
    if not dst_path.parent.is_dir():
        raise FileNotFoundError("Hedef klasör bulunamadı.")

    doc = fitz.open(str(src_path))
    tmp: Path | None = None
    try:
        # PyMuPDF authenticates owner passwords with bit 4; bit 2 is user-only.
        encrypted = bool(doc.needs_pass or doc.is_encrypted or doc.xref_get_key(-1, "Encrypt")[0] != "null")
        if encrypted:
            auth = doc.authenticate(password or "")
            if not password or not (auth & 4):
                raise ValueError("Şifrelemeyi kaldırmak için geçerli sahip parolası gerekir.")
        with tempfile.NamedTemporaryFile(
            prefix=".quantoria-unsec-", suffix=".pdf", dir=dst_path.parent, delete=False
        ) as handle:
            tmp = Path(handle.name)
        doc.save(str(tmp), garbage=4, deflate=True, encryption=fitz.PDF_ENCRYPT_NONE)
        os.replace(tmp, dst_path)
        return dst_path
    finally:
        doc.close()
        if tmp is not None and tmp.exists():
            tmp.unlink(missing_ok=True)
