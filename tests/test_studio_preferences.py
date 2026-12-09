import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from dataclasses import replace

import fitz
import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QDialog

from studio_preferences import Preferences, PreferenceStore, validated
from ui_languages import InterfaceLanguages


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def store(tmp_path):
    return PreferenceStore(QSettings(str(tmp_path/"settings.ini"), QSettings.Format.IniFormat))


def test_preferences_validation_and_persistence(store):
    result = store.save(validated({"font_size": 999, "appearance": "unknown", "speech_volume": -10,
                                   "restore_view": "false", "default_zoom": "fit_page"}))
    assert result.font_size == 18 and result.appearance == "normal"
    assert result.speech_volume == 0 and result.restore_view is True
    assert store.load() == result
    store.settings.setValue("preferences/v1", "invalid JSON")
    assert store.load() == Preferences()


def test_view_restoration_and_bounded_recent_files(store, tmp_path):
    path = tmp_path/"file.pdf"
    path.write_bytes(b"original")
    store.remember_view(path, 99, 1.5)
    assert store.restore_view(path, 3) == (2, 1.5)
    path.write_bytes(b"changed")
    assert store.restore_view(path, 3) is None
    store.save(replace(Preferences(), recent_limit=2))
    for i in range(3):
        file = tmp_path/f"{i}.pdf"
        file.write_bytes(b"PDF")
        store.remember_file(file)
    assert len(store.recent_files()) == 2
    assert store.recent_files()[0].endswith("2.pdf")
    store.clear_history()
    assert store.recent_files() == []
    assert store.restore_view(path, 3) is None


def test_preference_dialog_cancel_and_values(app):
    from preferences_dialog import PreferencesDialog
    dialog = PreferencesDialog(Preferences(), ["Test voice"])
    dialog.fields["appearance"].setCurrentIndex(1)
    dialog.fields["speech_volume"].setValue(33)
    dialog.author.setText("Sample Author")
    values = dialog.values()
    assert values.appearance == "night" and values.speech_volume == 33
    assert values.comment_author == "Sample Author"
    dialog.reject()


def test_fullscreen_roundtrip_and_saved_view(app, store, tmp_path):
    from main import MainWindow
    previous = getattr(app, "_ui_languages", None)
    if previous:
        app.removeEventFilter(previous)
    service = InterfaceLanguages(app, store.settings)
    app._ui_languages = service
    path = tmp_path/"pages.pdf"
    with fitz.open() as pdf:
        pdf.new_page()
        pdf.new_page()
        pdf.save(path)
    window = MainWindow()
    try:
        window.show()
        window.open_path(path)
        app.processEvents()
        tab = window.current()
        before = window.menuBar().isVisible()
        window.toggle_fullscreen()
        app.processEvents()
        assert window.isFullScreen()
        assert not window.menuBar().isVisible()
        window._presentation_next()
        assert tab.index == 1
        window.exit_fullscreen()
        app.processEvents()
        assert not window.isFullScreen()
        assert window.menuBar().isVisible() == before
        tab.zoom = 1.5
        window.close_tab(window.tabs.currentIndex())
        window.open_path(path)
        app.processEvents()
        assert window.current().zoom == 1.5
        assert window.current().index == 1
    finally:
        window.close()
        window.deleteLater()
        app.processEvents()
        app.removeEventFilter(service)
        if previous:
            app._ui_languages = previous
            app.installEventFilter(previous)
        else:
            del app._ui_languages
