"""Persistent page-level PDF text catalog. No document scripts are executed."""
from pathlib import Path
import sqlite3
import fitz


class PdfCatalog:
    def __init__(self, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path))
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS documents(
                path TEXT PRIMARY KEY, size INTEGER NOT NULL, modified INTEGER NOT NULL);
            CREATE VIRTUAL TABLE IF NOT EXISTS pages USING fts5(
                path UNINDEXED, page UNINDEXED, text, tokenize='unicode61 remove_diacritics 2');
        """)

    def close(self):
        self.db.close()

    def update_steps(self, folder):
        root = Path(folder).resolve(strict=True)
        if not root.is_dir():
            raise ValueError("Bir klasör seçin.")
        paths = sorted(p.resolve() for p in root.rglob("*") if p.is_file() and p.suffix.lower() == ".pdf")
        seen = {str(p) for p in paths}
        for path in paths:
            key = str(path)
            try:
                before = path.stat()
                fingerprint = (before.st_size, before.st_mtime_ns)
                old = self.db.execute("SELECT size, modified FROM documents WHERE path=?", (key,)).fetchone()
                if old == fingerprint:
                    yield key, "Güncel"
                    continue
                with fitz.open(path) as doc:
                    if doc.needs_pass:
                        raise ValueError("Parolalı belge dizine alınmadı.")
                    rows = []
                    for i, page in enumerate(doc):
                        rows.append((key, i + 1, page.get_text()))
                        # Give the UI an opportunity to stop between pages.
                        # No partial document is committed before the final check.
                        yield key, f"Sayfa {i + 1}/{len(doc)}"
                after = path.stat()
                if (after.st_size, after.st_mtime_ns) != fingerprint:
                    raise ValueError("Belge işlem sırasında değişti.")
                with self.db:
                    self.db.execute("DELETE FROM pages WHERE path=?", (key,))
                    self.db.executemany("INSERT INTO pages(path,page,text) VALUES(?,?,?)", rows)
                    self.db.execute("INSERT OR REPLACE INTO documents VALUES(?,?,?)", (key, *fingerprint))
                yield key, "Dizine alındı"
            except Exception as exc:
                # Stale content must not survive a failed refresh.
                with self.db:
                    self.db.execute("DELETE FROM pages WHERE path=?", (key,))
                    self.db.execute("DELETE FROM documents WHERE path=?", (key,))
                yield key, str(exc)
        # Prune only the selected tree; cancellation never reaches this step.
        for (key,) in self.db.execute("SELECT path FROM documents").fetchall():
            if Path(key).is_relative_to(root) and key not in seen:
                with self.db:
                    self.db.execute("DELETE FROM pages WHERE path=?", (key,))
                    self.db.execute("DELETE FROM documents WHERE path=?", (key,))

    def search(self, text, limit=200):
        words = text.strip().split()
        if not words:
            return []
        # Literal terms only: user input never becomes FTS syntax or SQL.
        query = " AND ".join('"' + word.replace('"', '""') + '"' for word in words)
        return self.db.execute(
            "SELECT path,page,snippet(pages,2,'[',']',' … ',24) FROM pages "
            "WHERE pages MATCH ? ORDER BY rank LIMIT ?", (query, max(1, min(int(limit), 1000)))
        ).fetchall()

    def clear(self):
        with self.db:
            self.db.execute("DELETE FROM pages")
            self.db.execute("DELETE FROM documents")
        self.db.execute("VACUUM")
