import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
import re
import xml.etree.ElementTree as ET
import pytest
from PySide6.QtCore import QSettings
from licensing import LicenseStore
from store_licensing import StoreLicense, license_from_result


def test_old_full_license_requires_new_store_verification():
    state = StoreLicense(True)
    assert state.access(tick=state.verified_tick+299).allowed
    assert not state.access(tick=state.verified_tick+300).allowed


def test_trial_cannot_gain_time_by_changing_wall_clock():
    now = datetime.now(timezone.utc)
    state = StoreLicense(True, True, now+timedelta(seconds=30),
                         verified_wall=now)
    assert not state.access(now=now-timedelta(seconds=20), tick=state.verified_tick+31).allowed


def test_large_clock_rollback_locks_full_license_until_refresh():
    state = StoreLicense(True)
    assert not state.access(now=state.verified_wall-timedelta(hours=2),
                            tick=state.verified_tick+1).allowed


def test_monotonic_clock_anomaly_fails_closed():
    state = StoreLicense(True)
    assert not state.access(tick=state.verified_tick-1).allowed


@pytest.mark.parametrize("active,trial", [("true",False),(1,False),(True,"false"),(True,0)])
def test_malformed_flags_cannot_grant_store_access(active, trial):
    with pytest.raises(ValueError):
        license_from_result(SimpleNamespace(is_active=active,is_trial=trial))


def test_store_channel_cannot_switch_to_development_or_local_trial(tmp_path, monkeypatch):
    monkeypatch.setenv("QUANTORIA_DEVELOPMENT","1")
    store = LicenseStore(QSettings(str(tmp_path/"store.ini"),QSettings.IniFormat),store_enabled=True)
    assert not store.development and not store.access().allowed
    with pytest.raises(AttributeError):
        store.store_mode = False
    assert not store.settings.contains("trial/v1")


def test_msix_requests_windows_content_integrity_enforcement():
    script = (Path(__file__).resolve().parents[1]/"store"/"BUILD_MSIX.ps1").read_text(encoding="utf-8")
    xml = re.search(r"<\?xml.*?</Package>",script,re.S).group(0)
    root = ET.fromstring(xml)
    content = root.find(".//{http://schemas.microsoft.com/appx/manifest/uap/windows10/10}Content")
    assert content is not None and content.attrib["Enforcement"] == "on"
