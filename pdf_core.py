"""Document operations for Quantoria PDF Studio. No GUI dependencies."""
from __future__ import annotations

import os
import re
import tempfile
import unicodedata
from pathlib import Path
from typing import Iterable

from pypdf import PdfReader, PdfWriter


def _check_output(output: str | Path, sources: Iterable[str | Path]) -> Path:
    target = Path(output).expanduser().resolve()
    if target.suffix.lower() != '.pdf':
        raise ValueError('Çıktının uzantısı .pdf olmalıdır.')
    if any(target == Path(p).expanduser().resolve() or (target.exists() and Path(p).exists() and target.samefile(p)) for p in sources):
        raise ValueError('Kaynak dosyanın üzerine yazmak yerine yeni ad seçin.')
    if not target.parent.is_dir():
        raise FileNotFoundError('Hedef klasör bulunamadı.')
    return target


def _save(writer: PdfWriter, target: Path) -> Path:
    """Write to a temp file, then atomically replace the selected output."""
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(mode='wb', suffix='.pdf', prefix='.quantoria-', dir=target.parent, delete=False) as f:
            tmp = Path(f.name)
            writer.write(f)
            f.flush()
            os.fsync(f.fileno())
        probe = PdfReader(str(tmp), strict=True)
        if not probe.is_encrypted and len(probe.pages) == 0:
            raise ValueError('Çıktı PDF boş; mevcut dosya korunmuştur.')
        if hasattr(probe, 'close'):
            probe.close()
        del probe
        os.replace(tmp, target)
        return target
    finally:
        writer.close()
        if tmp and tmp.exists():
            tmp.unlink()


def _read(path: str | Path, password: str | None = None) -> PdfReader:
    reader = PdfReader(str(path))
    if reader.is_encrypted:
        if not password or not reader.decrypt(password):
            raise ValueError('PDF parolası eksik veya hatalı.')
    return reader


def merge(paths: list[str], output: str, passwords: dict[str,str] | None = None) -> Path:
    if len(paths) < 2:
        raise ValueError('En az iki PDF seçin.')
    target = _check_output(output, paths)
    writer = PdfWriter()
    try:
        for p in paths:
            reader = _read(p, (passwords or {}).get(p))
            writer.append(reader)
        return _save(writer, target)
    except Exception:
        writer.close()
        raise


def extract(path: str, page_indices: list[int], output: str, password: str | None = None) -> Path:
    target = _check_output(output, [path])
    reader = _read(path, password)
    indices = list(dict.fromkeys(page_indices))
    if not indices or any(i < 0 or i >= len(reader.pages) for i in indices):
        raise ValueError('Geçerli sayfa numarası seçilmedi.')
    writer = PdfWriter()
    try:
        for i in indices:
            writer.add_page(reader.pages[i])
        return _save(writer, target)
    except Exception:
        writer.close()
        raise


def _open_fitz(path: str, password: str | None):
    import fitz
    doc = fitz.open(str(path))
    if doc.needs_pass and not doc.authenticate(password or ''):
        doc.close()
        raise ValueError('PDF parolası eksik veya hatalı.')
    return doc


def _save_fitz(doc, target: Path) -> Path:
    """Save via PyMuPDF to preserve full object trees (TOC, attachments, forms, annots) atomically."""
    import fitz
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(
            prefix='.quantoria-', suffix='.pdf', dir=target.parent, delete=False
        ) as handle:
            tmp = Path(handle.name)
        doc.save(str(tmp), garbage=4, deflate=True, encryption=fitz.PDF_ENCRYPT_KEEP)
        os.replace(tmp, target)
        return target
    finally:
        if tmp is not None and tmp.exists():
            tmp.unlink(missing_ok=True)


def _snapshot_embfiles(doc) -> list[tuple[str, bytes, dict]]:
    items = []
    for name in list(doc.embfile_names() or ()):
        try:
            items.append((name, doc.embfile_get(name), doc.embfile_info(name) or {}))
        except Exception:
            continue
    return items


def _restore_embfiles(doc, items: list[tuple[str, bytes, dict]]) -> None:
    if not items:
        return
    existing = set(doc.embfile_names() or ())
    for name, payload, info in items:
        if name in existing:
            continue
        kwargs = {}
        if info.get('filename'):
            kwargs['filename'] = info['filename']
        if info.get('desc'):
            kwargs['desc'] = info['desc']
        try:
            doc.embfile_add(name, payload, **kwargs)
        except Exception:
            continue


def delete_pages(path: str, page_indices: list[int], output: str, password: str | None = None) -> Path:
    target = _check_output(output, [path])
    doc = _open_fitz(path, password)
    try:
        remove = set(page_indices)
        if not remove or any(i < 0 or i >= len(doc) for i in remove):
            raise ValueError('Geçerli sayfa numarası seçilmedi.')
        if len(remove) >= len(doc):
            raise ValueError('Belgenin bütün sayfaları silinemez.')
        embfiles = _snapshot_embfiles(doc)
        doc.delete_pages(sorted(remove))
        _restore_embfiles(doc, embfiles)
        return _save_fitz(doc, target)
    finally:
        doc.close()


def rotate(path: str, page_indices: list[int], degrees: int, output: str, password: str | None = None) -> Path:
    if degrees not in (90, 180, 270):
        raise ValueError('Döndürme açısı 90, 180 veya 270 olmalıdır.')
    target = _check_output(output, [path])
    doc = _open_fitz(path, password)
    try:
        indexes = set(page_indices)
        if not indexes or any(i < 0 or i >= len(doc) for i in indexes):
            raise ValueError('Geçerli sayfa numarası seçilmedi.')
        for i in indexes:
            page = doc[i]
            page.set_rotation((page.rotation + degrees) % 360)
        return _save_fitz(doc, target)
    finally:
        doc.close()


def encrypt(path: str, output: str, password: str, source_password: str | None = None) -> Path:
    if not password:
        raise ValueError('Boş parola kullanılamaz.')
    import fitz
    target = _check_output(output, [path])
    doc = _open_fitz(path, source_password)
    tmp: Path | None = None
    try:
        perms = (
            fitz.PDF_PERM_PRINT
            | fitz.PDF_PERM_PRINT_HQ
            | fitz.PDF_PERM_COPY
            | fitz.PDF_PERM_MODIFY
            | fitz.PDF_PERM_ASSEMBLE
            | fitz.PDF_PERM_ANNOTATE
            | fitz.PDF_PERM_FORM
            | fitz.PDF_PERM_ACCESSIBILITY
        )
        with tempfile.NamedTemporaryFile(
            prefix='.quantoria-enc-', suffix='.pdf', dir=target.parent, delete=False
        ) as handle:
            tmp = Path(handle.name)
        doc.save(
            str(tmp),
            garbage=4,
            deflate=True,
            encryption=fitz.PDF_ENCRYPT_AES_256,
            user_pw=password,
            owner_pw=password,
            permissions=perms,
        )
        os.replace(tmp, target)
        return target
    finally:
        doc.close()
        if tmp is not None and tmp.exists():
            tmp.unlink(missing_ok=True)


def metadata(path: str, password: str | None = None) -> dict[str, str]:
    reader = _read(path, password)
    return {str(k).lstrip('/'): str(v) for k, v in (reader.metadata or {}).items()}


def parse_pages(spec: str, count: int) -> list[int]:
    """1-based user input such as '1,3-5,8' -> zero-based unique ordered list."""
    chosen = []
    for part in spec.replace(' ', '').split(','):
        if not part:
            raise ValueError('Sayfa aralığı boş bırakılamaz.')
        if '-' in part:
            a, b = part.split('-', 1)
            if not (a.isdigit() and b.isdigit()):
                raise ValueError('Aralık örneği: 2-5')
            start, end = int(a), int(b)
            if start > end:
                raise ValueError('Sayfa aralığı küçükten büyüğe olmalıdır.')
            chosen.extend(range(start - 1, end))
        else:
            if not part.isdigit():
                raise ValueError('Sayfa seçimi örneği: 1,3-5,8')
            chosen.append(int(part) - 1)
    if any(i < 0 or i >= count for i in chosen):
        raise ValueError(f'Sayfalar 1 ile {count} arasında olmalıdır.')
    return list(dict.fromkeys(chosen))


def reorder(path: str, order: list[int], output: str, password: str | None = None) -> Path:
    """Reorder all pages according to a zero-based permutation while preserving document objects."""
    target = _check_output(output, [path])
    doc = _open_fitz(path, password)
    try:
        if len(order) != len(doc) or set(order) != set(range(len(doc))):
            raise ValueError('Sıralama tüm sayfaları tam bir kez içermelidir.')
        embfiles = _snapshot_embfiles(doc)
        old_toc = doc.get_toc(simple=False)
        remap = {old_idx + 1: new_idx + 1 for new_idx, old_idx in enumerate(order)}
        doc.select(list(order))
        _restore_embfiles(doc, embfiles)
        if old_toc and not doc.get_toc():
            new_toc = []
            for entry in old_toc:
                new_entry = list(entry)
                if len(new_entry) >= 3 and new_entry[2] in remap:
                    new_entry[2] = remap[new_entry[2]]
                new_toc.append(new_entry)
            try:
                doc.set_toc(new_toc)
            except Exception:
                pass
        return _save_fitz(doc, target)
    finally:
        doc.close()


