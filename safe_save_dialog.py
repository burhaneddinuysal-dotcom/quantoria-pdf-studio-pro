"""Safe save target dialog & verified sibling backup helper (KOMUT 02)."""
from __future__ import annotations

from datetime import datetime
import os
from pathlib import Path
import shutil

from PySide6.QtWidgets import (
    QButtonGroup,
    QDialog,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
)

from production_recovery import digest
from ui_languages import tr
from ui_theme import DARK_STYLE, STYLE


def default_copy_path(source: str, suffix: str = "_kopya") -> str:
    """Return a unique sibling PDF path preserving the source file."""
    src = Path(source).resolve()
    clean_suffix = suffix if suffix.startswith("_") else f"_{suffix}"
    candidate = src.with_name(f"{src.stem}{clean_suffix}.pdf")
    counter = 1
    while candidate.exists():
        candidate = src.with_name(f"{src.stem}{clean_suffix}_{counter}.pdf")
        counter += 1
    return str(candidate)


def create_verified_backup(source: str) -> Path:
    """Create a flushed, fsynced, SHA-256-verified backup copy next to source."""
    src = Path(source).resolve()
    if not src.is_file():
        raise FileNotFoundError("Kaynak PDF bulunamadı.")
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup = src.with_name(f"{src.stem}_yedek_{stamp}.pdf")
    counter = 1
    while backup.exists():
        backup = src.with_name(f"{src.stem}_yedek_{stamp}_{counter}.pdf")
        counter += 1
    try:
        with src.open("rb") as reader, backup.open("wb") as writer:
            shutil.copyfileobj(reader, writer, length=1024 * 1024)
            writer.flush()
            os.fsync(writer.fileno())
        if digest(backup) != digest(src):
            raise IOError("Yedek kopyanın bütünlük özeti (SHA-256) kaynakla eşleşmedi.")
        return backup
    except BaseException:
        try:
            backup.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def find_backups_for(source: str) -> list[Path]:
    """Return sibling verified backups and crash-recovery PDFs sorted newest-first."""
    src = Path(source).resolve()
    if not src.parent.is_dir():
        return []
    found: dict[Path, float] = {}
    for pattern in (f"{src.stem}_yedek_*.pdf", f".{src.name}.quantoria-recovery-*.pdf"):
        for cand in src.parent.glob(pattern):
            try:
                if cand.is_file() and cand.resolve() != src:
                    found[cand.resolve()] = cand.stat().st_mtime
            except OSError:
                continue
    return [p for p, _ in sorted(found.items(), key=lambda item: item[1], reverse=True)]


