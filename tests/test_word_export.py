import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from io import BytesIO

import fitz
import pytest
from docx import Document
from docx.oxml.ns import qn
from PIL import Image

from export_formats import export_document, export_steps


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def document(tmp_path):
    path = tmp_path / "layout.pdf"
    with fitz.open() as pdf:
        page = pdf.new_page(width=420, height=595)
        page.insert_text((30, 45), "QUANTORIA TABLE", fontsize=18, fontname="hebo")
        for x in (30, 180, 330):
            page.draw_line((x, 80), (x, 170))
        for y in (80, 110, 140, 170):
            page.draw_line((30, y), (330, y))
        for row, cells in enumerate((("Product", "Quantity"), ("Apple", "12"), ("Pear", "24"))):
            for col, text in enumerate(cells):
                page.insert_text((40 + col * 150, 100 + row * 30), text)
        buffer = BytesIO()
        Image.new("RGB", (60, 40), "#1878dd").save(buffer, format="PNG")
        page.insert_image(fitz.Rect(30, 200, 150, 280), stream=buffer.getvalue())
        page = pdf.new_page(width=595, height=420)
        page.insert_text((30, 45), "SECOND PAGE")
        pdf.new_page(width=420, height=595)
        pdf.save(path)
    return path


def test_editable_layout_preserves_table_images_and_font(document, tmp_path):
    output = tmp_path / "layout.docx"
    result = export_document(document, output, "docx", pages=[0])
    word = Document(output)
    assert len(word.tables) == 1
    assert [[cell.text for cell in row.cells] for row in word.tables[0].rows] == [
        ["Product", "Quantity"], ["Apple", "12"], ["Pear", "24"]]
    assert len(word.inline_shapes) >= 1
    assert any(run.bold and run.font.size.pt == 18 for p in word.paragraphs for run in p.runs)
    assert result.textless_pages == ()
    assert not list(tmp_path.glob(".quantoria-export-*"))


def test_layout_page_selection_order(document, tmp_path):
    output = tmp_path / "ordered.docx"
    export_document(document, output, "docx", pages=[1, 0])
    word = Document(output)
    text = "\n".join(p.text for p in word.paragraphs)
    assert text.index("SECOND PAGE") < text.index("QUANTORIA TABLE")
    assert len(word.sections) == 2


def test_visual_blank_pages_and_orientation(document, tmp_path):
    output = tmp_path / "visual.docx"
    result = export_document(document, output, "docx", pages=[1, 2], word_mode="visual", dpi=200)
    word = Document(output)
    assert len(word.sections) == 2
    assert abs(word.sections[0].page_width.pt - 595) < 1
    assert abs(word.sections[1].page_width.pt - 420) < 1
    anchors = word.element.findall(".//" + qn("wp:anchor"))
    assert len(anchors) == 2
    images = [part for part in word.part.related_parts.values() if part.content_type.startswith("image/")]
    assert len(images) == 2
    with Image.open(BytesIO(images[0].blob)) as image:
        assert image.width == 1653
    assert result.textless_pages == ()
    assert "düzenlenemez" in result.notes[0]


@pytest.mark.parametrize("mode", ["layout", "visual"])
def test_cancel_cleans_temporary_files(document, tmp_path, mode):
    output = tmp_path / "cancel.docx"
    steps = export_steps(document, output, "docx", word_mode=mode)
    next(steps)
    next(steps)
    steps.close()
    assert not output.exists()
    assert not list(tmp_path.glob(".quantoria-export-*"))


def test_layout_failure_preserves_existing(document, tmp_path, monkeypatch):
    from pdf2docx import Converter
    output = tmp_path / "existing.docx"
    output.write_bytes(b"KEEP")
    def fail(*args, **kwargs):
        raise RuntimeError("conversion failure")
    monkeypatch.setattr(Converter, "parse_document", fail)
    with pytest.raises(RuntimeError, match="conversion failure"):
        export_document(document, output, "docx", overwrite=True)
    assert output.read_bytes() == b"KEEP"
    assert not list(tmp_path.glob(".quantoria-export-*"))


def test_dialog_word_modes(qapp, document):
    from export_dialog import ExportDialog
    dialog = ExportDialog(document, 3, initial_format="docx")
    assert dialog.word_mode.currentData() == "layout"
    assert not dialog.dpi.isEnabled()
    dialog.word_mode.setCurrentIndex(1)
    assert dialog.dpi.isEnabled()
    assert dialog.dpi.currentData() == 200
    assert "düzenlenemez" in dialog.description.text()
    dialog.set_busy(True)
    assert not dialog.word_mode.isEnabled()
    assert not dialog.dpi.isEnabled()
    dialog.set_busy(False)
    assert dialog.dpi.isEnabled()
    dialog.close()
