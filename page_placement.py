"""Interactive placement uses displayed PDF coordinates and never edits the preview."""
from __future__ import annotations

from pathlib import Path

import pypdfium2 as pdfium
from PySide6.QtCore import Qt, Signal, QRectF, QPointF
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog,
    QFormLayout, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QMessageBox,
    QPushButton, QSpinBox, QVBoxLayout, QWidget,
)
from advanced_pdf_tools import STAMPS, measure_distance
from signature_vault import SignatureVault
from ui_theme import STYLE
from ui_languages import tr


class PageCanvas(QWidget):
    selected = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(420, 320)
        self.setMouseTracking(True)
        self.pixmap = None
        self.page_size = (1, 1)
        self.selection = None
        self.start = None
        self.line_mode = False
        self.setCursor(Qt.CursorShape.CrossCursor)

    def image_rect(self):
        width, height = self.page_size
        scale = min((self.width()-20)/width, (self.height()-20)/height)
        return QRectF((self.width()-width*scale)/2, (self.height()-height*scale)/2,
                      width*scale, height*scale)

    def point(self, position):
        rect = self.image_rect()
        if not rect.contains(position):
            return None
        return ((position.x()-rect.x()) / rect.width() * self.page_size[0],
                (position.y()-rect.y()) / rect.height() * self.page_size[1])

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#e5eaf2"))
        area = self.image_rect()
        if self.pixmap is not None:
            painter.drawPixmap(area.toRect(), self.pixmap)
        if self.selection:
            first, last = self.selection
            def point(value):
                return QPointF(area.x()+value[0]/self.page_size[0]*area.width(),
                               area.y()+value[1]/self.page_size[1]*area.height())
            painter.setPen(QPen(QColor("#1976d2"), 2))
            if self.line_mode:
                painter.drawLine(point(first), point(last))
            else:
                painter.setBrush(QColor(25, 118, 210, 35))
                painter.drawRect(QRectF(point(first), point(last)).normalized())

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.start = self.point(event.position())
            self.selection = None
            self.update()

    def mouseMoveEvent(self, event):
        if self.start is not None and event.buttons() & Qt.MouseButton.LeftButton:
            end = self.point(event.position())
            if end is not None:
                self.selection = self.start, end
                self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.start is not None:
            end = self.point(event.position())
            if end is not None and end != self.start:
                self.selection = self.start, end
                self.selected.emit(self.selection)
            self.start = None
            self.update()