def split_every(path: str, pages_per_file: int, output_folder: str,
                password: str | None = None) -> list[Path]:
    """Split a document into numbered PDFs without replacing existing results."""
    reader = _read(path, password)
    if pages_per_file < 1:
        raise ValueError('Dosya başına sayfa sayısı en az 1 olmalıdır.')
    folder = Path(output_folder).expanduser().resolve()
    if not folder.is_dir():
        raise FileNotFoundError('Hedef klasör bulunamadı.')
    source = Path(path).expanduser().resolve()
    targets = [folder / f'{source.stem}_parca_{i+1:03d}.pdf'
               for i in range((len(reader.pages) + pages_per_file - 1)//pages_per_file)]
    if any(t.exists() for t in targets):
        raise FileExistsError('Hedefte aynı isimli parça dosyaları var; farklı klasör seçin.')
    created = []
    try:
        for part, target in enumerate(targets):
            writer = PdfWriter()
            try:
                start = part * pages_per_file
                for p in reader.pages[start:start + pages_per_file]:
                    writer.add_page(p)
                created.append(_save(writer, _check_output(target, [source])))
            except Exception:
                writer.close()
                raise
    except Exception:
        for f in created:
            f.unlink(missing_ok=True)
        raise
    return created


def add_note(path: str, page_index: int, text: str, output: str,
             x_fraction: float = .15, y_fraction: float = .80,
             password: str | None = None, author: str = "") -> Path:
    """Add a PDF sticky-note annotation while preserving all existing document objects."""
    target = _check_output(output, [path])
    if not text.strip():
        raise ValueError('Not boş olamaz.')
    if not (0 <= x_fraction <= 1 and 0 <= y_fraction <= 1):
        raise ValueError('Not koordinatı 0-1 arasında olmalıdır.')
    doc = _open_fitz(path, password)
    try:
        if not 0 <= page_index < len(doc):
            raise ValueError('Geçersiz sayfa.')
        page = doc[page_index]
        x = page.rect.x0 + page.rect.width * x_fraction
        y = page.rect.y0 + page.rect.height * (1.0 - y_fraction)
        annot = page.add_text_annot((x, y), text.strip())
        from annotation_manager import ensure_annot_nm, pdf_timestamp
        ts = pdf_timestamp()
        info = {"creationDate": ts, "modDate": ts}
        if author:
            info["title"] = author
        annot.set_info(info)
        annot.update()
        ensure_annot_nm(doc, annot.xref)
        # Drop the auto-created /Popup companion so /Annots contains a single /Text note object;
        # standard PDF viewers synthesize popup UI on click from the /Text annotation itself.
        import re as _re
        popup_key = doc.xref_get_key(annot.xref, 'Popup')
        if popup_key[0] == 'xref':
            popup_xref = int(popup_key[1].split()[0])
            doc.xref_set_key(annot.xref, 'Popup', 'null')
            ann_key = doc.xref_get_key(page.xref, 'Annots')
            if ann_key[0] == 'array':
                cleaned = _re.sub(rf'\b{popup_xref}\s+0\s+R\b', '', ann_key[1]).strip()
                doc.xref_set_key(page.xref, 'Annots', cleaned)
        return _save_fitz(doc, target)
    finally:
        doc.close()


# v0.4: additional local document utilities.
def export_text(path: str, output: str, password: str | None = None) -> Path:
    from pypdfium2 import PdfDocument
    target = Path(output).expanduser().resolve()
    if target.suffix.lower() != '.txt':
        raise ValueError('Çıktı .txt olmalıdır.')
    if target.resolve() == Path(path).resolve():
        raise ValueError('Kaynak dosyanın üzerine yazılamaz.')
    pdf = PdfDocument(path, password=password)
    try:
        chunks = []
        for i in range(len(pdf)):
            page = pdf[i]
            try:
                tp = page.get_textpage()
                try:
                    chunks.append(f'--- Sayfa {i+1} ---\n'+tp.get_text_range())
                finally: tp.close()
            finally: page.close()
        target.write_text('\n\n'.join(chunks), encoding='utf-8')
    finally: pdf.close()
    return target


def images_to_pdf(paths: list[str], output: str) -> Path:
    from PIL import Image, ImageOps
    if not paths: raise ValueError('En az bir görsel seçin.')
    target = _check_output(output, paths)
    images=[]
    try:
        for path in paths:
            with Image.open(path) as src:
                image = ImageOps.exif_transpose(src).convert('RGB')
                images.append(image)
        temp = None
        try:
            with tempfile.NamedTemporaryFile(suffix='.pdf', prefix='.quantoria-', dir=target.parent, delete=False) as tmp:
                temp = Path(tmp.name)
            images[0].save(temp, save_all=True, append_images=images[1:], resolution=150)
            os.replace(temp, target)
        finally:
            if temp and temp.exists(): temp.unlink()
        return target
    finally:
        for im in images: im.close()


def pdf_to_images(path: str, folder: str, scale: float = 1.5, password: str | None = None) -> list[Path]:
    import pypdfium2 as pdfium
    dest = Path(folder).expanduser().resolve()
    if not dest.is_dir(): raise FileNotFoundError('Hedef klasör bulunamadı.')
    if not .4 <= scale <= 4: raise ValueError('Ölçek 0.4 ile 4 arasında olmalı.')
    pdf=pdfium.PdfDocument(path, password=password)
    try:
        pdf.init_forms(config=pdfium.raw.FPDF_FORMFILLINFO(version=2, xfa_disabled=True))
    except Exception:
        pass
    outputs=[dest/f'{Path(path).stem}_sayfa_{i+1:03}.png' for i in range(len(pdf))]
    if any(p.exists() for p in outputs):
        pdf.close(); raise FileExistsError('Hedefte aynı adlı PNG dosyaları mevcut.')
    created=[]
    try:
        for i, out in enumerate(outputs):
            pg=pdf[i]
            try:
                bitmap=pg.render(scale=scale)
                try: bitmap.to_pil().save(out, format='PNG')
                finally: bitmap.close()
                created.append(out)
            finally: pg.close()
    except Exception:
        for f in created: f.unlink(missing_ok=True)
        raise
    finally: pdf.close()
    return outputs


def _resolve_unicode_font_path() -> Path | None:
    import sys
    base = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent))
    for cand in (base / 'assets' / 'DejaVuSans.ttf', Path(__file__).resolve().parent / 'assets' / 'DejaVuSans.ttf'):
        if cand.is_file():
            return cand
    return None


def _norm_ws(text: str) -> str:
    return ' '.join(str(text or '').split())


def verify_text_box_output(
    pdf_path: str | Path,
    page_index: int,
    text: str,
    rect: tuple[float, float, float, float],
    *,
    expect_transparent: bool = True,
) -> dict:
    """Independently verify inserted text box visibility & selectability in PyMuPDF + PDFium."""
    import fitz
    import pypdfium2 as pdfium

    clean = _norm_ws(text)
    if not clean:
        raise ValueError('Doğrulanacak metin boş.')
    tokens = [tok for tok in clean.split() if len(tok) >= 2] or [clean[:1]]
    probe_tok = tokens[0]

    with fitz.open(str(pdf_path)) as doc:
        if not 0 <= page_index < len(doc):
            raise ValueError('Doğrulama: geçersiz sayfa indeksi.')
        fitz_text = _norm_ws(doc[page_index].get_text('text'))
        fitz_ok = probe_tok in fitz_text

    pdfium_doc = pdfium.PdfDocument(str(pdf_path))
    try:
        if not 0 <= page_index < len(pdfium_doc):
            raise ValueError('Doğrulama: geçersiz PDFium sayfası.')
        page = pdfium_doc[page_index]
        tp = page.get_textpage()
        try:
            pdfium_text = _norm_ws(tp.get_text_range())
        finally:
            tp.close()
        pdfium_ok = probe_tok in pdfium_text

        scale = 1.5
        bm = page.render(scale=scale)
        try:
            img = bm.to_pil().convert('RGB')
        finally:
            bm.close()
        x0, y0, x1, y1 = rect
        px0 = max(0, int(x0 * scale))
        py0 = max(0, int(y0 * scale))
        px1 = min(img.width, max(px0 + 4, int(x1 * scale)))
        py1 = min(img.height, max(py0 + 4, int(y1 * scale)))
        crop = img.crop((px0, py0, px1, py1))
        pixels = list(crop.get_flattened_data() if hasattr(crop, 'get_flattened_data') else crop.getdata())
        total_px = max(1, len(pixels))
        ink_px = 0
        yellow_cover_px = 0
        for r, g, b in pixels:
            lum = 0.299 * r + 0.587 * g + 0.114 * b
            if lum < 190:
                ink_px += 1
            if r > 245 and g > 235 and 195 <= b <= 230:
                yellow_cover_px += 1
        yellow_ratio = yellow_cover_px / total_px
        has_yellow_box = bool(expect_transparent and yellow_ratio > 0.35)
    finally:
        pdfium_doc.close()

    ok = bool(fitz_ok and pdfium_ok and ink_px > 0 and not has_yellow_box)
    return {
        'ok': ok,
        'probe_token': probe_tok,
        'fitz_text_ok': fitz_ok,
        'pdfium_text_ok': pdfium_ok,
        'ink_pixels': ink_px,
        'yellow_cover_ratio': round(yellow_ratio, 4),
        'has_yellow_box': has_yellow_box,
    }


def _strip_marked_text_box(doc, page, box_id: str) -> int:
    """Remove `/QuantoriaTextBox <</ID (box_id)>> BDC ... EMC` segments from page streams."""
    import re
    pat = re.compile(
        rb'/QuantoriaTextBox\s*<<\s*/ID\s*\(' + re.escape(box_id.encode('ascii', 'ignore')) + rb'\)\s*>>\s*BDC\b.*?\bEMC\s*',
        re.DOTALL,
    )
    removed = 0
    for xref in list(page.get_contents() or []):
        try:
            raw = doc.xref_stream(xref)
        except Exception:
            continue
        if not raw:
            continue
        updated, count = pat.subn(b'', raw)
        if count:
            removed += count
            doc.update_stream(xref, updated)
    return removed


def list_text_boxes(path: str, page_index: int, password: str | None = None) -> list[dict]:
    """List Quantoria-managed text boxes on a page (with rect in visual page coords)."""
    import json
    doc = _open_fitz(path, password)
    try:
        if not 0 <= page_index < len(doc):
            raise ValueError('Geçersiz sayfa.')
        page = doc[page_index]
        results: list[dict] = []
        for annot in (page.annots() or []):
            try:
                info = annot.info or {}
                subj = str(info.get('subject') or '')
                if not subj.startswith('{'):
                    continue
                meta = json.loads(subj)
                if not isinstance(meta, dict) or not meta.get('quantoria_text_box'):
                    continue
                bid = str(meta.get('id') or info.get('id') or '')
                if not bid:
                    continue
                rect_vals = meta.get('rect') or [annot.rect.x0, annot.rect.y0, annot.rect.x1, annot.rect.y1]
                results.append({
                    'id': bid,
                    'xref': int(annot.xref),
                    'text': str(info.get('content') or ''),
                    'rect': tuple(float(v) for v in rect_vals[:4]),
                    'fontsize': float(meta.get('fontsize', 13.0)),
                    'color': tuple(float(c) for c in (meta.get('color') or (0.09, 0.19, 0.37))[:3]),
                    'bg_color': tuple(float(c) for c in meta['bg_color'][:3]) if meta.get('bg_color') else None,
                    'bg_opacity': float(meta.get('bg_opacity', 0.0)),
                    'rotation': int(meta.get('rotation', page.rotation)),
                })
            except Exception:
                continue
        return results
    finally:
        doc.close()


