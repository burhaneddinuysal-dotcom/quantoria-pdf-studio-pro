"""Local forms, stamps, image signatures and calibrated 2D measurements."""
import math
import shutil
import os
from pathlib import Path
import tempfile
import sys

import fitz

from pro_tools import _document


def save_copy(doc, source, output, overwrite=True):
    source, target = Path(source).resolve(), Path(output).resolve()
    if source == target or (target.exists() and target.samefile(source)):
        raise ValueError("Kaynak PDF üzerine yazılamaz.")
    if not target.parent.is_dir():
        raise ValueError("Hedef klasör mevcut değil.")
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(prefix=".quantoria-tools-", suffix=".pdf",
                                         dir=target.parent, delete=False) as handle:
            temporary = Path(handle.name)
        doc.save(temporary, garbage=4, deflate=True, encryption=fitz.PDF_ENCRYPT_KEEP)
        with fitz.open(temporary) as check:
            if not check.is_pdf:
                raise ValueError("PDF doğrulanamadı.")
        if overwrite:
            os.replace(temporary, target)
        else:
            from export_formats import _publish
            _publish([temporary], [target], False)
        return target
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)


def _page(doc, number):
    if type(number) is not int or not 0 <= number < len(doc):
        raise ValueError("Sayfa numarası geçersiz.")
    return doc[number]


def _area(page, bounds):
    rect = fitz.Rect(bounds)
    if not all(math.isfinite(value) for value in rect) or rect.is_empty or not page.rect.contains(rect):
        raise ValueError("Alan sayfa sınırları içinde olmalıdır.")
    if min(rect.width, rect.height) < 5:
        raise ValueError("Daha büyük bir alan seçin.")
    # The canvas uses displayed (rotated) page coordinates.
    return rect * page.derotation_matrix


def form_fields(source, password=None):
    result = []
    with _document(source, password) as doc:
        for number, page in enumerate(doc):
            for widget in page.widgets() or ():
                result.append({
                    "page": number, "xref": widget.xref, "name": widget.field_name,
                    "type": widget.field_type, "value": widget.field_value,
                    "choices": widget.choice_values or [],
                    "label": widget.field_label or widget.button_caption or "",
                    "readonly": bool(widget.field_flags & fitz.PDF_FIELD_IS_READ_ONLY),
                    "on": widget.on_state() if widget.field_type in {fitz.PDF_WIDGET_TYPE_CHECKBOX, fitz.PDF_WIDGET_TYPE_RADIOBUTTON} else None,
                })
    return result


def create_form_field(source, output, page_index, bounds, name, kind="text",
                      choices=(), password=None):
    name = name.strip()
    if not name or len(name) > 120:
        raise ValueError("1–120 karakterlik bir alan adı girin.")
    if kind not in {"text", "checkbox", "choice"}:
        raise ValueError("Desteklenmeyen form alanı türü.")
    if kind == "choice" and (not choices or any(not str(value).strip() for value in choices)):
        raise ValueError("Açılır liste için seçenek girin.")
    with _document(source, password) as doc:
        for page in doc:
            if any(w.field_name == name for w in page.widgets() or ()):
                raise ValueError("Bu alan adı zaten kullanılıyor.")
        page = _page(doc, page_index)
        area = _area(page, bounds)
        widget = fitz.Widget()
        widget.field_name = name
        widget.field_label = name
        widget.rect = area
        widget.field_type = {"text": fitz.PDF_WIDGET_TYPE_TEXT,
                             "checkbox": fitz.PDF_WIDGET_TYPE_CHECKBOX,
                             "choice": fitz.PDF_WIDGET_TYPE_COMBOBOX}[kind]
        widget.border_width = 1
        widget.border_color = (.2, .4, .7)
        widget.fill_color = (.96, .98, 1)
        widget.text_fontsize = 11
        if kind == "choice":
            widget.choice_values = list(dict.fromkeys(str(value).strip() for value in choices))
        page.add_widget(widget)
        return save_copy(doc, source, output)


