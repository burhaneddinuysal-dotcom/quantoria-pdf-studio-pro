import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QLocale, QSettings
from PySide6.QtWidgets import QApplication
import ui_languages


@pytest.mark.parametrize("locale,expected", [
    ("tr_TR", "tr"), ("fr_CA", "fr"), ("es_MX", "es"), ("pt_BR", "pt"),
    ("zh_TW", "zh-CN"), ("ja_JP", "ja"), ("ar_SA", "ar"), ("de_DE", "en"),
])
def test_system_language_mapping(monkeypatch, locale, expected):
    class SystemLocale:
        @staticmethod
        def system():
            return QLocale(locale)
    monkeypatch.setattr(ui_languages, "QLocale", SystemLocale)
    assert ui_languages.system_language() == expected


def test_default_and_explicit_language_survive_restart(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    settings = QSettings(str(tmp_path / "language.ini"), QSettings.IniFormat)
    monkeypatch.setattr(ui_languages, "system_language", lambda: "fr")
    service = ui_languages.InterfaceLanguages(app, settings)
    try:
        assert (service.preference, service.code) == ("system", "fr")
        service.set_language("ja")
        restarted = ui_languages.InterfaceLanguages(app, settings)
        try:
            assert (restarted.preference, restarted.code) == ("ja", "ja")
        finally:
            app.removeEventFilter(restarted)
            restarted.deleteLater()
        service.set_language("system")
        assert settings.value("interface/language") == "system"
        assert service.code == "fr"
        settings.setValue("interface/language", "invalid")
        restored = ui_languages.InterfaceLanguages(app, settings)
        try:
            assert (restored.preference, restored.code) == ("system", "fr")
        finally:
            app.removeEventFilter(restored)
            restored.deleteLater()
    finally:
        app.removeEventFilter(service)
        service.deleteLater()
        app.setLayoutDirection(ui_languages.Qt.LeftToRight)
