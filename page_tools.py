"""Sayfa ekleme, çoğaltma, aktarma ve taşıma işlemleri (PyMuPDF tabanlı).

Yer imlerini (TOC), bağlantıları, form alanlarını, açıklamaları ve gömülü ekleri korur.
Kaynak dosyayı doğrudan değiştirmez; geçici hedefe yazıp atomik olarak kaydeder.
"""
from __future__ import annotations

import os
from pathlib import Path
import tempfile

import fitz


def _open(path: str | Path, password: str | None = None):
    doc = fitz.open(str(path))
    if doc.needs_pass and not doc.authenticate(password or ""):
        doc.close()
        raise ValueError("PDF parolası eksik veya hatalı.")
    return doc


def _out(source: str | Path, output: str | Path, other: str | Path | None = None) -> Path:
    out = Path(output).resolve()
    if out.suffix.lower() != ".pdf":
        raise ValueError("Çıktı PDF olmalıdır.")
    if out == Path(source).resolve() or (other and out == Path(other).resolve()):
        raise ValueError("İşlem önce ayrı geçici dosyaya kaydedilmelidir.")
    return out


def _snapshot_embfiles(doc) -> list[tuple[str, bytes, dict]]:
    items: list[tuple[str, bytes, dict]] = []
    try:
        names = list(doc.embfile_names() or [])
    except Exception:
        return items
    for name in names:
        try:
            items.append((name, doc.embfile_get(name), doc.embfile_info(name) or {}))
        except Exception:
            continue
    return items


def _restore_embfiles(doc, items: list[tuple[str, bytes, dict]]) -> None:
    existing = set()
    try:
        existing = set(doc.embfile_names() or [])
    except Exception:
        pass
    for name, data, info in items:
        if name in existing:
            continue
        try:
            doc.embfile_add(
                name,
                data,
                filename=info.get("filename") or name,
                desc=info.get("desc") or "",
            )
        except Exception:
            continue


def _remap_toc(toc: list, old_to_new_first: dict[int, int]) -> tuple[list, int]:
    """Remap 1-based PyMuPDF TOC entries using 0-based old->new page mapping."""
    remapped: list = []
    dropped = 0
    for entry in toc or []:
        if len(entry) < 3:
            continue
        level, title, page_1based = int(entry[0]), entry[1], int(entry[2])
        old_idx = page_1based - 1
        if old_idx not in old_to_new_first:
            dropped += 1
            continue
        new_page = old_to_new_first[old_idx] + 1
        if len(entry) >= 4 and isinstance(entry[3], dict):
            remapped.append([level, title, new_page, dict(entry[3])])
        else:
            remapped.append([level, title, new_page])
    # Clamp level jumps so PyMuPDF set_toc stays valid when a parent entry was dropped.
    normalized: list = []
    prev_lvl = 0
    for item in remapped:
        lvl = max(1, min(item[0], prev_lvl + 1)) if normalized else 1
        item[0] = lvl
        prev_lvl = lvl
        normalized.append(item)
    return normalized, dropped


def _save_fitz_atomic(doc, dest: Path) -> Path:
    tmp: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb", suffix=".pdf", prefix=".quantoria-page-", dir=dest.parent, delete=False
        ) as handle:
            tmp = Path(handle.name)
        doc.save(str(tmp), garbage=4, deflate=True, encryption=fitz.PDF_ENCRYPT_KEEP)
        with open(tmp, "r+b") as rf:
            os.fsync(rf.fileno())
        os.replace(tmp, dest)
        return dest
    finally:
        doc.close()
        if tmp is not None and tmp.exists():
            tmp.unlink(missing_ok=True)


