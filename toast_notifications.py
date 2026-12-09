"""Non-blocking toast / task cards shown bottom-right, e.g. "Tamamlandı — Aç / Klasörde Göster"."""
from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QToolButton, QVBoxLayout, QWidget

from ui_languages import tr


class ToastCard(QFrame):
    closed = Signal(object)

    def __init__(self, parent: QWidget, title: str, message: str = "", actions=None,
                 timeout_ms: int = 7000, kind: str = "success"):
        super().__init__(parent)
        self.setObjectName("toastCard")
        self.setProperty("kind", kind)
        self.setFixedWidth(360)
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 10, 10, 10)
        root.setSpacing(6)

        head = QHBoxLayout()
        icon = {"success": "✓", "error": "!", "info": "i"}.get(kind, "✓")
        badge = QLabel(icon)
        badge.setObjectName("toastBadge")
        badge.setProperty("kind", kind)
        badge.setFixedSize(22, 22)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        head.addWidget(badge)
        self.title_lbl = QLabel(title)
        self.title_lbl.setObjectName("toastTitle")
        self.title_lbl.setWordWrap(True)
        head.addWidget(self.title_lbl, 1)
        self.close_btn = QToolButton()
        self.close_btn.setObjectName("toastClose")
        self.close_btn.setText("×")
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.clicked.connect(self.dismiss)
        head.addWidget(self.close_btn)
        root.addLayout(head)

        self.message_lbl = QLabel(message)
        self.message_lbl.setObjectName("muted")
        self.message_lbl.setWordWrap(True)
        self.message_lbl.setVisible(bool(message))
        root.addWidget(self.message_lbl)

        self.action_buttons: list[QPushButton] = []
        if actions:
            row = QHBoxLayout()
            row.setSpacing(6)
            for label, callback in actions:
                btn = QPushButton(label)
                btn.setObjectName("toastAction")
                btn.setCursor(Qt.CursorShape.PointingHandCursor)
                btn.clicked.connect(lambda _c=False, cb=callback: self._run(cb))
                row.addWidget(btn)
                self.action_buttons.append(btn)
            row.addStretch(1)
            root.addLayout(row)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.dismiss)
        if timeout_ms > 0:
            self._timer.start(timeout_ms)
        self.adjustSize()

    def _run(self, callback):
        try:
            callback()
        finally:
            self.dismiss()

    def enterEvent(self, event):
        self._timer.stop()
        super().enterEvent(event)

    def dismiss(self):
        self._timer.stop()
        if self.isHidden() and self.parent() is None:
            return
        self.hide()
        self.closed.emit(self)
        self.setParent(None)
        self.deleteLater()


class ToastManager(QObject):
    """Stacks toast cards at the bottom-right corner of a host window."""

    MAX_VISIBLE = 4
    MARGIN = 16

    def __init__(self, host: QWidget, bottom_offset: int = 34):
        super().__init__(host)
        self.host = host
        self.bottom_offset = bottom_offset
        self.cards: list[ToastCard] = []
        host.installEventFilter(self)

    def show_toast(self, title: str, message: str = "", actions=None,
                   timeout_ms: int = 7000, kind: str = "success") -> ToastCard:
        while len(self.cards) >= self.MAX_VISIBLE:
            self.cards[0].dismiss()
        card = ToastCard(self.host, title, message, actions, timeout_ms, kind)
        card.closed.connect(self._on_closed)
        self.cards.append(card)
        card.show()
        self._reposition()
        return card

    def _on_closed(self, card):
        if card in self.cards:
            self.cards.remove(card)
        self._reposition()

    def clear(self):
        for card in list(self.cards):
            card.dismiss()
        self.cards.clear()

    def _reposition(self):
        y = self.host.height() - self.bottom_offset
        for card in reversed(self.cards):
            card.adjustSize()
            y -= card.height()
            card.move(self.host.width() - card.width() - self.MARGIN, y)
            card.raise_()
            y -= 8

    def eventFilter(self, obj, event):
        if obj is self.host and event.type() == QEvent.Type.Resize:
            self._reposition()
        return False
