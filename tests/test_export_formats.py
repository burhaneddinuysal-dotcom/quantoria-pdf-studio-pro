from pathlib import Path
import hashlib

import fitz
from PIL import Image
import pytest

from export_formats import export_document, export_steps, ExportProgress


@pytest.fixture
def source(tmp_path):
    path = tmp_path / "sample.pdf"
    font = Path(__file__).resolve().parents[1] / "assets" / "DejaVuSans.ttf"
    with fitz.open() as doc:
        page = doc.new_page(width=300, height=400)
        page.insert_text((25, 70), "İstanbul Türkçe belge", fontname="TestFont", fontfile=str(font))
        page = doc.new_page(width=300, height=400)
        page.insert_text((25, 70), "<script>Visible text</script>")
        doc.new_page(width=300, height=400)
        doc.save(path)
    return path


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_full_pdf_copy_and_page_subset(source, tmp_path):
    original = digest(source)
    copy = tmp_path / "copy.pdf"
    export_document(source, copy, "pdf")
    assert digest(copy) == original
    subset = tmp_path / "subset.pdf"
    export_document(source, subset, "pdf", pages=[1, 0])
    with fitz.open(subset) as doc:
        assert len(doc) == 2
        assert "Visible text" in doc[0].get_text()
        assert "İstanbul" in doc[1].get_text()
    assert digest(source) == original


@pytest.mark.parametrize("kind", ["txt", "html", "docx"])
def test_text_formats_unicode_empty_pages_and_html_escaping(source, tmp_path, kind):
    target = tmp_path / ("result." + kind)
    original = digest(source)
    result = export_document(source, target, kind, word_mode="text")
    assert result.textless_pages == (3,)
    assert result.files == (target,)
    if kind == "docx":
        from docx import Document
        doc = Document(target)
        text = "\n".join(p.text for p in doc.paragraphs)
    else:
        text = target.read_text(encoding="utf-8")
    assert "İstanbul Türkçe belge" in text
    assert "Sayfa 3" in text
    if kind == "html":
        assert "&lt;script&gt;" in text
        assert "<script>" not in text
    assert digest(source) == original


@pytest.mark.parametrize("kind,extension,pil_format", [
    ("png", ".png", "PNG"), ("jpeg", ".jpg", "JPEG"),
    ("webp", ".webp", "WEBP"), ("tiff", ".tif", "TIFF"),
])
def test_image_formats_dimensions_and_selected_page(source, tmp_path, kind, extension, pil_format):
    folder = tmp_path / kind
    folder.mkdir()
    result = export_document(source, folder, kind, pages=[1], dpi=144)
    assert len(result.files) == 1
    assert result.files[0].name == "sample_sayfa_0002" + extension
    with Image.open(result.files[0]) as image:
        assert image.format == pil_format
        assert image.size == (600, 800)
        assert getattr(image, "n_frames", 1) == 1


def test_source_protection_and_existing_outputs(source, tmp_path):
    original = digest(source)
    with pytest.raises(ValueError, match="Kaynak"):
        export_document(source, source, "pdf", overwrite=True)
    target = tmp_path / "existing.txt"
    target.write_text("KEEP", encoding="utf-8")
    with pytest.raises(FileExistsError):
        export_document(source, target, "txt")
    assert target.read_text(encoding="utf-8") == "KEEP"
    export_document(source, target, "txt", overwrite=True, pages=[0])
    assert "İstanbul" in target.read_text(encoding="utf-8")
    assert digest(source) == original


def test_all_textless_rejects_without_replacing_existing(source, tmp_path):
    target = tmp_path / "keep.txt"
    target.write_text("KEEP", encoding="utf-8")
    with pytest.raises(ValueError, match="OCR"):
        export_document(source, target, "txt", pages=[2], overwrite=True)
    assert target.read_text(encoding="utf-8") == "KEEP"
    assert not list(tmp_path.glob(".quantoria-export-*"))


def test_cancel_removes_staged_outputs(source, tmp_path):
    folder = tmp_path / "cancel"
    folder.mkdir()
    steps = export_steps(source, folder, "png")
    assert isinstance(next(steps), ExportProgress)
    next(steps)
    steps.close()
    assert not list(folder.iterdir())


def test_image_collision_is_preflighted(source, tmp_path):
    folder = tmp_path / "collision"
    folder.mkdir()
    existing = folder / "sample_sayfa_0002.png"
    existing.write_bytes(b"KEEP")
    with pytest.raises(FileExistsError):
        export_document(source, folder, "png")
    assert list(folder.iterdir()) == [existing]
    assert existing.read_bytes() == b"KEEP"


def test_commit_failure_rolls_back_new_images(source, tmp_path, monkeypatch):
    import export_formats
    folder = tmp_path / "rollback"
    folder.mkdir()
    original_copy = export_formats.shutil.copyfileobj
    calls = 0

    def fail_second(*args, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError("Disk failure")
        return original_copy(*args, **kwargs)

    monkeypatch.setattr(export_formats.shutil, "copyfileobj", fail_second)
    with pytest.raises(OSError, match="Disk failure"):
        export_document(source, folder, "png", pages=[0, 1], dpi=72)
    assert not list(folder.iterdir())


def test_encrypted_pdf_subset_keeps_password(source, tmp_path):
    encrypted = tmp_path / "locked.pdf"
    with fitz.open(source) as doc:
        doc.save(encrypted, encryption=fitz.PDF_ENCRYPT_AES_256,
                 user_pw="test-password", owner_pw="owner-password")
    output = tmp_path / "selected.pdf"
    with pytest.raises(ValueError, match="parolası"):
        export_document(encrypted, output, "pdf", pages=[1])
    export_document(encrypted, output, "pdf", pages=[1], password="test-password")
    with fitz.open(output) as doc:
        assert doc.needs_pass
        assert doc.authenticate("test-password")
        assert len(doc) == 1
        assert "Visible text" in doc[0].get_text()


def test_changed_source_and_invalid_options(source, tmp_path):
    output = tmp_path / "text.txt"
    steps = export_steps(source, output, "txt", pages=[0])
    next(steps)
    next(steps)
    with source.open("ab") as handle:
        handle.write(b"\n")
    with pytest.raises(ValueError, match="değişti"):
        next(steps)
    assert not output.exists()
    with pytest.raises(ValueError):
        export_document(source, output, "txt", pages=[-1])
    with pytest.raises(ValueError):
        export_document(source, output, "txt", dpi=600)
