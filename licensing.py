"""Offline, signed perpetual licenses. Private keys never ship with the app."""
import base64
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import wraps
import json
from pathlib import Path
import sys
import os

from trial_access import TrialStore
from store_licensing import StoreLicense, has_package_identity

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

PRODUCT = "quantoria-pdf-studio"
APP_MAJOR = 1
MAX_LICENSE_BYTES = 32768


def canonical(payload):
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


@dataclass(frozen=True)
class Entitlement:
    pro: bool = False
    customer: str = ""
    license_id: str = ""
    max_major: int = 0
    reason: str = "Ücretsiz sürüm"


def public_key_path():
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / "assets" / "license_public_key.pem"


def verify_license(token, public_pem, major=APP_MAJOR):
    try:
        if not isinstance(token, str) or len(token.encode("utf-8")) > MAX_LICENSE_BYTES:
            raise ValueError()
        envelope = json.loads(token)
        if set(envelope) != {"payload", "signature"}:
            raise ValueError()
        payload = envelope["payload"]
        required = {"schema", "product", "kind", "license_id", "customer", "max_major", "issued_at"}
        if not isinstance(payload, dict) or set(payload) != required:
            raise ValueError()
        key = serialization.load_pem_public_key(public_pem)
        if not isinstance(key, Ed25519PublicKey):
            raise ValueError()
        signature = base64.b64decode(envelope["signature"], validate=True)
        key.verify(signature, canonical(payload))
        if type(payload["schema"]) is not int or payload["schema"] != 1:
            raise ValueError()
        if payload["product"] != PRODUCT or payload["kind"] != "perpetual":
            raise ValueError()
        if type(payload["max_major"]) is not int or payload["max_major"] < 1:
            raise ValueError()
        for field in ("customer", "license_id"):
            if not isinstance(payload[field], str) or not 1 <= len(payload[field].strip()) <= 200:
                raise ValueError()
        issued = datetime.fromisoformat(payload["issued_at"])
        if issued.tzinfo is None or issued > datetime.now(timezone.utc):
            raise ValueError()
        if major > payload["max_major"]:
            return Entitlement(reason="Bu lisans önceki ana sürüm içindir.")
        return Entitlement(True, payload["customer"], payload["license_id"], payload["max_major"], "")
    except Exception:
        return Entitlement(reason="Lisans imzası veya içeriği doğrulanamadı.")


class LicenseStore:
    def __init__(self, settings, store_enabled=None, free_edition=False):
        self.settings = settings
        self._free_edition = bool(free_edition)
        self._store_mode = False if self._free_edition else (
            (bool(getattr(sys, "frozen", False)) or has_package_identity()) if store_enabled is None else store_enabled
        )
        self.store_license = StoreLicense()
        self.trial = TrialStore(settings)

    @property
    def free_edition(self):
        return self._free_edition

    @property
    def store_mode(self):
        return self._store_mode

    def public_key(self):
        try:
            return public_key_path().read_bytes()
        except OSError:
            return b""

    def current(self):
        if self._free_edition:
            return Entitlement(True, "Open Source", "AGPL-3.0-or-later", APP_MAJOR, "")
        if self.store_mode:
            state = self.store_license
            if state.access().allowed and not state.trial:
                return Entitlement(True, "Microsoft Store", "Microsoft Store", APP_MAJOR, "")
            return Entitlement(reason=state.access().reason)
        token = self.settings.value("license/signed", "")
        if not token:
            return Entitlement()
        return verify_license(token, self.public_key())

    @property
    def development(self):
        # This switch is deliberately unavailable in packaged customer executables.
        return not self.store_mode and not getattr(sys, "frozen", False) and os.environ.get("QUANTORIA_DEVELOPMENT") == "1"

    def access(self):
        """Paid licenses remain valid regardless of the local trial clock."""
        from trial_access import TrialAccess
        if self._free_edition:
            return TrialAccess(True)
        if self.development:
            return TrialAccess(True)
        if self.store_mode:
            return self.store_license.access()
        if self.current().pro:
            return TrialAccess(True)
        return self.trial.check()

    def activate(self, path):
        if self.store_mode:
            raise ValueError("Microsoft Store sürümünde lisans dosyası kullanılmaz.")
        path = Path(path)
        with path.open("rb") as source:
            data = source.read(MAX_LICENSE_BYTES + 1)
        if len(data) > MAX_LICENSE_BYTES:
            raise ValueError("Lisans dosyası çok büyük.")
        token = data.decode("utf-8")
        result = verify_license(token, self.public_key())
        if not result.pro:
            raise ValueError(result.reason)
        self.settings.setValue("license/signed", token)
        self.settings.sync()
        return result

    def remove(self):
        self.settings.remove("license/signed")
        self.settings.sync()


def requires_pro(method):
    @wraps(method)
    def guarded(self, *args, **kwargs):
        if not self.ensure_pro():
            return None
        return method(self, *args, **kwargs)
    return guarded
