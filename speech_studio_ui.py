"""Floating Speech Studio control bar and MP3/WAV Audiobook export dialog."""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path
import threading

import fitz
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QToolButton,
    QVBoxLayout,
)

from pdf_core import parse_pages
from speech_languages import (
    SPEECH_LANGUAGE_LABELS,
    all_speech_language_choices,
    featured_neural_voices,
    neural_voices_for_language,
)
from studio_preferences import Preferences, validated
from ui_languages import tr


SPEED_PRESETS = [
    ("0.75x", -25),
    ("0.90x", -10),
    ("1.0x", 0),
    ("1.15x", 15),
    ("1.25x", 25),
    ("1.5x", 50),
    ("2.0x", 100),
]


def _closest_speed_value(rate: int) -> int:
    return min((val for _, val in SPEED_PRESETS), key=lambda val: abs(val - int(rate)))


def _populate_voice_combo(combo: QComboBox, engine: str, language: str, local_voices: list[str], preferred: str = ""):
    combo.blockSignals(True)
    combo.clear()
    combo.addItem("Otomatik ses", "")
    if engine == "neural":
        if language == "auto":
            items = featured_neural_voices()
        else:
            items = [(label, vid) for vid, label in neural_voices_for_language(language)]
        for label, vid in items:
            combo.addItem(label, vid)
    else:
        for name in local_voices:
            combo.addItem(name, name)
    idx = combo.findData(preferred)
    combo.setCurrentIndex(idx if idx >= 0 else 0)
    combo.blockSignals(False)


