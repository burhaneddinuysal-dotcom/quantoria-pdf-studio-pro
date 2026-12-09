from pathlib import Path
import fitz
import pytest
from export_formats import export_document


def make_table(path):
    with fitz.open() as doc:
        page = doc.new_page(width=400,height=400)
        for x in (30,180,330):
            page.draw_line((x,70),(x,160))
        for y in (70,100,130,160):
            page.draw_line((30,y),(330,y))
        for row, cells in enumerate((("Name","Value"),("Apple","42"),("=1+1","=SUM(A1:A2)"))):
            for col,text in enumerate(cells):
                page.insert_text((40+col*150,90+row*30),text)
        doc.new_page(width=600,height=300).insert_text((30,50),"Second page")
        doc.save(path)


def test_excel_tables_are_editable_and_never_formulas(tmp_path):
    from openpyxl import load_workbook
    source, target = tmp_path/"source.pdf",tmp_path/"tables.xlsx"
    make_table(source)
    export_document(source,target,"xlsx")
    book = load_workbook(target, data_only=False)
    assert book.sheetnames == ["P1_T1"]
    sheet = book.active
    assert sheet["A2"].value == "Apple"
    assert sheet["A3"].value == "=1+1"
    assert sheet["A3"].data_type == "s"
    assert sheet["B3"].value == "=SUM(A1:A2)"
    assert sheet["B3"].data_type == "s"
    book.close()


def test_no_tables_does_not_replace_existing(tmp_path):
    source,target=tmp_path/"source.pdf",tmp_path/"keep.xlsx"
    make_table(source)
    target.write_bytes(b"KEEP")
    with pytest.raises(ValueError,match="tablo"):
        export_document(source,target,"xlsx",pages=[1],overwrite=True)
    assert target.read_bytes()==b"KEEP"


def test_powerpoint_preserves_selected_page_order_as_images(tmp_path):
    from pptx import Presentation
    source,target=tmp_path/"source.pdf",tmp_path/"slides.pptx"
    make_table(source)
    result=export_document(source,target,"pptx",pages=[1,0],dpi=150)
    deck=Presentation(target)
    assert len(deck.slides)==2
    for slide in deck.slides:
        assert len(slide.shapes)==1
        image=slide.shapes[0]
        assert image.width <= deck.slide_width and image.height <= deck.slide_height
    assert deck.slides[0].shapes[0].image.size[0] > deck.slides[0].shapes[0].image.size[1]
    assert "düzenlenemez" in result.notes[0]
