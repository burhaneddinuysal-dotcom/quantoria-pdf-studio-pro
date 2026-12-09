import hashlib
from pathlib import Path

import fitz
from PIL import Image
import pytest

from advanced_pdf_tools import (
    create_form_field, form_fields, fill_form_fields, add_stamp,
    add_image_signature, add_measurement, measure_distance, STAMPS,
)


@pytest.fixture
def source(tmp_path):
    path = tmp_path / "source.pdf"
    with fitz.open() as doc:
        doc.new_page(width=400, height=500).insert_text((30, 40), "Original content")
        doc.save(path)
    return path


def test_create_and_fill_form_fields(source, tmp_path):
    original = source.read_bytes()
    one, two, three, filled = [tmp_path / (name + ".pdf") for name in ("one","two","three","filled")]
    create_form_field(source, one, 0, (30,70,230,100), "Full name")
    create_form_field(one, two, 0, (30,120,50,140), "Consent", "checkbox")
    create_form_field(two, three, 0, (30,160,230,190), "Department", "choice", ("Sales", "Engineering"))
    fields = form_fields(three)
    updates = [{**field, "value": {"Full name": "Çağrı ŞİMŞEK", "Consent": True,
                                  "Department": "Engineering"}[field["name"]]} for field in fields]
    fill_form_fields(three, filled, updates)
    values = {field["name"]: field["value"] for field in form_fields(filled)}
    assert values["Full name"] == "Çağrı ŞİMŞEK"
    assert values["Consent"] != "Off"
    assert values["Department"] == "Engineering"
    assert source.read_bytes() == original
    with fitz.open(filled) as doc:
        assert "Original content" in doc[0].get_text()
        page = doc[0]
        assert len(list(page.widgets())) == 3
        # A correct field value is insufficient: the saved appearance must
        # visibly contain the Turkish text, without static duplicate content.
        rect = fitz.Rect(34,75,225,97)
        pixmap = page.get_pixmap(clip=rect, dpi=100)
        assert sum(value < 70 for value in pixmap.samples) > 100
        widget = next(item for item in page.widgets() if item.field_name == "Full name")
        page.delete_widget(widget)
        assert "Çağrı" not in page.get_text("text")


def test_validation_and_source_protection(source, tmp_path):
    with pytest.raises(ValueError, match="Kaynak"):
        create_form_field(source, source, 0, (20,50,100,80), "x")
    with pytest.raises(ValueError):
        create_form_field(source, tmp_path/"bad.pdf", 0, (-1,20,60,80), "x")
    target = tmp_path/"field.pdf"
    create_form_field(source, target, 0, (20,50,100,80), "x")
    with pytest.raises(ValueError, match="zaten"):
        create_form_field(target, tmp_path/"duplicate.pdf", 0, (20,100,100,130), "x")
    assert not list(tmp_path.glob(".quantoria-tools-*"))


def test_readonly_fields_are_not_changed(source, tmp_path):
    field_pdf, locked_pdf = tmp_path/"field.pdf", tmp_path/"locked.pdf"
    create_form_field(source, field_pdf, 0, (20,50,200,80), "x")
    with fitz.open(field_pdf) as doc:
        page = doc[0]
        widget = next(page.widgets())
        widget.field_flags |= fitz.PDF_FIELD_IS_READ_ONLY
        widget.update()
        doc.save(locked_pdf)
    field = form_fields(locked_pdf)[0]
    with pytest.raises(ValueError, match="Salt"):
        fill_form_fields(locked_pdf, tmp_path/"bad.pdf", [{**field, "value": "new"}])


def test_rotated_page_and_encryption(source, tmp_path):
    encrypted, output = tmp_path/"encrypted.pdf", tmp_path/"output.pdf"
    with fitz.open(source) as doc:
        doc[0].set_rotation(90)
        doc.save(encrypted, encryption=fitz.PDF_ENCRYPT_AES_256,
                 user_pw="secret", owner_pw="owner")
    create_form_field(encrypted, output, 0, (30,30,150,60), "x", password="secret")
    with fitz.open(output) as doc:
        assert doc.needs_pass
        assert doc.authenticate("secret")
        page = doc[0]
        widget = next(page.widgets())
        assert (widget.rect * page.rotation_matrix) == fitz.Rect(30,30,150,60)


def test_stamp_signature_and_measurement(source, tmp_path):
    stamp, signature, measured = [tmp_path/(name+".pdf") for name in ("stamp","signature","measured")]
    add_stamp(source, stamp, 0, (30,80,220,150), next(iter(STAMPS)), author="Test Author")
    with fitz.open(stamp) as doc:
        page = doc[0]
        annotation = next(page.annots())
        assert annotation.info["title"] == "Test Author"
    image = tmp_path/"signature.png"
    Image.new("RGBA", (100, 30), (10, 30, 90, 255)).save(image)
    add_image_signature(stamp, signature, 0, (30,180,230,240), image)
    with fitz.open(signature) as doc:
        assert doc[0].get_images()
    assert measure_distance((0,0), (72,0), "mm") == pytest.approx(25.4)
    assert measure_distance((0,0), (72,0), "m", 100) == pytest.approx(2.54)
    add_measurement(signature, measured, 0, (30,300), (102,300), "mm", author="Measure")
    with fitz.open(measured) as doc:
        page = doc[0]
        annotations = list(page.annots())
        assert "25.400 mm" in annotations[-1].info["content"]


def test_unicode_form_visible_in_pdfium_viewer(source, tmp_path):
    import pypdfium2 as pdfium
    field, filled = tmp_path/"field.pdf", tmp_path/"filled.pdf"
    create_form_field(source, field, 0, (30,70,230,100), "name")
    item = form_fields(field)[0]
    fill_form_fields(field, filled, [{**item, "value": "Çağrı ŞİMŞEK"}])
    with pdfium.PdfDocument(str(filled)) as doc:
        doc.init_forms()
        page = doc[0]
        bitmap = page.render(scale=1)
        image = bitmap.to_pil()
        try:
            # Check the interior of the form, excluding its blue border.
            crop = image.crop((34,74,225,97)).convert("RGB")
            assert sum(value < 80 for value in crop.convert("L").tobytes()) > 40
        finally:
            image.close()
            bitmap.close()
            page.close()
