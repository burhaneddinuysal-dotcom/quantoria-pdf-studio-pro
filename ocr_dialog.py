"""Cancellable per-page local OCR export."""
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout, QLabel,
    QLineEdit, QPlainTextEdit, QProgressBar, QPushButton, QVBoxLayout,
)
from ocr_tools import apply_manual_ocr_correction, installed_languages, ocr_steps, OcrResult
from pdf_core import parse_pages
from ui_languages import tr
from ui_theme import STYLE, dialog_stylesheet


class OcrDialog(QDialog):
    def __init__(self, source, page_count, current_page=0, password=None, parent=None):
        super().__init__(parent)
        self.source, self.page_count, self.current_page, self.password = source, page_count, current_page, password
        self.steps = None
        self.output = None
        self.overwrite = False
        self.setWindowTitle("Quantoria • Tarama ve OCR")
        self.setStyleSheet(dialog_stylesheet(parent))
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
        self.confidence_label = QLabel("")
        self.confidence_label.setObjectName("muted")
        self.confidence_label.setWordWrap(True)
        self.confidence_label.hide()
        layout.addWidget(self.confidence_label)

        self._ocr_texts: dict[int, str] = {}
        self.review_group = QGroupBox(tr("Elle Düzelt"))
        rg_l = QVBoxLayout(self.review_group)
        rg_top = QHBoxLayout()
        self.review_page_combo = QComboBox()
        self.review_page_combo.currentIndexChanged.connect(self._load_review_page)
        rg_top.addWidget(self.review_page_combo, 1)
        self.save_correction_btn = QPushButton(tr("Düzeltmeyi Kaydet…"))
        self.save_correction_btn.setObjectName("secondary")
        self.save_correction_btn.clicked.connect(self._save_manual_correction)
        rg_top.addWidget(self.save_correction_btn)
        rg_l.addLayout(rg_top)
        self.review_editor = QPlainTextEdit()
        self.review_editor.setMaximumHeight(120)
        rg_l.addWidget(self.review_editor)
        self.review_group.hide()
        layout.addWidget(self.review_group)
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
                if result.page_confidences:
                    conf_msg = f"{tr('Ortalama OCR güveni')}: %{result.mean_confidence:.1f} (sezgisel kalite tahmini)"
                    if result.low_confidence_pages:
                        low_str = ", ".join(str(p + 1) for p in result.low_confidence_pages)
                        conf_msg += f" • {tr('Düşük güvenli sayfalar')}: {low_str}"
                    self.confidence_label.setText(conf_msg)
                    self.confidence_label.show()
                if result.page_texts:
                    self._ocr_texts = {int(p): txt for p, txt in result.page_texts}
                    conf_map = {int(p): c for p, c in result.page_confidences}
                    self.review_page_combo.blockSignals(True)
                    self.review_page_combo.clear()
                    for p, _txt in result.page_texts:
                        c = conf_map.get(int(p), 0.0)
                        self.review_page_combo.addItem(f"{tr('Sayfa')} {int(p) + 1} (%{c:.0f})", int(p))
                    self.review_page_combo.blockSignals(False)
                    self.review_group.show()
                    self._load_review_page(0)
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

    def _load_review_page(self, _index: int):
        p = self.review_page_combo.currentData()
        if p is not None:
            self.review_editor.setPlainText(self._ocr_texts.get(int(p), ""))

    def _save_manual_correction(self):
        if not self.output or not Path(self.output).is_file():
            return
        p = self.review_page_combo.currentData()
        if p is None:
            return
        proposed = str(Path(self.output).with_name(Path(self.output).stem + "_duzeltildi.pdf"))
        target, _ = QFileDialog.getSaveFileName(self, tr("Düzeltmeyi Kaydet…"), proposed, "PDF (*.pdf)")
        if not target:
            return
        if not target.lower().endswith(".pdf"):
            target += ".pdf"
        try:
            apply_manual_ocr_correction(
                self.output,
                target,
                int(p),
                self.review_editor.toPlainText(),
                password=self.password,
                overwrite=Path(target).exists(),
            )
            self._ocr_texts[int(p)] = self.review_editor.toPlainText()
            self.status.setText(f"{tr('Düzeltmeyi Kaydet…')} -> {target}")
        except Exception as exc:
            self.status.setText(str(exc))

    def done(self, result):
        self.stop()
        super().done(result)
