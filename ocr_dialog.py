"""Cancellable per-page local OCR export."""
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
    QLineEdit, QProgressBar, QPushButton, QVBoxLayout,
)
from ocr_tools import installed_languages, ocr_steps, OcrResult
from pdf_core import parse_pages
from ui_languages import tr
from ui_theme import STYLE


class OcrDialog(QDialog):
    def __init__(self, source, page_count, current_page=0, password=None, parent=None):
        super().__init__(parent)
        self.source, self.page_count, self.current_page, self.password = source, page_count, current_page, password
        self.steps = None
        self.output = None
        self.overwrite = False
        self.setWindowTitle("Quantoria • Tarama ve OCR")
        self.setStyleSheet(STYLE)
        self.resize(680, 440)
        layout = QVBoxLayout(self)
        note = QLabel("Türkçe/İngilizce OCR yerel çalışır. Metin katmanı olmayan sayfalara aranabilir metin ekler; kaynak PDF korunur. Mevcut metinli sayfalar atlanır. Sonucu kontrol edin; OCR hata yapabilir.")
        note.setWordWrap(True)
        layout.addWidget(note)
        form = QFormLayout()
        self.language = QComboBox()
        installed = installed_languages()
        for label, value in [("Türkçe + English", "tur+eng"), ("Türkçe", "tur"), ("English", "eng")]:
            if all(code in installed for code in value.split("+")):
                self.language.addItem(label, value)
        form.addRow("OCR dili", self.language)
        self.pages = QComboBox()
        self.pages.addItems(["Tüm sayfalar", "Geçerli sayfa", "Sayfa aralığı"])
        form.addRow("Sayfalar", self.pages)
        self.range = QLineEdit()
        self.range.setPlaceholderText("Örnek: 1,3-5")
        self.range.setEnabled(False)
        self.pages.currentIndexChanged.connect(lambda i: self.range.setEnabled(i == 2))
        form.addRow("Aralık", self.range)
        self.dpi = QComboBox()
        for value in (150, 200, 300):
            self.dpi.addItem(f"{value} DPI", value)
        self.dpi.setCurrentIndex(1)
        form.addRow("Çözünürlük", self.dpi)
        self.preprocess = QCheckBox("Eğiklik düzeltme, temizleme ve sütun sırası (önerilen)")
        self.preprocess.setChecked(True)
        form.addRow("", self.preprocess)
        self.path = QLineEdit()
        self.path.setReadOnly(True)
        self.browse = QPushButton("Konum seç…")
        self.browse.clicked.connect(self.choose_output)
        row = QHBoxLayout()
        row.addWidget(self.path, 1)
        row.addWidget(self.browse)
        form.addRow("Yeni PDF", row)
        layout.addLayout(form)
        self.status = QLabel("Çıktı konumunu seçin.")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.progress = QProgressBar()
        layout.addWidget(self.progress)
        row = QHBoxLayout()
        row.addStretch()
        self.close_button = QPushButton("Kapat")
        self.close_button.clicked.connect(self.reject)
        row.addWidget(self.close_button)
        self.start_button = QPushButton("OCR başlat")
        self.start_button.setEnabled(bool(installed))
        self.start_button.clicked.connect(self.start)
        row.addWidget(self.start_button)
        layout.addLayout(row)
        self.timer = QTimer(self)
        self.timer.setInterval(1)
        self.timer.timeout.connect(self.next_page)
        if not installed:
            self.status.setText("OCR dil modeli kurulu değil.")

    def choose_output(self):
        proposed = str(Path(self.source).with_name(Path(self.source).stem + "_ocr.pdf"))
        path, _ = QFileDialog.getSaveFileName(self, tr("OCR çıktısını kaydet"), proposed, "PDF (*.pdf)")
        if path:
            if not Path(path).suffix:
                path += ".pdf"
            self.path.setText(path)
            self.overwrite = Path(path).exists()

    def set_busy(self, busy):
        for widget in (self.language, self.pages, self.dpi, self.preprocess, self.browse, self.start_button):
            widget.setEnabled(not busy)
        self.range.setEnabled(not busy and self.pages.currentIndex() == 2)
        self.close_button.setText("Vazgeç" if busy else "Kapat")

    def start(self):
        if self.steps or not self.path.text():
            return
        try:
            mode = self.pages.currentIndex()
            pages = [self.current_page] if mode == 1 else (parse_pages(self.range.text(), self.page_count) if mode == 2 else None)
            self.steps = ocr_steps(self.source, self.path.text(), password=self.password, pages=pages,
                                   language=self.language.currentData(), dpi=self.dpi.currentData(),
                                   overwrite=self.overwrite, preprocess=self.preprocess.isChecked())
            self.output = None
            self.set_busy(True)
            self.timer.start()
        except Exception as exc:
            self.status.setText(str(exc))

    def next_page(self):
        try:
            result = next(self.steps)
            if isinstance(result, OcrResult):
                self.output = result.output
                self.stop()
                self.status.setText(f"OCR tamamlandı: {result.recognized} sayfaya metin eklendi; {result.skipped} metinli sayfa atlandı.\n{result.output}")
            else:
                self.progress.setRange(0, result.total)
                self.progress.setValue(result.done)
                self.status.setText(result.message)
        except StopIteration:
            self.stop()
        except Exception as exc:
            self.stop()
            self.status.setText(str(exc))

    def stop(self):
        self.timer.stop()
        if self.steps is not None:
            self.steps.close()
            self.steps = None
        self.set_busy(False)

    def done(self, result):
        self.stop()
        super().done(result)
