"""A local, cancellable batch workflow that never overwrites source PDFs."""
from dataclasses import dataclass
import json
from pathlib import Path
import tempfile

import fitz
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout,
    QLabel, QLineEdit, QListWidget, QPushButton, QVBoxLayout,
)

from export_formats import _publish
from pdf_core import add_watermark, add_page_numbers
from pro_tools import clean_metadata, optimize_pdf
from ui_theme import STYLE
from ui_languages import tr


ACTIONS = {
    "metadata": "Üstveriyi temizle",
    "watermark": "Filigran ekle",
    "numbers": "Sayfa numarası ekle",
    "optimize": "Kayıpsız optimize et",
    "pii_redact": "Akıllı PII karart (doğrulamalı)",
    "compress": "PDF sıkıştır (Dengeli)",
    "pdfa": "PDF/A-2b arşiv formatına çevir",
    "flatten_forms": "Form alanlarını düzleştir",
    "annotate_ai_traces": "Yapay zeka izlerini PDF üzerinde vurgula",
}


@dataclass(frozen=True)
class BatchResult:
    source: str
    output: str
    error: str = ""


def batch_steps(sources, folder, actions, watermark=""):
    sources = [Path(value).resolve() for value in sources]
    folder = Path(folder).resolve()
    actions = list(dict.fromkeys(actions))
    if not sources or not actions or any(key not in ACTIONS for key in actions):
        raise ValueError("En az bir dosya ve geçerli işlem seçin.")
    if not folder.is_dir():
        raise ValueError("Hedef klasör mevcut değil.")
    if "watermark" in actions and not watermark.strip():
        raise ValueError("Filigran metni girin.")
    targets = [folder/(source.stem+"_islenmis.pdf") for source in sources]
    if len({str(path).casefold() for path in targets}) != len(targets):
        raise ValueError("Aynı adlı kaynaklar aynı çıktı dosyasına yazılamaz.")
    for source, target in zip(sources, targets):
        if source == target or target.exists():
            raise FileExistsError(f"Çıktı mevcut veya kaynakla aynı: {target.name}")
    for number, (source, target) in enumerate(zip(sources, targets)):
        try:
            initial = source.stat()
            with fitz.open(source) as check:
                if not check.is_pdf or check.needs_pass:
                    raise ValueError("Parolalı veya PDF olmayan dosya toplu işleme alınmadı.")
            with tempfile.TemporaryDirectory(prefix=".quantoria-batch-", dir=folder) as temporary:
                current = source
                for index, key in enumerate(actions):
                    stage = Path(temporary)/f"step_{index}.pdf"
                    if key == "metadata":
                        clean_metadata(str(current), str(stage))
                    elif key == "optimize":
                        optimize_pdf(str(current), str(stage))
                    elif key == "watermark":
                        add_watermark(str(current), watermark, str(stage))
                    elif key == "numbers":
                        add_page_numbers(str(current), str(stage))
                    elif key == "pii_redact":
                        from enterprise_tools import auto_redact_pii
                        auto_redact_pii(str(current), str(stage), validate_checksums=True)
                    elif key == "compress":
                        from pdf_compressor import compress_pdf
                        compress_pdf(str(current), str(stage), profile="balanced")
                    elif key == "pdfa":
                        from enterprise_tools import convert_to_pdfa
                        convert_to_pdfa(str(current), str(stage))
                    elif key == "flatten_forms":
                        from form_engine import flatten_forms
                        flatten_forms(str(current), str(stage))
                    elif key == "annotate_ai_traces":
                        from ai_detector import annotate_ai_traces_pdf
                        annotate_ai_traces_pdf(str(current), str(stage))
                    current = stage
                    yield f"{number+1}/{len(sources)} • {source.name} • {ACTIONS[key]}"
                final = source.stat()
                if (initial.st_size, initial.st_mtime_ns) != (final.st_size, final.st_mtime_ns):
                    raise ValueError("Kaynak PDF işlem sırasında değişti.")
                _publish([current], [target], False)
            yield BatchResult(str(source), str(target))
        except Exception as exc:
            yield BatchResult(str(source), "", str(exc))


