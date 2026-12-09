"""Layout-aware and appearance-preserving Word conversion."""
from io import BytesIO
import math

import fitz
from docx import Document
from docx.enum.section import WD_SECTION_START
from docx.oxml import OxmlElement
from docx.shared import Pt


WORD_DESCRIPTIONS = {
    "layout": "Metin, tablo, görsel ve sayfa düzenini düzenlenebilir Word öğelerine dönüştürür. Karmaşık belgelerde düzen farklılıkları olabilir; OCR yapılmaz.",
    "visual": "Sayfaları yüksek çözünürlüklü görüntü olarak Word'e yerleştirir. Görünüm korunur; metin ve tablolar Word içinde doğrudan düzenlenemez.",
    "text": "Seçilebilir metni düzenlenebilir paragraflara aktarır. Tablo düzeni ve görseller aktarılmaz; OCR yapılmaz.",
}


def _anchor(inline):
    """Position a full-page image independently of paragraph line height."""
    anchor = OxmlElement("wp:anchor")
    for key, value in dict(distT="0", distB="0", distL="0", distR="0",
                           simplePos="0", relativeHeight="0", behindDoc="1",
                           locked="0", layoutInCell="1", allowOverlap="1").items():
        anchor.set(key, value)
    simple = OxmlElement("wp:simplePos")
    simple.set("x", "0")
    simple.set("y", "0")
    anchor.append(simple)
    for axis in ("H", "V"):
        position = OxmlElement("wp:position" + axis)
        position.set("relativeFrom", "page")
        offset = OxmlElement("wp:posOffset")
        offset.text = "0"
        position.append(offset)
        anchor.append(position)
    for child in list(inline):
        if child.tag.endswith("}docPr"):
            anchor.append(OxmlElement("wp:wrapNone"))
        anchor.append(child)
    inline.getparent().replace(inline, anchor)


def word_steps(pdf, selected, destination, mode, dpi, title):
    if mode == "visual":
        word = Document()
        style = word.styles["Normal"]
        style.font.size = Pt(1)
        style.paragraph_format.space_before = Pt(0)
        style.paragraph_format.space_after = Pt(0)
        style.paragraph_format.line_spacing = Pt(1)
        for position, index in enumerate(selected):
            page = pdf[index]
            rect = page.rect
            if math.ceil(rect.width * dpi / 72) * math.ceil(rect.height * dpi / 72) > 24_000_000:
                raise ValueError(f"{index+1}. sayfa çok büyük. Daha düşük DPI seçin.")
            section = word.sections[0] if not position else word.add_section(WD_SECTION_START.NEW_PAGE)
            section.page_width, section.page_height = Pt(rect.width), Pt(rect.height)
            section.top_margin = section.bottom_margin = Pt(0)
            section.left_margin = section.right_margin = Pt(0)
            section.header_distance = section.footer_distance = Pt(0)
            pixmap = page.get_pixmap(dpi=dpi, alpha=False)
            image = BytesIO(pixmap.tobytes("png"))
            del pixmap
            try:
                picture = word.add_paragraph().add_run().add_picture(
                    image, width=Pt(rect.width), height=Pt(rect.height))
                _anchor(picture._inline)
            finally:
                image.close()
            yield position + 1, f"{index+1}. sayfanın görünümü Word'e aktarıldı."
        word.core_properties.author = "Quantoria PDF Studio"
        word.core_properties.title = title
        word.save(destination)
        return

    try:
        from pdf2docx import Converter
    except ImportError as exc:
        raise ValueError("Düzeni koruyan Word aktarımı için pdf2docx bileşeni kurulmalıdır.") from exc
    # Work on selected pages in user order; never decrypt or modify the source on disk.
    prepared = destination.with_suffix(".layout.pdf")
    converter = None
    try:
        with fitz.open() as subset:
            for index in selected:
                subset.insert_pdf(pdf, from_page=index, to_page=index)
            subset.save(prepared)
        converter = Converter(str(prepared))
        settings = converter.default_settings
        settings.update(ignore_page_error=False, raw_exceptions=True, multi_processing=False)
        yield 0, "Sayfa düzeni ve tablolar analiz ediliyor…"
        converter.load_pages()
        converter.parse_document(**settings)
        word = Document()
        for position, page in enumerate(converter.pages):
            page.parse(**settings)
            page.make_docx(word)
            yield position + 1, f"{selected[position]+1}. sayfanın düzeni Word'e aktarıldı."
        word.core_properties.author = "Quantoria PDF Studio"
        word.core_properties.title = title
        word.save(destination)
    finally:
        if converter is not None:
            converter.close()
        prepared.unlink(missing_ok=True)
