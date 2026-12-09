"""Fill supported interactive PDF form fields locally, without executing PDF scripts."""
import fitz
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel,
    QLineEdit, QScrollArea, QVBoxLayout, QWidget,
)
from advanced_pdf_tools import form_fields
from ui_theme import STYLE


class FillFormDialog(QDialog):
    def __init__(self, source, password=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("PDF formunu doldur")
        self.setStyleSheet(STYLE + "QDialog { background:#f3f5fa; }")
        self.resize(680, 580)
        self.editors = []
        fields = form_fields(source, password)
        layout = QVBoxLayout(self)
        note = QLabel("Metin alanları, onay kutuları ve listeler desteklenir. Form JavaScript'i ve otomatik hesaplama çalıştırılmaz.")
        note.setWordWrap(True)
        layout.addWidget(note)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        form = QFormLayout(content)
        for field in fields:
            kind = field["type"]
            if kind == fitz.PDF_WIDGET_TYPE_TEXT:
                control = QLineEdit(str(field["value"] or ""))
            elif kind in (fitz.PDF_WIDGET_TYPE_CHECKBOX, fitz.PDF_WIDGET_TYPE_RADIOBUTTON):
                control = QCheckBox()
                control.setChecked(field["value"] not in (None, "", "Off", False))
            elif kind in (fitz.PDF_WIDGET_TYPE_COMBOBOX, fitz.PDF_WIDGET_TYPE_LISTBOX):
                control = QComboBox()
                control.setProperty("interfaceUserItems", True)
                for choice in field["choices"]:
                    control.addItem(str(choice), str(choice))
                index = control.findData(str(field["value"] or ""))
                control.setCurrentIndex(index)
            else:
                continue
            control.setEnabled(not field["readonly"])
            self.editors.append((field, control))
            suffix = f" ({field['label']})" if kind == fitz.PDF_WIDGET_TYPE_RADIOBUTTON and field.get("label") else ""
            form.addRow(f'{field["name"]}{suffix} • Sayfa {field["page"]+1}', control)
        if not self.editors:
            form.addRow(QLabel("Doldurulabilir desteklenen form alanı bulunamadı. Form Tasarla ile alan ekleyebilirsiniz."))
        scroll.setWidget(content)
        layout.addWidget(scroll, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(any(not item["readonly"] for item, _ in self.editors))
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Tamam")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Vazgeç")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def updates(self):
        result = []
        for field, control in self.editors:
            if field["readonly"]:
                continue
            if isinstance(control, QCheckBox):
                value = control.isChecked()
            elif isinstance(control, QComboBox):
                value = control.currentData()
                if value is None:
                    continue
            else:
                value = control.text()
            result.append({"page": field["page"], "xref": field["xref"],
                           "name": field["name"], "value": value})
        return result
