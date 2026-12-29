"""Staged Redaction Preview & Apply dialog with safe new-copy default and verification options."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QDialog,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
)

from ui_languages import tr
from ui_theme import DARK_STYLE, STYLE


def _default_redacted_path(source: str) -> str:
    src = Path(source)
    candidate = src.with_name(f"{src.stem}_karartildi.pdf")
    counter = 1
    while candidate.exists():
        candidate = src.with_name(f"{src.stem}_karartildi_{counter}.pdf")
        counter += 1
    return str(candidate)


class RedactionApplyDialog(QDialog):
    """Separate Review/Preview & Apply dialog defaulting to a new copy (source preserved)."""

    def __init__(self, tab, parent=None):
        super().__init__(parent)
        self.tab = tab
        self.setWindowTitle(tr("Redaksiyonları Uygula"))
        self.setStyleSheet(DARK_STYLE if getattr(parent, "dark_mode", False) else STYLE)
        self.resize(620, 490)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)

        intro = QLabel(
            tr(
                "İşaretlenen alanlar önizlenip onaylandıktan sonra kalıcı olarak kaldırılır. "
                "Varsayılan olarak kaynak PDF korunur ve yeni bir güvenli kopya oluşturulur."
            )
        )
        intro.setWordWrap(True)
        layout.addWidget(intro)

        # Staged marks list
        marks_grp = QGroupBox(tr("İşaretli Alanlar"))
        mg_lay = QVBoxLayout(marks_grp)
        mg_lay.setSpacing(6)
        self.marks_list = QListWidget()
        self.marks_list.setProperty("interfaceUserItems", True)
        mg_lay.addWidget(self.marks_list, 1)

        mark_btns = QHBoxLayout()
        self.chk_preview = QCheckBox(tr("Önizleme modu (belge üzerinde siyah maske göster)"))
        self.chk_preview.setChecked(bool(getattr(tab, "redaction_preview_mode", False)))
        self.chk_preview.toggled.connect(self._on_preview_toggled)
        mark_btns.addWidget(self.chk_preview, 1)

        self.remove_btn = QPushButton(tr("Seçili işareti kaldır"))
        self.remove_btn.setObjectName("secondary")
        self.remove_btn.clicked.connect(self._remove_selected_mark)
        mark_btns.addWidget(self.remove_btn)
        mg_lay.addLayout(mark_btns)
        layout.addWidget(marks_grp, 1)

        # Output mode group (safe new copy is DEFAULT)
        out_grp = QGroupBox(tr("Çıktı Hedefi"))
        og_lay = QVBoxLayout(out_grp)
        og_lay.setSpacing(7)
        self.mode_group = QButtonGroup(self)
        self.rb_new_copy = QRadioButton(tr("Yeni güvenli kopya oluştur (kaynak dosya korunur)"))
        self.rb_overwrite = QRadioButton(tr("Mevcut PDF dosyasının üzerine yaz (geri alınamaz)"))
        self.rb_new_copy.setChecked(True)
        self.mode_group.addButton(self.rb_new_copy)
        self.mode_group.addButton(self.rb_overwrite)
        self.rb_new_copy.toggled.connect(self._sync_target_controls)
        og_lay.addWidget(self.rb_new_copy)

        path_row = QHBoxLayout()
        self.path_edit = QLineEdit(_default_redacted_path(tab.path))
        self.browse_btn = QPushButton(tr("Gözat…"))
        self.browse_btn.setObjectName("secondary")
        self.browse_btn.clicked.connect(self._browse_output)
        path_row.addWidget(self.path_edit, 1)
        path_row.addWidget(self.browse_btn)
        og_lay.addLayout(path_row)
        og_lay.addWidget(self.rb_overwrite)
        layout.addWidget(out_grp)

        # Security options
        sec_grp = QGroupBox(tr("Güvenlik ve Doğrulama"))
        sg_lay = QVBoxLayout(sec_grp)
        self.chk_scrub_hidden = QCheckBox(
            tr("Üstveri (XMP/metadata) ve kesişen açıklama/bağlantıları temizle")
        )
        self.chk_scrub_hidden.setChecked(True)
        sg_lay.addWidget(self.chk_scrub_hidden)

        self.chk_verify_output = QCheckBox(
            tr("Uygulama sonrası geri getirilemezliği bağımsız motorlarla doğrula")
        )
        self.chk_verify_output.setChecked(True)
        sg_lay.addWidget(self.chk_verify_output)
        layout.addWidget(sec_grp)

        # Action buttons
        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        self.cancel_btn = QPushButton(tr("İptal"))
        self.cancel_btn.setObjectName("secondary")
        self.cancel_btn.clicked.connect(self.reject)
        self.apply_btn = QPushButton(tr("Redaksiyonu Uygula"))
        self.apply_btn.setDefault(True)
        self.apply_btn.clicked.connect(self._on_accept)
        btn_row.addWidget(self.apply_btn)
        btn_row.addWidget(self.cancel_btn)
        layout.addLayout(btn_row)

        self._reload_marks_list()
        self._sync_target_controls()

    def _reload_marks_list(self):
        self.marks_list.clear()
        for page_idx, items in sorted(self.tab.pending_redactions.items()):
            for mark_idx, entry in enumerate(items):
                r = entry["rect"]
                snippet = str(entry.get("text") or "").replace("\n", " ").strip()
                if len(snippet) > 48:
                    snippet = snippet[:48] + "…"
                label = (
                    f"{tr('Sayfa')} {page_idx + 1} — "
                    f"({r[0]:.0f}, {r[1]:.0f} → {r[2]:.0f}, {r[3]:.0f})"
                )
                if snippet:
                    label += f" • {snippet}"
                item = QListWidgetItem(label)
                item.setData(Qt.ItemDataRole.UserRole, (int(page_idx), int(mark_idx)))
                self.marks_list.addItem(item)
        has_marks = self.marks_list.count() > 0
        self.remove_btn.setEnabled(has_marks)
        self.apply_btn.setEnabled(has_marks)

    def _on_preview_toggled(self, checked: bool):
        if hasattr(self.tab, "set_redaction_preview"):
            self.tab.set_redaction_preview(checked)

    def _remove_selected_mark(self):
        item = self.marks_list.currentItem()
        if item is None:
            return
        data = item.data(Qt.ItemDataRole.UserRole)
        if not data:
            return
        page_idx, mark_idx = data
        self.tab.remove_redaction_mark(page_idx, mark_idx)
        self._reload_marks_list()

    def _sync_target_controls(self):
        new_copy = self.rb_new_copy.isChecked()
        self.path_edit.setEnabled(new_copy)
        self.browse_btn.setEnabled(new_copy)

    def _browse_output(self):
        chosen, _ = QFileDialog.getSaveFileName(
            self,
            tr("Yeni PDF oluştur"),
            self.path_edit.text() or _default_redacted_path(self.tab.path),
            "PDF (*.pdf)",
        )
        if chosen:
            if not chosen.lower().endswith(".pdf"):
                chosen += ".pdf"
            self.path_edit.setText(chosen)

    def _on_accept(self):
        if self.tab.pending_redaction_count() <= 0:
            QMessageBox.information(self, tr("Redaksiyon"), tr("Uygulanacak işaretli alan yok."))
            return
        if self.rb_new_copy.isChecked():
            out_txt = self.path_edit.text().strip()
            if not out_txt:
                QMessageBox.warning(self, tr("Redaksiyon"), tr("Lütfen geçerli bir çıktı dosyası seçin."))
                return
            if Path(out_txt).resolve() == Path(self.tab.path).resolve():
                QMessageBox.warning(
                    self,
                    tr("Redaksiyon"),
                    tr("Kaynak PDF üzerine yazmak için alttaki seçeneği kullanın."),
                )
                return
        self.accept()

    def use_new_copy(self) -> bool:
        return bool(self.rb_new_copy.isChecked())

    def output_path(self) -> str:
        return self.path_edit.text().strip()

    def scrub_hidden(self) -> bool:
        return bool(self.chk_scrub_hidden.isChecked())

    def verify_output(self) -> bool:
        return bool(self.chk_verify_output.isChecked())
