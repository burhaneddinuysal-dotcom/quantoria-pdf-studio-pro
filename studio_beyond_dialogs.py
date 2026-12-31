"""Unified dark-mode-aware dialogs for Quantoria's next-gen local PDF capabilities."""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QImage, QPixmap
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QGroupBox,
    QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QSpinBox,
    QVBoxLayout, QWidget,
)

from accessibility_auditor import audit_pdf_accessibility
from pdf_color_and_qr import (
    COLORIZE_MODES, build_verification_qr_payload, encode_qr_matrix,
)
from prompt_command_engine import EXAMPLE_COMMANDS, CommandPlan, parse_natural_command
from ui_languages import tr
from ui_theme import dialog_stylesheet, is_dark_parent


class PromptCommandDialog(QDialog):
    """100% local natural-language command studio with live preview before execution."""

    def __init__(self, owner, parent=None):
        super().__init__(parent or owner)
        self.owner = owner
        self.selected_plan: CommandPlan | None = None
        self.setWindowTitle(tr("Quantoria • Doğal Dil Komut Asistanı"))
        self.setStyleSheet(dialog_stylesheet(
            parent or owner,
            extra_light="QDialog { background:#f3f5fa; }",
            extra_dark="QDialog { background:#0f172a; }",
        ))
        self.resize(640, 440)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(10)

        badge = QLabel(tr("%100 Yerel • Buluta veri gönderilmez"))
        badge.setObjectName("inspectorBadge")
        lay.addWidget(badge)

        self.input = QLineEdit()
        self.input.setPlaceholderText(tr("Ne yapmak istediğinizi yazın… (örn. 2. sayfayı 90 derece sağa döndür)"))
        self.input.textChanged.connect(self._update_preview)
        self.input.returnPressed.connect(self._accept_if_supported)
        lay.addWidget(self.input)

        chips_hdr = QLabel(tr("Örnek komutlar"))
        chips_hdr.setObjectName("muted")
        lay.addWidget(chips_hdr)

        self.examples = QListWidget()
        self.examples.setMaximumHeight(140)
        for ex in EXAMPLE_COMMANDS:
            self.examples.addItem(tr(ex))
        self.examples.itemClicked.connect(lambda it: self.input.setText(it.text()))
        self.examples.itemDoubleClicked.connect(lambda it: (self.input.setText(it.text()), self._accept_if_supported()))
        lay.addWidget(self.examples)

        grp = QGroupBox(tr("Çalıştırılacak işlem önizlemesi"))
        g_lay = QVBoxLayout(grp)
        self.preview_title = QLabel(tr("Komut bekleniyor"))
        self.preview_title.setObjectName("section")
        self.preview_summary = QLabel(tr("Örnek bir komut yazın veya aşağıdan bir öneri seçin."))
        self.preview_summary.setWordWrap(True)
        g_lay.addWidget(self.preview_title)
        g_lay.addWidget(self.preview_summary)
        lay.addWidget(grp)

        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel_btn = QPushButton(tr("İptal"))
        cancel_btn.setObjectName("secondary")
        cancel_btn.clicked.connect(self.reject)
        self.apply_btn = QPushButton(tr("Uygula"))
        self.apply_btn.setEnabled(False)
        self.apply_btn.clicked.connect(self._accept_if_supported)
        btns.addWidget(cancel_btn)
        btns.addWidget(self.apply_btn)
        lay.addLayout(btns)
        self.input.setFocus()

    def _doc_context(self) -> tuple[int, int]:
        tab = self.owner.current() if hasattr(self.owner, "current") else None
        if tab is None:
            return 1, 0
        return len(tab.pdf), int(tab.index)

    def _update_preview(self, text: str):
        total, cur = self._doc_context()
        plan = parse_natural_command(text, page_count=total, current_page=cur)
        self.selected_plan = plan
        self.preview_title.setText(tr(plan.title))
        self.preview_summary.setText(tr(plan.summary))
        self.apply_btn.setEnabled(bool(plan.supported))

    def _accept_if_supported(self):
        if self.selected_plan and self.selected_plan.supported:
            self.accept()


