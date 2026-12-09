"""Microsoft Store entitlements: never grant access from local settings."""
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
import ctypes
import math
import sys
import time
from trial_access import TrialAccess


def has_package_identity():
    if sys.platform != "win32":
        return False
    size = ctypes.c_uint32()
    result = ctypes.windll.kernel32.GetCurrentPackageFullName(ctypes.byref(size), None)
    return result == 122 and size.value > 0  # ERROR_INSUFFICIENT_BUFFER


@dataclass(frozen=True)
class StoreLicense:
    active: bool = False
    trial: bool = False
    expires_at: datetime | None = None
    reason: str = "Microsoft Store lisansı henüz doğrulanmadı."

    verified_tick: float = field(default_factory=time.monotonic)
    verified_wall: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def access(self, now=None, tick=None):
        now = now or datetime.now(timezone.utc)
        tick = time.monotonic() if tick is None else tick
        if not self.active:
            return TrialAccess(False, reason=self.reason or "Microsoft Store lisansı etkin değil.")
        elapsed = tick - self.verified_tick
        if elapsed < 0 or elapsed >= 300:
            return TrialAccess(False, reason="Store lisansı güncel değil. Lisansı yenileyin.")
        effective = self.verified_wall + timedelta(seconds=elapsed)
        if now + timedelta(minutes=5) < effective:
            return TrialAccess(False, reason="Sistem saati değişmiş. Saati düzeltip Store lisansını yenileyin.")
        now = max(now, effective)
        if not self.trial:
            return TrialAccess(True)
        if self.expires_at is None or self.expires_at.tzinfo is None:
            return TrialAccess(False, reason="Microsoft Store deneme süresi doğrulanamadı.")
        seconds = (self.expires_at - now).total_seconds()
        return TrialAccess(seconds > 0, self.expires_at, max(0, math.ceil(seconds / 86400)),
                           "" if seconds > 0 else "Microsoft Store denemesi sona erdi. Devam etmek için satın alın.")


def license_from_result(result):
    if type(result.is_active) is not bool or type(result.is_trial) is not bool:
        raise ValueError("Invalid Store entitlement flags")
    return StoreLicense(result.is_active, result.is_trial,
                        result.expiration_date if result.is_trial else None,
                        "" if result.is_active else "Microsoft Store lisansı etkin değil. Satın almayı veya hesabınızı kontrol edin.")
