"""Offline OCR adds an invisible text layer while retaining original page objects."""
from dataclasses import dataclass
import shutil
import tempfile
from contextlib import contextmanager
import math
from pathlib import Path
import sys

import fitz

from advanced_pdf_tools import save_copy
from pro_tools import _document


@dataclass(frozen=True)
class OcrProgress:
    done: int
    total: int
    recognized: int
    skipped: int
    message: str


@dataclass(frozen=True)
class OcrResult:
    output: Path
    recognized: int
    skipped: int


def model_directory():
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / "assets" / "tessdata"


def installed_languages():
    return [code for code in ("tur", "eng") if (model_directory() / (code + ".traineddata")).is_file()]


@contextmanager
def ocr_model_path(languages):
    # Tesseract's Windows file API cannot reliably open non-ASCII paths.
    directory = model_directory()
    if str(directory).isascii():
        yield str(directory)
        return
    with tempfile.TemporaryDirectory(prefix="quantoria-ocr-models-") as temporary:
        destination = Path(temporary)
        for code in languages:
            shutil.copyfile(directory / (code + ".traineddata"), destination / (code + ".traineddata"))
        path = str(destination)
        if not path.isascii() and sys.platform == "win32":
            import ctypes
            buffer = ctypes.create_unicode_buffer(32768)
            count = ctypes.windll.kernel32.GetShortPathNameW(path, buffer, len(buffer))
            if 0 < count < len(buffer):
                path = buffer.value
        if not path.isascii():
            raise ValueError("OCR modelleri için Türkçe karakter içermeyen bir geçici klasör gerekir.")
        yield path


def ocr_steps(source, output, *, password=None, pages=None, language="tur+eng", dpi=200,
              overwrite=False):
    source, output = Path(source).resolve(), Path(output).resolve()
    if source == output or (output.exists() and output.samefile(source)):
        raise ValueError("OCR için farklı bir çıktı adı seçin.")
    if output.suffix.lower() != ".pdf":
        raise ValueError("OCR çıktısı PDF olmalıdır.")
    if output.exists() and not overwrite:
        raise FileExistsError("Çıktı dosyası zaten var.")
    if dpi not in (150, 200, 300):
        raise ValueError("OCR çözünürlüğü 150, 200 veya 300 DPI olmalıdır.")
    languages = language.split("+")
    if not languages or any(code not in installed_languages() for code in languages):
        raise ValueError("Seçilen OCR dil modeli kurulu değil.")
    initial = source.stat()
    recognized = skipped = 0
    with _document(source, password) as doc, ocr_model_path(languages) as tessdata:
        selected = list(range(len(doc))) if pages is None else list(dict.fromkeys(pages))
        if not selected or any(type(n) is not int or not 0 <= n < len(doc) for n in selected):
            raise ValueError("Geçersiz OCR sayfa seçimi.")
        yield OcrProgress(0, len(selected), 0, 0, "Yerel OCR hazırlanıyor…")
        for position, number in enumerate(selected):
            page = doc[number]
            if page.get_text("text").strip():
                skipped += 1
                message = f"{number+1}. sayfada metin var; yeniden OCR yapılmadı."
            else:
                rotation = page.rotation
                try:
                    page.set_rotation(0)
                    area = page.rect
                    if math.ceil(area.width*dpi/72) * math.ceil(area.height*dpi/72) > 24_000_000:
                        raise ValueError(f"{number+1}. sayfa çok büyük. Daha düşük DPI seçin.")
                    pixmap = page.get_pixmap(dpi=dpi, alpha=False, annots=False)
                    try:
                        data = pixmap.pdfocr_tobytes(language=language, tessdata=tessdata)
                    finally:
                        del pixmap
                    with fitz.open("pdf", data) as text_pdf:
                        ocr_page = text_pdf[0]
                        if ocr_page.get_text("text").strip():
                            # Remove the duplicate raster; keep OCR's invisible text.
                            for xref in {image[0] for image in ocr_page.get_images(full=True)}:
                                ocr_page.delete_image(xref)
                            page.show_pdf_page(area, text_pdf, 0, overlay=False)
                            recognized += 1
                            message = f"{number+1}. sayfaya aranabilir metin eklendi."
                        else:
                            message = f"{number+1}. sayfada OCR metni bulunamadı."
                finally:
                    page.set_rotation(rotation)
            yield OcrProgress(position+1, len(selected), recognized, skipped, message)
        final = source.stat()
        if (initial.st_size, initial.st_mtime_ns) != (final.st_size, final.st_mtime_ns):
            raise ValueError("Kaynak PDF işlem sırasında değişti.")
        if output.exists() and not overwrite:
            raise FileExistsError("Çıktı dosyası işlem sırasında oluşturuldu.")
        save_copy(doc, source, output, overwrite=overwrite)
    yield OcrResult(output, recognized, skipped)
