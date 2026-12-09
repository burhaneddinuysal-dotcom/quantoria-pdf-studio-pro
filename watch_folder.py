"""Automated Watch Folder pipeline: zero-leak sanitization, compression, and archival for dropped PDFs."""
from __future__ import annotations

import os
from pathlib import Path
import tempfile

import fitz

from action_wizard import ACTIONS
from pdf_core import add_page_numbers, add_watermark
from pro_tools import clean_metadata, optimize_pdf


class WatchFolderEngine:
    """Watches an inbox folder for new/modified PDFs and outputs processed copies without altering sources."""

    def __init__(
        self,
        inbox_dir: str | Path,
        outbox_dir: str | Path,
        actions: list[str],
        *,
        watermark: str = "",
        target_mb: float | None = None,
    ):
        self.inbox_dir = Path(inbox_dir).expanduser().resolve()
        self.outbox_dir = Path(outbox_dir).expanduser().resolve()
        if not self.inbox_dir.is_dir():
            raise FileNotFoundError("Gelen klasörü bulunamadı.")
        if self.inbox_dir == self.outbox_dir:
            raise ValueError("Gelen ve çıktı klasörleri farklı olmalıdır.")

        self.actions = list(dict.fromkeys(actions or ()))
        if any(a not in ACTIONS for a in self.actions):
            raise ValueError("Geçersiz otomasyon adımı seçildi.")
        if not self.actions and target_mb is None:
            raise ValueError("En az bir işlem veya hedef boyut seçin.")
        if "watermark" in self.actions and not str(watermark or "").strip():
            raise ValueError("Filigran metni girin.")

        self.watermark = str(watermark or "").strip()
        self.target_mb = float(target_mb) if target_mb is not None else None
        self.outbox_dir.mkdir(parents=True, exist_ok=True)
        self.processed: dict[str, tuple[int, int]] = {}

    def _unique_output(self, stem: str) -> Path:
        cand = self.outbox_dir / f"{stem}_islenmis.pdf"
        if not cand.exists():
            return cand
        idx = 2
        while True:
            alt = self.outbox_dir / f"{stem}_islenmis_{idx}.pdf"
            if not alt.exists():
                return alt
            idx += 1

    def scan_once(self) -> list[dict]:
        events: list[dict] = []
        if not self.inbox_dir.is_dir():
            return events

        pdfs = sorted(
            p for p in self.inbox_dir.iterdir()
            if p.is_file() and p.suffix.lower() == ".pdf" and not p.name.startswith(".")
        )
        for src in pdfs:
            try:
                st = src.stat()
            except OSError:
                continue
            sig = (int(st.st_size), int(st.st_mtime_ns))
            key = src.name.casefold()
            if self.processed.get(key) == sig:
                continue

            try:
                with fitz.open(str(src)) as check:
                    if not check.is_pdf or check.needs_pass:
                        raise ValueError("Parolalı veya geçersiz PDF atlandı.")

                dst = self._unique_output(src.stem)
                with tempfile.TemporaryDirectory(prefix=".quantoria-watch-", dir=self.outbox_dir) as tmp_dir:
                    tmp_root = Path(tmp_dir)
                    current = src
                    step_idx = 0
                    for action_key in self.actions:
                        stage = tmp_root / f"step_{step_idx}.pdf"
                        step_idx += 1
                        if action_key == "metadata":
                            clean_metadata(str(current), str(stage))
                        elif action_key == "optimize":
                            optimize_pdf(str(current), str(stage))
                        elif action_key == "watermark":
                            add_watermark(str(current), self.watermark, str(stage))
                        elif action_key == "numbers":
                            add_page_numbers(str(current), str(stage))
                        elif action_key == "pii_redact":
                            from enterprise_tools import auto_redact_pii
                            auto_redact_pii(str(current), str(stage), validate_checksums=True)
                        elif action_key == "compress":
                            from pdf_compressor import compress_pdf
                            compress_pdf(str(current), str(stage), profile="balanced")
                        elif action_key == "pdfa":
                            from enterprise_tools import convert_to_pdfa
                            convert_to_pdfa(str(current), str(stage))
                        elif action_key == "flatten_forms":
                            from form_engine import flatten_forms
                            flatten_forms(str(current), str(stage))
                        elif action_key == "annotate_ai_traces":
                            from ai_detector import annotate_ai_traces_pdf
                            annotate_ai_traces_pdf(str(current), str(stage))
                        current = stage

                    if self.target_mb is not None:
                        from pdf_compressor import compress_pdf_to_target_size
                        stage = tmp_root / f"step_{step_idx}.pdf"
                        compress_pdf_to_target_size(
                            str(current),
                            str(stage),
                            int(round(self.target_mb * 1024 * 1024)),
                        )
                        current = stage

                    latest = src.stat()
                    if (latest.st_size, latest.st_mtime_ns) != sig:
                        raise ValueError("Kaynak işlem sırasında değişti; sonraki taramada yeniden denenecek.")
                    os.replace(current, dst)

                self.processed[key] = sig
                events.append({
                    "source": str(src),
                    "output": str(dst),
                    "status": "ok",
                    "message": f"{src.name} → {dst.name}",
                })
            except Exception as exc:
                # Do not mark failed jobs as completed; retry on a subsequent scan.
                events.append({
                    "source": str(src),
                    "output": "",
                    "status": "error",
                    "message": f"{src.name}: {exc}",
                })
        return events
