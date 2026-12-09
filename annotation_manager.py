"""Annotation inspector, editor, summary exporter, and PDF embedded-attachment manager."""
from __future__ import annotations

import csv
import os
from pathlib import Path
import tempfile

import fitz

from pro_tools import _document, _write


_ANNOT_LABELS = {
    fitz.PDF_ANNOT_TEXT: "Yapışkan Not",
    fitz.PDF_ANNOT_FREE_TEXT: "Metin Kutusu",
    fitz.PDF_ANNOT_LINE: "Çizgi / Ölçüm",
    fitz.PDF_ANNOT_SQUARE: "Dikdörtgen",
    fitz.PDF_ANNOT_CIRCLE: "Daire / Elips",
    fitz.PDF_ANNOT_POLYGON: "Çokgen / Alan",
    fitz.PDF_ANNOT_POLY_LINE: "Çoklu Çizgi",
    fitz.PDF_ANNOT_HIGHLIGHT: "Vurgu",
    fitz.PDF_ANNOT_UNDERLINE: "Alt Çizgi",
    fitz.PDF_ANNOT_SQUIGGLY: "Dalgalı Çizgi",
    fitz.PDF_ANNOT_STRIKE_OUT: "Üstü Çizili",
    fitz.PDF_ANNOT_STAMP: "Damga",
    fitz.PDF_ANNOT_INK: "Serbest Kalem",
    fitz.PDF_ANNOT_FILE_ATTACHMENT: "Sayfa Eki",
    fitz.PDF_ANNOT_REDACT: "Bekleyen Karartma",
}


def list_annotations(source: str, password: str | None = None) -> list[dict]:
    """Return all annotations across pages with metadata and bounding rect."""
    doc = _document(source, password)
    try:
        items: list[dict] = []
        for page_idx, page in enumerate(doc):
            for annot in page.annots() or ():
                kind_id = int(annot.type[0]) if annot.type else -1
                kind_name = annot.type[1] if annot.type and len(annot.type) > 1 else "Açıklama"
                info = annot.info or {}
                items.append({
                    "page": page_idx,
                    "xref": int(annot.xref),
                    "type_id": kind_id,
                    "type_label": _ANNOT_LABELS.get(kind_id, kind_name),
                    "author": str(info.get("title") or "").strip(),
                    "content": str(info.get("content") or "").strip(),
                    "subject": str(info.get("subject") or "").strip(),
                    "rect": tuple(round(float(v), 2) for v in annot.rect),
                    "modified": str(info.get("modDate") or "").strip(),
                })
        return items
    finally:
        doc.close()


def update_annotation_text(
    source: str,
    output: str,
    page_index: int,
    xref: int,
    new_content: str,
    password: str | None = None,
) -> Path:
    """Update the text content of an existing annotation by page index and xref."""
    doc = _document(source, password)
    try:
        if not 0 <= page_index < len(doc):
            raise ValueError("Sayfa numarası geçersiz.")
        page = doc[page_index]
        annot = page.load_annot(int(xref))
        if annot is None:
            raise ValueError("Belirtilen açıklama bulunamadı.")
        info = dict(annot.info or {})
        info["content"] = new_content.strip()
        annot.set_info(info)
        annot.update()
        return _write(doc, source, output)
    finally:
        doc.close()


def delete_annotation(
    source: str,
    output: str,
    page_index: int,
    xref: int,
    password: str | None = None,
) -> Path:
    """Delete an annotation from a PDF page by xref."""
    doc = _document(source, password)
    try:
        if not 0 <= page_index < len(doc):
            raise ValueError("Sayfa numarası geçersiz.")
        page = doc[page_index]
        annot = page.load_annot(int(xref))
        if annot is None:
            raise ValueError("Silinecek açıklama bulunamadı.")
        page.delete_annot(annot)
        return _write(doc, source, output)
    finally:
        doc.close()


