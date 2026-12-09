from pathlib import Path
import fitz
import pytest

from action_wizard import batch_steps, BatchResult


def make_pdf(path, title="Private title"):
    with fitz.open() as doc:
        doc.new_page().insert_text((40,50), "BATCH TEST")
        doc.set_metadata({"title": title, "author": "Original author"})
        doc.save(path)


def test_workflow_creates_copy_and_preserves_source(tmp_path):
    source = tmp_path/"source.pdf"
    make_pdf(source)
    original = source.read_bytes()
    folder = tmp_path/"output"
    folder.mkdir()
    results = list(batch_steps([source], folder, ["metadata","numbers","optimize"]))
    result = results[-1]
    assert isinstance(result, BatchResult) and not result.error
    with fitz.open(result.output) as doc:
        assert not doc.metadata.get("author")
        assert "BATCH TEST" in doc[0].get_text()
        assert "1" in doc[0].get_text()
    assert source.read_bytes() == original
    assert not list(folder.glob(".quantoria-batch-*"))


def test_cancel_and_existing_output_are_preserved(tmp_path):
    source = tmp_path/"source.pdf"
    make_pdf(source)
    folder = tmp_path/"output"
    folder.mkdir()
    steps = batch_steps([source], folder, ["metadata","optimize"])
    next(steps)
    steps.close()
    assert not list(folder.iterdir())
    existing = folder/"source_islenmis.pdf"
    existing.write_bytes(b"KEEP")
    with pytest.raises(FileExistsError):
        list(batch_steps([source], folder, ["optimize"]))
    assert existing.read_bytes() == b"KEEP"


def test_failed_file_does_not_prevent_next_file(tmp_path):
    bad, good = tmp_path/"bad.pdf", tmp_path/"good.pdf"
    bad.write_bytes(b"not a PDF")
    make_pdf(good)
    folder = tmp_path/"output"
    folder.mkdir()
    results = [step for step in batch_steps([bad,good], folder, ["optimize"]) if isinstance(step, BatchResult)]
    assert results[0].error and not results[1].error
    assert Path(results[1].output).is_file()
