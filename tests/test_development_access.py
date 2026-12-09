import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import sys
from PySide6.QtCore import QSettings
from licensing import LicenseStore
from trial_access import TRIAL_KEY


def test_development_access_ignores_expired_trial_without_reset(tmp_path, monkeypatch):
    settings = QSettings(str(tmp_path / "trial.ini"), QSettings.IniFormat)
    settings.setValue(TRIAL_KEY, "invalid-or-expired-record")
    store = LicenseStore(settings)
    monkeypatch.setenv("QUANTORIA_DEVELOPMENT", "1")
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    assert store.development
    assert store.access().allowed
    assert not store.current().pro
    assert settings.value(TRIAL_KEY) == "invalid-or-expired-record"
    monkeypatch.delenv("QUANTORIA_DEVELOPMENT")
    assert not store.access().allowed


def test_packaged_executable_never_accepts_development_environment(tmp_path, monkeypatch):
    settings = QSettings(str(tmp_path / "trial.ini"), QSettings.IniFormat)
    settings.setValue(TRIAL_KEY, "invalid-or-expired-record")
    store = LicenseStore(settings)
    monkeypatch.setenv("QUANTORIA_DEVELOPMENT", "1")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert not store.development
    assert not store.access().allowed


def test_development_license_screen_has_no_trial_expiry(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication
    from license_dialog import LicenseDialog
    app = QApplication.instance() or QApplication([])
    monkeypatch.setenv("QUANTORIA_DEVELOPMENT", "1")
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    settings = QSettings(str(tmp_path / "trial.ini"), QSettings.IniFormat)
    store = LicenseStore(settings)
    dialog = LicenseDialog(store)
    try:
        status_text = dialog.status.text()
        assert ("Tüm özellikler açık" in status_text) or ("All features unlocked" in status_text)
        assert not settings.contains(TRIAL_KEY)
    finally:
        dialog.close()
