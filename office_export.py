"""Spreadsheet tables and appearance-preserving slide export."""
from io import BytesIO
import math




def office_steps(pdf, selected, output, kind, dpi=200):
    if kind == "xlsx":
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
        from openpyxl.utils import get_column_letter
        book = Workbook()
        book.remove(book.active)
        count = 0
        for position, number in enumerate(selected):
            page = pdf[number]
            for index, table in enumerate(page.find_tables().tables):
                data = table.extract()
                if not data:
                    continue
                count += 1
                sheet = book.create_sheet(f"P{number+1}_T{index+1}")
                for row in data:
                    sheet.append([str(value) if value is not None else "" for value in row])
                for row in sheet:
                    for cell in row:
                        # Extracted PDF text is data, never executable spreadsheet formulas.
                        cell.data_type = "s"
                        cell.alignment = Alignment(wrap_text=True, vertical="top")
                for cell in sheet[1]:
                    cell.font = Font(bold=True, color="FFFFFF")
                    cell.fill = PatternFill("solid", fgColor="245AC7")
                for column in range(1, sheet.max_column+1):
                    sheet.column_dimensions[get_column_letter(column)].width = 24
                sheet.freeze_panes = "A2"
            yield position+1, f"{number+1}. sayfanın tabloları incelendi."
        if not count:
            raise ValueError("Seçilen sayfalarda algılanabilir tablo bulunamadı. Taranmış tablolar önce OCR gerektirebilir.")
        book.save(output)
        book.close()
        return
    from pptx import Presentation
    from pptx.util import Emu, Inches
    deck = Presentation()
    rect = pdf[selected[0]].rect
    # PowerPoint uses one common slide size; differently sized pages are fitted.
    width_inches = min(56, max(1, rect.width/72))
    height_inches = min(56, max(1, rect.height/72))
    deck.slide_width = Inches(width_inches)
    deck.slide_height = Inches(height_inches)
    for position, number in enumerate(selected):
        page = pdf[number]
        if math.ceil(page.rect.width*dpi/72) * math.ceil(page.rect.height*dpi/72) > 24_000_000:
            raise ValueError("Sayfa çok büyük. Daha düşük DPI seçin.")
        pixmap = page.get_pixmap(dpi=dpi, alpha=False)
        image = BytesIO(pixmap.tobytes("png"))
        del pixmap
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        scale = min(deck.slide_width/page.rect.width, deck.slide_height/page.rect.height)
        width, height = int(page.rect.width*scale), int(page.rect.height*scale)
        try:
            slide.shapes.add_picture(image, Emu((deck.slide_width-width)//2),
                                     Emu((deck.slide_height-height)//2),
                                     Emu(width), Emu(height))
        finally:
            image.close()
        yield position+1, f"{number+1}. sayfa PowerPoint'e aktarıldı."
    deck.save(output)