def export_annotations_summary(
    source: str,
    output_path: str,
    fmt: str = "md",
    password: str | None = None,
) -> Path:
    """Export all annotations in a PDF to Markdown (.md), plain text (.txt), or CSV (.csv)."""
    fmt = fmt.lower().strip()
    if fmt not in {"md", "txt", "csv"}:
        raise ValueError("Biçim 'md', 'txt' veya 'csv' olmalıdır.")
    target = Path(output_path).expanduser().resolve()
    if not target.parent.is_dir():
        raise FileNotFoundError("Hedef klasör bulunamadı.")

    items = list_annotations(source, password=password)
    src_name = Path(source).name

    if fmt == "csv":
        with open(target, "w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.DictWriter(handle, fieldnames=["page", "type", "author", "content", "xref"])
            writer.writeheader()
            for it in items:
                writer.writerow({
                    "page": it["page"] + 1,
                    "type": it["type_label"],
                    "author": it["author"],
                    "content": it["content"],
                    "xref": it["xref"],
                })
    elif fmt == "md":
        lines = [f"# Yorum ve Açıklama Özeti — {src_name}", "", f"Toplam açıklama: {len(items)}", ""]
        for it in items:
            who = f" ({it['author']})" if it["author"] else ""
            body = it["content"] or "_(Metin yok)_"
            lines.append(f"- **Sayfa {it['page'] + 1}** · {it['type_label']}{who}: {body}")
        target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    else:
        lines = [f"Yorum ve Açıklama Özeti — {src_name}", f"Toplam açıklama: {len(items)}", ""]
        for it in items:
            who = f" ({it['author']})" if it["author"] else ""
            body = it["content"] or "(Metin yok)"
            lines.append(f"[Sayfa {it['page'] + 1}] {it['type_label']}{who}: {body}")
        target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target


def list_attachments(source: str, password: str | None = None) -> list[dict]:
    """List all document-level embedded files in a PDF."""
    doc = _document(source, password)
    try:
        items: list[dict] = []
        for name in doc.embfile_names():
            info = doc.embfile_info(name) or {}
            size = int(info.get("size", 0) or 0)
            if not size:
                try:
                    size = len(doc.embfile_get(name))
                except Exception:
                    size = 0
            items.append({
                "name": str(name),
                "filename": str(info.get("filename") or name),
                "size": size,
                "desc": str(info.get("desc") or "").strip(),
            })
        return items
    finally:
        doc.close()


def add_attachment(
    source: str,
    output: str,
    file_path: str,
    desc: str = "",
    password: str | None = None,
) -> Path:
    """Embed a local file as a PDF attachment."""
    src_file = Path(file_path).expanduser().resolve()
    if not src_file.is_file():
        raise FileNotFoundError("Eklenecek dosya bulunamadı.")
    data = src_file.read_bytes()
    doc = _document(source, password)
    try:
        existing = set(doc.embfile_names())
        key = src_file.name
        if key in existing:
            idx = 2
            while f"{src_file.stem}_{idx}{src_file.suffix}" in existing:
                idx += 1
            key = f"{src_file.stem}_{idx}{src_file.suffix}"
        doc.embfile_add(key, data, filename=src_file.name, desc=desc.strip())
        return _write(doc, source, output)
    finally:
        doc.close()


def extract_attachment(
    source: str,
    name: str,
    dest_path: str,
    password: str | None = None,
) -> Path:
    """Extract an embedded attachment by its catalog name to `dest_path`."""
    target = Path(dest_path).expanduser().resolve()
    if not target.parent.is_dir():
        raise FileNotFoundError("Hedef klasör bulunamadı.")
    doc = _document(source, password)
    tmp: Path | None = None
    try:
        if name not in set(doc.embfile_names()):
            raise ValueError(f"Ek dosya bulunamadı: {name}")
        data = doc.embfile_get(name)
        with tempfile.NamedTemporaryFile(
            prefix=".quantoria-att-", dir=target.parent, delete=False
        ) as handle:
            tmp = Path(handle.name)
            handle.write(data)
        os.replace(tmp, target)
        return target
    finally:
        doc.close()
        if tmp is not None and tmp.exists():
            tmp.unlink(missing_ok=True)


def delete_attachment(
    source: str,
    output: str,
    name: str,
    password: str | None = None,
) -> Path:
    """Delete an embedded attachment by its catalog name."""
    doc = _document(source, password)
    try:
        if name not in set(doc.embfile_names()):
            raise ValueError(f"Silinecek ek bulunamadı: {name}")
        doc.embfile_del(name)
        return _write(doc, source, output)
    finally:
        doc.close()
