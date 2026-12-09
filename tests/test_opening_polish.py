import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import fitz
from PySide6.QtWidgets import QApplication, QMessageBox, QInputDialog
from main import MainWindow


def create(path, encrypted=False):
    with fitz.open() as doc:
        doc.new_page().insert_text((40, 60), "Sample")
        if encrypted:
            doc.save(path, encryption=fitz.PDF_ENCRYPT_AES_256, owner_pw="owner", user_pw="secret")
        else:
            doc.save(path)


def test_existing_pdf_reuses_tab_and_has_path_tooltip(tmp_path):
    app = QApplication.instance() or QApplication([])
    path = tmp_path / "sample.pdf"
    create(path)
    window = MainWindow()
    try:
        window.open_path(str(path))
        tab = window.current()
        window.open_path(str(tmp_path / "." / "sample.pdf"))
        assert window.current() is tab and window.tabs.count() == 2
        assert window.tabs.tabToolTip(1) == str(path.resolve())
    finally:
        window.close()


def test_missing_and_broken_pdf_never_prompt_password(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    errors = []
    monkeypatch.setattr(QMessageBox, "critical", lambda *args: errors.append(args[2]))
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: errors.append(args[2]))
    def unexpected(*args):
        raise AssertionError("Password should not be requested")
    monkeypatch.setattr(QInputDialog, "getText", unexpected)
    window = MainWindow()
    try:
        window.open_path(str(tmp_path / "missing.pdf"))
        broken = tmp_path / "broken.pdf"
        broken.write_bytes(b"not a PDF")
        window.open_path(str(broken))
        assert len(errors) == 2 and window.tabs.count() == 1
    finally:
        window.close()


def test_encrypted_pdf_prompts_and_opens(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    path = tmp_path / "encrypted.pdf"
    create(path, True)
    calls = []
    def password(*args):
        calls.append(1)
        return "secret", True
    monkeypatch.setattr(QInputDialog, "getText", password)
    window = MainWindow()
    try:
        window.open_path(str(path))
        assert len(calls) == 1 and window.tabs.count() == 2
        assert window.current().password == "secret"
    finally:
        window.close()