def analyze_page_op_impact(
    path: str | Path,
    removed_pages: list[int],
    password: str | None = None,
) -> dict:
    """Report bookmarks, links, and form fields affected if `removed_pages` (0-based) are removed."""
    removed = {int(i) for i in removed_pages}
    with _open(path, password) as doc:
        toc = doc.get_toc(simple=False) or []
        lost_bookmarks = sum(1 for e in toc if len(e) >= 3 and (int(e[2]) - 1) in removed)
        lost_links = 0
        lost_widgets = 0
        for idx in sorted(removed):
            if 0 <= idx < len(doc):
                p = doc[idx]
                lost_links += len(p.get_links() or [])
                lost_widgets += len(list(p.widgets() or []))
    return {
        "removed_pages": sorted(removed),
        "lost_bookmarks": lost_bookmarks,
        "lost_links": lost_links,
        "lost_form_fields": lost_widgets,
    }


def add_blank_pages(source, position, count, output, password=None):
    """position: eklenecek 0-based ara konum (0..sayfa sayısı)."""
    doc = _open(source, password)
    total = len(doc)
    if not 0 <= position <= total:
        doc.close()
        raise ValueError("Ekleme konumu geçersiz.")
    if not 1 <= count <= 100:
        doc.close()
        raise ValueError("Bir işlemde 1–100 boş sayfa ekleyebilirsiniz.")
    dest = _out(source, output)
    toc = doc.get_toc(simple=False) or []
    embfiles = _snapshot_embfiles(doc)
    ref_idx = min(max(position - 1, 0), total - 1) if total else None
    w = float(doc[ref_idx].rect.width) if ref_idx is not None else 595.0
    h = float(doc[ref_idx].rect.height) if ref_idx is not None else 842.0
    for offset in range(count):
        doc.new_page(pno=position + offset, width=w, height=h)
    mapping = {i: (i + count if i >= position else i) for i in range(total)}
    new_toc, _ = _remap_toc(toc, mapping)
    if toc:
        doc.set_toc(new_toc)
    _restore_embfiles(doc, embfiles)
    return _save_fitz_atomic(doc, dest)


def insert_pdf_pages(source, other, chosen, position, output, password=None, other_password=None):
    base = _open(source, password)
    incoming = _open(other, other_password)
    try:
        total = len(base)
        ids = list(chosen)
        if not 0 <= position <= total:
            raise ValueError("Ekleme konumu geçersiz.")
        if not ids or any(i < 0 or i >= len(incoming) for i in ids):
            raise ValueError("Aktarılacak sayfa aralığı geçersiz.")
        dest = _out(source, output, other)
        toc = base.get_toc(simple=False) or []
        embfiles = _snapshot_embfiles(base)
        for offset, page_num in enumerate(ids):
            base.insert_pdf(
                incoming,
                from_page=page_num,
                to_page=page_num,
                start_at=position + offset,
                links=True,
                annots=True,
                widgets=True,
            )
        mapping = {i: (i + len(ids) if i >= position else i) for i in range(total)}
        new_toc, _ = _remap_toc(toc, mapping)
        if toc:
            base.set_toc(new_toc)
        _restore_embfiles(base, embfiles)
        return _save_fitz_atomic(base, dest)
    except Exception:
        base.close()
        raise
    finally:
        incoming.close()


def duplicate_pages(source, indices, position, output, password=None):
    base = _open(source, password)
    clone = _open(source, password)
    try:
        total = len(base)
        ids = list(indices)
        if not ids or any(i < 0 or i >= total for i in ids):
            raise ValueError("Çoğaltılacak sayfalar geçersiz.")
        if not 0 <= position <= total:
            raise ValueError("Ekleme konumu geçersiz.")
        dest = _out(source, output)
        toc = base.get_toc(simple=False) or []
        embfiles = _snapshot_embfiles(base)
        for offset, idx in enumerate(ids):
            base.insert_pdf(
                clone,
                from_page=idx,
                to_page=idx,
                start_at=position + offset,
                links=True,
                annots=True,
                widgets=True,
            )
        mapping = {i: (i + len(ids) if i >= position else i) for i in range(total)}
        new_toc, _ = _remap_toc(toc, mapping)
        if toc:
            base.set_toc(new_toc)
        _restore_embfiles(base, embfiles)
        return _save_fitz_atomic(base, dest)
    except Exception:
        base.close()
        raise
    finally:
        clone.close()