class SpeechStudioBar(QFrame):
    """Compact floating studio bar for live multilingual PDF reading control."""

    play_pause_clicked = Signal()
    stop_clicked = Signal()
    prev_clicked = Signal()
    next_clicked = Signal()
    audiobook_clicked = Signal()
    settings_changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("speechStudioBar")
        self._local_voices: list[str] = []
        self._playing_state = "stopped"

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 6, 12, 6)
        layout.setSpacing(6)

        self.badge = QLabel("Sesli Stüdyo")
        self.badge.setObjectName("speechStudioBadge")
        layout.addWidget(self.badge)

        self.btn_prev = QToolButton()
        self.btn_prev.setText("◀ Önceki")
        self.btn_prev.clicked.connect(self.prev_clicked.emit)
        layout.addWidget(self.btn_prev)

        self.btn_play_pause = QToolButton()
        self.btn_play_pause.setObjectName("speechPrimaryBtn")
        self.btn_play_pause.setText(tr("Oynat"))
        self.btn_play_pause.clicked.connect(self.play_pause_clicked.emit)
        layout.addWidget(self.btn_play_pause)

        self.btn_next = QToolButton()
        self.btn_next.setText("Sonraki ▶")
        self.btn_next.clicked.connect(self.next_clicked.emit)
        layout.addWidget(self.btn_next)

        self.btn_stop = QToolButton()
        self.btn_stop.setText("Durdur")
        self.btn_stop.clicked.connect(self.stop_clicked.emit)
        layout.addWidget(self.btn_stop)

        self.engine_combo = QComboBox()
        self.engine_combo.addItem("Yerel (Çevrimdışı)", "local")
        self.engine_combo.addItem("Neural Stüdyo (Çevrimiçi)", "neural")
        self.engine_combo.setToolTip("Çevrimdışı yerel Windows sesi veya çevrimiçi Microsoft Neural sesleri")
        layout.addWidget(self.engine_combo)

        self.language_combo = QComboBox()
        for label, code in all_speech_language_choices():
            self.language_combo.addItem(label, code)
        layout.addWidget(self.language_combo)

        self.voice_combo = QComboBox()
        self.voice_combo.setMinimumWidth(145)
        layout.addWidget(self.voice_combo)

        self.speed_combo = QComboBox()
        for label, val in SPEED_PRESETS:
            self.speed_combo.addItem(label, val)
        layout.addWidget(self.speed_combo)

        self.progress_label = QLabel("Hazır")
        self.progress_label.setObjectName("speechProgressLabel")
        self.progress_label.setMinimumWidth(130)
        layout.addWidget(self.progress_label, 1)

        self.btn_audiobook = QPushButton("Sesli Kitap…")
        self.btn_audiobook.setObjectName("secondary")
        self.btn_audiobook.clicked.connect(self.audiobook_clicked.emit)
        layout.addWidget(self.btn_audiobook)

        self.btn_close = QToolButton()
        self.btn_close.setText("✕")
        self.btn_close.setToolTip("Stüdyo çubuğunu gizle")
        self.btn_close.clicked.connect(self.hide)
        layout.addWidget(self.btn_close)

        self.engine_combo.currentIndexChanged.connect(self._on_engine_or_lang_changed)
        self.language_combo.currentIndexChanged.connect(self._on_engine_or_lang_changed)
        self.voice_combo.currentIndexChanged.connect(lambda: self.settings_changed.emit())
        self.speed_combo.currentIndexChanged.connect(lambda: self.settings_changed.emit())

    def _on_engine_or_lang_changed(self):
        engine = self.engine_combo.currentData()
        lang = self.language_combo.currentData()
        current_voice = self.voice_combo.currentData() or ""
        _populate_voice_combo(self.voice_combo, engine, lang, self._local_voices, current_voice)
        self.settings_changed.emit()

    def sync_from_preferences(self, preferences: Preferences, local_voices: list[str] | None = None):
        if local_voices is not None:
            self._local_voices = list(local_voices)
        for widget in (self.engine_combo, self.language_combo, self.voice_combo, self.speed_combo):
            widget.blockSignals(True)
        try:
            eng_idx = self.engine_combo.findData(getattr(preferences, "speech_engine", "local"))
            self.engine_combo.setCurrentIndex(eng_idx if eng_idx >= 0 else 0)
            lang_idx = self.language_combo.findData(getattr(preferences, "speech_language", "auto"))
            self.language_combo.setCurrentIndex(lang_idx if lang_idx >= 0 else 0)
            spd_idx = self.speed_combo.findData(_closest_speed_value(getattr(preferences, "speech_rate", 0)))
            self.speed_combo.setCurrentIndex(spd_idx if spd_idx >= 0 else 2)
            _populate_voice_combo(
                self.voice_combo,
                self.engine_combo.currentData(),
                self.language_combo.currentData(),
                self._local_voices,
                getattr(preferences, "speech_voice", ""),
            )
        finally:
            for widget in (self.engine_combo, self.language_combo, self.voice_combo, self.speed_combo):
                widget.blockSignals(False)

    def apply_to_preferences(self, preferences: Preferences) -> Preferences:
        from dataclasses import asdict

        data = asdict(preferences)
        data["speech_engine"] = self.engine_combo.currentData() or "local"
        data["speech_language"] = self.language_combo.currentData() or "auto"
        data["speech_voice"] = self.voice_combo.currentData() or ""
        data["speech_rate"] = int(self.speed_combo.currentData() or 0)
        return validated(data)

    def update_progress(self, current: int, total: int, language: str, voice: str):
        lang_name = SPEECH_LANGUAGE_LABELS.get(language, language.upper() if language else "")
        short_voice = (voice or "").split("-")[-1].replace("Neural", "")
        parts = [tr(f"Cümle {current}/{total}")]
        if lang_name:
            parts.append(lang_name)
        if short_voice:
            parts.append(short_voice)
        self.progress_label.setText(" • ".join(parts))

    def update_state(self, state: str):
        self._playing_state = state
        if state == "playing":
            self.btn_play_pause.setText(tr("Duraklat"))
            self.btn_prev.setEnabled(True)
            self.btn_next.setEnabled(True)
            self.btn_stop.setEnabled(True)
        elif state == "paused":
            self.btn_play_pause.setText(tr("Sürdür"))
            self.btn_prev.setEnabled(True)
            self.btn_next.setEnabled(True)
            self.btn_stop.setEnabled(True)
        else:
            self.btn_play_pause.setText(tr("Oynat"))
            self.btn_prev.setEnabled(False)
            self.btn_next.setEnabled(False)
            self.btn_stop.setEnabled(False)
            self.progress_label.setText(tr("Hazır"))


