"""Document scrolling with Ctrl+wheel zoom in the user's requested direction."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QScrollArea


class PdfScrollArea(QScrollArea):
    zoom_requested = Signal(float)

    def wheelEvent(self, event):
        if not event.modifiers() & Qt.ControlModifier:
            return super().wheelEvent(event)
        delta = event.angleDelta().y() or event.pixelDelta().y()
        if not delta:
            event.ignore()
            return
        if event.inverted():
            delta = -delta
        # Toward the user (negative wheel delta) enlarges the document.
        delta = max(-1200, min(1200, delta))
        self.zoom_requested.emit(1.1 ** (-delta / 120))
        event.accept()
