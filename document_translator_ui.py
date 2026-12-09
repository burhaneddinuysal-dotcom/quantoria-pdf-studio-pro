"""Document Translation Studio dialog: 16 languages, live preview, reflow PDF/DOCX/MD/TXT & bilingual export."""
from __future__ import annotations

from pathlib import Path
import threading

import fitz
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QApplication, QComboBox, QDialog, QFileDialog, QGridLayout, QHBoxLayout,
    QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton,
    QSplitter, QVBoxLayout, QWidget,
)

from document_translator import export_translated_document, translate_document_pages
from pdf_core import parse_pages
from translation_engine import LANGUAGE_LABELS
from ui_languages import tr
from ui_theme import DARK_STYLE, STYLE, command_icon


def _dialog_style(owner) -> str:
    return DARK_STYLE if getattr(owner, "dark_mode", False) else STYLE


class _DocTranslateWorker(QThread):
    progressed = Signal(int, int)
    preview_ready = Signal(dict)
    export_ready = Signal(dict)
    failed = Signal(str)

    def __init__(self, mode: str, source: str, out_path: str, kwargs: dict, translator=None):
        super().__init__()
        self._mode = mode
        self._source = source
        self._out_path = out_path
        self._kwargs = dict(kwargs)
        self._translator = translator
        self._cancelled = threading.Event()

    def cancel(self):
        self._cancelled.set()

    def run(self):
        try:
            if self._mode == "preview":
                res = translate_document_pages(
                    self._source,
                    translator=self._translator,
                    progress_cb=lambda d, t: self.progressed.emit(d, t),
                    cancel_check=self._cancelled.is_set,
                    **self._kwargs,
                )
                self.preview_ready.emit(res)
            else:
                res = export_translated_document(
                    self._source,
                    self._out_path,
                    translator=self._translator,
                    progress_cb=lambda d, t: self.progressed.emit(d, t),
                    cancel_check=self._cancelled.is_set,
                    **self._kwargs,
                )
                self.export_ready.emit(res)
        except Exception as exc:
            self.failed.emit(str(exc) or exc.__class__.__name__)