def _insert_text_box_on_page(
    doc,
    page,
    text: str,
    *,
    rect: tuple[float, float, float, float] | None,
    fontsize: float,
    color: tuple[float, float, float],
    bg_color: tuple[float, float, float] | None,
    bg_opacity: float,
    bid: str,
) -> tuple[tuple[float, float, float, float], float]:
    """Insert transparent, font-embedded real PDF text + invisible metadata FreeText marker."""
    import json
    import fitz

    clean_text = text.strip()
    if not clean_text:
        raise ValueError('Metin boş olamaz.')
    pr = page.rect
    w, h = float(pr.width), float(pr.height)
    fs = max(6.0, min(72.0, float(fontsize)))
    if rect is None:
        x0 = min(72.0, max(12.0, w * 0.10))
        y0 = min(72.0, max(12.0, h * 0.12))
        x1 = min(w - 24.0, x0 + min(340.0, max(120.0, w * 0.72)))
        y1 = min(h - 24.0, y0 + 110.0)
    else:
        x0, y0, x1, y1 = (float(v) for v in rect)
        if x1 < x0:
            x0, x1 = x1, x0
        if y1 < y0:
            y0, y1 = y1, y0
    min_w = min(48.0, max(20.0, w - 24.0))
    min_h = min(max(24.0, fs * 1.6), max(20.0, h - 24.0))
    x0 = max(pr.x0 + 4.0, min(x0, pr.x1 - min_w - 4.0))
    y0 = max(pr.y0 + 4.0, min(y0, pr.y1 - min_h - 4.0))
    x1 = max(x0 + min_w, min(x1, pr.x1 - 4.0))
    y1 = max(y0 + min_h, min(y1, pr.y1 - 4.0))

    font_path = _resolve_unicode_font_path()
    fontname = 'QuantoriaSans'
    fontfile = str(font_path) if font_path else None
    if fontfile is not None:
        page.insert_font(fontname=fontname, fontfile=fontfile)
    else:
        try:
            clean_text.encode('latin-1')
        except UnicodeEncodeError as exc:
            raise ValueError('Türkçe karakterler için Unicode yazı tipi (DejaVuSans.ttf) bulunamadı.') from exc
        fontname = 'helv'

    # Measure fit without modifying page content first (expand downward if needed).
    probe_doc = fitz.open()
    used_size = fs
    final_rect = fitz.Rect(x0, y0, x1, y1)
    try:
        probe_page = probe_doc.new_page(width=max(w, 60.0), height=max(h, 60.0))
        if fontfile is not None:
            probe_page.insert_font(fontname=fontname, fontfile=fontfile)
        rc = probe_page.insert_textbox(
            final_rect, clean_text, fontsize=used_size, fontname=fontname, fontfile=fontfile, color=color
        )
        if rc < 0 and final_rect.y1 < pr.y1 - 8.0:
            expanded = fitz.Rect(final_rect.x0, final_rect.y0, final_rect.x1, pr.y1 - 8.0)
            rc2 = probe_page.insert_textbox(
                expanded, clean_text, fontsize=used_size, fontname=fontname, fontfile=fontfile, color=color
            )
            if rc2 >= 0:
                final_rect = fitz.Rect(
                    expanded.x0,
                    expanded.y0,
                    expanded.x1,
                    min(pr.y1 - 8.0, max(y1, expanded.y1 - rc2 + 6.0)),
                )
                rc = rc2
        while rc < 0 and used_size > 7.5:
            used_size = round(used_size - 1.0, 1)
            rc = probe_page.insert_textbox(
                final_rect, clean_text, fontsize=used_size, fontname=fontname, fontfile=fontfile, color=color
            )
        if rc < 0:
            raise ValueError('Metin seçilen kutuya sığmadı; kutuyu büyütün veya metni kısaltın.')
    finally:
        probe_doc.close()

    # Keep the original page content isolated from our appended marked-content stream.
    page.wrap_contents()
    before_xrefs = set(page.get_contents() or [])
    rot = int(page.rotation) % 360
    # Map visual page coordinates to unrotated MediaBox coordinates so 0/90/180/270
    # all place upright text at the exact same visual position in PyMuPDF, PDFium & Chrome.
    insert_rect = (final_rect * page.derotation_matrix).normalize() if rot else final_rect
    if bg_color is not None and float(bg_opacity) > 0.0:
        page.draw_rect(
            insert_rect,
            fill=tuple(float(c) for c in bg_color[:3]),
            fill_opacity=max(0.0, min(1.0, float(bg_opacity))),
            color=None,
            overlay=True,
        )
    rc_real = page.insert_textbox(
        insert_rect,
        clean_text,
        fontsize=used_size,
        fontname=fontname,
        fontfile=fontfile,
        color=color,
        rotate=rot,
        overlay=True,
    )
    if rc_real < 0:
        raise ValueError('Metin sayfaya yerleştirilemedi; kutuyu büyütün veya metni kısaltın.')

    new_xrefs = [x for x in (page.get_contents() or []) if x not in before_xrefs]
    header = f'/QuantoriaTextBox <</ID ({bid})>> BDC\n'.encode('ascii')
    for xref in new_xrefs:
        raw = doc.xref_stream(xref) or b''
        doc.update_stream(xref, header + raw + b'\nEMC\n')

    # Add invisible metadata FreeText annotation for CRUD discovery + ISO/test compatibility.
    # Replace /AP /N with empty `q Q` and set Hidden|NoView flags so no reader paints a yellow box.
    meta = {
        'quantoria_text_box': True,
        'id': bid,
        'rect': [round(final_rect.x0, 2), round(final_rect.y0, 2), round(final_rect.x1, 2), round(final_rect.y1, 2)],
        'fontsize': used_size,
        'color': [round(float(c), 4) for c in color[:3]],
        'bg_color': [round(float(c), 4) for c in bg_color[:3]] if (bg_color and float(bg_opacity) > 0.0) else None,
        'bg_opacity': round(max(0.0, min(1.0, float(bg_opacity))), 3) if bg_color else 0.0,
        'rotation': int(page.rotation),
    }
    annot = page.add_freetext_annot(
        insert_rect,
        clean_text,
        fontsize=used_size,
        text_color=tuple(float(c) for c in color[:3]),
        fill_color=None,
        border_color=None,
    )
    annot.set_info(subject=json.dumps(meta, ensure_ascii=True), content=clean_text, title='QuantoriaTextBox')
    annot.set_flags(fitz.PDF_ANNOT_IS_HIDDEN | fitz.PDF_ANNOT_IS_NO_VIEW)
    annot.update(opacity=0.0)
    # Write stable /NM identifier and ensure /AP /N is an empty stream (never opaque yellow or double-drawn).
    axref = annot.xref
    doc.xref_set_key(axref, 'NM', f'({bid})')
    doc.xref_set_key(axref, 'Contents', fitz.get_pdf_str(clean_text))
    doc.xref_set_key(axref, 'F', str(int(fitz.PDF_ANNOT_IS_HIDDEN | fitz.PDF_ANNOT_IS_NO_VIEW)))
    # Build empty XObject appearance stream
    empty_xref = doc.get_new_xref()
    w_box = max(1.0, float(final_rect.width))
    h_box = max(1.0, float(final_rect.height))
    doc.update_object(
        empty_xref,
        f'<</Type /XObject /Subtype /Form /BBox [0 0 {w_box:.2f} {h_box:.2f}] /Resources <<>> >>',
    )
    doc.update_stream(empty_xref, b'q Q\n')
    doc.xref_set_key(axref, 'AP', f'<</N {empty_xref} 0 R>>')
    return (float(final_rect.x0), float(final_rect.y0), float(final_rect.x1), float(final_rect.y1)), used_size


def add_text_box(
    path: str,
    page_index: int,
    text: str,
    output: str,
    password: str | None = None,
    *,
    rect: tuple[float, float, float, float] | None = None,
    fontsize: float = 13.0,
    color: tuple[float, float, float] = (0.09, 0.19, 0.37),
    bg_color: tuple[float, float, float] | None = None,
    bg_opacity: float = 0.0,
    box_id: str | None = None,
    verify: bool = True,
) -> Path:
    """Insert a transparent, Unicode-font-embedded, independently verified text box on a PDF page."""
    import uuid

    if not (text or '').strip():
        raise ValueError('Metin boş olamaz.')
    target = _check_output(output, [path])
    bid = box_id or f'qtb_{uuid.uuid4().hex[:10]}'
    doc = _open_fitz(path, password)
    created_target = False
    try:
        if not 0 <= page_index < len(doc):
            raise ValueError('Geçersiz sayfa.')
        page = doc[page_index]
        final_rect, _used_size = _insert_text_box_on_page(
            doc,
            page,
            text,
            rect=rect,
            fontsize=fontsize,
            color=color,
            bg_color=bg_color,
            bg_opacity=bg_opacity,
            bid=bid,
        )
        saved = _save_fitz(doc, target)
        created_target = True
    finally:
        doc.close()

    if verify:
        check = verify_text_box_output(
            saved,
            page_index,
            text,
            final_rect,
            expect_transparent=(bg_color is None or float(bg_opacity) <= 0.0),
        )
        if not check['ok']:
            if created_target:
                try:
                    saved.unlink(missing_ok=True)
                except OSError:
                    pass
            raise RuntimeError(
                'Metin çıktısı doğrulanamadı; kaynak dosya korundu. '
                f"(PyMuPDF={check['fitz_text_ok']}, PDFium={check['pdfium_text_ok']}, "
                f"ink={check['ink_pixels']}, yellow={check['yellow_cover_ratio']})"
            )
    return saved


