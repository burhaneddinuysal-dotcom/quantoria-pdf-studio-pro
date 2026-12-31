"""Interactive local preflight, with cooperative per-page scanning."""
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QDialog, QFileDialog, QHBoxLayout, QLabel,
    QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit, QProgressBar,
    QPushButton, QSplitter, QVBoxLayout,
)
from pathlib import Path
from document_audit import AuditReport, LIMITATIONS, audit_steps, export_audit
from ui_theme import dialog_stylesheet, is_dark_parent


class AuditDialog(QDialog):
    page_requested = Signal(int)
    sanitize_requested = Signal()
    ai_trace_requested = Signal()

    def __init__(self, source, password=None, parent=None):
        super().__init__(parent)
        self.source = source
        self.password = password
        self.report = None
        self.steps = None
        self.setWindowTitle("Quantoria • Belge Otopsisi")
        self.setStyleSheet(dialog_stylesheet(
            parent,
            extra_light="QDialog { background:#f3f5fa; }",
            extra_dark="QDialog { background:#0f172a; }",
        ))
        self.resize(960, 660)
        layout = QVBoxLayout(self)
        title = QLabel("PAYLAŞMADAN ÖNCE BELGENİZİ İNCELEYİN")
        title_color = "#93c5fd" if is_dark_parent(parent) else "#163e78"
        title.setStyleSheet(f"font-size:19px; font-weight:700; color:{title_color};")
        layout.addWidget(title)
        subtitle = QLabel("Yerel inceleme • Orijinal dosya korunur • Bulgular doğrulanacak adaylardır")
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)
        self.progress = QProgressBar()
        layout.addWidget(self.progress)
        row = QHBoxLayout()
        row.addWidget(QLabel("Bulgular"))
        self.filter = QComboBox()
        for label, value in [("Tümü", None), ("Öncelikli", "high"),
                             ("İncelenecek", "review"), ("Bilgi", "info")]:
            self.filter.addItem(label, value)
        self.filter.currentIndexChanged.connect(self.populate)
        row.addWidget(self.filter)
        row.addStretch()
        layout.addLayout(row)
        split = QSplitter()
        self.listing = QListWidget()
        self.listing.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.listing.currentItemChanged.connect(self.show_finding)
        self.details = QPlainTextEdit()
        self.details.setReadOnly(True)
        split.addWidget(self.listing)
        split.addWidget(self.details)
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 1)
        layout.addWidget(split, 1)
        limitation = QLabel("Kapsam: Metin katmanı, üstveri, ek envanteri, açıklamalar, form alanları ve bağlantılar. "
                            "OCR, ek içerikleri, imza doğrulaması ve sahte siyah örtü tespiti yapılmaz.")
        limitation.setWordWrap(True)
        layout.addWidget(limitation)
        buttons = QHBoxLayout()
        self.scan_button = QPushButton("Taramayı durdur")
        self.scan_button.clicked.connect(self.toggle_scan)
        buttons.addWidget(self.scan_button)
        self.goto_button = QPushButton("Bulgunun sayfasına git")
        self.goto_button.setEnabled(False)
        self.goto_button.clicked.connect(self.goto_finding)
        buttons.addWidget(self.goto_button)
        self.export_button = QPushButton("Raporu kaydet")
        self.export_button.setEnabled(False)
        self.export_button.clicked.connect(self.save_report)
        buttons.addWidget(self.export_button)
        self.sanitize_button = QPushButton("Tek Tıkla Paylaşıma Hazırla…")
        self.sanitize_button.clicked.connect(self._request_sanitize)
        buttons.addWidget(self.sanitize_button)
        self.ai_trace_button = QPushButton("Yapay Zeka İzi Kontrolü…")
        self.ai_trace_button.clicked.connect(self._request_ai_trace)
        buttons.addWidget(self.ai_trace_button)
        close = QPushButton("Kapat")
        close.clicked.connect(self.reject)
        buttons.addWidget(close)
        layout.addLayout(buttons)
        self.timer = QTimer(self)
        self.timer.setInterval(1)
        self.timer.timeout.connect(self.scan_next)
        self.start_scan()

    def start_scan(self):
        self.stop_scan()
        self.report = None
        self.listing.clear()
        self.details.setPlainText("\n\n".join(LIMITATIONS))
        self.export_button.setEnabled(False)
        self.goto_button.setEnabled(False)
        self.progress.setRange(0, 0)
        self.summary.setText("Belge incelemeye hazırlanıyor…")
        self.scan_button.setText("Taramayı durdur")
        self.steps = audit_steps(self.source, self.password)
        self.timer.start()

    def stop_scan(self):
        self.timer.stop()
        if self.steps is not None:
            self.steps.close()
            self.steps = None

    def toggle_scan(self):
        if self.steps is not None:
            self.stop_scan()
            self.summary.setText("Tarama durduruldu. Tamamlanmış rapor oluşturulmadı.")
            self.progress.setRange(0, 1)
            self.progress.setValue(0)
            self.scan_button.setText("Yeniden tara")
        else:
            self.start_scan()

    def scan_next(self):
        try:
            result = next(self.steps)
            if isinstance(result, AuditReport):
                self.report = result
                self.stop_scan()
                self.scan_button.setText("Yeniden tara")
                counts = result.counts
                message = (f"{result.scanned_pages}/{result.pages} sayfa incelendi • "
                           f"{counts['high']} öncelikli • {counts['review']} incelenecek • "
                           f"{counts['info']} bilgi")
                if result.truncated:
                    message += " • Bulgu sınırına ulaşıldı; rapor eksik."
                elif not result.findings:
                    message += " • Bu kontrollerde bulgu yok; güvenlik garantisi değildir."
                self.summary.setText(message)
                self.export_button.setEnabled(True)
                self.populate()
            else:
                self.progress.setRange(0, result["total"])
                self.progress.setValue(result["page"])
                self.summary.setText(f"{result['page']}/{result['total']} sayfa incelendi • "
                                     f"{result['findings']} bulgu kaydedildi")
        except StopIteration:
            self.stop_scan()
        except Exception as exc:
            self.stop_scan()
            self.summary.setText("İnceleme tamamlanamadı. Rapor oluşturulmadı.")
            self.details.setPlainText(str(exc))
            self.progress.setRange(0, 1)
            self.progress.setValue(0)
            self.scan_button.setText("Yeniden tara")

    def populate(self, *_):
        self.listing.clear()
        if self.report is None:
            return
        severity = self.filter.currentData()
        labels = {"high": "ÖNCELİKLİ", "review": "İNCELE", "info": "BİLGİ"}
        for finding in self.report.findings:
            if severity and finding.severity != severity:
                continue
            location = f"Sayfa {finding.page}" if finding.page else "Belge geneli"
            item = QListWidgetItem(f"{labels[finding.severity]} • {location}\n{finding.title}")
            item.setData(Qt.ItemDataRole.UserRole, finding)
            self.listing.addItem(item)
        if self.listing.count():
            self.listing.setCurrentRow(0)
        else:
            self.details.setPlainText("Bu filtrede bulgu yok.\n\n" + "\n\n".join(LIMITATIONS))

    def show_finding(self, item, *_):
        finding = item.data(Qt.ItemDataRole.UserRole) if item else None
        self.goto_button.setEnabled(bool(finding and finding.page))
        if finding:
            self.details.setPlainText(f"{finding.title}\n\n{finding.detail}\n\n"
                                      f"Önerilen işlem\n{finding.action}\n\n"
                                      "Ham değerler raporda gösterilmez; belge üzerinde kontrol edin.")

    def goto_finding(self):
        item = self.listing.currentItem()
        if item:
            finding = item.data(Qt.ItemDataRole.UserRole)
            if finding.page:
                self.accept()
                self.page_requested.emit(finding.page)

    def _request_sanitize(self):
        self.accept()
        self.sanitize_requested.emit()

    def _request_ai_trace(self):
        self.accept()
        self.ai_trace_requested.emit()

    def save_report(self):
        if self.report is None:
            return
        destination, _ = QFileDialog.getSaveFileName(
            self, "Belge inceleme raporu", str(Path(self.source).with_suffix(".otopsi.json")),
            "JSON raporu (*.json)")
        if not destination:
            return
        try:
            export_audit(self.report, destination, source=self.source)
            QMessageBox.information(self, "Rapor kaydedildi",
                                    "Rapor kaydedildi. Ham metin ve alan değerleri rapora eklenmedi.")
        except Exception as exc:
            QMessageBox.warning(self, "Rapor kaydedilemedi", str(exc))

    def done(self, result):
        self.stop_scan()
        super().done(result)
