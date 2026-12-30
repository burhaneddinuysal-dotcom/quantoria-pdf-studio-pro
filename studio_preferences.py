"""Validated user preferences and bounded local viewing history."""
from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
import time
import uuid

from PySide6.QtCore import QSettings


@dataclass(frozen=True)
class Preferences:
    restore_view: bool = True
    default_zoom: str = "115"
    appearance: str = "normal"
    render_quality: int = 2
    font_size: int = 10
    confirm_close: bool = False
    fullscreen_seconds: int = 0
    fullscreen_loop: bool = False
    fullscreen_sidebar: bool = False
    speech_engine: str = "local"
    speech_rate: int = 0
    speech_volume: int = 80
    speech_voice: str = ""
    speech_language: str = "auto"
    speech_skip_citations: bool = True
    speech_natural_pacing: bool = True
    speech_skip_headers_footers: bool = True
    speech_pitch: int = 0
    comment_author: str = ""
    recent_limit: int = 20
    restore_session: bool = True
    smart_column_selection: bool = True


def validated(values):
    defaults = Preferences()
    result = {}
    for name, default in asdict(defaults).items():
        value = values.get(name, default)
        if type(default) is bool:
            value = value if type(value) is bool else default
        elif type(default) is int:
            value = value if type(value) is int else default
        elif not isinstance(value, str):
            value = default
        result[name] = value
    ranges = {"render_quality": (1, 2), "font_size": (8, 18),
              "fullscreen_seconds": (0, 300), "speech_rate": (-100, 100),
              "speech_pitch": (-50, 50), "speech_volume": (0, 100), "recent_limit": (0, 100)}
    for key, (low, high) in ranges.items():
        result[key] = max(low, min(high, result[key]))
    if result["appearance"] not in {"normal", "night", "sepia"}:
        result["appearance"] = defaults.appearance
    if result["default_zoom"] not in {"fit_width", "fit_page", "50", "75", "100", "115", "125", "150", "200"}:
        result["default_zoom"] = defaults.default_zoom
    if result["speech_engine"] not in {"local", "neural"}:
        result["speech_engine"] = "local"
    from speech_languages import SUPPORTED as _SPEECH_SUPPORTED
    if result["speech_language"] not in ({"auto"} | _SPEECH_SUPPORTED):
        result["speech_language"] = "auto"
    result["speech_voice"] = result["speech_voice"][:200]
    result["comment_author"] = result["comment_author"].strip()[:100]
    return Preferences(**result)


