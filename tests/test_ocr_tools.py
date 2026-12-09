from pathlib import Path

import fitz
import pytest

from ocr_tools import ocr_steps, OcrResult, installed_languages


@pytest.fixture
def scanned(tmp_path):
    path = tmp_path/"scanned.pdf"
    with fitz.open() as original:
        page = original.new_page(width=500, height=250)
        page.insert_text((35,90), "QUANTORIA OCR TEST", fontsize=26)
        pixmap = page.get_pixmap(dpi=150)
        with fitz.open() as scan:
            page = scan.new_page(width=500, height=250)
            page.insert_image(page.rect, stream=pixmap.tobytes("png"))
            page.insert_link({"kind": fitz.LINK_URI, "from": fitz.Rect(10,10,30,30),
                              "uri": "https://example.org"})
            scan.new_page().insert_text((30,50), "Existing searchable text")
            scan.save(path)
    return path


@pytest.mark.parametrize("rotation", [0, 90])
def test_real_ocr_retains_appearance_and_links(scanned, tmp_path, rotation):
    assert "eng" in installed_languages()
    source = scanned
    if rotation:
        source = tmp_path/"rotated.pdf"
        with fitz.open(scanned) as doc:
            doc[0].set_rotation(rotation)
            doc.save(source)
    original = source.read_bytes()
    with fitz.open(source) as doc:
        before = doc[0].get_pixmap().samples
        assert not doc[0].get_text().strip()
    target = tmp_path/"ocr.pdf"
    steps = list(ocr_steps(source, target, language="eng", dpi=150))
    result = steps[-1]
    assert isinstance(result, OcrResult)
    assert result.recognized == 1 and result.skipped == 1
    with fitz.open(target) as doc:
        assert "QUANTORIA" in doc[0].get_text().upper()
        assert doc[0].rotation == rotation
        assert doc[0].get_pixmap().samples == before
        assert doc[0].get_links()[0]["uri"] == "https://example.org"
        assert "Existing searchable text" in doc[1].get_text()
    assert source.read_bytes() == original


def test_ocr_cancel_and_target_protection(scanned, tmp_path):
    target = tmp_path/"cancel.pdf"
    steps = ocr_steps(scanned, target, language="eng")
    next(steps)
    next(steps)
    steps.close()
    assert not target.exists()
    target.write_bytes(b"KEEP")
    with pytest.raises(FileExistsError):
        list(ocr_steps(scanned, target, language="eng"))
    assert target.read_bytes() == b"KEEP"
    with pytest.raises(ValueError, match="farklı"):
        list(ocr_steps(scanned, scanned, language="eng"))
    with pytest.raises(ValueError, match="kurulu"):
        list(ocr_steps(scanned, tmp_path/"bad.pdf", language="xyz"))


def test_ocr_preserves_encrypted_output(scanned, tmp_path):
    encrypted, output = tmp_path/"locked.pdf", tmp_path/"locked_ocr.pdf"
    with fitz.open(scanned) as doc:
        doc.save(encrypted, encryption=fitz.PDF_ENCRYPT_AES_256,
                 user_pw="secret", owner_pw="owner")
    result = list(ocr_steps(encrypted, output, language="eng", dpi=150, password="secret"))[-1]
    assert result.recognized == 1
    with fitz.open(output) as doc:
        assert doc.needs_pass
        assert doc.authenticate("secret")
        assert "QUANTORIA" in doc[0].get_text().upper()
