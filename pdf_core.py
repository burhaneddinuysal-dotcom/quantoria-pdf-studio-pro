"""Document operations for Quantoria PDF Studio. No GUI dependencies."""
from __future__ import annotations

import os
import tempfile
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


def delete_pages(path: str, page_indices: list[int], output: str, password: str | None = None) -> Path:
    target = _check_output(output, [path])
    reader = _read(path, password)
    remove = set(page_indices)
    if not remove or any(i < 0 or i >= len(reader.pages) for i in remove):
        raise ValueError('Geçerli sayfa numarası seçilmedi.')
    if len(remove) >= len(reader.pages):
        raise ValueError('Belgenin bütün sayfaları silinemez.')
    writer = PdfWriter()
    try:
        for i, page in enumerate(reader.pages):
            if i not in remove:
                writer.add_page(page)
        return _save(writer, target)
    except Exception:
        writer.close()
        raise


def rotate(path: str, page_indices: list[int], degrees: int, output: str, password: str | None = None) -> Path:
    if degrees not in (90, 180, 270):
        raise ValueError('Döndürme açısı 90, 180 veya 270 olmalıdır.')
    target = _check_output(output, [path])
    reader = _read(path, password)
    indexes = set(page_indices)
    if not indexes or any(i < 0 or i >= len(reader.pages) for i in indexes):
        raise ValueError('Geçerli sayfa numarası seçilmedi.')
    writer = PdfWriter()
    try:
        for i, page in enumerate(reader.pages):
            if i in indexes:
                page.rotate(degrees)
            writer.add_page(page)
        return _save(writer, target)
    except Exception:
        writer.close()
        raise


def encrypt(path: str, output: str, password: str, source_password: str | None = None) -> Path:
    if not password:
        raise ValueError('Boş parola kullanılamaz.')
    target = _check_output(output, [path])
    reader = _read(path, source_password)
    writer = PdfWriter()
    try:
        writer.append(reader)
        writer.encrypt(password, algorithm='AES-256')
        return _save(writer, target)
    except Exception:
        writer.close()
        raise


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
    """Reorder all pages according to a zero-based permutation."""
    target = _check_output(output, [path])
    reader = _read(path, password)
    if len(order) != len(reader.pages) or set(order) != set(range(len(reader.pages))):
        raise ValueError('Sıralama tüm sayfaları tam bir kez içermelidir.')
    writer = PdfWriter()
    try:
        for index in order:
            writer.add_page(reader.pages[index])
        return _save(writer, target)
    except Exception:
        writer.close()
        raise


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
    """Add a PDF sticky-note annotation (not a flattened visual text overlay)."""
    from pypdf.annotations import Text
    reader = _read(path, password)
    target = _check_output(output, [path])
    if not 0 <= page_index < len(reader.pages):
        raise ValueError('Geçersiz sayfa.')
    if not text.strip():
        raise ValueError('Not boş olamaz.')
    if not (0 <= x_fraction <= 1 and 0 <= y_fraction <= 1):
        raise ValueError('Not koordinatı 0-1 arasında olmalıdır.')
    writer = PdfWriter()
    try:
        writer.append(reader)
        p = writer.pages[page_index]
        box = p.mediabox
        left, bottom = float(box.left), float(box.bottom)
        width, height = float(box.width), float(box.height)
        x, y = left + width*x_fraction, bottom + height*y_fraction
        note = Text(rect=(x, y, x+22, y+22), text=text.strip(), open=False)
        if author:
            from pypdf.generic import NameObject, TextStringObject
            note[NameObject("/T")] = TextStringObject(author)
        writer.add_annotation(page_number=page_index, annotation=note)
        return _save(writer, target)
    except Exception:
        writer.close()
        raise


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