class SaveTargetDialog(QDialog):
    """Explicit save target prompt showing exact source path, defaulting to a new copy."""

    def __init__(
        self,
        source: str,
        operation_title: str,
        *,
        suffix: str = "_kopya",
        external_conflict: bool = False,
        parent=None,
    ):
        super().__init__(parent)
        self.source = str(Path(source).resolve())
        self.operation_title = str(operation_title)
        self.setWindowTitle(tr("Kaydetme Hedefi") + f" — {tr(self.operation_title)}")
        self.setStyleSheet(DARK_STYLE if getattr(parent, "dark_mode", False) else STYLE)
        self.resize(600, 360 if external_conflict else 320)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(12)

        if external_conflict:
            warn = QLabel(
                tr("Çatışma Algılandı") + ": "
                + tr("Bu PDF açıldıktan sonra diskte başka bir işlem tarafından değiştirilmiş. "
                     "Diğer kullanıcının değişikliklerini korumak için yeni kopya olarak kaydetmeniz önerilir.")
            )
            warn.setWordWrap(True)
            warn.setStyleSheet(
                "background:#fffbeb; color:#92400e; border:1px solid #fcd34d; "
                "border-radius:6px; padding:8px; font-weight:600;"
            )
            lay.addWidget(warn)

        header = QLabel(
            tr("İşlem") + f": {tr(self.operation_title)}\n"
            + tr("Kaynak dosya") + f": {self.source}"
        )
        header.setWordWrap(True)
        header.setObjectName("section")
        lay.addWidget(header)

        grp = QGroupBox(tr("Hangi dosya güncellensin?"))
        gl = QVBoxLayout(grp)
        gl.setSpacing(8)
        self.mode_group = QButtonGroup(self)

        self.rb_new_copy = QRadioButton(tr("Güvenli yeni kopya oluştur (kaynak dosya korunur)"))
        self.rb_backup_inplace = QRadioButton(tr("Kaynağın yedeğini al ve mevcut dosyayı güncelle"))
        self.rb_overwrite = QRadioButton(tr("Mevcut dosyanın üzerine yaz (yedeksiz)"))
        self.rb_new_copy.setChecked(True)

        for rb in (self.rb_new_copy, self.rb_backup_inplace, self.rb_overwrite):
            self.mode_group.addButton(rb)
        self.rb_new_copy.toggled.connect(self._sync_controls)

        gl.addWidget(self.rb_new_copy)
        path_row = QHBoxLayout()
        self.path_edit = QLineEdit(default_copy_path(self.source, suffix))
        self.browse_btn = QPushButton(tr("Gözat…"))
        self.browse_btn.setObjectName("secondary")
        self.browse_btn.clicked.connect(self._browse)
        path_row.addWidget(self.path_edit, 1)
        path_row.addWidget(self.browse_btn)
        gl.addLayout(path_row)

        gl.addWidget(self.rb_backup_inplace)
        gl.addWidget(self.rb_overwrite)
        lay.addWidget(grp)

        note = QLabel(
            tr("Kayıt sırasında bir hata oluşursa kaynak dosya değiştirilmez ve mevcut hâliyle korunur.")
        )
        note.setWordWrap(True)
        note.setObjectName("muted")
        lay.addWidget(note)

        btns = QHBoxLayout()
        btns.addStretch(1)
        self.cancel_btn = QPushButton(tr("İptal"))
        self.cancel_btn.setObjectName("secondary")
        self.cancel_btn.clicked.connect(self.reject)
        self.ok_btn = QPushButton(tr("Devam et"))
        self.ok_btn.setDefault(True)
        self.ok_btn.clicked.connect(self._on_accept)
        btns.addWidget(self.ok_btn)
        btns.addWidget(self.cancel_btn)
        lay.addLayout(btns)

        self._sync_controls()

    def _sync_controls(self):
        is_copy = self.rb_new_copy.isChecked()
        self.path_edit.setEnabled(is_copy)
        self.browse_btn.setEnabled(is_copy)

    def _browse(self):
        chosen, _ = QFileDialog.getSaveFileName(
            self,
            tr("Yeni PDF oluştur"),
            self.path_edit.text() or default_copy_path(self.source),
            "PDF (*.pdf)",
        )
        if chosen:
            if not chosen.lower().endswith(".pdf"):
                chosen += ".pdf"
            self.path_edit.setText(chosen)

    def _on_accept(self):
        if self.rb_new_copy.isChecked():
            raw = self.path_edit.text().strip()
            if not raw:
                QMessageBox.warning(self, tr("Kaydetme Hedefi"), tr("Lütfen geçerli bir çıktı dosyası seçin."))
                return
            if Path(raw).resolve() == Path(self.source).resolve():
                QMessageBox.warning(
                    self,
                    tr("Kaydetme Hedefi"),
                    tr("Kaynak dosya üzerine yazmak için alttaki seçeneklerden birini seçin."),
                )
                return
        self.accept()

    def save_mode(self) -> str:
        if self.rb_new_copy.isChecked():
            return "new_copy"
        if self.rb_backup_inplace.isChecked():
            return "backup_inplace"
        return "overwrite"

    def copy_path(self) -> str:
        return self.path_edit.text().strip()