class ActionWizard(QDialog):
    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.steps = None
        self.results = []
        self.sources = []
        self.setWindowTitle("Quantoria • Toplu İşlem Akışı")
        self.setStyleSheet(STYLE)
        self.resize(760, 650)
        layout = QVBoxLayout(self)
        note = QLabel("Seçilen işlemler sırayla yeni PDF kopyalarına uygulanır. Kaynaklar ve mevcut çıktılar korunur. Vazgeçerseniz tamamlanan çıktılar kalır. Parolalı dosyalar atlanır.")
        note.setWordWrap(True)
        layout.addWidget(note)
        profiles = QHBoxLayout()
        self.profile = QComboBox()
        self.profile.addItem("Kayıtlı iş akışı seçin", "")
        try:
            saved = json.loads(settings.value("wizard/profiles", "{}"))
            self.profiles = saved if isinstance(saved, dict) else {}
        except (TypeError, ValueError):
            self.profiles = {}
        for name in self.profiles:
            self.profile.addItem(name, name)
        self.profile.currentIndexChanged.connect(self.load_profile)
        profiles.addWidget(self.profile, 1)
        self.profile_name = QLineEdit()
        self.profile_name.setPlaceholderText("İş akışı adı")
        profiles.addWidget(self.profile_name)
        save = QPushButton("İş akışını kaydet")
        save.clicked.connect(self.save_profile)
        profiles.addWidget(save)
        layout.addLayout(profiles)
        self.choose = QPushButton("PDF dosyalarını seç…")
        self.choose.clicked.connect(self.choose_sources)
        layout.addWidget(self.choose)
        self.files = QListWidget()
        self.files.setMaximumHeight(110)
        layout.addWidget(self.files)
        self.checks = {}
        for key, label in ACTIONS.items():
            check = QCheckBox(label)
            self.checks[key] = check
            layout.addWidget(check)
        self.checks["optimize"].setChecked(True)
        form = QFormLayout()
        self.watermark = QLineEdit()
        form.addRow("Filigran metni", self.watermark)
        target = QHBoxLayout()
        self.folder = QLineEdit()
        self.folder.setReadOnly(True)
        self.choose_folder_button = QPushButton("Klasör seç…")
        self.choose_folder_button.clicked.connect(self.choose_folder)
        target.addWidget(self.folder, 1)
        target.addWidget(self.choose_folder_button)
        form.addRow("Çıktı klasörü", target)
        layout.addLayout(form)
        self.status = QLabel("İşlemleri ve çıktı klasörünü seçin.")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.log = QListWidget()
        layout.addWidget(self.log, 1)
        row = QHBoxLayout()
        self.report = QPushButton("İşlem raporunu kaydet…")
        self.report.clicked.connect(self.save_report)
        self.report.setEnabled(False)
        row.addWidget(self.report)
        row.addStretch()
        self.close_button = QPushButton("Kapat")
        self.close_button.clicked.connect(self.reject)
        row.addWidget(self.close_button)
        self.start_button = QPushButton("İş akışını çalıştır")
        self.start_button.clicked.connect(self.start)
        row.addWidget(self.start_button)
        layout.addLayout(row)
        self.timer = QTimer(self)
        self.timer.setInterval(1)
        self.timer.timeout.connect(self.next_step)

    def choose_sources(self):
        paths, _ = QFileDialog.getOpenFileNames(self, tr("PDF dosyalarını seç"), "", "PDF (*.pdf)")
        if paths:
            self.sources = paths
            self.files.clear()
            self.files.addItems(paths)

    def choose_folder(self):
        path = QFileDialog.getExistingDirectory(self, tr("Çıktı klasörü"))
        if path:
            self.folder.setText(path)

    def save_profile(self):
        name = self.profile_name.text().strip()[:80]
        if not name:
            return
        if name not in self.profiles and len(self.profiles) >= 20:
            self.status.setText("En fazla 20 iş akışı kaydedilebilir.")
            return
        self.profiles[name] = {"actions": [key for key, value in self.checks.items() if value.isChecked()],
                              "watermark": self.watermark.text()}
        self.settings.setValue("wizard/profiles", json.dumps(self.profiles, ensure_ascii=False))
        self.settings.sync()
        if self.profile.findData(name) < 0:
            self.profile.addItem(name, name)

    def load_profile(self):
        value = self.profiles.get(self.profile.currentData(), {})
        if not isinstance(value, dict):
            return
        for key, check in self.checks.items():
            check.setChecked(key in value.get("actions", []))
        self.watermark.setText(str(value.get("watermark", "")))

    def start(self):
        if self.steps is not None:
            return
        self.results = []
        self.log.clear()
        self.steps = batch_steps(self.sources, self.folder.text(),
                                  [key for key, box in self.checks.items() if box.isChecked()],
                                  self.watermark.text())
        for control in (self.choose, self.choose_folder_button, self.start_button, self.profile,
                        self.profile_name, self.watermark, *self.checks.values()):
            control.setEnabled(False)
        self.report.setEnabled(False)
        self.close_button.setText("Vazgeç")
        self.timer.start()

    def next_step(self):
        try:
            result = next(self.steps)
            if isinstance(result, BatchResult):
                self.results.append(result)
                self.log.addItem(("OK • " + result.output) if not result.error else ("ERROR • " + Path(result.source).name + " • " + result.error))
            else:
                self.status.setText(result)
        except StopIteration:
            failures = sum(bool(result.error) for result in self.results)
            self.stop()
            self.status.setText(f"Tamamlandı • {len(self.results)-failures} başarılı • {failures} hata")
        except Exception as exc:
            self.stop()
            self.status.setText(str(exc))

    def stop(self):
        self.timer.stop()
        if self.steps is not None:
            self.steps.close()
            self.steps = None
        for control in (self.choose, self.choose_folder_button, self.start_button, self.profile,
                        self.profile_name, self.watermark, *self.checks.values()):
            control.setEnabled(True)
        self.report.setEnabled(bool(self.results))
        self.close_button.setText("Kapat")

    def save_report(self):
        from dataclasses import asdict
        path, _ = QFileDialog.getSaveFileName(self, tr("İşlem raporunu kaydet"), "quantoria-batch.json", "JSON (*.json)")
        if path:
            try:
                Path(path).write_text(json.dumps([asdict(result) for result in self.results],
                                                ensure_ascii=False, indent=2), encoding="utf-8")
            except OSError as exc:
                self.status.setText(str(exc))

    def done(self, result):
        self.stop()
        super().done(result)