def add_text_box(path: str, page_index: int, text: str, output: str,
                 password: str | None = None) -> Path:
    from pypdf.annotations import FreeText
    if not text.strip(): raise ValueError('Metin boş olamaz.')
    reader=_read(path,password)
    if not 0<=page_index<len(reader.pages): raise ValueError('Geçersiz sayfa.')
    target=_check_output(output,[path])
    writer=PdfWriter()
    try:
        writer.append(reader)
        box=writer.pages[page_index].mediabox
        x=float(box.left)+float(box.width)*.12
        y=float(box.bottom)+float(box.height)*.55
        writer.add_annotation(page_number=page_index, annotation=FreeText(
            text=text.strip(), rect=(x,y,x+min(340,float(box.width)*.75),y+90),
            font_size='14pt', font_color='17315f', background_color='fff6d7'))
        return _save(writer,target)
    except Exception:
        writer.close(); raise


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
        if not any(fitz.Rect(w[:4]).intersects(box) for w in page.get_text('words')):
            raise ValueError('Seçilen alanda düzenlenebilir metin bulunamadı. OCR gerekebilir.')
        # Redact content, rather than merely painting white over an underlying word.
        page.add_redact_annot(box, fill=(1, 1, 1), cross_out=False)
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
            # Expand towards right, but not onto another line. Warn if text cannot fit.
            area = fitz.Rect(box.x0, max(0,box.y0-1), min(page.rect.x1-8, max(box.x1+20, box.x0+max(40, len(new_text)*8))), min(page.rect.y1, box.y1+5))
            inserted = False
            for size in (max(7.0,min(18.0, box.height*.82)), 12.0, 10.0, 8.0, 6.0):
                # one line only; failed attempts do not write anything
                result = page.insert_textbox(area, new_text, fontsize=size, fontname=fname, color=(0,0,0), overlay=True)
                if result >= 0:
                    inserted=True
                    break
            if not inserted:
                raise ValueError('Yeni metin seçilen alana sığmadı. Daha kısa metin deneyin.')
        with tempfile.NamedTemporaryFile(mode='wb', suffix='.pdf', prefix='.quantoria-edit-',dir=target.parent,delete=False) as f:
            tmp=Path(f.name)
        # garbage=4 removes unreachable streams (including redacted original text).
        doc.save(str(tmp), garbage=4, deflate=True)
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


def words_on_page(path: str, page_index: int, password: str | None = None):
    """Return selectable PDF words in page coordinates (top-left origin)."""
    import fitz
    with fitz.open(path) as document:
        if document.needs_pass and not document.authenticate(password or ''):
            raise ValueError('PDF parolası hatalı.')
        if not 0 <= page_index < len(document):
            raise ValueError('Geçersiz sayfa.')
        return [tuple(word) for word in document[page_index].get_text('words',sort=True)]


def selected_word_range(words, start, end):
    """Map a mouse drag onto a contiguous range of PDF words, with lines preserved.

    Returns (copyable text, selected rectangles, combined bbox). Pure function,
    independent of Qt so it can be tested headlessly.
    """
    if not words:
        return '', [], None
    def nearest(point):
        px,py=point
        def distance(w):
            x0,y0,x1,y1=w[:4]
            return (max(x0-px,0,px-x1)**2+max(y0-py,0,py-y1)**2)
        return min(range(len(words)),key=lambda i:distance(words[i]))
    first,last=sorted((nearest(start),nearest(end)))
    selected=words[first:last+1]
    output=[]
    previous=None
    for w in selected:
        block,line=w[5:7]
        if previous is not None:
            output.append('\n' if previous!=(block,line) else ' ')
        output.append(w[4])
        previous=(block,line)
    rects=[tuple(map(float,w[:4])) for w in selected]
    bbox=(min(r[0] for r in rects), min(r[1] for r in rects),
          max(r[2] for r in rects), max(r[3] for r in rects))
    return ''.join(output),rects,bbox


def nearest_word_index(words, point: tuple[float, float]) -> int | None:
    """Return index of the nearest word in ``words`` to PDF coordinate ``point``."""
    if not words:
        return None
    px, py = float(point[0]), float(point[1])

    def _dist(w):
        x0, y0, x1, y1 = w[:4]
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
        doc.save(str(tmp),garbage=4,deflate=True)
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
