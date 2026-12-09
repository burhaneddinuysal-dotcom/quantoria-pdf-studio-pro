"""Editable zoom percentage with a separate, always visible percent suffix."""
from PySide6.QtCore import Qt, QTimer, Signal, QRegularExpression
from PySide6.QtGui import QRegularExpressionValidator
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QLineEdit


class ZoomPercentEdit(QFrame):
    valueChanged = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._value = 100
        self.setObjectName("zoomControl")
        self.setFixedSize(62, 24)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 0, 4, 0)
        layout.setSpacing(1)
        self.editor = QLineEdit("100")
        self.editor.setObjectName("zoomValue")
        self.editor.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.editor.setMinimumWidth(0)
        self.editor.setAccessibleName("Yakınlaştırma yüzdesi")
        self.editor.setValidator(QRegularExpressionValidator(
            QRegularExpression(r"\s*[0-9]{0,3}\s*%?\s*"), self.editor))
        self.editor.editingFinished.connect(self._commit)
        layout.addWidget(self.editor, 1)
        self.suffix = QLabel("%")
        self.suffix.setObjectName("zoomSuffix")
        self.suffix.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.suffix.setFixedWidth(13)
        layout.addWidget(self.suffix)
        self.setFocusProxy(self.editor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def lineEdit(self):
        return self.editor

    def value(self):
        return self._value

    def setValue(self, value):
        value = max(25, min(400, int(value)))
        changed = value != self._value
        self._value = value
        self.editor.setText(str(value))
        if changed:
            self.valueChanged.emit(value)

    def _commit(self):
        text = self.editor.text().strip().removesuffix("%").strip()
        self.setValue(int(text) if text.isascii() and text.isdigit() else self._value)



class PageNumberEdit(QLineEdit):
    """Editable page number box that never blocks multi-digit typing mid-entry."""
    valueChanged = Signal(int)

    def __init__(self, parent=None):
        super().__init__("1", parent)
        self._min = 1
        self._max = 1
        self._value = 1
        self.setObjectName("pageNumberEdit")
        self.setFixedSize(44, 24)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setValidator(QRegularExpressionValidator(QRegularExpression(r"\s*[0-9]{0,6}\s*"), self))
        self.returnPressed.connect(self._commit)
        self.editingFinished.connect(self._commit)

    def focusInEvent(self, event):
        super().focusInEvent(event)
        QTimer.singleShot(0, self.selectAll)

    def setRange(self, minimum: int, maximum: int):
        self._min = int(minimum)
        self._max = max(self._min, int(maximum))
        self._value = max(self._min, min(self._max, self._value))

    def value(self) -> int:
        return self._value

    def setValue(self, value: int):
        clamped = max(self._min, min(self._max, int(value)))
        changed = clamped != self._value
        self._value = clamped
        self.setText(str(clamped))
        if changed:
            self.valueChanged.emit(clamped)

    def _commit(self):
        raw = self.text().strip()
        if raw.isascii() and raw.isdigit():
            self.setValue(int(raw))
        else:
            self.setText(str(self._value))