def _unicode_appearance(doc, page, widget, value):
    """Keep the field editable, with an embedded Unicode appearance font."""
    font_file = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / "assets" / "DejaVuSans.ttf"
    rect = widget.rect
    font = fitz.Font(fontfile=str(font_file))
    text = value.replace("\n", " ")
    fontsize = widget.text_fontsize or 11
    fontsize = min(fontsize, max(4, rect.height*.5))
    length = font.text_length(text, fontsize=1)
    if length:
        fontsize = max(4, min(fontsize, (rect.width-6)/length))
    with fitz.open() as appearance:
        canvas = appearance.new_page(width=rect.width, height=rect.height)
        canvas.draw_rect(canvas.rect, color=widget.border_color or (0,0,0),
                         fill=widget.fill_color, width=widget.border_width or 0)
        canvas.insert_text((3, rect.height/2+fontsize*.35), text,
                           fontname="QntUnicode", fontfile=str(font_file),
                           fontsize=fontsize, color=widget.text_color or (0,0,0))
        previous = page.get_contents()
        appearance_xref = page.show_pdf_page(rect, appearance, 0, overlay=True)
        # Only use the copied Form XObject as the widget appearance, never as
        # static page content (which would duplicate text on later edits).
        doc.xref_set_key(page.xref, "Contents",
                         "[" + " ".join(f"{xref} 0 R" for xref in previous) + "]")
        doc.xref_set_key(widget.xref, "AP/N", f"{appearance_xref} 0 R")


def fill_form_fields(source, output, updates, password=None):
    with _document(source, password) as doc:
        for item in updates:
            page = _page(doc, item["page"])
            widget = page.load_widget(item["xref"])
            if widget is None or widget.field_name != item["name"]:
                raise ValueError("Form alanları değişti. Formu yeniden açın.")
            if widget.field_flags & fitz.PDF_FIELD_IS_READ_ONLY:
                raise ValueError("Salt okunur form alanı değiştirilemez.")
            value = item["value"]
            if widget.field_type == fitz.PDF_WIDGET_TYPE_CHECKBOX:
                if type(value) is not bool:
                    raise ValueError("Onay kutusu değeri geçersiz.")
                widget.field_value = widget.on_state() if value else "Off"
            elif widget.field_type == fitz.PDF_WIDGET_TYPE_RADIOBUTTON:
                on_val = widget.on_state() or "Yes"
                if isinstance(value, bool):
                    widget.field_value = on_val if value else "Off"
                else:
                    sval = str(value).strip()
                    truthy = sval.lower() in {"1", "true", "yes", "evet", "on", on_val.lower()}
                    widget.field_value = on_val if truthy else "Off"
            elif widget.field_type in {fitz.PDF_WIDGET_TYPE_TEXT, fitz.PDF_WIDGET_TYPE_COMBOBOX,
                                       fitz.PDF_WIDGET_TYPE_LISTBOX}:
                value = str(value)
                if widget.field_type != fitz.PDF_WIDGET_TYPE_TEXT and value not in (widget.choice_values or []):
                    raise ValueError("Liste değeri seçeneklerden biri olmalıdır.")
                if widget.text_maxlen and len(value) > widget.text_maxlen:
                    raise ValueError("Form alanının karakter sınırı aşıldı.")
                widget.field_value = value
            else:
                raise ValueError("Bu form alanı türü burada düzenlenemez.")
            widget.update()
            if widget.field_type == fitz.PDF_WIDGET_TYPE_TEXT and not str(value).isascii():
                _unicode_appearance(doc, page, widget, str(value))
        return save_copy(doc, source, output)


STAMPS = {
    "Onaylandı / APPROVED": fitz.STAMP_Approved,
    "Taslak / DRAFT": fitz.STAMP_Draft,
    "Son sürüm / FINAL": fitz.STAMP_Final,
    "Gizli / CONFIDENTIAL": fitz.STAMP_Confidential,
    "Reddedildi / NOT APPROVED": fitz.STAMP_NotApproved,
}