class _AudiobookWorker(QThread):
    progressed = Signal(int, int)
    succeeded = Signal(str)
    failed = Signal(str)

    def __init__(
        self,
        pdf_path: str | Path,
        page_numbers: list[int],
        out_path: str | Path,
        language: str,
        voice: str,
        rate: float,
        mode: str,
        password: str | None = None,
        exporter=None,
        skip_headers_footers: bool = True,
        pitch: float = 0.0,
    ):
        super().__init__()
        self._pdf_path = str(pdf_path)
        self._page_numbers = list(page_numbers)
        self._out_path = str(out_path)
        self._language = language
        self._voice = voice
        self._rate = rate
        self._mode = mode
        self._password = password
        self._skip_headers_footers = bool(skip_headers_footers)
        self._pitch = float(pitch)
        if exporter is None:
            from neural_speech import export_audiobook as _default_exporter
            self._exporter = _default_exporter
        else:
            self._exporter = exporter
        self._cancelled = threading.Event()

    def cancel(self):
        self._cancelled.set()

    def run(self):
        doc = None
        try:
            doc = fitz.open(self._pdf_path)
            if doc.needs_pass and not doc.authenticate(self._password or ""):
                raise ValueError("PDF parolası eksik veya yanlış.")
            if self._skip_headers_footers:
                from reading_tools import detect_running_headers_footers, extract_speech_page_text
                headers, footers = detect_running_headers_footers(doc)
                pages = [
                    extract_speech_page_text(
                        doc[idx - 1],
                        skip_headers_footers=True,
                        header_patterns=headers,
                        footer_patterns=footers,
                    )
                    for idx in self._page_numbers
                ]
            else:
                pages = [doc[idx - 1].get_text("text", sort=True) for idx in self._page_numbers]
            doc.close()
            doc = None
            import inspect
            kwargs = {
                "language": self._language,
                "voice": self._voice,
                "rate": self._rate,
                "mode": self._mode,
                "progress_cb": lambda done, total: self.progressed.emit(done, total),
                "cancel_check": self._cancelled.is_set,
            }
            try:
                sig = inspect.signature(self._exporter)
                if "pitch" in sig.parameters or any(
                    p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
                ):
                    kwargs["pitch"] = self._pitch
            except (TypeError, ValueError):
                pass
            result = self._exporter(pages, self._out_path, **kwargs)
            self.succeeded.emit(str(result or self._out_path))
        except Exception as exc:
            self.failed.emit(str(exc) or exc.__class__.__name__)
        finally:
            if doc is not None:
                try:
                    doc.close()
                except Exception:
                    pass