class PreferenceStore:
    def __init__(self, settings=None):
        self.settings = settings or QSettings(QSettings.defaultFormat(), QSettings.Scope.UserScope, "Quantoria", "PDF Studio")

    def _json(self, key, fallback):
        try:
            value = json.loads(self.settings.value(key, "null"))
            return value if isinstance(value, type(fallback)) else fallback
        except (TypeError, ValueError):
            return fallback

    def load(self):
        return validated(self._json("preferences/v1", {}))

    def save(self, preferences):
        result = validated(asdict(preferences))
        self.settings.setValue("preferences/v1", json.dumps(asdict(result), ensure_ascii=False))
        self.settings.sync()
        return result

    @staticmethod
    def view_key(path):
        return "views/" + hashlib.sha256(str(Path(path).resolve()).casefold().encode("utf-8")).hexdigest()

    def remember_view(self, path, page, zoom, page_count: int | None = None):
        if not self.load().restore_view:
            return
        try:
            stat = Path(path).stat()
        except OSError:
            return
        key = self.view_key(path)
        prev = self._json(key, {})
        total = 0
        if page_count is not None:
            try:
                total = max(0, int(page_count))
            except (TypeError, ValueError):
                total = 0
        elif isinstance(prev.get("page_count"), int):
            total = max(0, int(prev["page_count"]))

        clamped_page = max(0, int(page))
        payload = {
            "page": clamped_page,
            "zoom": max(.25, min(4, float(zoom))),
            "size": stat.st_size,
            "mtime": stat.st_mtime_ns,
        }
        if total > 0:
            shown = min(clamped_page, total - 1)
            pct = 100 if total == 1 else max(1, min(100, int(round(((shown + 1) / total) * 100))))
            payload["page_count"] = total
            payload["percent"] = pct

        order = [key] + [value for value in self._json("views/order", []) if value != key]
        for old in order[100:]:
            self.settings.remove(old)
        self.settings.setValue("views/order", json.dumps(order[:100]))
        self.settings.setValue(key, json.dumps(payload))

    def reading_progress(self, path) -> dict | None:
        state = self._json(self.view_key(path), {})
        try:
            stat = Path(path).stat()
            if (state.get("size"), state.get("mtime")) != (stat.st_size, stat.st_mtime_ns):
                return None
            total = int(state.get("page_count", 0))
            if total <= 0:
                return None
            page = min(max(0, int(state["page"])), total - 1)
            zoom = max(.25, min(4.0, float(state["zoom"])))
            pct = 100 if total == 1 else max(1, min(100, int(round(((page + 1) / total) * 100))))
            return {"page": page, "page_count": total, "zoom": zoom, "percent": pct}
        except (OSError, KeyError, TypeError, ValueError):
            return None

    def restore_view(self, path, pages):
        if not self.load().restore_view:
            return None
        state = self._json(self.view_key(path), {})
        try:
            stat = Path(path).stat()
            if (state["size"], state["mtime"]) != (stat.st_size, stat.st_mtime_ns):
                return None
            if type(state["page"]) is not int or type(state["zoom"]) not in (int, float):
                return None
            return min(max(0, state["page"]), pages-1), max(.25, min(4, state["zoom"]))
        except (OSError, KeyError, TypeError, ValueError):
            return None

    def recent_files(self):
        return [value for value in self._json("recent/files", [])
                if isinstance(value, str) and Path(value).is_file()][:self.load().recent_limit]

    def remember_file(self, path):
        limit = self.load().recent_limit
        path = str(Path(path).resolve())
        paths = [path] + [item for item in self.recent_files() if item.casefold() != path.casefold()]
        self.settings.setValue("recent/files", json.dumps(paths[:limit], ensure_ascii=False))

    def clear_history(self):
        self.settings.remove("recent/files")
        self.settings.remove("views")
        self.settings.sync()

    def pinned_files(self) -> list[str]:
        valid = []
        seen = set()
        for value in self._json("pinned/files", []):
            if not isinstance(value, str) or not value.strip():
                continue
            p = Path(value).expanduser()
            if not p.is_file():
                continue
            resolved = str(p.resolve())
            key = resolved.casefold()
            if key not in seen:
                seen.add(key)
                valid.append(resolved)
            if len(valid) >= 20:
                break
        return valid

    def is_pinned(self, path: str) -> bool:
        try:
            key = str(Path(path).expanduser().resolve()).casefold()
        except OSError:
            return False
        return any(item.casefold() == key for item in self.pinned_files())

    def toggle_pin_file(self, path: str) -> bool:
        resolved = str(Path(path).expanduser().resolve())
        key = resolved.casefold()
        pins = self.pinned_files()
        if any(item.casefold() == key for item in pins):
            new_pins = [item for item in pins if item.casefold() != key]
            pinned_now = False
        else:
            if not Path(resolved).is_file():
                return False
            new_pins = [resolved] + [item for item in pins if item.casefold() != key]
            pinned_now = True
        self.settings.setValue("pinned/files", json.dumps(new_pins[:20], ensure_ascii=False))
        self.settings.sync()
        return pinned_now

    def save_session(self, tabs: list[dict], active_index: int = 0) -> None:
        cleaned = []
        seen = set()
        for item in tabs:
            if not isinstance(item, dict):
                continue
            raw_path = item.get("path")
            if not isinstance(raw_path, str) or not raw_path.strip():
                continue
            p = Path(raw_path).expanduser()
            if not p.is_file() or p.suffix.lower() != ".pdf":
                continue
            resolved = str(p.resolve())
            key = resolved.casefold()
            if key in seen:
                continue
            seen.add(key)
            try:
                page = max(0, int(item.get("page", 0)))
            except (TypeError, ValueError):
                page = 0
            try:
                zoom = max(0.25, min(4.0, float(item.get("zoom", 1.15))))
            except (TypeError, ValueError):
                zoom = 1.15
            # Never persist passwords or document contents in session state.
            cleaned.append({"path": resolved, "page": page, "zoom": zoom})
            if len(cleaned) >= 12:
                break
        clamped_active = max(0, min(len(cleaned) - 1, int(active_index))) if cleaned else 0
        self.settings.setValue("session/tabs", json.dumps(cleaned, ensure_ascii=False))
        self.settings.setValue("session/active_index", clamped_active)
        self.settings.sync()

    def load_session(self) -> tuple[list[dict], int]:
        raw_tabs = self._json("session/tabs", [])
        tabs = []
        for item in raw_tabs:
            if not isinstance(item, dict):
                continue
            raw_path = item.get("path")
            if not isinstance(raw_path, str) or not raw_path.strip():
                continue
            p = Path(raw_path).expanduser()
            if not p.is_file() or p.suffix.lower() != ".pdf":
                continue
            try:
                page = max(0, int(item.get("page", 0)))
            except (TypeError, ValueError):
                page = 0
            try:
                zoom = max(0.25, min(4.0, float(item.get("zoom", 1.15))))
            except (TypeError, ValueError):
                zoom = 1.15
            tabs.append({"path": str(p.resolve()), "page": page, "zoom": zoom})
            if len(tabs) >= 12:
                break
        try:
            active_index = int(self.settings.value("session/active_index", 0))
        except (TypeError, ValueError):
            active_index = 0
        if not tabs:
            return [], 0
        return tabs, max(0, min(len(tabs) - 1, active_index))

    @staticmethod
    def _clean_workspace_tabs(tabs: list[dict], limit: int = 16) -> list[dict]:
        cleaned = []
        seen = set()
        for item in tabs or ():
            if not isinstance(item, dict):
                continue
            raw_path = item.get("path")
            if not isinstance(raw_path, str) or not raw_path.strip():
                continue
            p = Path(raw_path).expanduser()
            if not p.is_file() or p.suffix.lower() != ".pdf":
                continue
            resolved = str(p.resolve())
            key = resolved.casefold()
            if key in seen:
                continue
            seen.add(key)
            try:
                page = max(0, int(item.get("page", 0)))
            except (TypeError, ValueError):
                page = 0
            try:
                zoom = max(0.25, min(4.0, float(item.get("zoom", 1.15))))
            except (TypeError, ValueError):
                zoom = 1.15
            # Never store passwords or document text inside workspace presets.
            cleaned.append({"path": resolved, "page": page, "zoom": zoom})
            if len(cleaned) >= limit:
                break
        return cleaned

    def list_workspaces(self) -> list[dict]:
        raw = self._json("workspaces/v1", [])
        result: list[dict] = []
        for entry in raw:
            if not isinstance(entry, dict):
                continue
            name = " ".join(str(entry.get("name") or "").split())[:60]
            ws_id = str(entry.get("id") or "").strip()
            tabs = self._clean_workspace_tabs(entry.get("tabs") or [])
            if not name or not ws_id or not tabs:
                continue
            try:
                active = max(0, min(len(tabs) - 1, int(entry.get("active_index", 0))))
            except (TypeError, ValueError):
                active = 0
            try:
                updated_at = int(entry.get("updated_at", 0))
            except (TypeError, ValueError):
                updated_at = 0
            result.append({
                "id": ws_id,
                "name": name,
                "updated_at": updated_at,
                "active_index": active,
                "tabs": tabs,
            })
        return result[:25]

    def _write_workspaces(self, items: list[dict]) -> None:
        self.settings.setValue("workspaces/v1", json.dumps(items[:25], ensure_ascii=False))
        self.settings.sync()

    def save_workspace(self, name: str, tabs: list[dict], active_index: int = 0) -> dict:
        clean_name = " ".join(str(name or "").split())[:60]
        if not clean_name:
            raise ValueError("Çalışma oturumu adı boş olamaz.")
        cleaned_tabs = self._clean_workspace_tabs(tabs)
        if not cleaned_tabs:
            raise ValueError("Kaydedilecek açık PDF bulunamadı.")
        clamped_active = max(0, min(len(cleaned_tabs) - 1, int(active_index)))
        existing = self.list_workspaces()
        matched_id = next(
            (w["id"] for w in existing if w["name"].casefold() == clean_name.casefold()),
            None,
        )
        ws_id = matched_id or uuid.uuid4().hex[:12]
        record = {
            "id": ws_id,
            "name": clean_name,
            "updated_at": int(time.time()),
            "active_index": clamped_active,
            "tabs": cleaned_tabs,
        }
        updated = [record] + [w for w in existing if w["id"] != ws_id]
        self._write_workspaces(updated)
        return record

    def get_workspace(self, workspace_id: str) -> dict | None:
        target = str(workspace_id or "").strip()
        if not target:
            return None
        for w in self.list_workspaces():
            if w["id"] == target or w["name"].casefold() == target.casefold():
                return w
        return None

    def delete_workspace(self, workspace_id: str) -> bool:
        target = str(workspace_id or "").strip()
        items = self.list_workspaces()
        filtered = [w for w in items if w["id"] != target]
        if len(filtered) == len(items):
            return False
        self._write_workspaces(filtered)
        return True

    def rename_workspace(self, workspace_id: str, new_name: str) -> dict:
        clean_name = " ".join(str(new_name or "").split())[:60]
        if not clean_name:
            raise ValueError("Çalışma oturumu adı boş olamaz.")
        items = self.list_workspaces()
        target_item = next((w for w in items if w["id"] == workspace_id), None)
        if target_item is None:
            raise ValueError("Çalışma oturumu bulunamadı.")
        if any(w["id"] != workspace_id and w["name"].casefold() == clean_name.casefold() for w in items):
            raise ValueError("Bu adda başka bir çalışma oturumu zaten var.")
        target_item["name"] = clean_name
        target_item["updated_at"] = int(time.time())
        self._write_workspaces(items)
        return target_item
