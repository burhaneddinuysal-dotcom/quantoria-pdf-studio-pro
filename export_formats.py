"""Local PDF exports with staged output, cancellation and source protection."""
from dataclasses import dataclass
from html import escape
from pathlib import Path
import math
import os
import re
import shutil
import tempfile
import time

import fitz
from PIL import Image


@dataclass(frozen=True)
class Format:
    key: str
    label: str
    suffix: str
    description: str
    images: bool = False


FORMATS = (
    Format("pdf", "PDF kopyası", ".pdf", "Yeni bir PDF kopyası oluşturur. Kaynak dosya korunur."),
    Format("docx", "Word belgesi • DOCX", ".docx",
           "Seçilebilir metni düzenlenebilir Word belgesine aktarır. Düzen, tablo ve görseller için aktarım biçimi seçilebilir; OCR yapılmaz."),
    Format("xlsx", "Excel tabloları • XLSX", ".xlsx",
           "Algılanan tabloları ayrı Excel sayfalarına aktarır. Sayfa düzeni ve görseller aktarılmaz; tüm PDF içeriğini tabloya dönüştürmez."),
    Format("pptx", "PowerPoint • PPTX (sayfa görüntüleri)", ".pptx",
           "Her sayfayı yüksek çözünürlüklü görsel olarak bir slayda aktarır. Metin ve tablolar doğrudan düzenlenemez."),
    Format("txt", "Düz metin • TXT", ".txt", "Seçilebilir metni UTF-8 metin dosyasına aktarır. Görseller aktarılmaz; OCR yapılmaz."),
    Format("html", "Web sayfası • HTML", ".html", "Seçilebilir metni tek bir HTML dosyasına aktarır. Özgün görseller ve sayfa düzeni aktarılmaz."),
    Format("png", "PNG görselleri", ".png", "Her seçili sayfayı ayrı, kayıpsız PNG görseli olarak kaydeder.", True),
    Format("jpeg", "JPEG görselleri", ".jpg", "Her seçili sayfayı ayrı JPEG görseli olarak kaydeder. Kalite dosya boyutunu etkiler.", True),
    Format("webp", "WebP görselleri", ".webp", "Her seçili sayfayı ayrı WebP görseli olarak kaydeder.", True),
    Format("tiff", "TIFF görselleri", ".tif", "Her seçili sayfayı ayrı, kayıpsız sıkıştırılmış TIFF dosyası olarak kaydeder.", True),
)
FORMAT_MAP = {fmt.key: fmt for fmt in FORMATS}
MAX_PIXELS = 24_000_000


@dataclass(frozen=True)
class ExportProgress:
    done: int
    total: int
    message: str


@dataclass(frozen=True)
class ExportResult:
    files: tuple[Path, ...]
    textless_pages: tuple[int, ...]
    notes: tuple[str, ...] = ()


def _clean_text(text):
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]", "", text)


def _publish(stages, targets, overwrite):
    if len(targets) == 1 and overwrite:
        last_exc = None
        for attempt in range(3):
            try:
                os.replace(stages[0], targets[0])
                return
            except PermissionError as exc:
                last_exc = exc
                time.sleep(0.08 * (attempt + 1))
        try:
            with targets[0].open("wb") as destination, stages[0].open("rb") as source:
                shutil.copyfileobj(source, destination)
            return
        except Exception:
            if last_exc is not None:
                raise last_exc
            raise
    created = []
    try:
        for stage, target in zip(stages, targets):
            # Exclusive creation also protects files created after preflight.
            with target.open("xb") as destination:
                created.append(target)
                with stage.open("rb") as source:
                    shutil.copyfileobj(source, destination)
    except BaseException:
        for target in created:
            target.unlink(missing_ok=True)
        raise


