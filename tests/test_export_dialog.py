import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import fitz
import pytest
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QApplication

from export_dialog import ExportDialog


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def source(tmp_path):
    path = tmp_path / "dialog.pdf"
    with fitz.open() as doc:
        doc.new_page().insert_text((40, 70), "EXPORT TEST")
        doc.save(path)
    return path


def test_format_settings_and_bad_page_range(app, source):
    dialog = ExportDialog(source, 1, initial_format="jpeg")
    try:
        assert dialog.dpi.isEnabled() and dialog.quality.isEnabled()
        dialog.format_box.setCurrentIndex(0)
        assert not dialog.dpi.isEnabled() and not dialog.quality.isEnabled()
        dialog.page_mode.setCurrentIndex(2)
        dialog.range_box.setText("5")
        dialog.destination.setText(str(source.with_name("bad.pdf")))
        dialog.start_export()
        assert dialog.steps is None
        assert "1" in dialog.status.text()
    finally:
        dialog.reject()


def test_complete_export_and_cancel_cleanup(app, source, tmp_path):
    dialog = ExportDialog(source, 1, initial_format="txt")
    try:
        output = tmp_path / "exported.txt"
        dialog.destination.setText(str(output))
        dialog.page_mode.setCurrentIndex(1)
        dialog.start_export()
        for _ in range(10):
            if dialog.steps is None:
                break
            dialog.export_next()
        assert dialog.result is not None
        assert "EXPORT TEST" in output.read_text(encoding="utf-8")
        assert dialog.save_button.isEnabled()
        dialog.format_box.setCurrentIndex(dialog.format_box.findData("png"))
        folder = tmp_path / "cancelled"
        folder.mkdir()
        dialog.destination.setText(str(folder))
        dialog.start_export()
        dialog.export_next()
        dialog.export_next()
        dialog.reject()
        assert dialog.steps is None
        assert not list(folder.iterdir())
    finally:
        dialog.reject()


def test_save_as_shortcut_registered(app):
    from main import MainWindow
    window = MainWindow()
    try:
        menu = window.menuBar().actions()[0].menu()
        assert any(a.shortcut() == QKeySequence("Ctrl+Shift+S") for a in menu.actions())
    finally:
        window.close()