def delete_text_box(path: str, page_index: int, box_id: str, output: str, password: str | None = None) -> Path:
    """Delete a Quantoria-managed text box without altering underlying page content."""
    import json
    target = _check_output(output, [path])
    if not box_id:
        raise ValueError('Silinecek metin kutusu kimliği eksik.')
    doc = _open_fitz(path, password)
    try:
        if not 0 <= page_index < len(doc):
            raise ValueError('Geçersiz sayfa.')
        page = doc[page_index]
        removed_stream = _strip_marked_text_box(doc, page, box_id)
        removed_annot = 0
        for annot in list(page.annots() or []):
            try:
                nm = doc.xref_get_key(annot.xref, 'NM')
                nm_val = nm[1].strip('()') if nm and nm[0] == 'string' else ''
                subj = str((annot.info or {}).get('subject') or '')
                match_subj = False
                if subj.startswith('{'):
                    meta = json.loads(subj)
                    match_subj = isinstance(meta, dict) and meta.get('id') == box_id
                if nm_val == box_id or match_subj:
                    page.delete_annot(annot)
                    removed_annot += 1
            except Exception:
                continue
        if removed_stream == 0 and removed_annot == 0:
            raise ValueError('Belirtilen metin kutusu bu sayfada bulunamadı.')
        return _save_fitz(doc, target)
    finally:
        doc.close()


def update_text_box(
    path: str,
    page_index: int,
    box_id: str,
    output: str,
    *,
    text: str | None = None,
    rect: tuple[float, float, float, float] | None = None,
    fontsize: float | None = None,
    color: tuple[float, float, float] | None = None,
    bg_color: tuple[float, float, float] | None = None,
    bg_opacity: float | None = None,
    password: str | None = None,
    verify: bool = True,
) -> Path:
    """Update text, position, size, or style of an existing Quantoria text box atomically."""
    import json
    target = _check_output(output, [path])
    existing = next((b for b in list_text_boxes(path, page_index, password=password) if b['id'] == box_id), None)
    if existing is None:
        raise ValueError('Düzenlenecek metin kutusu bulunamadı.')
    new_text = existing['text'] if text is None else str(text)
    if not new_text.strip():
        raise ValueError('Metin boş olamaz.')
    new_rect = existing['rect'] if rect is None else rect
    new_fs = existing['fontsize'] if fontsize is None else float(fontsize)
    new_color = existing['color'] if color is None else color
    new_bg = existing['bg_color'] if bg_color is None else bg_color
    new_op = existing['bg_opacity'] if bg_opacity is None else float(bg_opacity)

    doc = _open_fitz(path, password)
    created_target = False
    try:
        if not 0 <= page_index < len(doc):
            raise ValueError('Geçersiz sayfa.')
        page = doc[page_index]
        _strip_marked_text_box(doc, page, box_id)
        for annot in list(page.annots() or []):
            try:
                nm = doc.xref_get_key(annot.xref, 'NM')
                nm_val = nm[1].strip('()') if nm and nm[0] == 'string' else ''
                subj = str((annot.info or {}).get('subject') or '')
                match_subj = False
                if subj.startswith('{'):
                    meta = json.loads(subj)
                    match_subj = isinstance(meta, dict) and meta.get('id') == box_id
                if nm_val == box_id or match_subj:
                    page.delete_annot(annot)
            except Exception:
                continue
        final_rect, _used_size = _insert_text_box_on_page(
            doc,
            page,
            new_text,
            rect=new_rect,
            fontsize=new_fs,
            color=new_color,
            bg_color=new_bg,
            bg_opacity=new_op,
            bid=box_id,
        )
        saved = _save_fitz(doc, target)
        created_target = True
    finally:
        doc.close()

    if verify:
        check = verify_text_box_output(
            saved,
            page_index,
            new_text,
            final_rect,
            expect_transparent=(new_bg is None or float(new_op) <= 0.0),
        )
        if not check['ok']:
            if created_target:
                try:
                    saved.unlink(missing_ok=True)
                except OSError:
                    pass
            raise RuntimeError(
                'Güncellenen metin çıktısı doğrulanamadı; kaynak dosya korundu. '
                f"(PyMuPDF={check['fitz_text_ok']}, PDFium={check['pdfium_text_ok']}, "
                f"ink={check['ink_pixels']}, yellow={check['yellow_cover_ratio']})"
            )
    return saved


def add_watermark(path: str, text: str, output: str, password: str | None = None) -> Path:
    if not (text or '').strip():
        raise ValueError('Filigran metni boş olamaz.')
    return add_watermark_advanced(
        path,
        output,
        text=text.strip()[:90],
        opacity=0.28,
        angle=35.0,
        font_size=44,
        color=(0.75, 0.78, 0.85),
        position='center',
        password=password,
    )


def add_page_numbers(path: str, output: str, password: str | None = None) -> Path:
    import io
    from reportlab.pdfgen import canvas
    reader=_read(path,password); target=_check_output(output,[path]); writer=PdfWriter()
    try:
        for i,source_page in enumerate(reader.pages):
            page = writer.add_page(source_page)
            w,h=float(page.mediabox.width),float(page.mediabox.height)
            buf=io.BytesIO();c=canvas.Canvas(buf,pagesize=(w,h))
            c.setFont('Helvetica',10);c.setFillColorRGB(.25,.3,.4)
            c.drawCentredString(w/2,20,str(i+1));c.save();buf.seek(0)
            page.merge_page(PdfReader(buf).pages[0])
        return _save(writer,target)
    except Exception:
        writer.close();raise


# v0.5: gerçek PDF içerik akışından metin çıkarma (redaction) ve yeni metin yazma.
# Metin akışı ile sayfa düzeni birbirinden bağımsızdır: bu işlem Word gibi reflow yapmaz.
def replace_text_at(path: str, page_index: int, target_rect: tuple[float,float,float,float],
                    new_text: str, output: str, password: str | None = None,
                    font_path: str | None = None) -> Path:
    """Remove all text glyphs intersecting bbox, then insert replacement within the same region.

    The caller must provide a bbox of a *single* word/span. Redaction permanently
    removes matching PDF text content; image and vector art are preserved wherever
    possible (overlapping content should nevertheless be visually reviewed).
    """
    import fitz
    target = _check_output(output, [path])
    doc = fitz.open(path)
    tmp = None
    try:
        if doc.needs_pass and not doc.authenticate(password or ''):
            raise ValueError('PDF parolası eksik veya hatalı.')
        if not 0 <= page_index < len(doc):
            raise ValueError('Sayfa numarası geçersiz.')
        page = doc[page_index]
        box = fitz.Rect(*target_rect)
        if box.is_empty or box.is_infinite or not page.rect.intersects(box):
            raise ValueError('Düzenlenecek metin alanı geçersiz.')
        page_words = page.get_text('words')
        if not any(fitz.Rect(w[:4]).intersects(box) for w in page_words):
            raise ValueError('Seçilen alanda düzenlenebilir metin bulunamadı. OCR gerekebilir.')
        # Preserve table borders/shading and avoid colliding with right-hand neighbors.
        from content_editor import _containing_cell, _find_table_cells, sample_background_color
        _, cell_rects = _find_table_cells(page)
        matched_cell = _containing_cell(box, cell_rects) if cell_rects else None
        if matched_cell is not None:
            inner_cell = fitz.Rect(
                matched_cell.x0 + 1.2,
                matched_cell.y0 + 1.2,
                matched_cell.x1 - 1.2,
                matched_cell.y1 - 1.2,
            )
            if inner_cell.is_empty or inner_cell.width < 4.0 or inner_cell.height < 4.0:
                inner_cell = matched_cell
            clipped_box = box & inner_cell
            redact_box = clipped_box if not clipped_box.is_empty else box
            fill_rgb = sample_background_color(page, redact_box, clip_rect=inner_cell)
            cell_max_x1 = matched_cell.x1 - 2.0
        else:
            redact_box = box
            fill_rgb = sample_background_color(page, box)
            cell_max_x1 = page.rect.x1 - 8.0

        box_cy = (box.y0 + box.y1) / 2.0
        tol_y = max(box.height, 8.0) * 0.75
        right_neighbors = [
            w[0]
            for w in page_words
            if not fitz.Rect(w[:4]).intersects(box)
            and abs(((w[1] + w[3]) / 2.0) - box_cy) <= tol_y
            and w[0] >= box.x1 - 1.0
        ]
        neighbor_max_x1 = (min(right_neighbors) - 2.0) if right_neighbors else (page.rect.x1 - 8.0)
        max_x1 = max(box.x1, min(cell_max_x1, neighbor_max_x1))

        # Redact content, rather than merely painting white over an underlying word.
        page.add_redact_annot(redact_box, fill=fill_rgb, cross_out=False)
        page.apply_redactions(images=0, graphics=0, text=0)
        if new_text:
            # font file should be bundled. A cross-platform fallback is tested below.
            if font_path and Path(font_path).is_file():
                page.insert_font(fontname='QuantoriaUnicode', fontfile=str(font_path))
                fname = 'QuantoriaUnicode'
            else:
                fname = 'helv'
                try:
                    new_text.encode('latin-1')
                except UnicodeEncodeError:
                    raise ValueError('Türkçe karakterler için Unicode yazı tipi dosyası gereklidir.')
            # Expand towards right, clamped to table cell wall and right-hand neighbor word.
            area = fitz.Rect(
                box.x0,
                max(0, box.y0 - 1),
                min(max_x1, max(box.x1 + 20, box.x0 + max(40, len(new_text) * 8))),
                min(page.rect.y1, box.y1 + 5),
            )
            inserted = False
            for size in (max(7.0, min(18.0, box.height * .82)), 12.0, 10.0, 8.0, 7.0, 6.0):
                # one line only; failed attempts do not write anything
                result = page.insert_textbox(area, new_text, fontsize=size, fontname=fname, color=(0, 0, 0), overlay=True)
                if result >= 0:
                    inserted = True
                    break
            if not inserted:
                raise ValueError('Yeni metin sağdaki komşu metinle çakışmadan sığmadı. Daha kısa metin deneyin.')
        with tempfile.NamedTemporaryFile(mode='wb', suffix='.pdf', prefix='.quantoria-edit-',dir=target.parent,delete=False) as f:
            tmp=Path(f.name)
        # garbage=4 removes unreachable streams (including redacted original text).
        doc.save(str(tmp), garbage=4, deflate=True, encryption=fitz.PDF_ENCRYPT_KEEP)
        os.replace(tmp,target)
        return target
    finally:
        doc.close()
        if tmp and tmp.exists(): tmp.unlink()