def export_steps(source, destination, format_key, *, pages=None, password=None,
                 dpi=144, quality=90, overwrite=False, word_mode="layout"):
    """Yield progress per page and a final result; close() cancels staged work."""
    if format_key not in FORMAT_MAP:
        raise ValueError("Desteklenmeyen çıktı biçimi.")
    if not 72 <= dpi <= 300 or not 50 <= quality <= 100:
        raise ValueError("Çözünürlük 72–300 DPI, kalite 50–100 arasında olmalıdır.")
    if word_mode not in {"layout", "visual", "text"}:
        raise ValueError("Geçersiz Word aktarım biçimi.")
    fmt = FORMAT_MAP[format_key]
    source = Path(source).resolve()
    initial = source.stat()
    destination = Path(destination).expanduser().resolve()
    with fitz.open(str(source)) as doc:
        if not doc.is_pdf:
            raise ValueError("Kaynak dosya PDF olmalıdır.")
        if doc.needs_pass and not doc.authenticate(password or ""):
            raise ValueError("PDF parolası eksik veya yanlış.")
        selected = list(range(len(doc))) if pages is None else list(dict.fromkeys(pages))
        if not selected or any(type(index) is not int or not 0 <= index < len(doc) for index in selected):
            raise ValueError("Geçerli en az bir sayfa seçin.")
        if fmt.images:
            if not destination.is_dir():
                raise ValueError("Görseller için mevcut bir hedef klasör seçin.")
            targets = [destination / f"{source.stem}_sayfa_{index+1:04d}{fmt.suffix}" for index in selected]
            parent = destination
            overwrite = False
            scale = dpi / 72
            for index in selected:
                rect = doc[index].rect
                if math.ceil(rect.width * scale) * math.ceil(rect.height * scale) > MAX_PIXELS:
                    raise ValueError(f"{index+1}. sayfa bu çözünürlükte çok büyük. Daha düşük DPI seçin.")
        else:
            if destination.suffix.lower() != fmt.suffix:
                raise ValueError(f"Çıktının uzantısı {fmt.suffix} olmalıdır.")
            targets = [destination]
            parent = destination.parent
            if not parent.is_dir():
                raise ValueError("Hedef klasör mevcut değil.")
        for target in targets:
            if target.resolve() == source or (target.exists() and target.samefile(source)):
                raise ValueError("Kaynak PDF üzerine yazılamaz. Farklı bir dosya adı seçin.")
            if target.exists() and not overwrite:
                raise FileExistsError(f"Hedefte dosya mevcut: {target.name}. Başka ad veya klasör seçin.")
        yield ExportProgress(0, len(selected), "Çıktılar hazırlanıyor…")
        textless = []
        notes = ()
        with tempfile.TemporaryDirectory(prefix=".quantoria-export-", dir=parent, ignore_cleanup_errors=True) as temporary:
            stages = [Path(temporary) / f"output_{i}{fmt.suffix}" for i in range(len(targets))]
            if format_key == "pdf":
                if selected == list(range(len(doc))):
                    # Keep signatures, metadata and encryption byte-for-byte for a full copy.
                    shutil.copyfile(source, stages[0])
                else:
                    doc.select(selected)
                    doc.save(str(stages[0]), garbage=4, deflate=True,
                             encryption=fitz.PDF_ENCRYPT_KEEP)
                yield ExportProgress(len(selected), len(selected), "PDF kopyası hazırlandı.")
            elif format_key in {"xlsx", "pptx"}:
                from office_export import office_steps
                for done, message in office_steps(doc, selected, stages[0], format_key, dpi):
                    yield ExportProgress(done, len(selected), message)
                if format_key == "pptx":
                    notes = ("Sayfalar slaytlara görüntü olarak aktarıldı; içerik doğrudan düzenlenemez.",)
                else:
                    notes = ("Yalnızca algılanan tablolar aktarıldı; çıktıyı kontrol edin.",)
            elif format_key == "docx" and word_mode != "text":
                from word_export import word_steps
                for done, message in word_steps(doc, selected, stages[0], word_mode, dpi, source.stem):
                    yield ExportProgress(done, len(selected), message)
                if word_mode == "visual":
                    notes = ("Sayfalar görüntü olarak aktarıldı; metin ve tablolar doğrudan düzenlenemez.",)
                else:
                    notes = ("Karmaşık sayfalarda düzen farklılıkları olabilir; çıktıyı kontrol edin.",)
            else:
                chunks = []
                if format_key == "docx":
                    try:
                        from docx import Document
                    except ImportError as exc:
                        raise ValueError("Word dışa aktarımı için python-docx bileşeni kurulmalıdır.") from exc
                    word = Document()
                    word.core_properties.author = "Quantoria PDF Studio"
                    word.core_properties.title = source.stem
                for position, index in enumerate(selected):
                    page = doc[index]
                    if fmt.images:
                        pixmap = page.get_pixmap(matrix=fitz.Matrix(dpi/72, dpi/72), alpha=False)
                        with Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples) as image:
                            options = {}
                            if format_key in {"jpeg", "webp"}:
                                options["quality"] = quality
                            if format_key == "tiff":
                                options["compression"] = "tiff_deflate"
                            if format_key != "webp":
                                options["dpi"] = (dpi, dpi)
                            image.save(stages[position], format={"jpeg": "JPEG", "tiff": "TIFF"}.get(format_key, format_key.upper()), **options)
                        del pixmap
                    else:
                        text = _clean_text(page.get_text("text", sort=True))
                        if not text.strip():
                            textless.append(index+1)
                            text = "[Bu sayfada çıkarılabilir metin yok. OCR gerekebilir.]"
                        if format_key == "docx":
                            if position:
                                word.add_page_break()
                            word.add_heading(f"Sayfa {index+1}", level=1)
                            for line in text.splitlines():
                                word.add_paragraph(line)
                        elif format_key == "html":
                            chunks.append(f'<section><h2>Sayfa {index+1}</h2><pre>{escape(text)}</pre></section>')
                        else:
                            chunks.append(f"--- Sayfa {index+1} ---\n{text}")
                    yield ExportProgress(position+1, len(selected), f"{index+1}. sayfa hazırlandı.")
                if not fmt.images:
                    if len(textless) == len(selected):
                        raise ValueError("Seçilen sayfalarda çıkarılabilir metin yok. Metin/Word çıktısı için OCR gerekir; görsel biçimlerini kullanabilirsiniz.")
                    if format_key == "docx":
                        word.save(stages[0])
                    elif format_key == "html":
                        html = ('<!doctype html><html lang="tr"><head><meta charset="utf-8">'
                                f'<title>{escape(source.stem)}</title><style>'
                                'body{max-width:960px;margin:40px auto;padding:0 24px;font-family:system-ui,sans-serif;color:#23324b}'
                                'section{margin-bottom:40px;break-after:page}pre{white-space:pre-wrap;font:inherit}'
                                '</style></head><body>' + "\n".join(chunks) + '</body></html>')
                        stages[0].write_text(html, encoding="utf-8")
                    else:
                        stages[0].write_text("\n\n".join(chunks), encoding="utf-8")
            final = source.stat()
            if (initial.st_size, initial.st_mtime_ns) != (final.st_size, final.st_mtime_ns):
                raise ValueError("Kaynak PDF işlem sırasında değişti. Dışa aktarımı yeniden başlatın.")
            _publish(stages, targets, overwrite)
    yield ExportResult(tuple(targets), tuple(textless), notes)


def export_document(source, destination, format_key, **kwargs):
    for step in export_steps(source, destination, format_key, **kwargs):
        if isinstance(step, ExportResult):
            return step
    raise ValueError("Dışa aktarım tamamlanamadı.")
