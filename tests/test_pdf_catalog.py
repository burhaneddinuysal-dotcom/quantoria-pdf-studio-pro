from pathlib import Path
import fitz
from pdf_catalog import PdfCatalog


def make_pdf(path, texts):
    with fitz.open() as doc:
        for text in texts:
            page = doc.new_page()
            page.insert_text((40, 60), text)
        doc.save(path)


def test_persistent_page_search_literal_terms_and_refresh(tmp_path):
    folder = tmp_path / "pdfs"
    folder.mkdir()
    pdf = folder / "sample.pdf"
    make_pdf(pdf, ["alpha contract", "beta invoice"])
    db = tmp_path / "catalog.db"
    catalog = PdfCatalog(db)
    assert list(catalog.update_steps(folder))[-1][1] == "Dizine alındı"
    catalog.close()
    catalog = PdfCatalog(db)
    rows = catalog.search("beta invoice")
    assert len(rows) == 1 and rows[0][1] == 2
    assert catalog.search('alpha OR beta') == []
    assert list(catalog.update_steps(folder))[0][1] == "Güncel"
    pdf.unlink()
    make_pdf(pdf, ["replacement"])
    list(catalog.update_steps(folder))
    assert catalog.search("alpha") == []
    assert len(catalog.search("replacement")) == 1
    pdf.unlink()
    list(catalog.update_steps(folder))
    assert catalog.search("replacement") == []
    catalog.close()


def test_cancel_keeps_committed_documents_and_other_folders(tmp_path):
    first, second = tmp_path / "one", tmp_path / "two"
    first.mkdir()
    second.mkdir()
    make_pdf(first / "a.pdf", ["first"])
    make_pdf(first / "b.pdf", ["second"])
    make_pdf(second / "c.pdf", ["outside"])
    catalog = PdfCatalog(tmp_path / "catalog.db")
    list(catalog.update_steps(second))
    steps = catalog.update_steps(first)
    while next(steps)[1] != "Dizine alındı":
        pass
    steps.close()
    assert len(catalog.search("first")) == 1
    assert catalog.search("second") == []
    assert len(catalog.search("outside")) == 1
    catalog.clear()
    assert catalog.search("first") == []
    catalog.close()


def test_encrypted_and_broken_documents_do_not_retain_stale_text(tmp_path):
    folder = tmp_path / "pdfs"
    folder.mkdir()
    pdf = folder / "a.pdf"
    make_pdf(pdf, ["secret"])
    catalog = PdfCatalog(tmp_path / "catalog.db")
    list(catalog.update_steps(folder))
    pdf.write_bytes(b"broken")
    results = list(catalog.update_steps(folder))
    assert results and catalog.search("secret") == []
    pdf.unlink()
    with fitz.open() as doc:
        doc.new_page().insert_text((40, 60), "protected")
        doc.save(pdf, encryption=fitz.PDF_ENCRYPT_AES_256, owner_pw="owner", user_pw="password")
    assert "Parolalı" in list(catalog.update_steps(folder))[0][1]
    assert catalog.search("protected") == []
    catalog.close()


def test_cancel_within_document_keeps_previous_index_atomically(tmp_path):
    folder = tmp_path / "pdfs"
    folder.mkdir()
    pdf = folder / "sample.pdf"
    make_pdf(pdf, ["old"])
    catalog = PdfCatalog(tmp_path / "catalog.db")
    list(catalog.update_steps(folder))
    pdf.unlink()
    make_pdf(pdf, ["new first", "new second"])
    steps = catalog.update_steps(folder)
    assert next(steps)[1] == "Sayfa 1/2"
    steps.close()
    assert len(catalog.search("old")) == 1
    assert catalog.search("new") == []
    list(catalog.update_steps(folder))
    assert catalog.search("old") == []
    assert len(catalog.search("new")) == 2
    catalog.close()
