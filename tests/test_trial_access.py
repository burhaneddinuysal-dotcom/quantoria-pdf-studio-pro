from datetime import datetime, timedelta, timezone
import json
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QSettings
from trial_access import TrialStore, TRIAL_KEY
from licensing import LicenseStore, Entitlement


def make_trial(tmp_path):
    settings = QSettings(str(tmp_path / "trial.ini"), QSettings.IniFormat)
    clock = SimpleNamespace(wall=datetime(2026, 1, 1, tzinfo=timezone.utc), tick=0)
    trial = TrialStore(settings, now=lambda: clock.wall, monotonic=lambda: clock.tick)
    return settings, clock, trial


def test_full_fifteen_days_and_exact_expiry(tmp_path):
    settings, clock, trial = make_trial(tmp_path)
    first = trial.check()
    assert first.allowed and first.days_left == 15
    clock.wall += timedelta(days=15, microseconds=-1)
    assert trial.check().allowed and trial.check().days_left == 1
    clock.wall += timedelta(microseconds=1)
    assert not trial.check().allowed
    assert trial.check().days_left == 0
    restarted = TrialStore(settings, now=lambda: clock.wall, monotonic=lambda: clock.tick)
    assert not restarted.check().allowed


def test_restart_preserves_start_and_does_not_extend_trial(tmp_path):
    settings, clock, trial = make_trial(tmp_path)
    expiry = trial.check().expires_at
    clock.wall += timedelta(days=8)
    restarted = TrialStore(settings, now=lambda: clock.wall, monotonic=lambda: clock.tick)
    state = restarted.check()
    assert state.expires_at == expiry and state.days_left == 7


@pytest.mark.parametrize("record", ["bad", "{}", '{"started":"bad","last":"bad","blocked":false}'])
def test_invalid_record_fails_closed(tmp_path, record):
    settings, clock, trial = make_trial(tmp_path)
    settings.setValue(TRIAL_KEY, record)
    assert not trial.check().allowed


def test_clock_rollback_blocks_and_stays_blocked(tmp_path):
    settings, clock, trial = make_trial(tmp_path)
    trial.check()
    clock.wall += timedelta(days=3)
    trial.check()
    clock.wall -= timedelta(days=2)
    assert not trial.check().allowed
    clock.wall += timedelta(days=2)
    restarted = TrialStore(settings, now=lambda: clock.wall, monotonic=lambda: clock.tick)
    assert not restarted.check().allowed


def test_monotonic_time_expires_open_session_without_wall_clock_advance(tmp_path):
    settings, clock, trial = make_trial(tmp_path)
    trial.check()
    clock.tick = 15 * 86400
    assert not trial.check().allowed


def test_paid_license_bypasses_expired_trial_and_remove_does_not_reset_it(tmp_path, monkeypatch):
    monkeypatch.delenv("QUANTORIA_DEVELOPMENT", raising=False)
    settings, clock, trial = make_trial(tmp_path)
    trial.check()
    clock.wall += timedelta(days=15)
    store = LicenseStore(settings)
    store.trial = trial
    store.current = lambda: Entitlement(pro=True)
    assert store.access().allowed
    original = settings.value(TRIAL_KEY)
    store.remove()
    assert settings.value(TRIAL_KEY) == original
    store.current = lambda: Entitlement()
    assert not store.access().allowed


def test_main_window_locks_open_session_and_unlocks_after_activation(tmp_path, monkeypatch):
    monkeypatch.delenv("QUANTORIA_DEVELOPMENT", raising=False)
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    from main import MainWindow
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    settings, clock, trial = make_trial(tmp_path)
    store = LicenseStore(settings)
    store.trial = trial
    window.license_store = store
    prompts = []
    monkeypatch.setattr(window, "show_license", lambda: prompts.append(True))
    try:
        assert window._check_access()
        assert window.ensure_pro()
        clock.wall += timedelta(days=15)
        assert not window._check_access()
        assert not window.tabs.isEnabled()
        assert window.license_status.isEnabled()
        assert not window.ensure_pro()
        assert prompts
        assert window.open_path(tmp_path / "missing.pdf") is None
        store.current = lambda: Entitlement(pro=True)
        assert window._check_access()
        assert window.tabs.isEnabled()
        assert window.ensure_pro()
    finally:
        window.close()
