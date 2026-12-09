"""Sayfa ekleme, çoğaltma, aktarma ve taşıma işlemleri.

Kaynak dosyayı doğrudan değiştirmez; geçici hedefe yazıp arayüzde doğrulanır.
"""
import os
from pathlib import Path
import tempfile
from pypdf import PdfReader, PdfWriter


def _open(path, password=None):
    r = PdfReader(str(path))
    if r.is_encrypted and (not password or not r.decrypt(password)):
        raise ValueError('PDF parolası eksik veya hatalı.')
    return r


def _out(source, output, other=None):
    out = Path(output).resolve()
    if out.suffix.lower() != '.pdf':
        raise ValueError('Çıktı PDF olmalıdır.')
    if out == Path(source).resolve() or (other and out == Path(other).resolve()):
        raise ValueError('İşlem önce ayrı geçici dosyaya kaydedilmelidir.')
    return out


def _write(writer, dest):
    try:
        with open(dest, 'wb') as f:
            writer.write(f)
    finally:
        writer.close()
    return Path(dest)


def add_blank_pages(source, position, count, output, password=None):
    """position: eklenecek 0-based ara konum (0..sayfa sayısı)."""
    r = _open(source, password)
    if not 0 <= position <= len(r.pages):
        raise ValueError('Ekleme konumu geçersiz.')
    if not 1 <= count <= 100:
        raise ValueError('Bir işlemde 1–100 boş sayfa ekleyebilirsiniz.')
    dest = _out(source, output)
    writer = PdfWriter()
    for i in range(len(r.pages)+1):
        if i == position:
            reference = r.pages[min(max(position-1, 0), len(r.pages)-1)] if len(r.pages) else None
            for _ in range(count):
                if reference:
                    writer.add_blank_page(width=float(reference.mediabox.width), height=float(reference.mediabox.height))
                else:
                    writer.add_blank_page(width=595, height=842)
        if i < len(r.pages):
            writer.add_page(r.pages[i])
    return _write(writer, dest)


def insert_pdf_pages(source, other, chosen, position, output, password=None, other_password=None):
    base = _open(source,password)
    incoming = _open(other,other_password)
    ids = list(chosen)
    if not 0 <= position <= len(base.pages):
        raise ValueError('Ekleme konumu geçersiz.')
    if not ids or any(i < 0 or i >= len(incoming.pages) for i in ids):
        raise ValueError('Aktarılacak sayfa aralığı geçersiz.')
    dest = _out(source,output,other)
    writer = PdfWriter()
    for i in range(len(base.pages)+1):
        if i == position:
            for page_num in ids:
                writer.add_page(incoming.pages[page_num])
        if i < len(base.pages):
            writer.add_page(base.pages[i])
    return _write(writer,dest)


def duplicate_pages(source, indices, position, output, password=None):
    base = _open(source,password)
    ids = list(indices)
    if not ids or any(i < 0 or i >= len(base.pages) for i in ids):
        raise ValueError('Çoğaltılacak sayfalar geçersiz.')
    if not 0 <= position <= len(base.pages):
        raise ValueError('Ekleme konumu geçersiz.')
    dest = _out(source,output)
    writer = PdfWriter()
    for i in range(len(base.pages)+1):
        if i == position:
            for idx in ids:
                writer.add_page(base.pages[idx])
        if i < len(base.pages):
            writer.add_page(base.pages[i])
    return _write(writer,dest)


def move_pages(source, indices, position, output, password=None):
    """position is insertion boundary in the ORIGINAL document."""
    base = _open(source,password)
    ids = list(dict.fromkeys(indices))
    total = len(base.pages)
    if not ids or any(i < 0 or i >= total for i in ids) or not 0 <= position <= total:
        raise ValueError('Sayfa taşıma seçimi geçersiz.')
    remaining = [i for i in range(total) if i not in ids]
    adjusted_position = sum(i < position for i in remaining)
    order = remaining[:adjusted_position] + ids + remaining[adjusted_position:]
    dest = _out(source,output)
    writer = PdfWriter()
    for i in order:
        writer.add_page(base.pages[i])
    return _write(writer,dest)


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
    ext_readers: dict[str, PdfReader] = {}
    writer = PdfWriter()
    tmp: Path | None = None
    try:
        for item in plan:
            kind = item.get("kind")
            rot = int(item.get("rotate", 0)) % 360
            if rot not in (0, 90, 180, 270):
                raise ValueError(f"Desteklenmeyen döndürme açısı: {rot}")
            if kind == "source":
                idx = int(item["page"])
                if not 0 <= idx < len(base.pages):
                    raise ValueError(f"Geçersiz sayfa indeksi: {idx + 1}")
                added = writer.add_page(base.pages[idx])
                if rot:
                    added.rotate(rot)
            elif kind == "blank":
                w = float(item.get("width", 595.28))
                h = float(item.get("height", 841.89))
                if w <= 0 or h <= 0:
                    raise ValueError("Boş sayfa boyutları pozitif olmalıdır.")
                writer.add_blank_page(width=w, height=h)
            elif kind == "external":
                ext_path = str(Path(item["path"]).expanduser().resolve())
                if ext_path == str(Path(dest).resolve()):
                    raise ValueError("Çıktı dosyası kaynak olarak kullanılamaz.")
                if ext_path not in ext_readers:
                    pw = (external_passwords or {}).get(ext_path) or (external_passwords or {}).get(str(item["path"]))
                    ext_readers[ext_path] = _open(ext_path, pw)
                ext_reader = ext_readers[ext_path]
                idx = int(item["page"])
                if not 0 <= idx < len(ext_reader.pages):
                    raise ValueError(f"Harici PDF sayfa numarası geçersiz: {idx + 1}")
                added = writer.add_page(ext_reader.pages[idx])
                if rot:
                    added.rotate(rot)
            else:
                raise ValueError(f"Geçersiz sayfa planı öğesi: {kind}")

        with tempfile.NamedTemporaryFile(
            prefix=".quantoria-plan-", suffix=".pdf", dir=dest.parent, delete=False
        ) as handle:
            tmp = Path(handle.name)
        with open(tmp, "wb") as f:
            writer.write(f)
        os.replace(tmp, dest)
        return dest
    finally:
        writer.close()
        if tmp is not None and tmp.exists():
            tmp.unlink(missing_ok=True)
