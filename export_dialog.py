"""Unified save-as dialog for local PDF, document and image output."""
from pathlib import Path
import os
import subprocess

from PySide6.QtCore import QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QComboBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QAbstractSpinBox,
    QLineEdit, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QSpinBox, QVBoxLayout,
)

from export_formats import FORMATS, FORMAT_MAP, ExportResult, export_steps
from pdf_core import parse_pages
from ui_languages import tr
from word_export import WORD_DESCRIPTIONS
from ui_theme import DARK_STYLE, STYLE, command_icon


class ExportDialog(QDialog):
    def __init__(self, source, page_count, current_page=0, password=None, parent=None,
                 initial_format="pdf", page_order: list[int] | None = None):
        super().__init__(parent)
        self.source = str(source)
        self.page_count = page_count
        self.current_page = current_page
        self.password = password
        self.page_order = list(page_order) if page_order else None
        self.steps = None
        self.result = None
        self.confirmed_overwrite = False
        self.setWindowTitle("Quantoria • Farklı kaydet / Dışa aktar")
        is_dark = bool(getattr(parent, "dark_mode", False))
        self.setStyleSheet(
            DARK_STYLE
            if is_dark
            else (STYLE + "QDialog { background:#f3f5fa; } QComboBox:disabled, QSpinBox:disabled { background:#e9edf4; color:#97a4b8; border-color:#e1e6ef; }")
        )
        self.resize(700, 680)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        title = QLabel("Belgenizi istediğiniz biçimde kaydedin")
        title.setObjectName("section")
        layout.addWidget(title)
        subtitle = QLabel("Yeni çıktılar oluşturulur; açık PDF dosyanız korunur.")
        subtitle.setObjectName("muted")
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)
        form = QFormLayout()
        form.setSpacing(12)
        self.format_box = QComboBox()
        self.format_box.setAccessibleName("Çıktı biçimi")
        for fmt in FORMATS:
            self.format_box.addItem(fmt.label, fmt.key)
        form.addRow("Dosya biçimi", self.format_box)
        self.description = QLabel()
        self.description.setWordWrap(True)
        self.description.setObjectName("muted")
        form.addRow("", self.description)
        self.word_label = QLabel("Word aktarımı")
        self.word_mode = QComboBox()
        self.word_mode.setAccessibleName("Word aktarım biçimi")
        for label, key in [("Düzen ve tablolar (düzenlenebilir)", "layout"),
                           ("Görünümü koru (sayfa görüntüsü)", "visual"),
                           ("Sade metin (düzenlenebilir)", "text")]:
            self.word_mode.addItem(label, key)
        form.addRow(self.word_label, self.word_mode)
        self.page_mode = QComboBox()
        self.page_mode.addItems(["Tüm sayfalar", "Geçerli sayfa", "Sayfa aralığı"])
        self.page_mode.setAccessibleName("Dışa aktarılacak sayfalar")
        form.addRow("Sayfalar", self.page_mode)
        self.range_box = QLineEdit()
        self.range_box.setPlaceholderText(f"Örnek: 1,3-5 • Toplam {page_count} sayfa")
        self.range_box.setAccessibleName("Sayfa aralığı")
        self.range_box.setEnabled(False)
        self.page_mode.currentIndexChanged.connect(lambda index: self.range_box.setEnabled(index == 2))
        form.addRow("Aralık", self.range_box)
        self.dpi = QComboBox()
        for value in (72, 144, 200, 300):
            self.dpi.addItem(f"{value} DPI", value)
        self.dpi.setCurrentIndex(1)
        form.addRow("Görsel çözünürlüğü", self.dpi)
        self.quality = QSpinBox()
        self.quality.setRange(50, 100)
        self.quality.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.quality.setValue(90)
        self.quality.setSuffix(" / 100")
        form.addRow("JPEG / WebP kalitesi", self.quality)
        destination = QHBoxLayout()
        self.destination = QLineEdit()
        self.destination.setReadOnly(False)
        self.destination.setAccessibleName("Çıktı konumu")
        destination.addWidget(self.destination, 1)
        self.browse = QPushButton("Konum seç…")
        self.browse.setObjectName("secondary")
        self.browse.clicked.connect(self.choose_destination)
        destination.addWidget(self.browse)
        form.addRow("Kayıt konumu", destination)
        layout.addLayout(form)
        self.status = QLabel("Biçimi ve kayıt konumunu seçin.")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.progress = QProgressBar()
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        layout.addWidget(self.progress)
        self.paths = QPlainTextEdit()
        self.paths.setReadOnly(True)
        self.paths.setPlaceholderText("Kaydedilen dosyalar burada gösterilecek.")
        self.paths.setMaximumHeight(100)
        layout.addWidget(self.paths, 1)
        buttons = QHBoxLayout()
        self.open_folder_button = QPushButton(tr("Klasörü aç"))
        self.open_folder_button.setObjectName("secondary")
        self.open_folder_button.setEnabled(False)
        self.open_folder_button.clicked.connect(self.open_output_folder)
        buttons.addWidget(self.open_folder_button)
        buttons.addStretch()
        self.close_button = QPushButton("Kapat")
        self.close_button.setObjectName("secondary")
        self.close_button.clicked.connect(self.reject)
        buttons.addWidget(self.close_button)
        self.save_button = QPushButton("Dışa aktar")
        self.save_button.setIcon(command_icon("export", color="#ffffff"))
        self.save_button.clicked.connect(self.start_export)
        buttons.addWidget(self.save_button)
        layout.addLayout(buttons)
        self.timer = QTimer(self)
        self.timer.setInterval(1)
        self.timer.timeout.connect(self.export_next)
        self.word_mode.currentIndexChanged.connect(self.update_word_options)
        self.format_box.currentIndexChanged.connect(self.update_format)
        index = self.format_box.findData(initial_format)
        self.format_box.setCurrentIndex(max(0, index))
        self.update_format()

    def _default_destination(self, fmt):
        src = Path(self.source)
        candidate = src.with_name(f"{src.stem}_kopya{fmt.suffix}")
        if not candidate.exists():
            return candidate
        for i in range(2, 1000):
            cand = src.with_name(f"{src.stem}_kopya_{i}{fmt.suffix}")
            if not cand.exists():
                return cand
        return candidate

    def open_output_folder(self):
        if self.result is None or not self.result.files:
            return
        target = Path(self.result.files[0]).resolve()
        if os.name == "nt" and target.is_file():
            subprocess.Popen(["explorer", "/select,", str(target)])
            return
        folder = target.parent if target.is_file() else target
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def update_format(self, *_):
        fmt = FORMAT_MAP[self.format_box.currentData()]
        self.word_label.setVisible(fmt.key == "docx")
        self.word_mode.setVisible(fmt.key == "docx")
        self.update_word_options()
        if not fmt.images and Path(self.source).parent.is_dir():
            self.destination.setText(str(self._default_destination(fmt)))
        else:
            self.destination.clear()
        self.save_button.setText("Farklı kaydet" if fmt.key == "pdf" else "Dışa aktar")
        self.destination.setPlaceholderText("Görseller için hedef klasör seçin" if fmt.images else "Yeni dosyanın konumunu seçin")
        self.confirmed_overwrite = False

    def update_word_options(self, *_):
        fmt = FORMAT_MAP[self.format_box.currentData()]
        visual = fmt.key == "docx" and self.word_mode.currentData() == "visual"
        self.description.setText(WORD_DESCRIPTIONS[self.word_mode.currentData()] if fmt.key == "docx" else fmt.description)
        self.dpi.setEnabled(fmt.images or visual or fmt.key == "pptx")
        if (visual or fmt.key == "pptx") and self.dpi.currentData() == 144:
            self.dpi.setCurrentIndex(self.dpi.findData(200))
        self.quality.setEnabled(fmt.key in {"jpeg", "webp"})

    def choose_destination(self):
        fmt = FORMAT_MAP[self.format_box.currentData()]
        if fmt.images:
            path = QFileDialog.getExistingDirectory(self, "Görsellerin kaydedileceği klasör", str(Path(self.source).parent))
            self.confirmed_overwrite = False
        else:
            proposed = Path(self.source).with_name(Path(self.source).stem + "_kopya" + fmt.suffix)
            path, _ = QFileDialog.getSaveFileName(self, "Farklı kaydet", str(proposed),
                                                  f"{fmt.label} (*{fmt.suffix})")
            if path and not Path(path).suffix:
                path += fmt.suffix
            # The native save dialog requests confirmation for an existing file.
            self.confirmed_overwrite = bool(path and Path(path).exists())
        if path:
            self.destination.setText(path)

    def selected_pages(self):
        mode = self.page_mode.currentIndex()
        if mode == 1:
            return [self.current_page]
        if mode == 2:
            return parse_pages(self.range_box.text(), self.page_count)
        if (
            self.page_order is not None
            and len(self.page_order) == self.page_count
            and sorted(self.page_order) == list(range(self.page_count))
        ):
            return list(self.page_order)
        return None

    def set_busy(self, busy):
        for widget in (self.format_box, self.word_mode, self.page_mode, self.browse, self.save_button):
            widget.setEnabled(not busy)
        self.range_box.setEnabled(not busy and self.page_mode.currentIndex() == 2)
        fmt = FORMAT_MAP[self.format_box.currentData()]
        self.dpi.setEnabled(not busy and (fmt.images or fmt.key == "pptx" or (fmt.key == "docx" and self.word_mode.currentData() == "visual")))
        self.quality.setEnabled(not busy and fmt.key in {"jpeg", "webp"})
        self.close_button.setText("Vazgeç" if busy else "Kapat")

    def start_export(self):
        if self.steps is not None:
            return
        dest = self.destination.text().strip()
        if not dest:
            self.choose_destination()
            dest = self.destination.text().strip()
            if not dest:
                self.status.setText("Önce Konum seç düğmesiyle bir dosya veya klasör seçin.")
                return
        fmt = FORMAT_MAP[self.format_box.currentData()]
        if not fmt.images:
            dest_path = Path(dest)
            if not dest_path.suffix:
                dest = dest + fmt.suffix
                self.destination.setText(dest)
                dest_path = Path(dest)
            if dest_path.exists() and not self.confirmed_overwrite:
                if dest_path.resolve() != Path(self.source).resolve():
                    ans = QMessageBox.question(
                        self,
                        tr("Dosya mevcut"),
                        f"{dest_path.name} zaten var. Üzerine yazılsın mı?",
                    )
                    if ans != QMessageBox.StandardButton.Yes:
                        return
                    self.confirmed_overwrite = True
        try:
            pages = self.selected_pages()
        except ValueError as exc:
            self.status.setText(str(exc))
            return
        self.result = None
        self.open_folder_button.setEnabled(False)
        self.paths.clear()
        self.progress.setValue(0)
        self.steps = export_steps(self.source, dest, fmt.key,
                                  pages=pages, password=self.password, dpi=self.dpi.currentData(),
                                  quality=self.quality.value(), overwrite=self.confirmed_overwrite,
                                  word_mode=self.word_mode.currentData())
        self.status.setText("Dışa aktarım hazırlanıyor…")
        self.set_busy(True)
        self.timer.start()

    def stop_export(self):
        self.timer.stop()
        if self.steps is not None:
            self.steps.close()
            self.steps = None

    def export_next(self):
        try:
            step = next(self.steps)
            if isinstance(step, ExportResult):
                self.result = step
                self.stop_export()
                self.set_busy(False)
                message = f"Tamamlandı: {len(step.files)} dosya kaydedildi. Kaynak PDF değiştirilmedi."
                if step.textless_pages:
                    message += (f" {len(step.textless_pages)} sayfada metin katmanı bulunamadı; "
                                "bu sayfalardaki içerik metin çıktısına aktarılamadı.")
                if step.notes:
                    message += " " + " ".join(step.notes)
                self.status.setText(message)
                self.paths.setPlainText("\n".join(str(path) for path in step.files))
                self.open_folder_button.setEnabled(bool(step.files))
                self.confirmed_overwrite = False
                fmt = FORMAT_MAP[self.format_box.currentData()]
                self.save_button.setText(tr("Yeniden kaydet") if fmt.key == "pdf" else "Yeniden dışa aktar")
            else:
                self.progress.setRange(0, step.total)
                self.progress.setValue(step.done)
                self.status.setText(f"{step.done}/{step.total} • {step.message}")
        except StopIteration:
            self.stop_export()
            self.set_busy(False)
        except Exception as exc:
            self.stop_export()
            self.set_busy(False)
            self.status.setText("Dışa aktarım tamamlanamadı: " + str(exc))
            self.progress.setValue(0)

    def done(self, result):
        self.stop_export()
        super().done(result)