class DocumentTranslatorDialog(QDialog):
    """Full-document translation dialog with live side-by-side preview and 7 output formats."""

    _FORMAT_EXTS = {
        "reflow_pdf": ("pdf", "PDF (*.pdf)"),
        "docx": ("docx", "Word (*.docx)"),
        "bilingual_docx": ("docx", "Word (*.docx)"),
        "bilingual_mirror": ("pdf", "PDF (*.pdf)"),
        "overlay_pdf": ("pdf", "PDF (*.pdf)"),
        "md": ("md", "Markdown (*.md)"),
        "txt": ("txt", "Text (*.txt)"),
    }

    def __init__(self, pdf_path: str | Path, page_count: int, password: str | None = None, parent=None, translator=None):
        super().__init__(parent)
        self._pdf_path = Path(pdf_path)
        self._page_count = max(1, int(page_count))
        self._password = password
        self._translator = translator
        self._worker: _DocTranslateWorker | None = None
        self.last_output: str = ""

        self.setWindowTitle(tr("Quantoria • Doküman Çevirisi"))
        self.setStyleSheet(_dialog_style(parent))
        self.resize(960, 680)

        root = QVBoxLayout(self)
        root.setSpacing(10)

        grid = QGridLayout()
        grid.setSpacing(8)

        grid.addWidget(QLabel(tr("Kaynak Dil:")), 0, 0)
        self.source_combo = QComboBox()
        self.source_combo.addItem(tr("Otomatik Algıla"), "auto")
        for code, label in LANGUAGE_LABELS.items():
            self.source_combo.addItem(label, code)
        grid.addWidget(self.source_combo, 0, 1)

        self.btn_swap = QPushButton("⇄")
        self.btn_swap.setObjectName("secondary")
        self.btn_swap.setFixedWidth(42)
        self.btn_swap.setToolTip(tr("Dil değiştir"))
        self.btn_swap.clicked.connect(self._swap_languages)
        grid.addWidget(self.btn_swap, 0, 2)

        grid.addWidget(QLabel(tr("Hedef Dil:")), 0, 3)
        self.target_combo = QComboBox()
        for code, label in LANGUAGE_LABELS.items():
            self.target_combo.addItem(label, code)
        tr_idx = self.target_combo.findData("tr")
        self.target_combo.setCurrentIndex(tr_idx if tr_idx >= 0 else 0)
        grid.addWidget(self.target_combo, 0, 4)

        grid.addWidget(QLabel(tr("Çeviri Sağlayıcısı:")), 1, 0)
        self.provider_combo = QComboBox()
        self.provider_combo.addItem(tr("Argos Translate (Çevrimdışı)"), "offline")
        self.provider_combo.addItem(tr("MyMemory (Çevrimiçi)"), "mymemory")
        self.provider_combo.addItem(tr("Google Translate (Çevrimiçi)"), "google")
        self.provider_combo.setCurrentIndex(0)
        grid.addWidget(self.provider_combo, 1, 1, 1, 2)

        grid.addWidget(QLabel(tr("Çıktı Biçimi:")), 1, 3)
        self.format_combo = QComboBox()
        for fmt_label, fmt_key in (
            ("Akışkan Çevrilmiş PDF (.pdf) — Taşmasız", "reflow_pdf"),
            ("Word Belgesi (.docx)", "docx"),
            ("Çift Dilli Word Tablosu (.docx)", "bilingual_docx"),
            ("Yan Yana Çift Dilli Ayna PDF (.pdf)", "bilingual_mirror"),
            ("Sayfa Üzeri Çeviri PDF (.pdf)", "overlay_pdf"),
            ("Markdown (.md)", "md"),
            ("Düz Metin (.txt)", "txt"),
        ):
            self.format_combo.addItem(tr(fmt_label), fmt_key)
        grid.addWidget(self.format_combo, 1, 4)

        grid.addWidget(QLabel(tr(f"Sayfa aralığı (1-{self._page_count}):")), 2, 0)
        self.range_edit = QLineEdit(f"1-{self._page_count}")
        grid.addWidget(self.range_edit, 2, 1)

        self.privacy_lbl = QLabel()
        self.privacy_lbl.setObjectName("muted")
        self.privacy_lbl.setWordWrap(True)
        grid.addWidget(self.privacy_lbl, 2, 2, 1, 3)
        root.addLayout(grid)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        left_w = QWidget()
        left_lay = QVBoxLayout(left_w)
        left_lay.setContentsMargins(0, 0, 4, 0)
        left_lay.addWidget(QLabel(tr("Orijinal Metin")))
        self.orig_preview = QPlainTextEdit()
        self.orig_preview.setProperty("interfaceUserItems", True)
        self.orig_preview.setReadOnly(True)
        left_lay.addWidget(self.orig_preview, 1)
        splitter.addWidget(left_w)

        right_w = QWidget()
        right_lay = QVBoxLayout(right_w)
        right_lay.setContentsMargins(4, 0, 0, 0)
        right_lay.addWidget(QLabel(tr("Çevrilmiş Metin")))
        self.trans_preview = QPlainTextEdit()
        self.trans_preview.setProperty("interfaceUserItems", True)
        right_lay.addWidget(self.trans_preview, 1)
        splitter.addWidget(right_w)
        splitter.setSizes([460, 460])
        root.addWidget(splitter, 1)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setVisible(False)
        root.addWidget(self.progress_bar)

        self.status_lbl = QLabel(tr("Hazır"))
        self.status_lbl.setObjectName("muted")
        root.addWidget(self.status_lbl)

        btns = QHBoxLayout()
        self.btn_preview = QPushButton(tr("Önizlemeyi Çevir"))
        self.btn_preview.setObjectName("secondary")
        self.btn_preview.setIcon(command_icon("translate"))
        self.btn_preview.clicked.connect(self._preview_clicked)
        btns.addWidget(self.btn_preview)

        self.btn_copy = QPushButton(tr("Çeviriyi Kopyala"))
        self.btn_copy.setObjectName("secondary")
        self.btn_copy.clicked.connect(self._copy_translation)
        btns.addWidget(self.btn_copy)

        btns.addStretch(1)
        self.btn_close = QPushButton(tr("Kapat"))
        self.btn_close.setObjectName("secondary")
        self.btn_close.clicked.connect(self._on_cancel)
        btns.addWidget(self.btn_close)

        self.btn_export = QPushButton(tr("Dokümanı Çevir ve Kaydet…"))
        self.btn_export.clicked.connect(self._export_clicked)
        btns.addWidget(self.btn_export)
        root.addLayout(btns)

        self.source_combo.currentIndexChanged.connect(self._sync_privacy)
        self.target_combo.currentIndexChanged.connect(self._sync_privacy)
        self.provider_combo.currentIndexChanged.connect(self._sync_privacy)
        self._sync_privacy()
        self._load_initial_sample()

    def _load_initial_sample(self):
        try:
            with fitz.open(str(self._pdf_path)) as doc:
                if doc.needs_pass and not doc.authenticate(self._password or ""):
                    return
                if len(doc) > 0:
                    self.orig_preview.setPlainText(doc[0].get_text("text", sort=True).strip())
        except Exception:
            pass

    def _sync_privacy(self):
        if self.provider_combo.currentData() == "offline":
            src = self.source_combo.currentData() or "auto"
            dst = self.target_combo.currentData() or "tr"
            if self._translator is None:
                from translation_engine import has_offline_model
                if not has_offline_model(src, dst):
                    self.privacy_lbl.setText(
                        tr("Bu dil çifti için çevrimdışı model kurulu değil; tüm 18 dil için yukarıdan MyMemory veya Google Translate (Çevrimiçi) seçebilirsiniz.")
                    )
                    return
            self.privacy_lbl.setText(tr("Tamamen çevrimdışı: Belge metni cihaz dışına gönderilmez."))
        else:
            self.privacy_lbl.setText(tr("Çevrimiçi sağlayıcı: Seçilen sayfaların metin blokları çeviri servisine gönderilir."))

    def _swap_languages(self):
        src = self.source_combo.currentData()
        dst = self.target_combo.currentData()
        if src == "auto":
            return
        idx_s = self.source_combo.findData(dst)
        idx_t = self.target_combo.findData(src)
        if idx_s >= 0 and idx_t >= 0:
            self.source_combo.setCurrentIndex(idx_s)
            self.target_combo.setCurrentIndex(idx_t)

    def _confirm_online_transfer(self) -> bool:
        if self.provider_combo.currentData() == "offline":
            if self._translator is not None:
                return True
            src = self.source_combo.currentData() or "auto"
            dst = self.target_combo.currentData() or "tr"
            from translation_engine import has_offline_model
            if has_offline_model(src, dst):
                return True
            switch_ok = QMessageBox.question(
                self,
                tr("Çevrim dışı dil modeli yok"),
                tr("Seçilen dil çifti için çevrimdışı Argos modeli kurulu değil.\n\nTüm 18 dili destekleyen çevrimiçi Google Translate sağlayıcısına geçip devam etmek ister misiniz?"),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if switch_ok == QMessageBox.StandardButton.Yes:
                idx = self.provider_combo.findData("google")
                if idx >= 0:
                    self.provider_combo.setCurrentIndex(idx)
                return True
            return False
        ans = QMessageBox.question(
            self,
            tr("Veri aktarımı"),
            tr("Seçilen PDF sayfalarının metni dış çeviri hizmetine gönderilecek. Gizli veri varsa devam etmeyin. Onaylıyor musunuz?"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return ans == QMessageBox.StandardButton.Yes

    def _parse_selected_pages(self) -> list[int] | None:
        try:
            return [p + 1 for p in parse_pages(self.range_edit.text(), self._page_count)]
        except Exception as exc:
            QMessageBox.warning(self, tr("Doküman Çevirisi"), str(exc))
            return None

    def _preview_clicked(self):
        pages = self._parse_selected_pages()
        if not pages or not self._confirm_online_transfer():
            return
        self.start_preview_job(pages[:3])

    def _export_clicked(self):
        pages = self._parse_selected_pages()
        if not pages or not self._confirm_online_transfer():
            return
        fmt = self.format_combo.currentData()
        ext, file_filter = self._FORMAT_EXTS[fmt]
        suggested = str(self._pdf_path.with_name(f"{self._pdf_path.stem}_{self.target_combo.currentData()}.{ext}"))
        out, _ = QFileDialog.getSaveFileName(self, tr("Çevrilen belgeyi kaydet"), suggested, file_filter)
        if out:
            self.start_export_job(pages, out)

    def _copy_translation(self):
        text = self.trans_preview.toPlainText().strip()
        if text:
            QApplication.clipboard().setText(text)
            self.status_lbl.setText(tr("Çeviri panoya kopyalandı."))

    def _set_busy(self, busy: bool):
        self.btn_preview.setEnabled(not busy)
        self.btn_export.setEnabled(not busy)
        self.btn_close.setText(tr("İptal et") if busy else tr("Kapat"))
        self.progress_bar.setVisible(busy)
        if busy:
            self.progress_bar.setValue(0)

    def start_preview_job(self, page_numbers: list[int]):
        self._set_busy(True)
        kwargs = {
            "source_lang": self.source_combo.currentData(),
            "target_lang": self.target_combo.currentData(),
            "provider": self.provider_combo.currentData(),
            "page_numbers": list(page_numbers),
            "password": self._password,
        }
        self._worker = _DocTranslateWorker("preview", str(self._pdf_path), "", kwargs, translator=self._translator)
        self._worker.progressed.connect(lambda d, t: self.progress_bar.setValue(int(round(d * 100 / max(1, t)))))
        self._worker.preview_ready.connect(self._on_preview_done)
        self._worker.failed.connect(self._on_err)
        self._worker.start()

    def start_export_job(self, page_numbers: list[int], out_path: str | Path):
        self._set_busy(True)
        kwargs = {
            "output_format": self.format_combo.currentData(),
            "source_lang": self.source_combo.currentData(),
            "target_lang": self.target_combo.currentData(),
            "provider": self.provider_combo.currentData(),
            "page_numbers": list(page_numbers),
            "password": self._password,
        }
        self._worker = _DocTranslateWorker("export", str(self._pdf_path), str(out_path), kwargs, translator=self._translator)
        self._worker.progressed.connect(lambda d, t: self.progress_bar.setValue(int(round(d * 100 / max(1, t)))))
        self._worker.export_ready.connect(self._on_export_done)
        self._worker.failed.connect(self._on_err)
        self._worker.start()

    def _on_preview_done(self, res: dict):
        self._set_busy(False)
        orig_parts = []
        tr_parts = []
        for pg in res.get("pages", []):
            if pg["has_text"]:
                orig_parts.append(f"--- S.{pg['page']} ---\n{pg['original']}")
                tr_parts.append(f"--- S.{pg['page']} ---\n{pg['translated']}")
        self.orig_preview.setPlainText("\n\n".join(orig_parts))
        self.trans_preview.setPlainText("\n\n".join(tr_parts))
        self.status_lbl.setText(f"{res['source_lang'].upper()} -> {res['target_lang'].upper()} • {tr('Tamamlandı')}")

    def _on_export_done(self, res: dict):
        self._set_busy(False)
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(100)
        self.last_output = res.get("output", "")
        self.status_lbl.setText(tr("Tamamlandı: ") + self.last_output)
        self.accept()

    def _on_err(self, msg: str):
        self._set_busy(False)
        self.status_lbl.setText(tr("Hata: ") + msg)
        QMessageBox.warning(self, tr("Doküman Çevirisi"), msg)

    def _on_cancel(self):
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait(3000)
            return
        self.reject()

    def closeEvent(self, event):
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait(3000)
        super().closeEvent(event)
