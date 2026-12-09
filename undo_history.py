"""Session-scoped, disk-backed PDF undo/redo. Original path remains unchanged."""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
from collections import defaultdict
import shutil
import tempfile
import os

@dataclass
class Change:
    before: Path
    after: Path
    label: str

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
        """Copies both versions *before* original PDF is overwritten."""
        old = self._copy(original)
        try:
            new = self._copy(new_pdf)
        except Exception:
            old.unlink(missing_ok=True)
            raise
        return Change(old, new, label)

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

    def close(self):
        self._workspace.cleanup()
