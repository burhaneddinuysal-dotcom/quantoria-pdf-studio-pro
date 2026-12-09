"""Local encrypted-free vault for reusable PNG/JPEG signatures and custom PDF stamps."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import uuid

from PIL import Image


MAX_SIGNATURE_BYTES = 5 * 1024 * 1024
ALLOWED_IMAGE_EXTS = {".png", ".jpg", ".jpeg"}
_HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


def default_vault_dir() -> Path:
    appdata = os.environ.get("APPDATA")
    base = Path(appdata) if appdata else (Path.home() / "AppData" / "Roaming")
    return base / "Quantoria" / "PDF Studio" / "vault"


class SignatureVault:
    """Manage locally saved signature images and custom stamp templates."""

    def __init__(self, base_dir: Path | str | None = None):
        self.base_dir = Path(base_dir) if base_dir is not None else default_vault_dir()
        self.sig_dir = self.base_dir / "signatures"
        self.manifest_path = self.base_dir / "vault.json"

    def _ensure_dirs(self) -> None:
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.sig_dir.mkdir(parents=True, exist_ok=True)

    def _load(self) -> dict:
        if not self.manifest_path.is_file():
            return {"signatures": [], "stamps": []}
        try:
            data = json.loads(self.manifest_path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                return {"signatures": [], "stamps": []}
            return {
                "signatures": data.get("signatures") if isinstance(data.get("signatures"), list) else [],
                "stamps": data.get("stamps") if isinstance(data.get("stamps"), list) else [],
            }
        except (OSError, ValueError):
            return {"signatures": [], "stamps": []}

    def _save(self, data: dict) -> None:
        self._ensure_dirs()
        tmp = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                suffix=".json",
                prefix=".vault_",
                dir=str(self.base_dir),
                delete=False,
            ) as handle:
                tmp = Path(handle.name)
                json.dump(data, handle, ensure_ascii=False, indent=2)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp, self.manifest_path)
        finally:
            if tmp and tmp.exists():
                tmp.unlink(missing_ok=True)

    def list_signatures(self) -> list[dict]:
        data = self._load()
        valid = []
        for entry in data["signatures"]:
            if not isinstance(entry, dict):
                continue
            path_str = entry.get("path")
            if not isinstance(path_str, str):
                continue
            p = Path(path_str)
            if p.is_file() and p.suffix.lower() in ALLOWED_IMAGE_EXTS:
                valid.append({
                    "id": str(entry.get("id", "")),
                    "name": str(entry.get("name", p.stem)),
                    "path": str(p),
                })
        return valid

    def save_signature(self, name: str, image_path: str) -> dict:
        clean_name = " ".join((name or "").strip().split())[:80]
        if not clean_name:
            raise ValueError("İmza için bir ad girin.")
        src = Path(image_path).expanduser().resolve()
        if not src.is_file() or src.suffix.lower() not in ALLOWED_IMAGE_EXTS:
            raise ValueError("İmza dosyası geçerli bir PNG veya JPEG görseli olmalıdır.")
        if src.stat().st_size > MAX_SIGNATURE_BYTES:
            raise ValueError("İmza görseli 5 MB boyut sınırını aşıyor.")
        try:
            with Image.open(src) as img:
                img.verify()
        except Exception as exc:
            raise ValueError("İmza görseli okunamadı veya bozuk.") from exc

        self._ensure_dirs()
        sig_id = uuid.uuid4().hex[:12]
        dest = self.sig_dir / f"sig_{sig_id}{src.suffix.lower()}"
        shutil.copy2(src, dest)
        record = {"id": sig_id, "name": clean_name, "path": str(dest)}

        data = self._load()
        data["signatures"] = [record] + [
            item for item in data["signatures"]
            if isinstance(item, dict) and item.get("id") != sig_id
        ][:49]
        self._save(data)
        return record

    def delete_signature(self, sig_id: str) -> bool:
        data = self._load()
        kept = []
        removed = None
        for item in data["signatures"]:
            if isinstance(item, dict) and item.get("id") == sig_id:
                removed = item
            else:
                kept.append(item)
        if removed is None:
            return False
        data["signatures"] = kept
        self._save(data)
        p = removed.get("path")
        if isinstance(p, str):
            try:
                Path(p).unlink(missing_ok=True)
            except OSError:
                pass
        return True

    def list_stamps(self) -> list[dict]:
        data = self._load()
        out = []
        for entry in data["stamps"]:
            if not isinstance(entry, dict):
                continue
            label = str(entry.get("label", "")).strip()
            if not label:
                continue
            color = str(entry.get("color", "#1d4ed8")).strip()
            if not _HEX_COLOR_RE.match(color):
                color = "#1d4ed8"
            out.append({
                "id": str(entry.get("id", "")),
                "label": label,
                "color": color,
            })
        return out

    def save_stamp(self, label: str, color: str = "#1d4ed8") -> dict:
        clean_label = " ".join((label or "").strip().split())[:60]
        if not clean_label:
            raise ValueError("Damga metni boş olamaz.")
        clean_color = color.strip() if isinstance(color, str) and _HEX_COLOR_RE.match(color.strip()) else "#1d4ed8"
        stamp_id = uuid.uuid4().hex[:12]
        record = {"id": stamp_id, "label": clean_label, "color": clean_color}
        data = self._load()
        data["stamps"] = [record] + [
            item for item in data["stamps"]
            if isinstance(item, dict) and str(item.get("label", "")).casefold() != clean_label.casefold()
        ][:49]
        self._save(data)
        return record

    def delete_stamp(self, stamp_id: str) -> bool:
        data = self._load()
        kept = [item for item in data["stamps"] if not (isinstance(item, dict) and item.get("id") == stamp_id)]
        if len(kept) == len(data["stamps"]):
            return False
        data["stamps"] = kept
        self._save(data)
        return True