def search_words(path: str, page_index: int, term: str, password: str | None = None):
    """Return occurrence bounding boxes (PDF top-left coordinates)."""
    import fitz
    doc=fitz.open(path)
    try:
        if doc.needs_pass and not doc.authenticate(password or ''):
            raise ValueError('Yanlış PDF parolası.')
        if not 0 <= page_index < len(doc):
            raise ValueError('Sayfa bulunamadı.')
        return [tuple(r) for r in doc[page_index].search_for(term) if not r.is_empty]
    finally:
        doc.close()


def find_word_at(path: str, page_index: int, x: float, y: float, password: str | None = None):
    """Return (word, rect) if point touches a selectable PDF word."""
    import fitz
    doc=fitz.open(path)
    try:
        if doc.needs_pass and not doc.authenticate(password or ''):
            raise ValueError('Yanlış PDF parolası.')
        if not 0 <= page_index < len(doc):
            raise ValueError('Sayfa bulunamadı.')
        for item in doc[page_index].get_text('words'):
            r=fitz.Rect(item[:4])
            if r.contains(fitz.Point(x,y)):
                return item[4],tuple(r)
        return None
    finally:
        doc.close()


_COLUMN_REGION_STRIDE = 100000
_MCID_BDC_RE = re.compile(r"/MCID\s+(\d+)\s*>>\s*BDC(.*?)EMC", re.S)
_MCID_CM_DO_RE = re.compile(
    r"([+-]?\d*\.?\d+)\s+([+-]?\d*\.?\d+)\s+([+-]?\d*\.?\d+)\s+"
    r"([+-]?\d*\.?\d+)\s+([+-]?\d*\.?\d+)\s+([+-]?\d*\.?\d+)\s+cm\s+/\S+\s+Do"
)
_MCID_K_INT_RE = re.compile(r"\b(\d+)\b")
_TR_LETTER_CLASS = r"A-Za-zÇÖÜçöüİıĞğŞşÂÎÛâîû"
_TR_UPPER_CLASS = r"A-ZÇÖÜİĞŞÂÎÛ\u2039\u2044"
_MACTR_NATIVE_RE = re.compile(r"[İıĞğŞş]")
_MACTR_STRONG_RE = re.compile(
    rf"(?:(?<=[{_TR_LETTER_CLASS}])[\u2039\u203a]|[\u2039\u203a](?=[{_TR_LETTER_CLASS}])"
    rf"|(?<=[{_TR_LETTER_CLASS}])[\u2044\u00a4](?=[{_TR_LETTER_CLASS}])"
    rf"|(?<=[{_TR_UPPER_CLASS}])\ufb01|\ufb01(?=[{_TR_UPPER_CLASS}]))"
)
_MACTR_REPAIR_RE = re.compile(
    rf"((?<=[{_TR_LETTER_CLASS}])[\u2039\u203a]|[\u2039\u203a](?=[{_TR_LETTER_CLASS}])"
    rf"|(?<=[{_TR_LETTER_CLASS}])\u2044(?=[{_TR_LETTER_CLASS}])"
    rf"|(?<=[{_TR_LETTER_CLASS}])\u00a4|\u00a4(?=[{_TR_LETTER_CLASS}])"
    rf"|\ufb01|\ufb02)"
)
_MACTR_MAP = {
    "\u2039": "İ",
    "\u203a": "ı",
    "\u2044": "Ğ",
    "\u00a4": "ğ",
    "\ufb01": "Ş",
    "\ufb02": "ş",
}


def normalize_extracted_words(words) -> list[tuple]:
    """Normalize extracted PDF word tokens to Unicode NFC and repair legacy MacTurkish encodings.

    QuarkXPress / older Type1 WinAnsiEncoding Turkish PDFs map Turkish dotted/dotless I,
    G-breve, and S-cedilla into glyph slots ``‹ › ⁄ ¤ ﬁ ﬂ``. Repair is gated on a
    page-level fingerprint so normal English, French, and fraction (``1⁄2``) text is
    never altered.
    """
    if not words:
        return []
    nfc_words = []
    for w in words:
        tup = tuple(w)
        if len(tup) >= 5 and isinstance(tup[4], str):
            norm_tok = unicodedata.normalize("NFC", tup[4])
            if norm_tok != tup[4]:
                tup = tup[:4] + (norm_tok,) + tup[5:]
        nfc_words.append(tup)

    strong_hits = 0
    native_tr = 0
    for w in nfc_words:
        tok = w[4]
        if not tok:
            continue
        strong_hits += len(_MACTR_STRONG_RE.findall(tok))
        native_tr += len(_MACTR_NATIVE_RE.findall(tok))

    if not ((strong_hits >= 2 and native_tr == 0) or strong_hits >= 4):
        return nfc_words

    repaired = []
    for w in nfc_words:
        tok = w[4]
        new_tok = _MACTR_REPAIR_RE.sub(lambda m: _MACTR_MAP.get(m.group(1), m.group(1)), tok)
        if new_tok != tok:
            w = w[:4] + (new_tok,) + w[5:]
        repaired.append(w)
    return repaired