class ColorizePdfDialog(QDialog):
    """Grayscale, ink-saver, high-contrast B&W, and sepia conversion with searchable text preservation."""

    def __init__(self, page_count: int, current_page: int = 0, parent=None):
        super().__init__(parent)
        self.page_count = max(1, int(page_count))
        self.current_page = max(0, min(self.page_count - 1, int(current_page)))
        self.setWindowTitle(tr("Quantoria • Renk dönüşümü"))
        self.setStyleSheet(dialog_stylesheet(
            parent,
            extra_light="QDialog { background:#f3f5fa; }",
            extra_dark="QDialog { background:#0f172a; }",
        ))
        self.resize(480, 300)

        lay = QVBoxLayout(self)
        note = QLabel(tr("Renkleri baskı veya arşiv için dönüştürür; orijinal dosya korunur."))
        note.setWordWrap(True)
        lay.addWidget(note)

        form = QFormLayout()
        self.mode_combo = QComboBox()
        for key, label in COLORIZE_MODES.items():
            self.mode_combo.addItem(tr(label), key)
        form.addRow(tr("Dönüşüm modu"), self.mode_combo)

        self.scope_combo = QComboBox()
        self.scope_combo.addItems([tr("Tüm sayfalar"), tr("Geçerli sayfa"), tr("Sayfa aralığı")])
        form.addRow(tr("Sayfalar"), self.scope_combo)

        self.range_edit = QLineEdit()
        self.range_edit.setPlaceholderText("1,3-5")
        self.range_edit.setEnabled(False)
        self.scope_combo.currentIndexChanged.connect(lambda i: self.range_edit.setEnabled(i == 2))
        form.addRow(tr("Aralık"), self.range_edit)

        self.dpi_combo = QComboBox()
        for val in (150, 180, 240):
            self.dpi_combo.addItem(f"{val} DPI", val)
        self.dpi_combo.setCurrentIndex(1)
        form.addRow(tr("Çözünürlük"), self.dpi_combo)
        lay.addLayout(form)

        self.preserve_text_chk = QCheckBox(tr("Aranabilir metin katmanını koru"))
        self.preserve_text_chk.setChecked(True)
        lay.addWidget(self.preserve_text_chk)

        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel_btn = QPushButton(tr("İptal"))
        cancel_btn.setObjectName("secondary")
        cancel_btn.clicked.connect(self.reject)
        ok_btn = QPushButton(tr("Kopya Oluştur…"))
        ok_btn.clicked.connect(self.accept)
        btns.addWidget(cancel_btn)
        btns.addWidget(ok_btn)
        lay.addLayout(btns)

    def options(self) -> dict:
        scope = self.scope_combo.currentIndex()
        pages: list[int] | None
        if scope == 0:
            pages = None
        elif scope == 1:
            pages = [self.current_page]
        else:
            from pdf_core import parse_pages
            pages = parse_pages(self.range_edit.text(), self.page_count)
        return {
            "mode": str(self.mode_combo.currentData() or "grayscale"),
            "pages": pages,
            "dpi": int(self.dpi_combo.currentData() or 180),
            "preserve_text": bool(self.preserve_text_chk.isChecked()),
        }


