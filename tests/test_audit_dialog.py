import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import fitz
import pytest
from PySide6.QtWidgets import QApplication

from audit_dialog import AuditDialog


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def source(tmp_path):
    path = tmp_path / "ui.pdf"
    with fitz.open() as doc:
        page = doc.new_page()
        page.insert_text((50, 70), "private@example.com")
        doc.save(path)
    return str(path)


def finish(dialog):
    # Drive cooperative scan deterministically, without sleeps.
    for _ in range(10):
        if dialog.steps is None:
            break
        dialog.scan_next()
    assert dialog.report is not None


def test_complete_filter_and_navigate(app, source):
    dialog = AuditDialog(source)
    try:
        assert not dialog.export_button.isEnabled()
        finish(dialog)
        assert dialog.export_button.isEnabled()
        assert dialog.listing.count() == 1
        assert dialog.goto_button.isEnabled()
        pages = []
        dialog.page_requested.connect(pages.append)
        dialog.filter.setCurrentIndex(3)
        assert dialog.listing.count() == 0
        assert not dialog.goto_button.isEnabled()
        dialog.filter.setCurrentIndex(0)
        dialog.goto_finding()
        assert pages == [1]
        assert dialog.steps is None
    finally:
        dialog.reject()


def test_cancel_restart_and_close(app, source):
    dialog = AuditDialog(source)
    dialog.scan_next()
    dialog.toggle_scan()
    assert dialog.steps is None
    assert dialog.report is None
    assert not dialog.export_button.isEnabled()
    dialog.toggle_scan()
    finish(dialog)
    dialog.start_scan()
    dialog.reject()
    assert dialog.steps is None


def test_error_keeps_export_disabled(app, tmp_path):
    dialog = AuditDialog(str(tmp_path / "missing.pdf"))
    try:
        dialog.scan_next()
        assert dialog.steps is None
        assert dialog.report is None
        assert not dialog.export_button.isEnabled()
        assert "tamamlanamadı" in dialog.summary.text()
    finally:
        dialog.reject()


def test_mainwindow_exposes_audit(app):
    from main import MainWindow
    window = MainWindow()
    try:
        window._show_workspace("İncele")
        assert any(a.text() == "Belge Otopsisi" for a in window.ribbon.actions())
        security = next(a.menu() for a in window.menuBar().actions() if a.text() == "Güvenlik")
        assert any("Belge Otopsisi" in a.text() for a in security.actions())
    finally:
        window.close()