def _bbox_overlap_ratio(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    ix0 = max(a[0], b[0])
    iy0 = max(a[1], b[1])
    ix1 = min(a[2], b[2])
    iy1 = min(a[3], b[3])
    if ix1 <= ix0 or iy1 <= iy0:
        return 0.0
    area_a = max(1e-6, (a[2] - a[0]) * (a[3] - a[1]))
    return ((ix1 - ix0) * (iy1 - iy0)) / area_a


def _extract_mcid_actualtext_words(doc, page, no_at_words: list[tuple]) -> list[tuple] | None:
    """Pair MCID-tagged word-images with StructTree ``/ActualText`` entries.

    Word-exported PDFs sometimes rasterize words into individual ``/Image Do``
    objects wrapped in ``/MCID N BDC ... EMC`` with ``/ActualText`` stored on
    ``/StructElem``. Both PDFium/Chrome and PyMuPDF default word extraction
    misplace or drop those boxes. Pairing CTM rectangles directly with MCID
    strings recovers every word with exact visual bounding boxes.
    """
    import fitz

    try:
        stream_bytes = page.read_contents()
    except Exception:
        return None
    if not stream_bytes or b"/MCID" not in stream_bytes or b" Do" not in stream_bytes:
        return None

    stream = stream_bytes.decode("latin1", errors="replace")
    mb_h = float(page.mediabox.height)
    cb_x0 = float(page.cropbox.x0)
    cb_y0 = float(page.cropbox.y0)
    rot = int(page.rotation or 0) % 360
    rot_mat = page.rotation_matrix if rot else None

    mcid_rects: dict[int, tuple[float, float, float, float]] = {}
    for m in _MCID_BDC_RE.finditer(stream):
        cm = _MCID_CM_DO_RE.search(m.group(2))
        if not cm:
            continue
        mcid = int(m.group(1))
        a, b, c, d, e, f = map(float, cm.groups())
        xs = (e, e + a, e + c, e + a + c)
        ys = (f, f + b, f + d, f + b + d)
        x0 = min(xs) - cb_x0
        x1 = max(xs) - cb_x0
        y0 = (mb_h - max(ys)) - cb_y0
        y1 = (mb_h - min(ys)) - cb_y0
        rect = fitz.Rect(x0, y0, x1, y1)
        if rot_mat is not None:
            rect = rect * rot_mat
        rect.normalize()
        if rect.width > 0.2 and rect.height > 0.2:
            mcid_rects[mcid] = (float(rect.x0), float(rect.y0), float(rect.x1), float(rect.y1))

    if not mcid_rects:
        return None

    pg_ref = f"/Pg {page.xref} 0 R"
    mcid_text: dict[int, str] = {}
    for xref in range(1, doc.xref_length()):
        try:
            obj = doc.xref_object(xref, compressed=True)
        except Exception:
            continue
        if pg_ref not in obj or "/ActualText" not in obj:
            continue
        val_type, val_str = doc.xref_get_key(xref, "ActualText")
        if val_type != "string" or not val_str or not val_str.strip():
            continue
        k_type, k_str = doc.xref_get_key(xref, "K")
        if k_type not in {"int", "array"} or not k_str:
            continue
        # Only take direct integer MCIDs (skip indirect object refs like "123 0 R").
        k_clean = re.sub(r"\d+\s+0\s+R", "", k_str)
        for num in _MCID_K_INT_RE.findall(k_clean):
            mcid_text[int(num)] = val_str

    paired_mcids = sorted(set(mcid_rects) & set(mcid_text))
    if not paired_mcids:
        return None

    base_boxes = [(float(w[0]), float(w[1]), float(w[2]), float(w[3])) for w in no_at_words]
    merged: list[tuple] = [tuple(w) for w in no_at_words]
    added = 0
    for mcid in paired_mcids:
        rx0, ry0, rx1, ry1 = mcid_rects[mcid]
        tokens = mcid_text[mcid].split()
        if not tokens:
            continue
        if any(_bbox_overlap_ratio((rx0, ry0, rx1, ry1), bb) >= 0.7 for bb in base_boxes):
            continue
        if len(tokens) == 1:
            merged.append((rx0, ry0, rx1, ry1, tokens[0], 9000, 0, mcid))
            added += 1
        else:
            total_chars = max(1, sum(len(t) for t in tokens))
            cursor = rx0
            width = rx1 - rx0
            for t_idx, tok in enumerate(tokens):
                seg_w = width * (len(tok) / total_chars)
                nx1 = rx1 if t_idx == len(tokens) - 1 else min(rx1, cursor + seg_w)
                merged.append((cursor, ry0, nx1, ry1, tok, 9000, 0, mcid * 100 + t_idx))
                cursor = nx1
                added += 1

    return merged if added > 0 else None


def _group_visual_rows(word_list) -> list[list[tuple]]:
    """Group words into visual horizontal rows without chaining across 2-line outlier boxes."""
    if not word_list:
        return []
    ordered = sorted(
        word_list,
        key=lambda w: ((float(w[1]) + float(w[3])) * 0.5, float(w[0])),
    )
    # Each entry: [anchor_y0, anchor_y1, rwords]
    rows: list[list] = []
    for w in ordered:
        wy0, wy1 = float(w[1]), float(w[3])
        wh = max(1.0, wy1 - wy0)
        wyc = (wy0 + wy1) * 0.5
        best_idx = -1
        best_dist = float("inf")
        for i in range(len(rows) - 1, -1, -1):
            ay0, ay1, _rwords = rows[i]
            ah = max(1.0, ay1 - ay0)
            ayc = (ay0 + ay1) * 0.5
            overlap = min(ay1, wy1) - max(ay0, wy0)
            if (
                overlap >= 0.45 * min(ah, wh)
                and abs(wyc - ayc) <= max(ah, wh) * 0.55
                and max(ah, wh) <= min(ah, wh) * 2.2
            ):
                dist = abs(wyc - ayc)
                if dist < best_dist:
                    best_dist = dist
                    best_idx = i
            if ay1 < wy0 - max(ah, wh):
                break
        if best_idx >= 0:
            ay0, ay1, rwords = rows[best_idx]
            ah = max(1.0, ay1 - ay0)
            rwords.append(w)
            # Only update row anchor gently for normal-height words so a single
            # oversized box can never expand the row to swallow adjacent lines.
            if wh <= ah * 1.4 and ah <= wh * 1.4:
                n = len(rwords)
                rows[best_idx][0] = (ay0 * (n - 1) + wy0) / n
                rows[best_idx][1] = (ay1 * (n - 1) + wy1) / n
        else:
            rows.append([wy0, wy1, [w]])
    rows.sort(key=lambda r: (r[0], r[1]))
    return [sorted(rwords, key=lambda w: (float(w[0]), float(w[1]))) for _, _, rwords in rows]


def _merged_x_intervals(word_list) -> list[tuple[float, float]]:
    if not word_list:
        return []
    iv = sorted((float(w[0]), float(w[2])) for w in word_list)
    merged = [iv[0]]
    for a, b in iv[1:]:
        pa, pb = merged[-1]
        if a <= pb:
            if b > pb:
                merged[-1] = (pa, b)
        else:
            merged.append((a, b))
    return merged


def _split_valid_direct_gutters(word_list, median_h: float) -> list[list[tuple]] | None:
    """Split words at all valid zero-crossing vertical gutters (left-to-right)."""
    merged = _merged_x_intervals(word_list)
    if len(merged) < 2:
        return None
    min_gutter = max(10.0, median_h * 0.95)
    tight_gutter = max(7.5, median_h * 0.62)
    two_row_gutter = max(16.0, median_h * 1.4)

    cuts: list[float] = []
    for (_, prev_x1), (next_x0, _) in zip(merged, merged[1:]):
        gw = next_x0 - prev_x1
        if gw < tight_gutter:
            continue
        mid = (prev_x1 + next_x0) * 0.5
        left_w = [w for w in word_list if (float(w[0]) + float(w[2])) * 0.5 < mid]
        right_w = [w for w in word_list if (float(w[0]) + float(w[2])) * 0.5 >= mid]
        if not left_w or not right_w:
            continue
        rows_l = len(_group_visual_rows(left_w))
        rows_r = len(_group_visual_rows(right_w))
        if rows_l < 2 or rows_r < 2:
            continue
        min_r = min(rows_l, rows_r)
        if min_r < 6 and gw < min_gutter:
            continue
        min_yl = min(float(w[1]) for w in left_w)
        max_yl = max(float(w[3]) for w in left_w)
        min_yr = min(float(w[1]) for w in right_w)
        max_yr = max(float(w[3]) for w in right_w)
        if min(max_yl, max_yr) - max(min_yl, min_yr) < median_h * 0.5:
            continue
        if min_r == 2 and gw < two_row_gutter:
            continue
        cuts.append(mid)

    if not cuts:
        return None

    # Validate each resulting column segment when there are multiple cuts.
    buckets: list[list[tuple]] = [[] for _ in range(len(cuts) + 1)]
    for w in word_list:
        cx = (float(w[0]) + float(w[2])) * 0.5
        idx = 0
        while idx < len(cuts) and cx >= cuts[idx]:
            idx += 1
        buckets[idx].append(w)
    buckets = [b for b in buckets if b]
    return buckets if len(buckets) >= 2 else None


def _find_band_gutter_candidates(
    rows: list[list[tuple]], min_gutter: float, tight_gutter: float | None = None
) -> list[tuple[float, float, int]]:
    """Find candidate vertical gutter intervals (g0, g1, clean_both_sides_rows)."""
    if len(rows) < 4:
        return []
    eff_min = tight_gutter if tight_gutter is not None else min_gutter
    all_x0 = min(float(w[0]) for r in rows for w in r)
    all_x1 = max(float(w[2]) for r in rows for w in r)
    start_bin = int(all_x0)
    end_bin = int(all_x1) + 1
    width = end_bin - start_bin
    if width < int(eff_min) + 2 or width > 5000:
        return []

    left_counts = [0] * width
    right_counts = [0] * width
    both_clean = [0] * width

    for r in rows:
        if len(r) < 2:
            continue
        r_min_x = float(r[0][0])
        r_max_x = max(float(w[2]) for w in r)
        # Mark words covering integer bins inside this row
        covered = [False] * width
        for w in r:
            b0 = max(0, int(float(w[0])) - start_bin)
            b1 = min(width, int(float(w[2])) + 1 - start_bin)
            for b in range(b0, b1):
                covered[b] = True
        b_lo = max(0, int(r_min_x) - start_bin)
        b_hi = min(width, int(r_max_x) - start_bin)
        for b in range(b_lo, b_hi):
            if not covered[b]:
                x_val = start_bin + b
                if r_min_x < x_val < r_max_x:
                    left_counts[b] += 1
                    right_counts[b] += 1
                    both_clean[b] += 1

    # Contiguous bins where >= 2 rows cleanly have text on both sides of the bin.
    active = [both_clean[b] >= 2 for b in range(width)]
    candidates: list[tuple[float, float, int]] = []
    b = 0
    while b < width:
        if not active[b]:
            b += 1
            continue
        j = b
        best_c = both_clean[b]
        while j < width and active[j]:
            if both_clean[j] > best_c:
                best_c = both_clean[j]
            j += 1
        gw = float(j - b)
        if gw >= min_gutter or (gw >= eff_min and best_c >= 6):
            candidates.append((float(start_bin + b), float(start_bin + j), best_c))
        b = j

    candidates.sort(key=lambda item: (item[2], item[1] - item[0]), reverse=True)
    return candidates[:3]


def _row_is_columnar(row: list[tuple], g0: float, g1: float, min_gutter: float) -> bool:
    """Return True if a visual row does not span across vertical gutter (g0, g1)."""
    mid = (g0 + g1) * 0.5
    max_left_x1 = None
    min_right_x0 = None
    for w in row:
        x0, x1 = float(w[0]), float(w[2])
        if x0 < mid < x1:
            return False
        if x1 <= mid:
            if max_left_x1 is None or x1 > max_left_x1:
                max_left_x1 = x1
        else:
            if min_right_x0 is None or x0 < min_right_x0:
                min_right_x0 = x0
    if max_left_x1 is not None and min_right_x0 is not None:
        if (min_right_x0 - max_left_x1) < min_gutter:
            return False
    return True


def _split_horizontal_bands(word_list, median_h: float) -> list[list[tuple]] | None:
    """Separate full-width spanning bands (titles/abstracts/footers) from columnar bands."""
    rows = _group_visual_rows(word_list)
    if len(rows) < 4:
        return None
    min_gutter = max(10.0, median_h * 0.95)
    tight_gutter = max(7.5, median_h * 0.62)
    strict_two_row_gutter = max(24.0, median_h * 2.0)

    candidates = _find_band_gutter_candidates(rows, min_gutter, tight_gutter)
    for g0, g1, _score in candidates:
        mid = (g0 + g1) * 0.5
        row_gutter = min(min_gutter, max(tight_gutter, (g1 - g0) * 0.85))
        tags = [_row_is_columnar(r, g0, g1, row_gutter) for r in rows]
        bands: list[tuple[bool, list[list[tuple]]]] = []
        for is_col, r in zip(tags, rows):
            if bands and bands[-1][0] == is_col:
                bands[-1][1].append(r)
            else:
                bands.append((is_col, [r]))
        if len(bands) < 2:
            continue

        # At least one columnar band must strictly split at (g0, g1).
        valid_columnar = False
        for is_col, b_rows in bands:
            if not is_col:
                continue
            b_words = [w for r in b_rows for w in r]
            left_w = [w for w in b_words if (float(w[0]) + float(w[2])) * 0.5 < mid]
            right_w = [w for w in b_words if (float(w[0]) + float(w[2])) * 0.5 >= mid]
            if not left_w or not right_w:
                continue
            rows_l = len(_group_visual_rows(left_w))
            rows_r = len(_group_visual_rows(right_w))
            min_yl = min(float(w[1]) for w in left_w)
            max_yl = max(float(w[3]) for w in left_w)
            min_yr = min(float(w[1]) for w in right_w)
            max_yr = max(float(w[3]) for w in right_w)
            if min(max_yl, max_yr) - max(min_yl, min_yr) < median_h * 0.5:
                continue
            gap_l = max(float(w[2]) for w in left_w)
            gap_r = min(float(w[0]) for w in right_w)
            actual_gw = gap_r - gap_l
            min_r = min(rows_l, rows_r)
            if (
                (min_r >= 6 and actual_gw >= tight_gutter)
                or (min_r >= 3 and actual_gw >= min_gutter)
                or (min_r >= 2 and actual_gw >= strict_two_row_gutter)
            ):
                valid_columnar = True
                break

        if valid_columnar:
            # Merge consecutive non-columnar / weak single-side rows properly while preserving band order.
            return [[w for r in b_rows for w in r] for _, b_rows in bands if b_rows]

    return None


def _decompose_regions(word_list, median_h: float, depth: int = 0) -> list[list[tuple]]:
    if depth >= 6 or len(word_list) <= 1:
        return [word_list]
    direct = _split_valid_direct_gutters(word_list, median_h)
    if direct is not None:
        regions: list[list[tuple]] = []
        for col in direct:
            regions.extend(_decompose_regions(col, median_h, depth + 1))
        return regions
    bands = _split_horizontal_bands(word_list, median_h)
    if bands is not None:
        regions = []
        for band in bands:
            regions.extend(_decompose_regions(band, median_h, depth + 1))
        return regions
    return [word_list]


def order_words_reading_flow(words, page_width: float | None = None) -> list[tuple]:
    """Reorder PDF words into true column / band reading order.

    Pure function independent of Qt. Preserves rotated/vertical text untouched
    and encodes distinct column/band regions in ``block_no`` using
    ``_COLUMN_REGION_STRIDE`` so line/paragraph selection and nearest-word lookup
    never bleed across columns.
    """
    del page_width  # Reserved for future page-geometry heuristics.
    if not words:
        return []

    raw = [tuple(w) for w in words]
    multi_char = [w for w in raw if len(str(w[4])) >= 2]
    if len(multi_char) >= 2:
        vertical_count = sum(
            1 for w in multi_char if (float(w[3]) - float(w[1])) > (float(w[2]) - float(w[0])) * 1.2
        )
        if vertical_count > len(multi_char) * 0.5:
            return raw

    heights = sorted(max(1.0, float(w[3]) - float(w[1])) for w in raw)
    median_h = heights[len(heights) // 2]
    median_h = max(6.0, min(24.0, median_h))

    regions = _decompose_regions(raw, median_h, 0)
    ordered: list[tuple] = []
    for region_id, region_words in enumerate(regions):
        if not region_words:
            continue
        rows = _group_visual_rows(region_words)
        block_map: dict[int, int] = {}
        next_block = 0
        for line_idx, row in enumerate(rows):
            orig_block = int(row[0][5]) if len(row[0]) >= 6 else 0
            if orig_block not in block_map:
                block_map[orig_block] = min(next_block, _COLUMN_REGION_STRIDE - 1)
                next_block += 1
            encoded_block = region_id * _COLUMN_REGION_STRIDE + block_map[orig_block]
            for word_idx, w in enumerate(row):
                base = (
                    float(w[0]),
                    float(w[1]),
                    float(w[2]),
                    float(w[3]),
                    str(w[4]),
                    encoded_block,
                    line_idx,
                    word_idx,
                )
                ordered.append(base + w[8:] if len(w) > 8 else base)
    return ordered


def words_on_page(path: str, page_index: int, password: str | None = None, *, smart_columns: bool = True):
    """Return selectable PDF words in page coordinates (top-left origin)."""
    import fitz
    with fitz.open(path) as document:
        if document.needs_pass and not document.authenticate(password or ''):
            raise ValueError('PDF parolası hatalı.')
        if not 0 <= page_index < len(document):
            raise ValueError('Geçersiz sayfa.')
        page = document[page_index]
        raw = [tuple(word) for word in page.get_text('words', sort=True)]
        # Recover exact bboxes on tagged image-word PDFs where PyMuPDF /ActualText
        # emits dropped words or oversized multi-line synthetic boxes (or misses them).
        if page.get_images(full=False):
            cat_at = document.xref_get_key(document.pdf_catalog(), "StructTreeRoot")
            if cat_at and cat_at[0] != "null":
                no_at_flags = fitz.TEXTFLAGS_WORDS | getattr(fitz, 'TEXT_IGNORE_ACTUALTEXT', 2048)
                no_at = [tuple(word) for word in page.get_text('words', flags=no_at_flags, sort=True)]
                recovered = _extract_mcid_actualtext_words(document, page, no_at)
                if recovered is not None:
                    raw = sorted(recovered, key=lambda w: (float(w[1]), float(w[0])))
        raw = normalize_extracted_words(raw)
        if smart_columns:
            return order_words_reading_flow(raw, page_width=float(page.rect.width))
        return raw


def selected_word_range(words, start, end):
    """Map a mouse drag onto a contiguous range of PDF words, with lines preserved.

    Returns (copyable text, selected rectangles, combined bbox). Pure function,
    independent of Qt so it can be tested headlessly.
    """
    if not words:
        return '', [], None
    first_idx = nearest_word_index(words, start)
    last_idx = nearest_word_index(words, end)
    if first_idx is None or last_idx is None:
        return '', [], None
    return selected_words_slice(words, first_idx, last_idx)


def nearest_word_index(words, point: tuple[float, float]) -> int | None:
    """Return index of the nearest word in ``words`` to PDF coordinate ``point``.

    When words carry multi-column region IDs (via ``_COLUMN_REGION_STRIDE``),
    points inside a column's horizontal bounding box are clamped to that column
    so trailing whitespace on short lines never snaps into a neighboring column.
    """
    if not words:
        return None
    px, py = float(point[0]), float(point[1])

    # 1. Exact hit check (prefer smallest-area box, then closest center)
    exact_hits = [
        i for i, w in enumerate(words)
        if float(w[0]) <= px <= float(w[2]) and float(w[1]) <= py <= float(w[3])
    ]
    if exact_hits:
        def _hit_key(i):
            x0, y0, x1, y1 = float(words[i][0]), float(words[i][1]), float(words[i][2]), float(words[i][3])
            area = max(0.0, x1 - x0) * max(0.0, y1 - y0)
            cdist = (((x0 + x1) * 0.5) - px) ** 2 + (((y0 + y1) * 0.5) - py) ** 2
            return (area, cdist)
        return min(exact_hits, key=_hit_key)

    # 2. Region-aware column clamping when multiple regions exist
    regions: dict[int, list[int]] = {}
    for i, w in enumerate(words):
        rid = (int(w[5]) // _COLUMN_REGION_STRIDE) if len(w) >= 6 else 0
        regions.setdefault(rid, []).append(i)

    candidate_indices: list[int] | None = None
    if len(regions) >= 2:
        region_boxes: list[tuple[int, float, float, float, float, float]] = []
        matching: list[tuple[int, float, float, int]] = []
        for rid, idxs in regions.items():
            rx0 = min(float(words[i][0]) for i in idxs)
            ry0 = min(float(words[i][1]) for i in idxs)
            rx1 = max(float(words[i][2]) for i in idxs)
            ry1 = max(float(words[i][3]) for i in idxs)
            heights = sorted(max(1.0, float(words[i][3]) - float(words[i][1])) for i in idxs)
            rh = max(6.0, min(24.0, heights[len(heights) // 2]))
            region_boxes.append((rid, rx0, ry0, rx1, ry1, rh))
            if (rx0 - 4.0) <= px <= (rx1 + 4.0) and (ry0 - rh) <= py <= (ry1 + rh):
                inside_y = 0 if (ry0 <= py <= ry1) else 1
                width = rx1 - rx0
                center_dist = abs(((rx0 + rx1) * 0.5) - px)
                matching.append((inside_y, width, center_dist, rid))
        if matching:
            matching.sort()
            candidate_indices = regions[matching[0][3]]
        else:
            # Cursor is in a vertical gutter or margin: assign to the closest
            # horizontally aligned column covering py vertically so dragging into
            # a column gutter near a short line stays on that line and column.
            y_covered = [
                (
                    0 if (ry0 <= py <= ry1) else 1,
                    max(rx0 - px, 0.0, px - rx1),
                    rx1 - rx0,
                    rid,
                )
                for rid, rx0, ry0, rx1, ry1, rh in region_boxes
                if (ry0 - rh) <= py <= (ry1 + rh)
            ]
            if y_covered:
                y_covered.sort()
                candidate_indices = regions[y_covered[0][3]]

    if candidate_indices is not None:
        # Prefer words vertically overlapping py inside the chosen column.
        row_overlap = [
            i for i in candidate_indices
            if (float(words[i][1]) - 2.0) <= py <= (float(words[i][3]) + 2.0)
        ]
        if row_overlap:
            def _row_dist(i):
                x0, y0, x1, y1 = float(words[i][0]), float(words[i][1]), float(words[i][2]), float(words[i][3])
                hx = max(x0 - px, 0.0, px - x1)
                cy = abs(((y0 + y1) * 0.5) - py)
                return (hx, cy)
            return min(row_overlap, key=_row_dist)

        def _reg_dist(i):
            x0, y0, x1, y1 = float(words[i][0]), float(words[i][1]), float(words[i][2]), float(words[i][3])
            return max(x0 - px, 0.0, px - x1) ** 2 + max(y0 - py, 0.0, py - y1) ** 2
        return min(candidate_indices, key=_reg_dist)

    def _dist(w):
        x0, y0, x1, y1 = float(w[0]), float(w[1]), float(w[2]), float(w[3])
        return max(x0 - px, 0.0, px - x1) ** 2 + max(y0 - py, 0.0, py - y1) ** 2

    return min(range(len(words)), key=lambda i: _dist(words[i]))


def selected_words_slice(
    words, first: int, last: int
) -> tuple[str, list[tuple[float, float, float, float]], tuple[float, float, float, float] | None]:
    """Slice ``words[first:last+1]`` into (text, rects, bbox) preserving line breaks."""
    if not words:
        return '', [], None
    lo = max(0, min(first, last))
    hi = min(len(words) - 1, max(first, last))
    if lo > hi:
        return '', [], None
    selected = words[lo:hi + 1]
    output: list[str] = []
    previous = None
    for w in selected:
        block, line = w[5:7]
        if previous is not None:
            output.append('\n' if previous != (block, line) else ' ')
        output.append(w[4])
        previous = (block, line)
    rects = [tuple(map(float, w[:4])) for w in selected]
    bbox = (
        min(r[0] for r in rects),
        min(r[1] for r in rects),
        max(r[2] for r in rects),
        max(r[3] for r in rects),
    )
    return ''.join(output), rects, bbox


def selected_word_range_multipage(
    words_provider,
    start_page: int,
    start_pt: tuple[float, float],
    end_page: int,
    end_pt: tuple[float, float],
) -> tuple[str, dict[int, tuple[tuple[float, float, float, float], list[tuple[float, float, float, float]]]]]:
    """Map a cross-page selection drag onto reading-order text and per-page (bbox, rects)."""
    if start_page == end_page:
        words = words_provider(start_page)
        text, rects, box = selected_word_range(words, start_pt, end_pt)
        if text and rects and box is not None:
            return text, {start_page: (box, rects)}
        return '', {}

    if start_page <= end_page:
        p_first, pt_first = start_page, start_pt
        p_last, pt_last = end_page, end_pt
    else:
        p_first, pt_first = end_page, end_pt
        p_last, pt_last = start_page, start_pt

    per_page: dict[int, tuple[tuple[float, float, float, float], list[tuple[float, float, float, float]]]] = {}
    text_parts: list[str] = []
    for p in range(p_first, p_last + 1):
        words = words_provider(p)
        if not words:
            continue
        if p == p_first:
            idx = nearest_word_index(words, pt_first)
            if idx is None:
                continue
            lo, hi = idx, len(words) - 1
        elif p == p_last:
            idx = nearest_word_index(words, pt_last)
            if idx is None:
                continue
            lo, hi = 0, idx
        else:
            lo, hi = 0, len(words) - 1

        txt, rects, box = selected_words_slice(words, lo, hi)
        if txt and rects and box is not None:
            per_page[p] = (box, rects)
            text_parts.append(txt)

    return '\n\n'.join(text_parts), per_page


def insert_text_at(path: str, page_index: int, x: float, y: float, text: str,
                   output: str, password: str | None = None,
                   font_path: str | None = None) -> Path:
    """Paste real PDF text at a clicked position. Does not reflow existing paragraphs."""
    import fitz
    target=_check_output(output,[path])
    if not text.strip(): raise ValueError('Yapıştırılacak metin boş.')
    doc=fitz.open(path)
    tmp=None
    try:
        if doc.needs_pass and not doc.authenticate(password or ''):
            raise ValueError('PDF parolası hatalı.')
        if not 0<=page_index<len(doc):raise ValueError('Geçersiz sayfa.')
        page=doc[page_index]
        x=max(0,min(float(x),page.rect.width-30))
        y=max(0,min(float(y),page.rect.height-25))
        font='helv'
        if font_path and Path(font_path).is_file():
            page.insert_font(fontname='QuantoriaUnicode',fontfile=str(font_path))
            font='QuantoriaUnicode'
        else:
            try:text.encode('latin-1')
            except UnicodeEncodeError:raise ValueError('Türkçe karakterler için Unicode font dosyası gerekli.')
        area=fitz.Rect(x,y,max(x+20,page.rect.x1-10),page.rect.y1-8)
        if area.height<15:raise ValueError('Yapıştırma alanı sayfanın altında. Üst kısma tıklayın.')
        result=page.insert_textbox(area,text,fontsize=11,fontname=font,color=(0,0,0),overlay=True)
        if result<0:raise ValueError('Metin sayfaya sığmadı. Daha kısa metin deneyin.')
        with tempfile.NamedTemporaryFile(mode='wb',suffix='.pdf',prefix='.quantoria-paste-',dir=target.parent,delete=False) as f:
            tmp=Path(f.name)
        doc.save(str(tmp),garbage=4,deflate=True,encryption=fitz.PDF_ENCRYPT_KEEP)
        os.replace(tmp,target)
        return target
    finally:
        doc.close()
        if tmp and tmp.exists():tmp.unlink()


def merge_advanced(entries: list[dict], output: str, *, add_bookmarks: bool = True) -> Path:
    """Merge PDF files with optional per-file page ranges and automatic outline bookmarks."""
    if not entries:
        raise ValueError('Birleştirilecek en az bir PDF dosyası seçin.')
    sources = [entry['path'] for entry in entries if isinstance(entry, dict) and entry.get('path')]
    if len(sources) != len(entries):
        raise ValueError('Geçersiz PDF dosya girdisi.')
    target = _check_output(output, sources)
    writer = PdfWriter()
    try:
        for entry in entries:
            src = entry['path']
            pw = entry.get('password')
            reader = _read(src, pw)
            total = len(reader.pages)
            if total == 0:
                continue
            spec = str(entry.get('pages') or '').strip()
            indices = parse_pages(spec, total) if spec else list(range(total))
            start_idx = len(writer.pages)
            for idx in indices:
                writer.add_page(reader.pages[idx])
            if add_bookmarks and indices:
                title = str(entry.get('title') or '').strip() or Path(src).stem
                writer.add_outline_item(title=title, page_number=start_idx)
        if len(writer.pages) == 0:
            raise ValueError('Birleştirilecek geçerli sayfa bulunamadı.')
        return _save(writer, target)
    except Exception:
        writer.close()
        raise


def _watermark_font_name() -> str:
    import sys
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    name = 'QuantoriaWM'
    if name in pdfmetrics.getRegisteredFontNames():
        return name
    base = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent))
    ttf = base / 'assets' / 'DejaVuSans.ttf'
    if ttf.is_file():
        pdfmetrics.registerFont(TTFont(name, str(ttf)))
        return name
    return 'Helvetica-Bold'


def add_watermark_advanced(
    path: str,
    output: str,
    *,
    text: str = '',
    image_path: str = '',
    opacity: float = 0.22,
    angle: float = 35.0,
    font_size: int = 44,
    color: tuple[float, float, float] = (0.45, 0.50, 0.60),
    position: str = 'center',
    pages: list[int] | None = None,
    scale: float = 0.35,
    password: str | None = None,
) -> Path:
    """Apply customizable text or image watermark using pure pypdf + ReportLab (no AGPL fitz)."""
    import io
    from PIL import Image
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas

    clean_text = (text or '').strip()[:120]
    has_image = bool(image_path and str(image_path).strip())
    if not clean_text and not has_image:
        raise ValueError('Filigran metni veya görseli belirtin.')
    positions = {
        'center', 'tile', 'top_left', 'top_center', 'top_right',
        'bottom_left', 'bottom_center', 'bottom_right',
    }
    if position not in positions:
        raise ValueError('Geçersiz filigran konumu.')
    op = float(opacity)
    ang = float(angle)
    fsize = int(font_size)
    sc = float(scale)
    if not (0.05 <= op <= 1.0):
        raise ValueError('Opaklık 0.05 ile 1.0 arasında olmalıdır.')
    if not (-180.0 <= ang <= 180.0):
        raise ValueError('Açı -180 ile 180 arasında olmalıdır.')
    if not (8 <= fsize <= 160):
        raise ValueError('Yazı boyutu 8 ile 160 arasında olmalıdır.')
    if not (0.05 <= sc <= 1.5):
        raise ValueError('Ölçek 0.05 ile 1.5 arasında olmalıdır.')

    img_buf = None
    img_aspect = 1.0
    if has_image:
        img_src = Path(image_path).expanduser().resolve()
        if not img_src.is_file() or img_src.suffix.lower() not in {'.png', '.jpg', '.jpeg'}:
            raise ValueError('Filigran görseli geçerli bir PNG veya JPEG olmalıdır.')
        with Image.open(img_src) as raw_im:
            rgba = raw_im.convert('RGBA')
            try:
                img_aspect = max(0.1, rgba.width / max(1, rgba.height))
                r_ch, g_ch, b_ch, a_ch = rgba.split()
                a_ch = a_ch.point(lambda p: int(round(p * op)))
                blended = Image.merge('RGBA', (r_ch, g_ch, b_ch, a_ch))
                img_buf = io.BytesIO()
                blended.save(img_buf, format='PNG')
                blended.close()
            finally:
                rgba.close()

    reader = _read(path, password)
    total_pages = len(reader.pages)
    if pages is not None:
        if any(i < 0 or i >= total_pages for i in pages):
            raise ValueError('Geçersiz sayfa aralığı.')
        target_set = set(pages)
    else:
        target_set = set(range(total_pages))

    target = _check_output(output, [path])
    font_name = _watermark_font_name()
    writer = PdfWriter()
    try:
        for idx, source_page in enumerate(reader.pages):
            page = writer.add_page(source_page)
            if idx not in target_set:
                continue
            w = float(page.mediabox.width)
            h = float(page.mediabox.height)
            buf = io.BytesIO()
            c = canvas.Canvas(buf, pagesize=(w, h))

            def _anchors():
                if position == 'tile':
                    cols = [w * 0.22, w * 0.50, w * 0.78]
                    rows = [h * 0.20, h * 0.50, h * 0.80]
                    return [(cx, cy) for cy in rows for cx in cols]
                margin_x = max(56.0, w * 0.14)
                margin_y = max(48.0, h * 0.12)
                mapping = {
                    'center': (w * 0.5, h * 0.5),
                    'top_left': (margin_x, h - margin_y),
                    'top_center': (w * 0.5, h - margin_y),
                    'top_right': (w - margin_x, h - margin_y),
                    'bottom_left': (margin_x, margin_y),
                    'bottom_center': (w * 0.5, margin_y),
                    'bottom_right': (w - margin_x, margin_y),
                }
                return [mapping[position]]

            for ax, ay in _anchors():
                c.saveState()
                c.translate(ax, ay)
                c.rotate(ang)
                if has_image and img_buf is not None:
                    img_buf.seek(0)
                    draw_w = min(w * 0.8, max(24.0, w * sc))
                    draw_h = draw_w / img_aspect
                    c.drawImage(ImageReader(img_buf), -draw_w / 2.0, -draw_h / 2.0,
                                width=draw_w, height=draw_h, mask='auto')
                else:
                    c.setFillColorRGB(float(color[0]), float(color[1]), float(color[2]))
                    if hasattr(c, 'setFillAlpha'):
                        c.setFillAlpha(op)
                    eff_size = fsize * (0.62 if position == 'tile' else 1.0)
                    c.setFont(font_name, eff_size)
                    c.drawCentredString(0, -eff_size * 0.35, clean_text)
                c.restoreState()

            c.save()
            buf.seek(0)
            stamp_page = PdfReader(buf).pages[0]
            page.merge_page(stamp_page)
        return _save(writer, target)
    except Exception:
        writer.close()
        raise