class QrStampDialog(QDialog):
    """Embed a crisp vector QR code or SHA-256 document verification stamp."""

    def __init__(self, pdf_path: str, page_count: int, current_page: int = 0, parent=None):
        super().__init__(parent)
        self.pdf_path = pdf_path
        self.setWindowTitle(tr("Quantoria • QR kod / Doğrulama damgası"))
        self.setStyleSheet(dialog_stylesheet(
            parent,
            extra_light="QDialog { background:#f3f5fa; }",
            extra_dark="QDialog { background:#0f172a; }",
        ))
        self.resize(560, 390)

        lay = QVBoxLayout(self)
        row = QHBoxLayout()
        form = QFormLayout()
        self.payload_edit = QLineEdit()
        self.payload_edit.setPlaceholderText("https://... veya doğrulama metni")
        self.payload_edit.textChanged.connect(self._render_preview)
        form.addRow(tr("QR içeriği"), self.payload_edit)

        gen_btn = QPushButton(tr("SHA-256 Doğrulama Kodu Üret"))
        gen_btn.setObjectName("secondary")
        gen_btn.clicked.connect(self._fill_sha256)
        form.addRow("", gen_btn)

        self.page_spin = QSpinBox()
        self.page_spin.setRange(1, max(1, int(page_count)))
        self.page_spin.setValue(max(1, min(int(page_count), int(current_page) + 1)))
        form.addRow(tr("Sayfa"), self.page_spin)

        self.corner_combo = QComboBox()
        for key, lbl in (
            ("bottom_right", "Sağ alt"),
            ("bottom_left", "Sol alt"),
            ("top_right", "Sağ üst"),
            ("top_left", "Sol üst"),
        ):
            self.corner_combo.addItem(tr(lbl), key)
        form.addRow(tr("Konum"), self.corner_combo)

        self.size_spin = QSpinBox()
        self.size_spin.setRange(48, 140)
        self.size_spin.setValue(72)
        self.size_spin.setSuffix(" pt")
        form.addRow(tr("Boyut"), self.size_spin)

        self.caption_edit = QLineEdit()
        self.caption_edit.setPlaceholderText(tr("İsteğe bağlı alt yazı"))
        form.addRow(tr("Alt yazı"), self.caption_edit)
        row.addLayout(form, 1)

        self.preview_lbl = QLabel()
        self.preview_lbl.setFixedSize(168, 168)
        self.preview_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_lbl.setStyleSheet("background:white; border:1px solid #cbd5e1; border-radius:8px;")
        row.addWidget(self.preview_lbl)
        lay.addLayout(row)

        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel_btn = QPushButton(tr("İptal"))
        cancel_btn.setObjectName("secondary")
        cancel_btn.clicked.connect(self.reject)
        self.ok_btn = QPushButton(tr("Damgayı Ekle"))
        self.ok_btn.clicked.connect(self.accept)
        btns.addWidget(cancel_btn)
        btns.addWidget(self.ok_btn)
        lay.addLayout(btns)

        self._fill_sha256()

    def _fill_sha256(self):
        try:
            payload, digest16 = build_verification_qr_payload(self.pdf_path)
            self.payload_edit.setText(payload)
            self.caption_edit.setText(f"SHA256: {digest16}")
        except Exception:
            self.payload_edit.setText("https://quantoria.app")

    def _render_preview(self, text: str):
        val = (text or "").strip()
        if not val:
            self.preview_lbl.setText("QR")
            self.ok_btn.setEnabled(False)
            return
        try:
            mat = encode_qr_matrix(val)
            n = len(mat)
            quiet = 2
            total = n + 2 * quiet
            img = QImage(total, total, QImage.Format.Format_RGB32)
            img.fill(QColor(255, 255, 255))
            black = QColor(15, 23, 42)
            for r in range(n):
                for c in range(n):
                    if mat[r][c]:
                        img.setPixelColor(c + quiet, r + quiet, black)
            pm = QPixmap.fromImage(img).scaled(
                156, 156, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.FastTransformation
            )
            self.preview_lbl.setPixmap(pm)
            self.ok_btn.setEnabled(True)
        except Exception as exc:
            self.preview_lbl.setText(str(exc)[:40])
            self.ok_btn.setEnabled(False)

    def options(self) -> dict:
        return {
            "page_index": int(self.page_spin.value()) - 1,
            "payload": self.payload_edit.text().strip(),
            "corner": str(self.corner_combo.currentData() or "bottom_right"),
            "size_pt": float(self.size_spin.value()),
            "caption": self.caption_edit.text().strip(),
        }


