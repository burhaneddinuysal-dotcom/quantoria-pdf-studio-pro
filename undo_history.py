"""Session-scoped, disk-backed PDF undo/redo. Original path remains unchanged."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from collections import defaultdict
import shutil
import tempfile
import os

from production_recovery import digest


@dataclass
class Change:
    before: Path
    after: Path
    label: str
    before_digest: str = ""
    after_digest: str = ""
    timestamp: str = ""

class PdfUndoHistory:
    def __init__(self, limit=20):
        self._workspace = tempfile.TemporaryDirectory(prefix='quantoria_undo_')
        self._root = Path(self._workspace.name)
        self._states = defaultdict(lambda: {'undo': [], 'redo': []})
        self._counter = 0
        self.limit = limit

    def _key(self, path):
        return str(Path(path).resolve())

    def _copy(self, source):
        self._counter += 1
        target = self._root / f'{self._counter:08d}.pdf'
        shutil.copyfile(source, target)
        return target

    def stage(self, original, new_pdf, label):
        """Copy and SHA-256-verify both versions *before* original PDF is overwritten."""
        orig_digest = digest(original)
        new_digest = digest(new_pdf)
        old = self._copy(original)
        try:
            if digest(old) != orig_digest:
                raise IOError('Geri alma kopyasının (önce) bütünlük doğrulaması başarısız.')
            new = self._copy(new_pdf)
            if digest(new) != new_digest:
                new.unlink(missing_ok=True)
                raise IOError('Geri alma kopyasının (sonra) bütünlük doğrulaması başarısız.')
        except Exception:
            old.unlink(missing_ok=True)
            raise
        return Change(
            old,
            new,
            label,
            before_digest=orig_digest,
            after_digest=new_digest,
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        )

    def verify_change(self, change: Change, reverse: bool = False) -> Path:
        """Verify target snapshot exists and matches its recorded SHA-256 digest."""
        target = change.after if reverse else change.before
        expected = change.after_digest if reverse else change.before_digest
        if not target.is_file():
            raise FileNotFoundError('Geri alma anlık görüntüsü bulunamadı.')
        if expected and digest(target) != expected:
            raise IOError('Geri alma anlık görüntüsü bozulmuş (SHA-256 uyuşmazlığı).')
        return target

    def record(self, path, change):
        state = self._states[self._key(path)]
        for old in state['redo']:
            self._discard(old)
        state['redo'].clear()
        state['undo'].append(change)
        while len(state['undo']) > self.limit:
            self._discard(state['undo'].pop(0))

    @staticmethod
    def _discard(change):
        change.before.unlink(missing_ok=True)
        change.after.unlink(missing_ok=True)

    def available(self, path, reverse=False):
        if not path: return False
        state = self._states.get(self._key(path))
        return bool(state and state['redo' if reverse else 'undo'])

    def peek(self, path, reverse=False):
        state = self._states.get(self._key(path))
        if not state: return None
        seq = state['redo' if reverse else 'undo']
        return seq[-1] if seq else None

    def applied(self, path, reverse=False):
        state = self._states[self._key(path)]
        src = state['redo' if reverse else 'undo']
        dst = state['undo' if reverse else 'redo']
        dst.append(src.pop())

    def list_history(self, path) -> dict[str, list[dict]]:
        """Return recorded undo/redo entries for `path` without mutating state."""
        state = self._states.get(self._key(path))
        if not state:
            return {"undo": [], "redo": []}
        def _fmt(entries):
            return [
                {
                    "label": ch.label,
                    "timestamp": ch.timestamp,
                    "before_digest": ch.before_digest,
                    "after_digest": ch.after_digest,
                }
                for ch in entries
            ]
        return {"undo": _fmt(state["undo"]), "redo": _fmt(state["redo"])}

    def close(self):
        self._workspace.cleanup()
