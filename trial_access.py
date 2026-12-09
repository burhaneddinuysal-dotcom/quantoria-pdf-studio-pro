"""Local 15-day trial. No document contents or personal data are recorded."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import math
import time

TRIAL_DAYS = 15
TRIAL_KEY = "trial/v1"


@dataclass(frozen=True)
class TrialAccess:
    allowed: bool
    expires_at: datetime | None = None
    days_left: int = 0
    reason: str = ""


class TrialStore:
    def __init__(self, settings, now=None, monotonic=None):
        self.settings = settings
        self.now = now or (lambda: datetime.now(timezone.utc))
        self.monotonic = monotonic or time.monotonic
        self.anchor_wall = self.now()
        self.anchor_tick = self.monotonic()

    def check(self):
        import json
        wall = self.now()
        elapsed = max(0, self.monotonic() - self.anchor_tick)
        effective = max(wall, self.anchor_wall + timedelta(seconds=elapsed))
        raw = self.settings.value(TRIAL_KEY, None)
        if raw is None:
            started = last = effective
        else:
            try:
                record = json.loads(raw)
                if set(record) != {"started", "last", "blocked"} or record["blocked"] is not False:
                    raise ValueError()
                started = datetime.fromisoformat(record["started"])
                last = datetime.fromisoformat(record["last"])
                if started.tzinfo is None or last.tzinfo is None or last < started:
                    raise ValueError()
            except (ValueError, TypeError, KeyError):
                return TrialAccess(False, reason="Deneme kaydı doğrulanamadı. Devam etmek için lisans etkinleştirin.")
            if wall + timedelta(minutes=5) < last or wall + timedelta(minutes=5) < self.anchor_wall:
                self.settings.setValue(TRIAL_KEY, json.dumps({
                    "started": started.isoformat(), "last": last.isoformat(), "blocked": True}))
                self.settings.sync()
                return TrialAccess(False, reason="Sistem saati geri alınmış. Devam etmek için lisans etkinleştirin.")
            effective = max(effective, last)
        expires = started + timedelta(days=TRIAL_DAYS)
        self.settings.setValue(TRIAL_KEY, json.dumps({
            "started": started.isoformat(), "last": effective.isoformat(), "blocked": False}))
        self.settings.sync()
        if self.settings.status() != self.settings.Status.NoError:
            return TrialAccess(False, reason="Deneme kaydı kaydedilemedi. Devam etmek için lisans etkinleştirin.")
        remaining = (expires - effective).total_seconds()
        return TrialAccess(remaining > 0, expires, max(0, math.ceil(remaining / 86400)),
                           "" if remaining > 0 else "15 günlük ücretsiz deneme sona erdi. Devam etmek için Pro lisansı etkinleştirin.")