class AccessibilityDialog(QDialog):
    """PDF/UA (ISO 14289-1) audit report and one-click safe remediation dialog."""
    page_requested = Signal(int)
    remediate_requested = Signal(dict)

    def __init__(self, source: str, password: str | None = None, parent=None):
        super().__init__(parent)
        self.source = source
        self.password = password
        self.report = audit_pdf_accessibility(source, password)
        self.setWindowTitle(tr("Quantoria • Erişilebilirlik denetimi (PDF/UA)"))
        self.setStyleSheet(dialog_stylesheet(
            parent,
            extra_light="QDialog { background:#f3f5fa; }",
            extra_dark="QDialog { background:#0f172a; }",
        ))
        self.resize(780, 600)

        lay = QVBoxLayout(self)
        title_col = "#93c5fd" if is_dark_parent(parent) else "#163e78"
        hdr = QLabel(tr(self.report.summary))
        hdr.setStyleSheet(f"font-size:16px; font-weight:700; color:{title_col};")
        lay.addWidget(hdr)

        self.score_bar = QProgressBar()
        self.score_bar.setRange(0, 100)
        self.score_bar.setValue(self.report.score)
        self.score_bar.setFormat(f"%p/100 ({self.report.grade})")
        lay.addWidget(self.score_bar)

        self.checks_list = QListWidget()
        self.checks_list.setWordWrap(True)
        status_icon = {"pass": "✓", "warn": "!", "fail": "✗"}
        for chk in self.report.checks:
            mark = status_icon.get(chk.status, "•")
            suffix = f" (Sayfa {chk.page})" if chk.page else ""
            it = QListWidgetItem(f"[{mark}] {tr(chk.title)}{suffix}\n{tr(chk.detail)}")
            if chk.page is not None:
                it.setData(Qt.ItemDataRole.UserRole, int(chk.page) - 1)
            self.checks_list.addItem(it)
        self.checks_list.itemDoubleClicked.connect(self._emit_page)
        lay.addWidget(self.checks_list, 1)

        rem_grp = QGroupBox(tr("Güvenli Kopyada Otomatik İyileştirme"))
        rem_form = QFormLayout(rem_grp)
        self.title_edit = QLineEdit()
        self.title_edit.setText(Path(source).stem.replace("_", " ").replace("-", " "))
        rem_form.addRow(tr("Belge başlığı"), self.title_edit)

        self.lang_combo = QComboBox()
        self.lang_combo.addItems(["tr-TR", "en-US", "de-DE", "fr-FR", "es-ES", "ar-SA"])
        rem_form.addRow(tr("Belge dili (/Lang)"), self.lang_combo)

        self.chk_disp_title = QCheckBox(tr("DisplayDocTitle özelliğini aç"))
        self.chk_disp_title.setChecked(True)
        self.chk_auto_bm = QCheckBox(tr("Başlıklardan otomatik yer imi oluştur"))
        self.chk_auto_bm.setChecked(True)
        self.chk_form_tu = QCheckBox(tr("Eksik form alanı ipuçlarını (/TU) doldur"))
        self.chk_form_tu.setChecked(True)
        rem_form.addRow("", self.chk_disp_title)
        rem_form.addRow("", self.chk_auto_bm)
        rem_form.addRow("", self.chk_form_tu)
        lay.addWidget(rem_grp)

        lim = QLabel(tr(self.report.limitations))
        lim.setObjectName("muted")
        lim.setWordWrap(True)
        lay.addWidget(lim)

        btns = QHBoxLayout()
        export_btn = QPushButton(tr("JSON Raporu Kaydet"))
        export_btn.setObjectName("secondary")
        export_btn.clicked.connect(self._export_json)
        btns.addWidget(export_btn)
        btns.addStretch(1)
        close_btn = QPushButton(tr("Kapat"))
        close_btn.setObjectName("secondary")
        close_btn.clicked.connect(self.close)
        btns.addWidget(close_btn)
        fix_btn = QPushButton(tr("Güvenli Kopyada İyileştir…"))
        fix_btn.clicked.connect(self._emit_remediate)
        btns.addWidget(fix_btn)
        lay.addLayout(btns)

    def _emit_page(self, item):
        p = item.data(Qt.ItemDataRole.UserRole)
        if p is not None:
            self.page_requested.emit(int(p))

    def _emit_remediate(self):
        self.remediate_requested.emit(self.remediation_options())
        self.accept()

    def remediation_options(self) -> dict:
        return {
            "title": self.title_edit.text().strip(),
            "lang": self.lang_combo.currentText(),
            "display_doc_title": bool(self.chk_disp_title.isChecked()),
            "auto_bookmarks": bool(self.chk_auto_bm.isChecked()),
            "fix_form_tooltips": bool(self.chk_form_tu.isChecked()),
        }

    def _export_json(self):
        dest, _ = QFileDialog.getSaveFileName(self, tr("JSON Raporu Kaydet"), "accessibility_report.json", "JSON (*.json)")
        if not dest:
            return
        payload = {
            "path": self.report.path,
            "score": self.report.score,
            "grade": self.report.grade,
            "summary": self.report.summary,
            "checks": [
                {"key": c.key, "title": c.title, "status": c.status, "detail": c.detail, "page": c.page}
                for c in self.report.checks
            ],
            "limitations": self.report.limitations,
        }
        Path(dest).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        QMessageBox.information(self, tr("Rapor kaydedildi"), dest)