class AudiobookExportDialog(QDialog):
    """Export PDF pages as a multilingual MP3 (neural) or WAV (offline) audiobook."""

    def __init__(
        self,
        pdf_path: str | Path,
        page_count: int,
        preferences: Preferences,
        local_voices: list[str] = (),
        password: str | None = None,
        parent=None,
        exporter=None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Quantoria • Sesli Kitap Oluştur")
        self.resize(520, 340)
        self._pdf_path = Path(pdf_path)
        self._page_count = max(1, int(page_count))
        self._local_voices = list(local_voices)
        self._password = password
        self._exporter = exporter
        self._skip_headers_footers = getattr(preferences, "speech_skip_headers_footers", True)
        self._pitch = float(getattr(preferences, "speech_pitch", 0)) / 100.0
        self._worker: _AudiobookWorker | None = None
        self._last_output: str = ""

        root = QVBoxLayout(self)
        form = QFormLayout()
        root.addLayout(form)

        self.range_edit = QLineEdit(f"1-{self._page_count}")
        self.range_edit.setPlaceholderText(f"Örnek: 1-{min(5, self._page_count)} veya 1,3,5")
        form.addRow(f"Sayfa aralığı (1-{self._page_count})", self.range_edit)

        self.mode_combo = QComboBox()
        self.mode_combo.addItem("MP3 — Microsoft Neural TTS (Çevrimiçi stüdyo)", "neural_mp3")
        self.mode_combo.addItem("WAV — Yerel Windows TTS (Çevrimdışı)", "local_wav")
        default_mode = "neural_mp3" if getattr(preferences, "speech_engine", "local") == "neural" else "local_wav"
        self.mode_combo.setCurrentIndex(self.mode_combo.findData(default_mode))
        form.addRow("Çıktı biçimi ve motor", self.mode_combo)

        self.language_combo = QComboBox()
        for label, code in all_speech_language_choices():
            self.language_combo.addItem(label, code)
        lang_idx = self.language_combo.findData(getattr(preferences, "speech_language", "auto"))
        self.language_combo.setCurrentIndex(lang_idx if lang_idx >= 0 else 0)
        form.addRow("Konuşma dili", self.language_combo)

        self.voice_combo = QComboBox()
        form.addRow("Ses", self.voice_combo)

        self.speed_combo = QComboBox()
        for label, val in SPEED_PRESETS:
            self.speed_combo.addItem(label, val)
        spd_idx = self.speed_combo.findData(_closest_speed_value(getattr(preferences, "speech_rate", 0)))
        self.speed_combo.setCurrentIndex(spd_idx if spd_idx >= 0 else 2)
        form.addRow("Okuma hızı", self.speed_combo)

        self.privacy_note = QLabel()
        self.privacy_note.setObjectName("muted")
        self.privacy_note.setWordWrap(True)
        root.addWidget(self.privacy_note)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setVisible(False)
        root.addWidget(self.progress_bar)

        self.status_label = QLabel("Hazır")
        self.status_label.setObjectName("muted")
        root.addWidget(self.status_label)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        self.btn_cancel = QPushButton("Kapat")
        self.btn_cancel.setObjectName("secondary")
        self.btn_cancel.clicked.connect(self._on_cancel)
        btn_row.addWidget(self.btn_cancel)

        self.btn_export = QPushButton("Sesli Kitap Oluştur…")
        self.btn_export.clicked.connect(self._start_export)
        btn_row.addWidget(self.btn_export)
        root.addLayout(btn_row)

        self.mode_combo.currentIndexChanged.connect(lambda: self._refresh_voices(preferences.speech_voice))
        self.language_combo.currentIndexChanged.connect(lambda: self._refresh_voices())
        self._refresh_voices(getattr(preferences, "speech_voice", ""))

    def _refresh_voices(self, preferred: str = ""):
        mode = self.mode_combo.currentData()
        engine = "neural" if mode == "neural_mp3" else "local"
        lang = self.language_combo.currentData()
        keep = preferred or self.voice_combo.currentData() or ""
        _populate_voice_combo(self.voice_combo, engine, lang, self._local_voices, keep)
        if engine == "neural":
            self.privacy_note.setText(tr(
                "Çevrimiçi stüdyo: Seçilen sayfa metinleri stüdyo kalitesinde MP3 oluşturmak için Microsoft Neural TTS'e gönderilir."
            ))
        else:
            self.privacy_note.setText(tr(
                "Tamamen çevrimdışı: WAV sesli kitap yalnızca cihazınızdaki yerel Windows sesleriyle oluşturulur."
            ))

    def _start_export(self):
        try:
            pages = parse_pages(self.range_edit.text(), self._page_count)
        except Exception as exc:
            QMessageBox.warning(self, tr("Sesli Kitap"), tr(str(exc)))
            return
        mode = self.mode_combo.currentData()
        ext = "mp3" if mode == "neural_mp3" else "wav"
        filter_str = tr("MP3 Ses Dosyası (*.mp3)" if ext == "mp3" else "WAV Ses Dosyası (*.wav)")
        suggested = str(self._pdf_path.with_name(f"{self._pdf_path.stem}_sesli_kitap.{ext}"))
        out_path, _ = QFileDialog.getSaveFileName(self, tr("Sesli kitabı kaydet"), suggested, filter_str)
        if not out_path:
            return
        if mode == "neural_mp3" and QMessageBox.question(self, tr("Veri aktarımı"), tr("Seçilen sayfaların metni çevrimiçi Microsoft ses hizmetine gönderilecek. Onaylıyor musunuz?"), QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        self.start_job(pages, out_path)

    def start_job(self, page_numbers: list[int], out_path: str | Path):
        """Run audiobook export in background QThread (separated for testability)."""
        mode = self.mode_combo.currentData()
        language = self.language_combo.currentData()
        voice = self.voice_combo.currentData() or ""
        rate = float(self.speed_combo.currentData() or 0) / 100.0
        self.btn_export.setEnabled(False)
        self.btn_cancel.setText(tr("İptal et"))
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        self.status_label.setText(tr("Sesli kitap hazırlanıyor…"))

        worker = _AudiobookWorker(
            self._pdf_path,
            page_numbers,
            out_path,
            language,
            voice,
            rate,
            mode,
            password=self._password,
            exporter=self._exporter,
            skip_headers_footers=self._skip_headers_footers,
            pitch=self._pitch,
        )
        self._worker = worker
        worker.progressed.connect(self._on_progress)
        worker.succeeded.connect(self._on_succeeded)
        worker.failed.connect(self._on_failed)
        worker.finished.connect(self._on_worker_finished)
        worker.start()

    def _on_progress(self, done: int, total: int):
        pct = int(round((done / max(1, total)) * 100))
        self.progress_bar.setValue(pct)
        self.status_label.setText(tr(f"Sentezleniyor: {done} / {total} bölüm (%{pct})"))

    def _on_succeeded(self, out_path: str):
        self._last_output = out_path
        self.progress_bar.setValue(100)
        self.status_label.setText(tr(f"Tamamlandı: {Path(out_path).name}"))
        notify = getattr(self.parent(), "notify", None)
        if callable(notify):
            notify(tr("Sesli kitap hazır"), Path(out_path).name, path=out_path)

    def _on_failed(self, message: str):
        self.status_label.setText(tr(f"Hata: {message}"))
        QMessageBox.warning(self, tr("Sesli Kitap"), tr(message))

    def _on_worker_finished(self):
        self.btn_export.setEnabled(True)
        self.btn_cancel.setText(tr("Kapat"))
        worker = self._worker
        self._worker = None
        if worker is not None:
            worker.deleteLater()

    def _on_cancel(self):
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self.status_label.setText(tr("İptal ediliyor…"))
        else:
            self.reject()

    def closeEvent(self, event):
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait(3000)
        super().closeEvent(event)