def move_pages(source, indices, position, output, password=None):
    """position is insertion boundary in the ORIGINAL document."""
    doc = _open(source, password)
    try:
        ids = list(dict.fromkeys(indices))
        total = len(doc)
        if not ids or any(i < 0 or i >= total for i in ids) or not 0 <= position <= total:
            raise ValueError("Sayfa taşıma seçimi geçersiz.")
        remaining = [i for i in range(total) if i not in ids]
        adjusted_position = sum(i < position for i in remaining)
        order = remaining[:adjusted_position] + ids + remaining[adjusted_position:]
        dest = _out(source, output)
        toc = doc.get_toc(simple=False) or []
        embfiles = _snapshot_embfiles(doc)
        doc.select(order)
        mapping = {old_idx: new_idx for new_idx, old_idx in enumerate(order)}
        new_toc, _ = _remap_toc(toc, mapping)
        if toc:
            doc.set_toc(new_toc)
        _restore_embfiles(doc, embfiles)
        return _save_fitz_atomic(doc, dest)
    except Exception:
        doc.close()
        raise


def apply_page_plan(
    source: str,
    output: str,
    plan: list[dict],
    *,
    password: str | None = None,
    external_passwords: dict[str, str] | None = None,
) -> Path:
    """Apply an ordered visual page plan (reorder, rotate, duplicate, delete, insert blank/external)."""
    if not plan:
        raise ValueError("Belgede en az bir sayfa kalmalıdır.")
    base = _open(source, password)
    dest = _out(source, output)
    out_doc = fitz.open()
    ext_docs: dict[str, object] = {}
    try:
        toc = base.get_toc(simple=False) or []
        embfiles = _snapshot_embfiles(base)
        old_to_new_first: dict[int, int] = {}
        for new_idx, item in enumerate(plan):
            kind = item.get("kind")
            rot = int(item.get("rotate", 0)) % 360
            if rot not in (0, 90, 180, 270):
                raise ValueError(f"Desteklenmeyen döndürme açısı: {rot}")
            if kind == "source":
                idx = int(item["page"])
                if not 0 <= idx < len(base):
                    raise ValueError(f"Geçersiz sayfa indeksi: {idx + 1}")
                out_doc.insert_pdf(
                    base, from_page=idx, to_page=idx, links=True, annots=True, widgets=True
                )
                if rot:
                    p = out_doc[new_idx]
                    p.set_rotation((p.rotation + rot) % 360)
                old_to_new_first.setdefault(idx, new_idx)
            elif kind == "blank":
                w = float(item.get("width", 595.28))
                h = float(item.get("height", 841.89))
                if w <= 0 or h <= 0:
                    raise ValueError("Boş sayfa boyutları pozitif olmalıdır.")
                out_doc.new_page(width=w, height=h)
            elif kind == "external":
                ext_path = str(Path(item["path"]).expanduser().resolve())
                if ext_path == str(Path(dest).resolve()):
                    raise ValueError("Çıktı dosyası kaynak olarak kullanılamaz.")
                if ext_path not in ext_docs:
                    pw = (external_passwords or {}).get(ext_path) or (external_passwords or {}).get(str(item["path"]))
                    ext_docs[ext_path] = _open(ext_path, pw)
                ext_doc = ext_docs[ext_path]
                idx = int(item["page"])
                if not 0 <= idx < len(ext_doc):
                    raise ValueError(f"Harici PDF sayfa numarası geçersiz: {idx + 1}")
                out_doc.insert_pdf(
                    ext_doc, from_page=idx, to_page=idx, links=True, annots=True, widgets=True
                )
                if rot:
                    p = out_doc[new_idx]
                    p.set_rotation((p.rotation + rot) % 360)
            else:
                raise ValueError(f"Geçersiz sayfa planı öğesi: {kind}")

        if toc:
            new_toc, _ = _remap_toc(toc, old_to_new_first)
            out_doc.set_toc(new_toc)
        _restore_embfiles(out_doc, embfiles)
        return _save_fitz_atomic(out_doc, dest)
    except Exception:
        out_doc.close()
        raise
    finally:
        base.close()
        for ed in ext_docs.values():
            try:
                ed.close()
            except Exception:
                pass