class PlacementDialog(QDialog):
    def __init__(self, source, page_index=0, password=None, mode="form", parent=None, vault: SignatureVault | None = None):
        super().__init__(parent)
        self.document = pdfium.PdfDocument(str(source), password=password)
        try:
            self.document.init_forms(config=pdfium.raw.FPDF_FORMFILLINFO(version=2, xfa_disabled=True))
        except Exception:
            pass
        self.mode = mode
        self.image_path = ""
        self.vault = vault or SignatureVault()
        self.setWindowTitle({"form": "Form Tasarla", "stamp": "Damga ekle",
                             "signature": "Görsel imza ekle", "measure": "2D ölçüm"}[mode])
        self.setStyleSheet(STYLE + "QDialog { background:#f3f5fa; }")
        self.resize(900, 760)
        layout = QVBoxLayout(self)
        self.instruction = QLabel("Sayfada fareyle sürükleyerek bir alan seçin.")
        self.instruction.setWordWrap(True)
        layout.addWidget(self.instruction)
        form = QFormLayout()
        self.page = QSpinBox()
        self.page.setRange(1, len(self.document))
        self.page.setValue(page_index+1)
        form.addRow("Sayfa", self.page)
        self.kind = QComboBox()
        for label, key in [
            ("Metin alanı", "text"),
            ("Onay kutusu", "checkbox"),
            ("Açılır liste", "choice"),
            ("Radyo düğmesi", "radio"),
            ("Tarih alanı (YYYY-AA-GG)", "date"),
            ("Sayısal alan", "number"),
            ("İmza alanı", "signature"),
        ]:
            self.kind.addItem(label, key)
        self.name = QLineEdit()
        self.name.setPlaceholderText("Benzersiz alan adı")
        self.choices = QLineEdit()
        self.choices.setPlaceholderText("Seçenekleri virgülle ayırın")
        self.group_value = QLineEdit("Secenek1")
        self.group_value.setPlaceholderText("Radyo seçeneği değeri")
        self.stamp = QComboBox()
        self.unit = QComboBox()
        self.unit.addItems(["mm", "cm", "m", "in"])
        self.ratio = QDoubleSpinBox()
        self.ratio.setRange(.001, 1_000_000)
        self.ratio.setDecimals(3)
        self.ratio.setValue(1)
        if mode == "form":
            form.addRow("Alan türü", self.kind)
            form.addRow("Alan adı", self.name)
            form.addRow("Liste seçenekleri", self.choices)
            form.addRow("Radyo seçenek değeri", self.group_value)
            def _sync_form_kind():
                k = self.kind.currentData()
                self.choices.setEnabled(k == "choice")
                self.group_value.setEnabled(k == "radio")
            self.kind.currentIndexChanged.connect(_sync_form_kind)
            _sync_form_kind()
        elif mode == "stamp":
            stamp_row = QHBoxLayout()
            stamp_row.addWidget(self.stamp, 1)
            add_stamp_btn = QPushButton(tr("Özel Damga Ekle…"))
            add_stamp_btn.setObjectName("secondary")
            add_stamp_btn.clicked.connect(self._create_custom_stamp)
            stamp_row.addWidget(add_stamp_btn)
            form.addRow("Damga", stamp_row)
            self._reload_stamps()
        elif mode == "signature":
            sig_row = QHBoxLayout()
            button = QPushButton("İmza görseli seç…")
            button.clicked.connect(self.choose_image)
            sig_row.addWidget(button)
            self.vault_combo = QComboBox()
            self.vault_combo.setMinimumWidth(190)
            self.vault_combo.currentIndexChanged.connect(self._on_vault_signature_changed)
            sig_row.addWidget(self.vault_combo, 1)
            self.save_vault_btn = QPushButton(tr("Kasaya Kaydet"))
            self.save_vault_btn.setObjectName("secondary")
            self.save_vault_btn.clicked.connect(self._save_signature_to_vault)
            sig_row.addWidget(self.save_vault_btn)
            self.del_vault_btn = QPushButton(tr("Sil"))
            self.del_vault_btn.setObjectName("secondary")
            self.del_vault_btn.clicked.connect(self._delete_signature_from_vault)
            sig_row.addWidget(self.del_vault_btn)
            form.addRow(tr("İmza Kasası"), sig_row)
            self._reload_signatures()
            self.instruction.setText("PNG/JPEG imza görseli seçin veya kasadan yükleyip yerleşim alanını sürükleyin. Bu görsel imza, sertifikalı dijital imza değildir.")
        else:
            form.addRow("Birim", self.unit)
            form.addRow("Ölçek çarpanı (1:1 için 1)", self.ratio)
            self.instruction.setText("Ölçmek istediğiniz iki nokta arasında sürükleyin. Sonuç seçilen ölçek çarpanına göre hesaplanır; çizim ölçeğini doğrulayın.")
        layout.addLayout(form)
        self.canvas = PageCanvas()
        self.canvas.line_mode = mode == "measure"
        layout.addWidget(self.canvas, 1)
        self.status = QLabel("Henüz alan seçilmedi.")
        layout.addWidget(self.status)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Tamam")
        self.buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Vazgeç")
        self.buttons.accepted.connect(self.validate)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        self.page.valueChanged.connect(self.load_page)
        self.canvas.selected.connect(self.selection_changed)
        self.unit.currentIndexChanged.connect(lambda: self.selection_changed(self.canvas.selection))
        self.ratio.valueChanged.connect(lambda: self.selection_changed(self.canvas.selection))
        self.load_page()

    def _reload_stamps(self, select_label: str | None = None):
        current = select_label or self.stamp.currentText()
        self.stamp.blockSignals(True)
        self.stamp.clear()
        for label in STAMPS:
            self.stamp.addItem(label, {"custom": False, "color": "#1d4ed8"})
        for entry in self.vault.list_stamps():
            if entry["label"] not in STAMPS:
                self.stamp.addItem(entry["label"], {"custom": True, "color": entry["color"], "id": entry["id"]})
        if current:
            idx = self.stamp.findText(current)
            if idx >= 0:
                self.stamp.setCurrentIndex(idx)
        self.stamp.blockSignals(False)

    def _create_custom_stamp(self):
        text, ok = QInputDialog.getText(self, tr("Özel Damga Ekle"), tr("Damga metni:"))
        if not ok or not text.strip():
            return
        try:
            rec = self.vault.save_stamp(text.strip())
            self._reload_stamps(select_label=rec["label"])
        except Exception as exc:
            QMessageBox.warning(self, tr("Damga"), str(exc))

    def _reload_signatures(self, select_id: str | None = None):
        if not hasattr(self, "vault_combo"):
            return
        self.vault_combo.blockSignals(True)
        self.vault_combo.clear()
        self.vault_combo.addItem(tr("Kayıtlı imza seçin…"), None)
        for rec in self.vault.list_signatures():
            self.vault_combo.addItem(rec["name"], rec)
        if select_id:
            for idx in range(self.vault_combo.count()):
                data = self.vault_combo.itemData(idx)
                if isinstance(data, dict) and data.get("id") == select_id:
                    self.vault_combo.setCurrentIndex(idx)
                    self.image_path = data["path"]
                    break
        self.vault_combo.blockSignals(False)

    def _on_vault_signature_changed(self, _index: int):
        data = self.vault_combo.currentData()
        if isinstance(data, dict) and data.get("path") and Path(data["path"]).is_file():
            self.image_path = data["path"]
            if hasattr(self, "status"):
                self.status.setText(f"{data['name']} ({Path(data['path']).name})")

    def _save_signature_to_vault(self):
        if not self.image_path or not Path(self.image_path).is_file():
            QMessageBox.information(self, tr("İmza Kasası"), tr("Önce imza görseli seçin."))
            return
        default_name = Path(self.image_path).stem
        name, ok = QInputDialog.getText(self, tr("Kasaya Kaydet"), tr("İmza adı:"), text=default_name)
        if not ok or not name.strip():
            return
        try:
            rec = self.vault.save_signature(name.strip(), self.image_path)
            self._reload_signatures(select_id=rec["id"])
            if hasattr(self, "status"):
                self.status.setText(f"{rec['name']} kasaya kaydedildi.")
        except Exception as exc:
            QMessageBox.warning(self, tr("İmza Kasası"), str(exc))

    def _delete_signature_from_vault(self):
        data = self.vault_combo.currentData()
        if not isinstance(data, dict) or not data.get("id"):
            return
        if self.vault.delete_signature(data["id"]):
            if self.image_path == data.get("path"):
                self.image_path = ""
            self._reload_signatures()

    def load_page(self, *_):
        page = self.document[self.page.value()-1]
        try:
            width, height = page.get_size()
            # A preview is bounded independently of the PDF's physical dimensions.
            scale = min(2.0, 1600.0 / max(1.0, width, height))
            bitmap = page.render(scale=scale)
            try:
                with bitmap.to_pil() as pil_img:
                    rgb = pil_img.convert("RGB")
                    try:
                        raw = rgb.tobytes("raw", "RGB")
                        qt_img = QImage(raw, rgb.width, rgb.height, rgb.width * 3, QImage.Format.Format_RGB888).copy()
                    finally:
                        rgb.close()
            finally:
                bitmap.close()
            self.canvas.pixmap = QPixmap.fromImage(qt_img)
            self.canvas.page_size = (width, height)
        finally:
            page.close()
        self.canvas.selection = None
        self.canvas.update()
        self.status.setText("Henüz alan seçilmedi.")

    def selection_changed(self, selection):
        if not selection:
            return
        first, last = selection
        if self.mode == "measure":
            value = measure_distance(first, last, self.unit.currentText(), self.ratio.value())
            self.status.setText(f"{value:.3f} {self.unit.currentText()} • 1:{self.ratio.value():g}")
        else:
            self.status.setText(f"{abs(last[0]-first[0]):.1f} × {abs(last[1]-first[1]):.1f} pt")

    def choose_image(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("İmza görseli seç"), "", "PNG / JPEG (*.png *.jpg *.jpeg)")
        if path:
            self.image_path = path
            self.status.setText(path)

    def validate(self):
        if not self.canvas.selection:
            self.status.setText("Önce sayfada bir alan seçin.")
            return
        if self.mode == "form" and not self.name.text().strip():
            self.status.setText("Alan adı girin.")
            return
        if self.mode == "form" and self.kind.currentData() == "choice" and not self.choices.text().strip():
            self.status.setText("Liste için en az bir seçenek girin.")
            return
        if self.mode == "signature" and not self.image_path:
            self.status.setText("Önce imza görseli seçin.")
            return
        self.accept()

    def bounds(self):
        first, last = self.canvas.selection
        return (min(first[0],last[0]), min(first[1],last[1]),
                max(first[0],last[0]), max(first[1],last[1]))

    def done(self, result):
        self.document.close()
        super().done(result)