def add_stamp(source, output, page_index, bounds, stamp, password=None, author="", color: str = "#1d4ed8"):
    clean = (stamp or "").strip()
    if not clean or len(clean) > 80:
        raise ValueError("Geçersiz damga.")
    with _document(source, password) as doc:
        page = _page(doc, page_index)
        rect = _area(page, bounds)
        if clean in STAMPS:
            annotation = page.add_stamp_annot(rect, stamp=STAMPS[clean])
            annotation.set_info(title=author or "Quantoria", content=clean)
            annotation.update()
        else:
            hex_c = color.lstrip("#")
            if len(hex_c) == 6:
                rgb = tuple(int(hex_c[i:i+2], 16) / 255.0 for i in (0, 2, 4))
            else:
                rgb = (0.11, 0.31, 0.85)
            fill = tuple(min(1.0, c * 0.12 + 0.88) for c in rgb)
            w, h = max(10.0, rect.width), max(10.0, rect.height)
            font_file = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / "assets" / "DejaVuSans.ttf"
            with fitz.open() as card:
                card_page = card.new_page(width=w, height=h)
                card_page.draw_rect(fitz.Rect(1.5, 1.5, w - 1.5, h - 1.5), color=rgb, fill=fill, width=2.0)
                if font_file.is_file():
                    card_page.insert_font(fontname="QntStamp", fontfile=str(font_file))
                    fname = "QntStamp"
                else:
                    fname = "helv"
                fontsize = max(8.0, min(20.0, h * 0.42))
                inserted = -1
                while fontsize >= 6.0:
                    box = fitz.Rect(6.0, max(2.0, (h - fontsize * 1.4) / 2.0), w - 6.0, h - 2.0)
                    inserted = card_page.insert_textbox(
                        box,
                        clean,
                        fontsize=fontsize,
                        fontname=fname,
                        color=rgb,
                        align=fitz.TEXT_ALIGN_CENTER,
                    )
                    if inserted >= 0:
                        break
                    fontsize -= 1.5
                if inserted < 0:
                    card_page.insert_text((6.0, h * 0.65), clean[:28], fontsize=8.0, fontname=fname, color=rgb)
                page.show_pdf_page(rect, card, 0, overlay=True)
            annot = page.add_rect_annot(rect)
            annot.set_colors(stroke=rgb)
            annot.set_border(width=0.8)
            annot.set_info(title=author or "Quantoria", content=clean)
            annot.update()
        return save_copy(doc, source, output)


def add_image_signature(source, output, page_index, bounds, image, password=None):
    if Path(image).suffix.lower() not in {".png", ".jpg", ".jpeg"}:
        raise ValueError("İmza için PNG veya JPEG seçin.")
    with _document(source, password) as doc:
        page = _page(doc, page_index)
        page.insert_image(_area(page, bounds), filename=str(image), keep_proportion=True)
        return save_copy(doc, source, output)


def measure_distance(start, end, unit="mm", ratio=1.0):
    if unit not in {"mm", "cm", "m", "in"} or not math.isfinite(ratio) or ratio <= 0:
        raise ValueError("Ölçek ve birim geçersiz.")
    values = tuple(start) + tuple(end)
    if len(values) != 4 or any(not math.isfinite(value) for value in values):
        raise ValueError("Ölçüm noktaları geçersiz.")
    points = math.hypot(end[0]-start[0], end[1]-start[1])
    return points / 72 * {"in": 1, "mm": 25.4, "cm": 2.54, "m": .0254}[unit] * ratio


def add_measurement(source, output, page_index, start, end, unit="mm", ratio=1.0,
                    password=None, author=""):
    value = measure_distance(start, end, unit, ratio)
    if value <= 0:
        raise ValueError("İki farklı nokta seçin.")
    with _document(source, password) as doc:
        page = _page(doc, page_index)
        if not all(page.rect.contains(fitz.Point(point)) for point in (start, end)):
            raise ValueError("Noktalar sayfa içinde olmalıdır.")
        annotation = page.add_line_annot(fitz.Point(start) * page.derotation_matrix,
                                         fitz.Point(end) * page.derotation_matrix)
        annotation.set_colors(stroke=(.1, .5, .8))
        annotation.set_info(title=author or "Quantoria",
                            content=f"{value:.3f} {unit} | scale 1:{ratio:g}")
        annotation.update()
        return save_copy(doc, source, output)
