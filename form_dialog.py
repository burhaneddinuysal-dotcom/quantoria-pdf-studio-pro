"""Fill supported interactive PDF form fields locally, without executing PDF scripts."""
import fitz
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QFrame, QLabel,
    QLineEdit, QScrollArea, QVBoxLayout, QWidget,
)
from advanced_pdf_tools import form_fields, inspect_form_capabilities
from ui_languages import tr
from ui_theme import STYLE


class FillFormDialog(QDialog):
    def __init__(self, source, password=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("PDF formunu doldur")
        self.setStyleSheet(STYLE + "QDialog { background:#f3f5fa; }")
        self.resize(680, 580)
        self.editors = []
        fields = form_fields(source, password)
        self.capabilities = inspect_form_capabilities(source, password)
        calc_set = set(self.capabilities["calculated_fields"])
        layout = QVBoxLayout(self)
        note = QLabel("Metin alanları, onay kutuları ve listeler desteklenir. Form JavaScript'i ve otomatik hesaplama çalıştırılmaz.")
        note.setWordWrap(True)
        layout.addWidget(note)

        self.limit_banner = QFrame()
        self.limit_banner.setObjectName("formLimitBanner")
        self.limit_banner.setStyleSheet(
            "QFrame#formLimitBanner { background: #fffbeb; border: 1px solid #f59e0b; border-radius: 6px; }"
            "QFrame#formLimitBanner QLabel { color: #92400e; }"
        )
        banner_lay = QVBoxLayout(self.limit_banner)
        banner_lay.setContentsMargins(10, 8, 10, 8)
        self.limit_banner_label = QLabel()
        self.limit_banner_label.setWordWrap(True)
        banner_lay.addWidget(self.limit_banner_label)

        warnings: list[str] = []
        if self.capabilities["xfa_only"]:
            warnings.append(tr("Bu belge dinamik XFA formu içeriyor. XFA formları Quantoria'da desteklenmez ve doldurulamaz."))
        elif self.capabilities["xfa_hybrid"]:
            warnings.append(tr("Bu belge karma XFA katmanı içeriyor. Değişiklikler yalnızca standart form katmanına yazılır; XFA XML verisi güncellenmez."))
        if self.capabilities["calculated_fields"]:
            preview = ", ".join(self.capabilities["calculated_fields"][:8])
            warnings.append(tr("Otomatik hesaplamalı alanlar tespit edildi (çalıştırılmaz — elle kontrol edin)") + f": {preview}")
        non_calc_scripts = [n for n in self.capabilities["scripted_fields"] if n not in calc_set]
        if self.capabilities["has_doc_js"] or non_calc_scripts:
            warnings.append(tr("Bu belgede PDF içi JavaScript betikleri bulundu; güvenlik ve kapsam gereği çalıştırılmaz."))
        if warnings:
            self.limit_banner_label.setText("\n".join(warnings))
            self.limit_banner.show()
        else:
            self.limit_banner.hide()
        layout.addWidget(self.limit_banner)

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
            row_label = f'{field["name"]}{suffix} • Sayfa {field["page"]+1}'
            if field["name"] in calc_set:
                row_label += " • " + tr("Otomatik hesaplama (elle kontrol edin)")
                control.setToolTip(tr("Bu alan PDF içi hesaplama betiğine sahiptir; Quantoria betiği çalıştırmaz, değeri elle kontrol edin."))
            form.addRow(row_label, control)
        if not self.editors:
            if self.capabilities["xfa_only"]:
                empty_lbl = QLabel(tr("Dinamik XFA formu algılandı. XFA şablonları ve PDF içi JavaScript Quantoria'da desteklenmez."))
            else:
                empty_lbl = QLabel("Doldurulabilir desteklenen form alanı bulunamadı. Form Tasarla ile alan ekleyebilirsiniz.")
            empty_lbl.setWordWrap(True)
            form.addRow(empty_lbl)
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
