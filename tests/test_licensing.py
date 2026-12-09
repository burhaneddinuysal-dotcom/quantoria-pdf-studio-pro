import base64
from datetime import datetime, timezone, timedelta
import json
from types import SimpleNamespace
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from PySide6.QtCore import QSettings
from licensing import LicenseStore, PRODUCT, canonical, verify_license, requires_pro


@pytest.fixture
def signer():
    key = Ed25519PrivateKey.generate()
    pem = key.public_key().public_bytes(serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo)
    def issue(**changes):
        payload = dict(schema=1, product=PRODUCT, kind="perpetual",
            license_id="test-license", customer="Test Customer", max_major=1,
            issued_at=datetime.now(timezone.utc).isoformat())
        payload.update(changes)
        return json.dumps(dict(payload=payload,
            signature=base64.b64encode(key.sign(canonical(payload))).decode()))
    return issue, pem


def test_perpetual_major_versions_and_signature(signer):
    issue, pem = signer
    token = issue(issued_at="2020-01-01T00:00:00+00:00")
    assert verify_license(token, pem, major=1).pro
    assert not verify_license(token, pem, major=2).pro
    tampered = json.loads(token)
    tampered["payload"]["max_major"] = 99
    assert not verify_license(json.dumps(tampered), pem).pro
    other = Ed25519PrivateKey.generate().public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    assert not verify_license(token, other).pro
    assert not verify_license(token, b"").pro


@pytest.mark.parametrize("changes", [
    {"product":"other"}, {"kind":"subscription"}, {"schema":True},
    {"max_major":True}, {"max_major":0}, {"customer":""},
    {"issued_at":"bad-date"}, {"issued_at":"2024-01-01T00:00:00"},
    {"issued_at":(datetime.now(timezone.utc)+timedelta(days=1)).isoformat()},
])
def test_signed_but_wrong_policy_is_rejected(signer, changes):
    issue, pem = signer
    assert not verify_license(issue(**changes), pem).pro


def test_activation_persists_only_verified_license_and_remove_keeps_files(tmp_path, signer):
    issue, pem = signer
    settings = QSettings(str(tmp_path / "license.ini"), QSettings.IniFormat)
    store = LicenseStore(settings)
    store.public_key = lambda: pem
    assert not store.current().pro
    path = tmp_path / "license.qlicense"
    path.write_text(issue(), encoding="utf-8")
    store.activate(path)
    assert store.current().pro
    invalid = tmp_path / "bad.qlicense"
    invalid.write_text("bad", encoding="utf-8")
    with pytest.raises(ValueError):
        store.activate(invalid)
    assert store.current().pro
    store.remove()
    assert not store.current().pro
    assert path.exists()
    invalid.write_bytes(b"x" * 32769)
    with pytest.raises(ValueError):
        store.activate(invalid)


def test_guard_prevents_side_effects_and_allows_pro():
    called = []
    @requires_pro
    def operation(self, value):
        called.append(value)
        return value
    owner = SimpleNamespace(ensure_pro=lambda: False)
    assert operation(owner, 1) is None and not called
    owner.ensure_pro = lambda: True
    assert operation(owner, 2) == 2 and called == [2]


def test_main_entry_and_execution_guards():
    from main import MainWindow
    owner = SimpleNamespace(ensure_pro=lambda: False)
    assert MainWindow.ocr_document(owner) is None
    assert MainWindow._export_as(owner, "docx") is None
    assert MainWindow.place_pdf_tool(owner, "form") is None
    assert MainWindow.show_certificates(owner) is None
    calls = []
    assert MainWindow._run_op(owner, "test", lambda: calls.append(1)) is None
    assert calls == []
