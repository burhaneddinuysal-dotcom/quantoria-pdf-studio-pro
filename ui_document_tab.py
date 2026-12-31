"""Interactive PDF page canvas, 4-tab Quantoria Studio sidebar, hand/facing modes, clickable links."""
from __future__ import annotations

from pathlib import Path
from collections import OrderedDict, deque
import sys
import threading
import time

import fitz
import pypdfium2 as pdfium
from PySide6.QtCore import QEvent, QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QIcon, QImage, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QComboBox, QDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QMenu, QPlainTextEdit, QPushButton, QSpinBox, QSplitter, QTabWidget, QToolButton,
    QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from annotation_manager import (
    REVIEW_STATE_LABELS, REVIEW_STATES, _ANNOT_LABELS, format_pdf_timestamp, list_annotations,
)
from pdf_core import selected_word_range, selected_word_range_multipage, words_on_page
from pdf_rendering import render_page_pixmap as _pixmap_from_page
from pdf_scroll_area import PdfScrollArea
from selection_gestures import select_line_at, select_paragraph_at, select_word_at
from studio_preferences import Preferences
from translation_popover import TranslationPopover
from ui_languages import tr
from ui_theme import DARK_STYLE, STYLE, command_icon


class StickyNoteDialog(QDialog):
    """Interactive viewer/editor popup with replies, review status, and revision history."""

    def __init__(self, annot: dict, *, dark_mode: bool = False, parent=None):
        super().__init__(parent)
        self.annot = dict(annot or {})
        self._initial_content = str(self.annot.get("content") or "").strip()
        self._initial_status = str(self.annot.get("review_status") or "None")
        if self._initial_status not in REVIEW_STATES:
            self._initial_status = "None"
        self.action_taken: str | None = None
        type_label = str(self.annot.get("type_label") or tr("Yapışkan Not"))
        page_no = int(self.annot.get("page", 0)) + 1
        self.setWindowTitle(f"{tr(type_label)} — {tr('Sayfa')} {page_no}")
        self.setStyleSheet(DARK_STYLE if dark_mode else STYLE)
        self.resize(500, 440)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(10)

        meta_parts = [f"{tr('Sayfa')} {page_no}", tr(type_label)]
        author = str(self.annot.get("author") or "").strip()
        if author:
            meta_parts.append(f"{tr('Yazar')}: {author}")
        ts_str = format_pdf_timestamp(self.annot.get("modified") or self.annot.get("created") or "")
        if ts_str:
            meta_parts.append(ts_str)
        if self._initial_status != "None":
            meta_parts.append(tr(REVIEW_STATE_LABELS.get(self._initial_status, self._initial_status)))
        meta_lbl = QLabel(" • ".join(meta_parts))
        meta_lbl.setObjectName("section")
        meta_lbl.setWordWrap(True)
        lay.addWidget(meta_lbl)

        status_row = QHBoxLayout()
        status_row.addWidget(QLabel(tr("İnceleme Durumu") + ":"))
        self.status_combo = QComboBox()
        for code in REVIEW_STATES:
            self.status_combo.addItem(tr(REVIEW_STATE_LABELS[code]), code)
        st_idx = self.status_combo.findData(self._initial_status)
        self.status_combo.setCurrentIndex(max(0, st_idx))
        self.status_combo.currentIndexChanged.connect(self._sync_status_state)
        status_row.addWidget(self.status_combo, 1)
        self.status_btn = QPushButton(tr("Durumu Kaydet"))
        self.status_btn.setObjectName("secondary")
        self.status_btn.setEnabled(False)
        self.status_btn.clicked.connect(self._on_status)
        status_row.addWidget(self.status_btn)
        lay.addLayout(status_row)

        self.editor = QPlainTextEdit()
        self.editor.setPlaceholderText(tr("Not içeriği"))
        self.editor.setPlainText(self._initial_content)
        self.editor.textChanged.connect(self._sync_save_state)
        lay.addWidget(self.editor, 1)

        replies = list(self.annot.get("replies") or [])
        self.replies_view = QPlainTextEdit()
        self.replies_view.setReadOnly(True)
        self.replies_view.setMaximumHeight(110)
        if replies:
            rep_lines = []
            for rep in replies:
                r_who = str(rep.get("author") or "Kullanıcı").strip()
                r_ts = format_pdf_timestamp(rep.get("modified") or rep.get("created") or "")
                r_head = f"{r_who} ({r_ts})" if r_ts else r_who
                rep_lines.append(f"• {r_head}: {rep.get('content', '')}")
            self.replies_view.setPlainText("\n".join(rep_lines))
            lay.addWidget(QLabel(f"{tr('Yanıtlar')} ({len(replies)})"))
            lay.addWidget(self.replies_view)
        else:
            self.replies_view.hide()

        reply_row = QHBoxLayout()
        self.reply_edit = QLineEdit()
        self.reply_edit.setPlaceholderText(tr("Yanıt yazın…"))
        self.reply_edit.textChanged.connect(self._sync_reply_state)
        reply_row.addWidget(self.reply_edit, 1)
        self.reply_btn = QPushButton(tr("Yanıt Ekle"))
        self.reply_btn.setObjectName("secondary")
        self.reply_btn.setEnabled(False)
        self.reply_btn.clicked.connect(self._on_reply)
        reply_row.addWidget(self.reply_btn)
        lay.addLayout(reply_row)

        history = list(self.annot.get("history") or [])
        has_rich_hist = len(history) > 1 or any(
            h.get("action") in {"edit", "status", "conflict", "reply"} for h in history
        )
        self.history_view = QPlainTextEdit()
        self.history_view.setReadOnly(True)
        self.history_view.setMaximumHeight(95)
        if has_rich_hist:
            h_lines = []
            for ev in history:
                act = str(ev.get("action") or "")
                e_ts = format_pdf_timestamp(ev.get("ts") or "")
                e_who = str(ev.get("author") or "").strip()
                prefix = " • ".join(p for p in (e_ts, e_who) if p)
                if act == "create":
                    desc = f"{tr('Not içeriği')}: {ev.get('content', '')}"
                elif act == "edit":
                    desc = f"{ev.get('previous_content', '')} -> {ev.get('new_content', '')}"
                elif act == "status":
                    st_lbl = tr(ev.get("status_label") or ev.get("status") or "")
                    desc = f"{tr('İnceleme Durumu')}: {st_lbl}"
                elif act == "reply":
                    desc = f"{tr('Yanıtlar')}: {ev.get('content', '')}"
                elif act == "conflict":
                    desc = f"[{tr('Çatışma Algılandı')}] {ev.get('incoming_content', '')}"
                else:
                    desc = str(ev.get("content") or act)
                h_lines.append(f"[{prefix}] {desc}" if prefix else desc)
            self.history_view.setPlainText("\n".join(h_lines))
            lay.addWidget(QLabel(tr("Sürüm / Düzenleme Geçmişi")))
            lay.addWidget(self.history_view)
        else:
            self.history_view.hide()

        btns = QHBoxLayout()
        self.delete_btn = QPushButton(tr("Sil"))
        self.delete_btn.setObjectName("secondary")
        self.delete_btn.clicked.connect(self._on_delete)
        btns.addWidget(self.delete_btn)
        btns.addStretch(1)
        self.save_btn = QPushButton(tr("Kaydet"))
        self.save_btn.setEnabled(False)
        self.save_btn.clicked.connect(self._on_save)
        btns.addWidget(self.save_btn)
        self.close_btn = QPushButton(tr("Kapat"))
        self.close_btn.setObjectName("secondary")
        self.close_btn.clicked.connect(self.reject)
        btns.addWidget(self.close_btn)
        lay.addLayout(btns)

    def _sync_save_state(self):
        changed = self.editor.toPlainText().strip() != self._initial_content
        self.save_btn.setEnabled(changed and bool(self.editor.toPlainText().strip()))

    def _sync_status_state(self):
        self.status_btn.setEnabled(self.status_combo.currentData() != self._initial_status)

    def _sync_reply_state(self):
        self.reply_btn.setEnabled(bool(self.reply_edit.text().strip()))

    def _on_save(self):
        self.action_taken = "save"
        self.accept()

    def _on_status(self):
        self.action_taken = "status"
        self.accept()

    def _on_reply(self):
        self.action_taken = "reply"
        self.accept()

    def _on_delete(self):
        self.action_taken = "delete"
        self.accept()

    def updated_text(self) -> str:
        return self.editor.toPlainText().strip()

    def reply_text(self) -> str:
        return self.reply_edit.text().strip()

    def selected_status(self) -> str:
        return str(self.status_combo.currentData() or "None")


class InlineTextBoxOverlay(QFrame):
    """Canvas-native text box editor placed directly at a clicked PDF coordinate."""
    committed = Signal(int, tuple, str, int, tuple)
    cancelled = Signal()

    _COLORS = (
        ("Siyah", (0.07, 0.09, 0.15)),
        ("Lacivert", (0.09, 0.24, 0.47)),
        ("Kırmızı", (0.72, 0.11, 0.11)),
    )

    def __init__(self, page_index: int, pdf_point: tuple[float, float], page_size: tuple[float, float], parent=None):
        super().__init__(parent)
        self.setObjectName("inlineTextBoxOverlay")
        self.page_index = int(page_index)
        self.pdf_point = (float(pdf_point[0]), float(pdf_point[1]))
        self.page_size = (float(page_size[0]), float(page_size[1]))

        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(5)
        bar = QHBoxLayout()
        bar.setContentsMargins(0, 0, 0, 0)
        bar.setSpacing(4)
        self.size_spin = QSpinBox(self)
        self.size_spin.setRange(8, 48)
        self.size_spin.setValue(12)
        self.size_spin.setToolTip("pt")
        bar.addWidget(self.size_spin)
        self.color_combo = QComboBox(self)
        for label, rgb in self._COLORS:
            self.color_combo.addItem(tr(label), rgb)
        bar.addWidget(self.color_combo)
        bar.addStretch(1)
        self.ok_btn = QPushButton(tr("Ekle"), self)
        self.ok_btn.setStyleSheet("padding: 3px 9px; font-size: 11px;")
        self.ok_btn.clicked.connect(self.commit)
        bar.addWidget(self.ok_btn)
        self.cancel_btn = QPushButton(tr("İptal"), self)
        self.cancel_btn.setObjectName("secondary")
        self.cancel_btn.setStyleSheet("padding: 3px 8px; font-size: 11px;")
        self.cancel_btn.clicked.connect(self._cancel)
        bar.addWidget(self.cancel_btn)
        lay.addLayout(bar)

        self.editor = QPlainTextEdit(self)
        self.editor.setPlaceholderText(tr("Metninizi yazın…"))
        self.editor.setMinimumSize(210, 62)
        self.editor.installEventFilter(self)
        lay.addWidget(self.editor)
        self.setMinimumWidth(240)
        self.adjustSize()

    def eventFilter(self, obj, event):
        if obj is self.editor and event.type() == QEvent.Type.KeyPress:
            if event.key() == Qt.Key.Key_Escape:
                self._cancel()
                return True
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and (
                event.modifiers() & Qt.KeyboardModifier.ControlModifier
            ):
                self.commit()
                return True
        return super().eventFilter(obj, event)

    def _cancel(self):
        self.cancelled.emit()
        self.hide()
        self.deleteLater()

    def commit(self):
        text = self.editor.toPlainText().strip()
        if not text:
            self._cancel()
            return
        pw, ph = self.page_size
        x0 = max(6.0, min(max(6.0, pw - 90.0), self.pdf_point[0]))
        y0 = max(6.0, min(max(6.0, ph - 30.0), self.pdf_point[1]))
        fontsize = int(self.size_spin.value())
        lines = text.splitlines() or [text]
        longest = max(len(ln) for ln in lines)
        est_w = max(140.0, min(pw - x0 - 6.0, longest * fontsize * 0.62 + 18.0))
        est_h = max(fontsize * 1.9, min(ph - y0 - 6.0, len(lines) * fontsize * 1.45 + 14.0))
        rect = (x0, y0, min(pw - 2.0, x0 + est_w), min(ph - 2.0, y0 + est_h))
        rgb = tuple(float(c) for c in (self.color_combo.currentData() or (0.07, 0.09, 0.15)))
        self.committed.emit(self.page_index, rect, text, fontsize, rgb)
        self.hide()
        self.deleteLater()


class FloatingSelectionBar(QFrame):
    """Compact floating action pill anchored near the active text selection."""
    action_triggered = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("floatingSelectionBar")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(6, 4, 6, 4)
        lay.setSpacing(2)
        for label, action_key, icon_key in (
            ("Vurgula", "highlight", "highlight"),
            ("Not", "comment", "note"),
            ("Çevir", "translate", "text"),
            ("Alıntı", "quote", "quote"),
            ("Seslendir", "read_from_here", "headphones"),
            ("Kopyala", "copy", "copy"),
            ("Karart", "redact", "redact"),
        ):
            btn = QToolButton(self)
            btn.setObjectName("floatingPillBtn")
            btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            btn.setIconSize(QSize(14, 14))
            btn.setIcon(command_icon(icon_key, color="#f1f5f9"))
            btn.setText(tr(label))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _c=False, k=action_key: self.action_triggered.emit(k))
            lay.addWidget(btn)
        self.hide()


_PLACEHOLDER_THUMB_ICON: QIcon | None = None


def _thumb_placeholder_icon() -> QIcon:
    """Return a cached lightweight 90x124 page placeholder so list layout stays stable."""
    global _PLACEHOLDER_THUMB_ICON
    if _PLACEHOLDER_THUMB_ICON is None or _PLACEHOLDER_THUMB_ICON.isNull():
        pm = QPixmap(90, 124)
        pm.fill(QColor("#f8fafc"))
        painter = QPainter(pm)
        painter.setPen(QPen(QColor("#cbd5e1"), 1))
        painter.drawRect(0, 0, 89, 123)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#e2e8f0"))
        for y in (20, 34, 48, 62, 76):
            painter.drawRect(14, y, 62 if y < 76 else 40, 6)
        painter.end()
        _PLACEHOLDER_THUMB_ICON = QIcon(pm)
    return _PLACEHOLDER_THUMB_ICON


def selection_palette(appearance: str) -> tuple[QColor, QColor]:
    """Return high-contrast (fill, border) colors adapted to the PDF paper mode."""
    if appearance == "night":
        return QColor(56, 189, 248, 128), QColor(125, 211, 252, 230)
    if appearance == "sepia":
        return QColor(29, 78, 216, 118), QColor(30, 64, 175, 220)
    return QColor(37, 99, 235, 118), QColor(29, 78, 216, 210)


class ClickablePage(QLabel):
    """Text selection, link navigation, and hand panning drawn above the PDF raster."""
    double_clicked = Signal(int, float, float)
    selected = Signal(int, object, object)
    selection_finished = Signal(int)
    copied = Signal()
    changed = Signal()
    removed = Signal()
    pasted = Signal(int, float, float)
    context_action = Signal(str, int, float, float)
    link_clicked = Signal(dict)
    annot_clicked = Signal(dict)
    link_hovered = Signal(str)
    pan_requested = Signal(int, int)
    drag_started = Signal(int, float, float, bool)
    drag_moved = Signal(int, object)
    drag_finished = Signal(int, object)
    textbox_place_requested = Signal(int, float, float)
    form_checkbox_toggled = Signal(int, dict)
    form_field_edit_requested = Signal(int, dict)
    ink_stroke_finished = Signal(int, list)

    def __init__(self, page_index, words_provider, links_provider=None, annotations_provider=None, form_fields_provider=None):
        super().__init__()
        self.page_index = page_index
        self.words_provider = words_provider
        self.links_provider = links_provider
        self.annotations_provider = annotations_provider
        self.form_fields_provider = form_fields_provider
        self.direct_textbox_mode = False
        self.ink_draw_mode = False
        self.ink_color_rgb = (0.86, 0.15, 0.15)
        self.ink_width = 2.5
        self.pending_ink_strokes: list[dict] = []
        self._active_ink_points: list[tuple[float, float]] = []
        self.pending_form_values: dict[int, object] = {}
        self.zoom = 1.0
        self.interaction_mode = "select"
        self.smart_column_selection = True
        self.start = None
        self.end = None
        self.last_click = (50.0, 50.0)
        self._fixed_rects = []
        self._external_rects = []
        self._managed_selection = False
        self._has_document_selection = None
        self._triple_deadline = 0.0
        self._double_point = None
        self._pan_last = None
        self._middle_panning = False
        self._hovered_link_hint = ""
        self._hovered_annot_xref = None
        self.active_annot_rect = None
        self.search_rects = []
        self.current_search_rect = None
        self.speech_rects = []
        self.redaction_marks = []
        self.redaction_preview_mode = False
        self.pending_highlights: list[dict] = []
        self.appearance = "normal"
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setCursor(Qt.CursorShape.IBeamCursor)
        self.setMouseTracking(True)
        self.setStyleSheet('background:white; border:1px solid #d3dae5;')

    def _form_field_at(self, point):
        if not self.form_fields_provider:
            return None
        px, py = point
        for field in self.form_fields_provider(self.page_index):
            x0, y0, x1, y1 = field["rect"]
            if x0 <= px <= x1 and y0 <= py <= y1:
                return field
        return None

    def set_direct_textbox_mode(self, enabled: bool):
        self.direct_textbox_mode = bool(enabled)
        if self.direct_textbox_mode or self.ink_draw_mode:
            self.setCursor(Qt.CursorShape.CrossCursor)
        elif self.interaction_mode == "hand":
            self.setCursor(Qt.CursorShape.OpenHandCursor)
        else:
            self.setCursor(Qt.CursorShape.IBeamCursor)

    def set_ink_draw_mode(self, enabled: bool):
        self.ink_draw_mode = bool(enabled)
        self._active_ink_points = []
        if self.ink_draw_mode or self.direct_textbox_mode:
            self.setCursor(Qt.CursorShape.CrossCursor)
        elif self.interaction_mode == "hand":
            self.setCursor(Qt.CursorShape.OpenHandCursor)
        else:
            self.setCursor(Qt.CursorShape.IBeamCursor)
        self.update()

    def set_interaction_mode(self, mode: str):
        self.interaction_mode = "hand" if mode == "hand" else "select"
        self._pan_last = None
        if self.interaction_mode == "hand":
            self.start = self.end = None
            self._fixed_rects = []
            self._external_rects = []
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            self.update()
        else:
            self.setCursor(Qt.CursorShape.IBeamCursor)

    def _pdf_point(self, pos):
        return (max(0, pos.x() / self.zoom), max(0, pos.y() / self.zoom))

    def _link_at(self, point):
        if not self.links_provider:
            return None
        try:
            links = self.links_provider(self.page_index)
        except Exception:
            return None
        px, py = point
        for link in links:
            rect = link.get("from")
            if rect is None:
                continue
            x0, y0, x1, y1 = float(rect[0]), float(rect[1]), float(rect[2]), float(rect[3])
            if x0 <= px <= x1 and y0 <= py <= y1:
                return link
        return None

    def _annot_at(self, point, pad: float = 4.0):
        if not self.annotations_provider:
            return None
        try:
            annots = self.annotations_provider(self.page_index) or ()
        except Exception:
            return None
        px, py = point
        matches = []
        for ann in annots:
            rect = ann.get("rect")
            if not rect or len(rect) != 4:
                continue
            x0, y0, x1, y1 = float(rect[0]) - pad, float(rect[1]) - pad, float(rect[2]) + pad, float(rect[3]) + pad
            if x0 <= px <= x1 and y0 <= py <= y1:
                matches.append(ann)
        if not matches:
            return None
        # Prioritize sticky notes (/Text) over wider highlight/markup boxes
        for ann in matches:
            if int(ann.get("type_id", -1)) == fitz.PDF_ANNOT_TEXT:
                return ann
        return matches[0]

    def _select(self):
        if self.start is None or self.end is None:
            self.selected.emit(self.page_index, '', None)
            self.update()
            return
        # A click positions the insertion point; dragging selects text.
        if abs(self.start[0] - self.end[0]) + abs(self.start[1] - self.end[1]) < 3 / self.zoom:
            self.selected.emit(self.page_index, '', None)
            self.update()
            return
        words = self.words_provider(self.page_index)
        text, rects, box = selected_word_range(words, self.start, self.end)
        self.selected.emit(self.page_index, text, (box, rects) if rects else None)
        self.update()

    def _fixed_select(self, mode, point):
        words = self.words_provider(self.page_index)
        selector = {
            'word': select_word_at,
            'line': select_line_at,
            'paragraph': select_paragraph_at,
        }.get(mode, select_line_at)
        text, rects, box = selector(words, point)
        self.start = self.end = point
        self._fixed_rects = rects
        self.selected.emit(self.page_index, text, (box, rects) if rects else None)
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.MiddleButton:
            self._middle_panning = True
            self._pan_last = event.globalPosition()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton:
            if self.interaction_mode == "hand":
                self._pan_last = event.globalPosition()
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
                event.accept()
                return
            point = self._pdf_point(event.position())
            if self.ink_draw_mode:
                self._active_ink_points = [point]
                self.update()
                event.accept()
                return
            if self.direct_textbox_mode:
                self.last_click = point
                self.textbox_place_requested.emit(self.page_index, point[0], point[1])
                event.accept()
                return
            field = self._form_field_at(point)
            if field is not None and not getattr(self, "_suppress_form_click", False):
                if field["type"] == fitz.PDF_WIDGET_TYPE_CHECKBOX:
                    self.form_checkbox_toggled.emit(self.page_index, field)
                else:
                    self.form_field_edit_requested.emit(self.page_index, field)
                event.accept()
                return
            if (self._double_point is not None and time.monotonic() < self._triple_deadline
                and abs(point[0] - self._double_point[0]) < 8 / self.zoom
                and abs(point[1] - self._double_point[1]) < 8 / self.zoom):
                self._double_point = None
                self._triple_deadline = 0
                self._fixed_select('paragraph', point)
                self.selection_finished.emit(self.page_index)
                event.accept()
                return
            self._double_point = None
            self._fixed_rects = []
            self.start = point
            self.end = point
            self.last_click = point
            if self._managed_selection:
                shift_held = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
                self.drag_started.emit(self.page_index, point[0], point[1], shift_held)
            else:
                self._select()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._middle_panning and (event.buttons() & Qt.MouseButton.MiddleButton) and self._pan_last is not None:
            delta = event.globalPosition() - self._pan_last
            self._pan_last = event.globalPosition()
            self.pan_requested.emit(int(round(delta.x())), int(round(delta.y())))
            event.accept()
            return
        if (event.buttons() & Qt.MouseButton.LeftButton):
            if self.interaction_mode == "hand" and self._pan_last is not None:
                delta = event.globalPosition() - self._pan_last
                self._pan_last = event.globalPosition()
                self.pan_requested.emit(int(round(delta.x())), int(round(delta.y())))
                event.accept()
                return
            if self.ink_draw_mode and self._active_ink_points:
                pt = self._pdf_point(event.position())
                lx, ly = self._active_ink_points[-1]
                if abs(pt[0] - lx) + abs(pt[1] - ly) >= 1.2:
                    self._active_ink_points.append(pt)
                    self.update()
                event.accept()
                return
            if self.start is not None:
                if self._fixed_rects:
                    event.accept()
                    return
                if self._managed_selection:
                    self.drag_moved.emit(self.page_index, event.globalPosition())
                    event.accept()
                    return
                self.end = self._pdf_point(event.position())
                self._select()
                event.accept()
                return
        elif self.interaction_mode == "select" and (self.annotations_provider is not None or self.links_provider is not None):
            pt = self._pdf_point(event.position())
            annot = self._annot_at(pt)
            if annot:
                self.setCursor(Qt.CursorShape.PointingHandCursor)
                xref = annot.get("xref")
                author = str(annot.get("author") or "").strip()
                content = str(annot.get("content") or "").strip()
                label = tr(str(annot.get("type_label") or "Yapışkan Not"))
                head = f"{label}" + (f" ({author})" if author else "")
                tip = f"{head}\n{content[:180]}" if content else head
                if xref != self._hovered_annot_xref:
                    self._hovered_annot_xref = xref
                    self.setToolTip(tip)
                if tip != self._hovered_link_hint:
                    self._hovered_link_hint = head
                    self.link_hovered.emit(head + (f": {content[:80]}" if content else ""))
            else:
                if self._hovered_annot_xref is not None:
                    self._hovered_annot_xref = None
                    self.setToolTip("")
                link = self._link_at(pt)
                if link:
                    self.setCursor(Qt.CursorShape.PointingHandCursor)
                    hint = str(link.get("uri") or (f"Sayfa {int(link['page']) + 1}" if link.get("page") is not None else "Bağlantı"))
                    if hint != self._hovered_link_hint:
                        self._hovered_link_hint = hint
                        self.link_hovered.emit(hint)
                else:
                    self.setCursor(Qt.CursorShape.IBeamCursor)
                    if self._hovered_link_hint:
                        self._hovered_link_hint = ""
                        self.link_hovered.emit("")
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.MiddleButton and self._middle_panning:
            self._middle_panning = False
            self._pan_last = None
            self.setCursor(
                Qt.CursorShape.OpenHandCursor if self.interaction_mode == "hand" else Qt.CursorShape.IBeamCursor
            )
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton:
            if self.interaction_mode == "hand":
                self._pan_last = None
                self.setCursor(Qt.CursorShape.OpenHandCursor)
                event.accept()
                return
            if self.ink_draw_mode and self._active_ink_points:
                pts = list(self._active_ink_points)
                self._active_ink_points = []
                if len(pts) == 1:
                    pts.append((pts[0][0] + 0.8, pts[0][1] + 0.8))
                self.ink_stroke_finished.emit(self.page_index, pts)
                self.update()
                event.accept()
                return
            if self.start is not None:
                if not self._fixed_rects:
                    if self._managed_selection:
                        self.drag_finished.emit(self.page_index, event.globalPosition())
                        event.accept()
                        return
                    self.end = self._pdf_point(event.position())
                    was_click = (abs(self.start[0] - self.end[0]) + abs(self.start[1] - self.end[1])) < 3 / self.zoom
                    self._select()
                    if was_click:
                        annot = self._annot_at(self.end)
                        if annot:
                            self.annot_clicked.emit(annot)
                        else:
                            link = self._link_at(self.end)
                            if link:
                                self.link_clicked.emit(link)
                    else:
                        self.selection_finished.emit(self.page_index)
                elif self._fixed_rects:
                    self.selection_finished.emit(self.page_index)
                event.accept()
                return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.interaction_mode != "hand":
            point = self._pdf_point(event.position())
            self._fixed_select('word', point)
            self._double_point = point
            self._triple_deadline = time.monotonic() + QApplication.doubleClickInterval() / 1000.0
            self.selection_finished.emit(self.page_index)
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setPen(Qt.PenStyle.NoPen)
        for x0, y0, x1, y1 in self.search_rects:
            painter.setBrush(QColor(255, 218, 72, 115))
            painter.drawRect(int(x0 * self.zoom), int(y0 * self.zoom), max(1, int((x1 - x0) * self.zoom)), max(1, int((y1 - y0) * self.zoom)))
        if self.current_search_rect is not None:
            x0, y0, x1, y1 = self.current_search_rect
            painter.setBrush(QColor(255, 143, 25, 165))
            painter.drawRect(int(x0 * self.zoom), int(y0 * self.zoom), max(1, int((x1 - x0) * self.zoom)), max(1, int((y1 - y0) * self.zoom)))
        rects = self._external_rects or self._fixed_rects
        if not rects and not self._managed_selection and self.start is not None and self.end is not None and abs(self.start[0] - self.end[0]) + abs(self.start[1] - self.end[1]) >= 3 / self.zoom:
            _, rects, _ = selected_word_range(self.words_provider(self.page_index), self.start, self.end)
        if rects:
            sel_fill, sel_border = selection_palette(self.appearance)
            painter.setBrush(sel_fill)
            painter.setPen(QPen(sel_border, 1.0))
            for x0, y0, x1, y1 in rects:
                painter.drawRect(int(x0 * self.zoom), int(y0 * self.zoom), max(1, int((x1 - x0) * self.zoom)), max(1, int((y1 - y0) * self.zoom)))
            painter.setPen(Qt.PenStyle.NoPen)
        if self.speech_rects:
            painter.setBrush(QColor(16, 185, 129, 85))
            painter.setPen(QPen(QColor(5, 150, 105, 190), 1.5))
            for x0, y0, x1, y1 in self.speech_rects:
                painter.drawRect(int(x0 * self.zoom) - 2, int(y0 * self.zoom) - 1, max(1, int((x1 - x0) * self.zoom)) + 4, max(1, int((y1 - y0) * self.zoom)) + 2)
        if self.pending_highlights:
            painter.setPen(Qt.PenStyle.NoPen)
            for item in self.pending_highlights:
                x0, y0, x1, y1 = item["rect"]
                rgb = item.get("rgb", (1.0, 0.92, 0.25))
                painter.setBrush(QColor(int(rgb[0] * 255), int(rgb[1] * 255), int(rgb[2] * 255), 118))
                painter.drawRect(
                    int(x0 * self.zoom),
                    int(y0 * self.zoom),
                    max(1, int((x1 - x0) * self.zoom)),
                    max(1, int((y1 - y0) * self.zoom)),
                )
        if self.form_fields_provider:
            fields = self.form_fields_provider(self.page_index)
            for field in fields:
                xref = int(field["xref"])
                x0, y0, x1, y1 = field["rect"]
                rx, ry = int(x0 * self.zoom), int(y0 * self.zoom)
                rw = max(2, int((x1 - x0) * self.zoom))
                rh = max(2, int((y1 - y0) * self.zoom))
                edited = xref in self.pending_form_values
                if edited:
                    painter.setBrush(QColor(219, 234, 254, 155))
                    painter.setPen(QPen(QColor(37, 99, 235, 225), 1.5))
                else:
                    painter.setBrush(QColor(59, 130, 246, 20))
                    painter.setPen(QPen(QColor(59, 130, 246, 115), 1.0, Qt.PenStyle.DashLine))
                painter.drawRect(rx, ry, rw, rh)
                if edited:
                    val = self.pending_form_values[xref]
                    if field["type"] == fitz.PDF_WIDGET_TYPE_CHECKBOX:
                        if bool(val):
                            painter.setPen(QPen(QColor(29, 78, 216), 2.0))
                            painter.drawLine(rx + 2, ry + rh // 2, rx + rw // 2 - 1, ry + rh - 3)
                            painter.drawLine(rx + rw // 2 - 1, ry + rh - 3, rx + rw - 2, ry + 3)
                    else:
                        painter.setPen(QColor(15, 23, 42))
                        painter.drawText(QRect(rx + 2, ry, max(1, rw - 4), rh), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, str(val))
            painter.setPen(Qt.PenStyle.NoPen)
        if self.redaction_marks:
            if self.redaction_preview_mode:
                painter.setBrush(QColor(15, 23, 42, 248))
                painter.setPen(QPen(QColor(220, 38, 38, 220), 1.0))
            else:
                painter.setBrush(QColor(220, 38, 38, 55))
                painter.setPen(QPen(QColor(220, 38, 38, 220), 1.5, Qt.PenStyle.DashLine))
            for x0, y0, x1, y1 in self.redaction_marks:
                painter.drawRect(
                    int(x0 * self.zoom),
                    int(y0 * self.zoom),
                    max(1, int((x1 - x0) * self.zoom)),
                    max(1, int((y1 - y0) * self.zoom)),
                )
        if self.active_annot_rect is not None:
            x0, y0, x1, y1 = self.active_annot_rect
            painter.setBrush(QColor(251, 191, 36, 55))
            painter.setPen(QPen(QColor(217, 119, 6, 235), 2.5))
            painter.drawRect(
                int(x0 * self.zoom) - 3,
                int(y0 * self.zoom) - 3,
                max(6, int((x1 - x0) * self.zoom)) + 6,
                max(6, int((y1 - y0) * self.zoom)) + 6,
            )
        if self.pending_ink_strokes or self._active_ink_points:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            for stroke in self.pending_ink_strokes:
                pts = stroke.get("points") or ()
                if len(pts) < 2:
                    continue
                rgb = stroke.get("rgb", (0.86, 0.15, 0.15))
                w = max(1.0, float(stroke.get("width", 2.5)) * self.zoom)
                pen = QPen(QColor(int(rgb[0] * 255), int(rgb[1] * 255), int(rgb[2] * 255), 235), w)
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
                painter.setPen(pen)
                path = QPainterPath()
                path.moveTo(pts[0][0] * self.zoom, pts[0][1] * self.zoom)
                for px, py in pts[1:]:
                    path.lineTo(px * self.zoom, py * self.zoom)
                painter.drawPath(path)
            if len(self._active_ink_points) >= 2:
                rgb = self.ink_color_rgb
                w = max(1.0, float(self.ink_width) * self.zoom)
                pen = QPen(QColor(int(rgb[0] * 255), int(rgb[1] * 255), int(rgb[2] * 255), 220), w)
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
                painter.setPen(pen)
                path = QPainterPath()
                path.moveTo(self._active_ink_points[0][0] * self.zoom, self._active_ink_points[0][1] * self.zoom)
                for px, py in self._active_ink_points[1:]:
                    path.lineTo(px * self.zoom, py * self.zoom)
                painter.drawPath(path)
        painter.end()

    def _context_menu(self):
        menu = QMenu(self)
        has_sel = bool(self._selection_available())

        def _add(target_menu, title, key, icon_key=None):
            act = target_menu.addAction(command_icon(icon_key or key), tr(title))
            act.triggered.connect(
                lambda checked=False, k=key: self.context_action.emit(k, self.page_index, *self.last_click)
            )
            return act

        if has_sel:
            for title, key in (
                ('Kopyala', 'copy'),
                ('Metni vurgula', 'highlight'),
                ('Metne not ekle…', 'comment'),
                ('Seçili metni çevir…', 'translate'),
                ('Metni düzenle…', 'edit'),
                ('Buradan sesli oku', 'read_from_here'),
                ('Kalıcı karart…', 'redact'),
            ):
                _add(menu, title, key)
            menu.addSeparator()
            more_sel = menu.addMenu(command_icon('sparkles'), tr('Diğer seçim araçları'))
            for title, key in (
                ('Biçimlendirmeyle birlikte kopyala', 'copy_rich'),
                ('Alıntı olarak kopyala (APA 7)', 'quote'),
                ('Kaynakça ve Alıntı (APA 7 / BibTeX / RIS)…', 'citation'),
                ('Seçimi dışa aktar…', 'export_selection'),
                ('---', ''),
                ('Metnin üstünü çiz', 'strikeout'),
                ('Metni değiştirmek için not ekle…', 'replacement_note'),
                ('Bağlantı oluştur…', 'link'),
                ('Bu bloğu düzenle…', 'edit_block'),
                ('---', ''),
                ('Akıllı düzeltme öner…', 'smart_fix'),
                ('Türkçe yazımı kontrol et…', 'spellcheck'),
                ('DOI / kaynak kontrolü…', 'source_check'),
                ('---', ''),
                ('Seçili metni sil', 'delete'),
            ):
                if title == '---':
                    more_sel.addSeparator()
                else:
                    _add(more_sel, title, key)
            menu.addSeparator()
            _add(menu, 'Yer imi ekle…', 'bookmark')
            _add(menu, 'Panodaki metni ekle', 'paste')
        else:
            _add(menu, 'Buradan sesli oku', 'read_from_here')
            _add(menu, 'Bu bloğu düzenle…', 'edit_block')
            _add(menu, 'Buraya doğrudan yaz', 'direct_text_box_here', 'text_block')
            _add(menu, 'Metin kutusu ekle…', 'add_text_box_here', 'text_box')
            _add(menu, 'Yapışkan not ekle…', 'add_note_here', 'note')
            _add(menu, 'Panodaki metni ekle', 'paste')
            _add(menu, 'Yer imi ekle…', 'bookmark')
            menu.addSeparator()
            _add(menu, 'Bu sayfayı 90° sağa döndür', 'rotate_page_cw', 'rotate_cw')
            _add(menu, 'Sayfadaki tüm metni seç', 'select_all_page', 'select_all')
            _add(menu, 'Kaynakça ve Alıntı (APA 7 / BibTeX / RIS)…', 'citation')

        menu.addSeparator()
        smart_col_act = menu.addAction(command_icon('text'), tr('Sütun düzenine göre metin seç'))
        smart_col_act.setCheckable(True)
        smart_col_act.setChecked(bool(self.smart_column_selection))
        smart_col_act.triggered.connect(
            lambda checked=False: self.context_action.emit('toggle_smart_columns', self.page_index, *self.last_click)
        )
        return menu

    def contextMenuEvent(self, event):
        self.last_click = self._pdf_point(event.pos())
        self._context_menu().exec(event.globalPos())

    def _selection_available(self):
        if self._external_rects or self._fixed_rects:
            return True
        if callable(self._has_document_selection) and self._has_document_selection():
            return True
        if self.start is None or self.end is None:
            return False
        if abs(self.start[0] - self.end[0]) + abs(self.start[1] - self.end[1]) < 3 / self.zoom:
            return False
        text, rects, _ = selected_word_range(self.words_provider(self.page_index), self.start, self.end)
        return bool(text and rects)


class DocumentTab(QWidget):
    """Continuous scrolling document with 4-tab Quantoria Studio sidebar, virtual lazy rendering, and facing mode."""
    word_double_clicked = Signal(int, float, float)
    active_page_changed = Signal(int)
    text_selected = Signal(int, object, object)
    copy_requested = Signal()
    edit_requested = Signal()
    remove_requested = Signal()
    paste_requested = Signal(int, float, float)
    context_requested = Signal(str, int, float, float)
    zoom_changed = Signal(float)

    bookmarks_edit_requested = Signal()
    thumb_action_requested = Signal(str, int, object)
    annotation_edit_requested = Signal(int, int, str)
    annotation_update_requested = Signal(int, int, str)
    annotation_delete_requested = Signal(int, int)
    annotation_reply_requested = Signal(int, int, str)
    annotation_status_requested = Signal(int, int, str)
    annotations_merge_requested = Signal()
    annotations_export_requested = Signal()
    attachment_add_requested = Signal()
    attachment_extract_requested = Signal(str)
    attachment_delete_requested = Signal(str)
    external_link_requested = Signal(str)
    link_hovered = Signal(str)
    redaction_apply_requested = Signal()
    redaction_marks_changed = Signal(int)
    highlighter_save_requested = Signal()
    ocr_requested = Signal()
    direct_textbox_committed = Signal(int, tuple, str, int, tuple)
    inline_form_save_requested = Signal()
    ink_save_requested = Signal()
    dirty_changed = Signal(bool)
    search_result_selected = Signal(int)

    def __init__(self, path: str, password: str | None = None, parent=None, preferences=None):
        super().__init__(parent)
        self.owner = parent
        self.setLayoutDirection(Qt.LeftToRight)
        self.path = str(Path(path).resolve())
        self.password = password
        self.pdf = pdfium.PdfDocument(self.path, password=password)
        self.pdf.init_forms(config=pdfium.raw.FPDF_FORMFILLINFO(version=2, xfa_disabled=True))
        if not len(self.pdf):
            raise ValueError('Belge boş.')
        self.index = 0
        self.preferences = preferences or Preferences()
        self.zoom = float(self.preferences.default_zoom) / 100 if self.preferences.default_zoom.isdigit() else 1.15
        self._words_cache = OrderedDict()
        self._links_cache = OrderedDict()
        self._pixmap_cache: OrderedDict[tuple[int, tuple], QPixmap] = OrderedDict()
        self._MAX_PIXMAP_CACHE = 24
        self._annotations_by_page: dict[int, list[dict]] = {}
        self.opened_stat: tuple[int, int] | None = None
        self.opened_digest: str = ""
        self.refresh_opened_fingerprint()
        self.interaction_mode = "select"
        self.facing_mode = False
        self.smart_column_selection = bool(getattr(self.preferences, "smart_column_selection", True))
        self.selection = None
        self.selection_pages = {}
        self._selection_is_full_page = False
        self.pending_redactions = {}
        self.redaction_preview_mode = False
        self.highlighter_mode = False
        self.highlighter_color = "yellow"
        self.pending_highlights: dict[int, list[dict]] = {}
        self._highlight_history: list[list[tuple[int, dict]]] = []
        self.direct_textbox_mode = False
        self._active_textbox_overlay: InlineTextBoxOverlay | None = None
        self._form_fields_cache: dict[int, list[dict]] = {}
        self.pending_form_updates: dict[tuple[int, int], dict] = {}
        self._active_form_editor = None
        self._active_form_meta: tuple[int, dict] | None = None
        self.ink_draw_mode = False
        self.ink_color = "red"
        self.ink_width = 2.5
        self.pending_ink: dict[int, list[dict]] = {}
        self._ink_history: list[tuple[int, dict]] = []
        self._dirty_reasons: set[str] = set()
        self._last_dirty_state = False
        self.signed_status: dict = {"is_signed": False}
        self._selection_anchor = None
        self._selection_end_page = None
        self._drag_active = False
        self._drag_last_global = None
        self._drag_was_shift = False
        self._drag_scroll_dx = 0
        self._drag_scroll_dy = 0
        self.matches = []
        self.match_index = -1
        self.search_term = ''
        self._updating = False

        # 4-tab Quantoria Studio Sidebar
        self.sidebar = QTabWidget()
        self.sidebar.setAccessibleName(tr("Belge yan paneli"))
        self.sidebar.setMinimumWidth(165)
        self.sidebar.setMaximumWidth(285)
        self.sidebar.setIconSize(QSize(15, 15))
        self.sidebar.setTabPosition(QTabWidget.TabPosition.North)

        # Tab 0: Sayfalar (preserve self.thumbs attribute name for backwards compatibility)
        pages_w = QWidget()
        pages_l = QVBoxLayout(pages_w)
        pages_l.setContentsMargins(4, 4, 4, 4)
        pages_l.setSpacing(4)
        pages_btns = QHBoxLayout()
        pages_btns.setContentsMargins(0, 0, 0, 0)
        pages_btns.setSpacing(4)
        self.thumbs_save_btn = QPushButton("Kaydet")
        self.thumbs_save_btn.setObjectName("secondary")
        self.thumbs_save_btn.setIcon(command_icon("save"))
        self.thumbs_save_btn.setToolTip(tr("Sayfaları kaydet (sürüklenen sırayı kaydet veya farklı kaydet)"))
        self.thumbs_save_btn.clicked.connect(self._emit_thumb_save)
        pages_btns.addWidget(self.thumbs_save_btn)
        pages_l.addLayout(pages_btns)

        self.thumb_status_label = QLabel("")
        self.thumb_status_label.setObjectName("navMuted")
        self.thumb_status_label.setStyleSheet("font-size: 11px; color: #64748b; padding: 1px 2px;")
        self.thumb_status_label.hide()
        pages_l.addWidget(self.thumb_status_label)

        self._thumbs_loaded: set[int] = set()
        self._thumb_lock = threading.Lock()
        self._thumb_stop = threading.Event()
        self._thumb_priority: deque[int] = deque()
        self._thumb_ready_queue: deque[tuple[int, QImage]] = deque()
        self._thumb_thread: threading.Thread | None = None
        self._thumb_worker_done = False
        self._thumb_drain_timer = QTimer(self)
        self._thumb_drain_timer.setInterval(16)
        self._thumb_drain_timer.timeout.connect(self._drain_ready_thumbs)

        self.thumbs = QListWidget()
        self.thumbs.setAccessibleName(tr("Sayfa küçük resimleri"))
        self.thumbs.setIconSize(QSize(90, 124))
        self.thumbs.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.thumbs.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.thumbs.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.thumbs.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.thumbs.customContextMenuRequested.connect(self._on_thumb_context_menu)
        self.thumbs.model().rowsMoved.connect(self._on_thumbs_reordered)
        self.thumbs.currentRowChanged.connect(self.goto_row)
        self.thumbs.verticalScrollBar().valueChanged.connect(self._prioritize_visible_thumbs)
        pages_l.addWidget(self.thumbs, 1)
        self.sidebar.addTab(pages_w, command_icon("pages"), "Sayfalar")

        # Tab 1: Yer İmleri
        bm_w = QWidget()
        bm_l = QVBoxLayout(bm_w)
        bm_l.setContentsMargins(4, 4, 4, 4)
        bm_l.setSpacing(4)
        bm_btn = QPushButton("Düzenle…")
        bm_btn.setObjectName("secondary")
        bm_btn.clicked.connect(self.bookmarks_edit_requested.emit)
        bm_l.addWidget(bm_btn)
        self.bookmarks_tree = QTreeWidget()
        self.bookmarks_tree.setAccessibleName(tr("Yer İmleri"))
        self.bookmarks_tree.setHeaderHidden(True)
        self.bookmarks_tree.itemClicked.connect(self._on_bookmark_clicked)
        bm_l.addWidget(self.bookmarks_tree, 1)
        self.sidebar.addTab(bm_w, command_icon("bookmark"), "Yer İmleri")

        # Tab 2: Yorumlar
        cm_w = QWidget()
        cm_l = QVBoxLayout(cm_w)
        cm_l.setContentsMargins(4, 4, 4, 4)
        cm_l.setSpacing(4)
        cm_btns = QHBoxLayout()
        cm_edit = QPushButton("Düzenle")
        cm_edit.setObjectName("secondary")
        cm_edit.clicked.connect(self._emit_edit_comment)
        cm_del = QPushButton("Sil")
        cm_del.setObjectName("secondary")
        cm_del.clicked.connect(self._emit_delete_comment)
        cm_exp = QPushButton("Dışa Aktar")
        cm_exp.setObjectName("secondary")
        cm_exp.clicked.connect(self.annotations_export_requested.emit)
        cm_merge = QPushButton(tr("Birleştir…"))
        cm_merge.setObjectName("secondary")
        cm_merge.clicked.connect(self.annotations_merge_requested.emit)
        cm_btns.addWidget(cm_edit)
        cm_btns.addWidget(cm_del)
        cm_btns.addWidget(cm_merge)
        cm_btns.addWidget(cm_exp)
        cm_l.addLayout(cm_btns)
        self.comments_list = QListWidget()
        self.comments_list.setAccessibleName(tr("Yorumlar ve notlar"))
        self.comments_list.setProperty("interfaceUserItems", True)
        self.comments_list.setWordWrap(True)
        self.comments_list.itemClicked.connect(self._on_comment_clicked)
        self.comments_list.itemDoubleClicked.connect(self._on_comment_double_clicked)
        self.comments_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.comments_list.customContextMenuRequested.connect(self._on_comment_context_menu)
        cm_l.addWidget(self.comments_list, 1)
        self.sidebar.addTab(cm_w, command_icon("note"), "Yorumlar")

        # Tab 3: Ekler
        at_w = QWidget()
        at_l = QVBoxLayout(at_w)
        at_l.setContentsMargins(4, 4, 4, 4)
        at_l.setSpacing(4)
        at_btns = QHBoxLayout()
        at_add = QPushButton("Dosya Ekle")
        at_add.setObjectName("secondary")
        at_add.clicked.connect(self.attachment_add_requested.emit)
        at_save = QPushButton("Kaydet")
        at_save.setObjectName("secondary")
        at_save.clicked.connect(self._emit_extract_attachment)
        at_del = QPushButton("Sil")
        at_del.setObjectName("secondary")
        at_del.clicked.connect(self._emit_delete_attachment)
        at_btns.addWidget(at_add)
        at_btns.addWidget(at_save)
        at_btns.addWidget(at_del)
        at_l.addLayout(at_btns)
        self.attachments_list = QListWidget()
        self.attachments_list.setAccessibleName(tr("Ekler"))
        self.attachments_list.setProperty("interfaceUserItems", True)
        self.attachments_list.setWordWrap(True)
        at_l.addWidget(self.attachments_list, 1)
        self.sidebar.addTab(at_w, command_icon("paperclip"), "Ekler")

        self.scroll = PdfScrollArea()
        self.scroll.setAccessibleName(tr("PDF belge görünümü"))
        self.scroll.zoom_requested.connect(self._wheel_zoom)
        self.scroll.setWidgetResizable(True)
        self.scroll.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        self.scroll.setStyleSheet('QScrollArea {background:#e5ebf3; border:0;}')
        self.stack = QWidget()
        self.stack.setStyleSheet('background:#e5ebf3;')
        self.pages_layout = QGridLayout(self.stack)
        self.pages_layout.setContentsMargins(22, 20, 22, 25)
        self.pages_layout.setSpacing(19)
        self.pages_layout.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        self.page_labels = []
        self.page_sizes = []
        self.scroll.setWidget(self.stack)
        self.scroll.verticalScrollBar().valueChanged.connect(self._schedule_visible)
        self.floating_bar = FloatingSelectionBar(self.scroll.viewport())
        self.floating_bar.action_triggered.connect(self._on_floating_action)
        self.translation_popover = TranslationPopover(self.scroll.viewport())
        self.scroll.verticalScrollBar().valueChanged.connect(self.hide_floating_bar)
        self.scroll.horizontalScrollBar().valueChanged.connect(self.hide_floating_bar)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(60)
        self._timer.timeout.connect(self._render_visible)
        self._drag_scroll_timer = QTimer(self)
        self._drag_scroll_timer.setInterval(30)
        self._drag_scroll_timer.timeout.connect(self._on_drag_auto_scroll)

        self.form_capabilities = None
        self.signed_banner = QFrame()
        self.signed_banner.setObjectName("signedStatusBanner")
        sb_lay = QHBoxLayout(self.signed_banner)
        sb_lay.setContentsMargins(12, 6, 12, 6)
        sb_lay.setSpacing(8)
        self.signed_banner_label = QLabel()
        self.signed_banner_label.setWordWrap(True)
        sb_lay.addWidget(self.signed_banner_label, 1)
        self.signed_banner.hide()

        self.form_limit_bar = QFrame()
        self.form_limit_bar.setObjectName("formLimitBar")
        self.form_limit_bar.setStyleSheet(
            "QFrame#formLimitBar { background: #fffbeb; border-bottom: 1px solid #fcd34d; }"
            "QFrame#formLimitBar QLabel { color: #92400e; font-weight: 500; }"
        )
        flb_lay = QHBoxLayout(self.form_limit_bar)
        flb_lay.setContentsMargins(12, 6, 12, 6)
        flb_lay.setSpacing(8)
        self.form_limit_bar_label = QLabel()
        self.form_limit_bar_label.setWordWrap(True)
        flb_lay.addWidget(self.form_limit_bar_label, 1)
        flb_close = QPushButton(tr("Kapat"))
        flb_close.setObjectName("secondary")
        flb_close.clicked.connect(self.form_limit_bar.hide)
        flb_lay.addWidget(flb_close)
        self.form_limit_bar.hide()

        self.redaction_bar = QFrame()
        self.redaction_bar.setObjectName("redactionStagingBar")
        self.redaction_bar.setStyleSheet(
            "QFrame#redactionStagingBar { background: #fef2f2; border-bottom: 1px solid #fecaca; }"
            "QFrame#redactionStagingBar QLabel { color: #991b1b; font-weight: 600; }"
        )
        rb_lay = QHBoxLayout(self.redaction_bar)
        rb_lay.setContentsMargins(12, 6, 12, 6)
        rb_lay.setSpacing(8)
        self.redaction_bar_label = QLabel()
        rb_lay.addWidget(self.redaction_bar_label, 1)
        self.redaction_preview_btn = QPushButton(tr("Önizle"))
        self.redaction_preview_btn.setObjectName("secondary")
        self.redaction_preview_btn.setCheckable(True)
        self.redaction_preview_btn.toggled.connect(self.set_redaction_preview)
        rb_lay.addWidget(self.redaction_preview_btn)
        self.redaction_apply_btn = QPushButton(tr("Uygula…"))
        self.redaction_apply_btn.clicked.connect(self.redaction_apply_requested.emit)
        rb_lay.addWidget(self.redaction_apply_btn)
        self.redaction_clear_btn = QPushButton(tr("Temizle"))
        self.redaction_clear_btn.setObjectName("secondary")
        self.redaction_clear_btn.clicked.connect(lambda: self.clear_redaction_marks())
        rb_lay.addWidget(self.redaction_clear_btn)
        self.redaction_bar.hide()

        self.ocr_banner = QFrame()
        self.ocr_banner.setObjectName("ocrHintBanner")
        ocr_lay = QHBoxLayout(self.ocr_banner)
        ocr_lay.setContentsMargins(12, 6, 12, 6)
        ocr_lay.setSpacing(8)
        self.ocr_banner_label = QLabel(tr("Bu belge taranmış görünüyor (aranabilir metin katmanı yok)."))
        self.ocr_banner_label.setWordWrap(True)
        ocr_lay.addWidget(self.ocr_banner_label, 1)
        self.ocr_start_btn = QPushButton(tr("OCR Başlat"))
        self.ocr_start_btn.clicked.connect(self.ocr_requested.emit)
        ocr_lay.addWidget(self.ocr_start_btn)
        ocr_close_btn = QPushButton(tr("Kapat"))
        ocr_close_btn.setObjectName("secondary")
        ocr_close_btn.clicked.connect(self.ocr_banner.hide)
        ocr_lay.addWidget(ocr_close_btn)
        self.ocr_banner.hide()

        self.highlighter_bar = QFrame()
        self.highlighter_bar.setObjectName("highlighterBar")
        hl_lay = QHBoxLayout(self.highlighter_bar)
        hl_lay.setContentsMargins(12, 5, 12, 5)
        hl_lay.setSpacing(6)
        self.highlighter_bar_label = QLabel(tr("Vurgulayıcı etkin"))
        hl_lay.addWidget(self.highlighter_bar_label)
        self._highlight_swatch_btns: dict[str, QToolButton] = {}
        for key, label, hx in (
            ("yellow", "Sarı", "#fde047"),
            ("green", "Yeşil", "#86efac"),
            ("pink", "Pembe", "#f9a8d4"),
            ("blue", "Mavi", "#93c5fd"),
        ):
            btn = QToolButton()
            btn.setObjectName("swatchBtn")
            btn.setCheckable(True)
            btn.setChecked(key == self.highlighter_color)
            btn.setText(tr(label))
            btn.setStyleSheet(f"QToolButton#swatchBtn {{ background: {hx}; }}")
            btn.clicked.connect(lambda _c=False, k=key: self.set_highlighter_color(k))
            self._highlight_swatch_btns[key] = btn
            hl_lay.addWidget(btn)
        hl_lay.addStretch(1)
        self.hl_undo_btn = QPushButton(tr("Geri al"))
        self.hl_undo_btn.setObjectName("secondary")
        self.hl_undo_btn.clicked.connect(self.undo_last_staged_highlight)
        hl_lay.addWidget(self.hl_undo_btn)
        self.hl_save_btn = QPushButton(tr("Kaydet"))
        self.hl_save_btn.clicked.connect(self.highlighter_save_requested.emit)
        hl_lay.addWidget(self.hl_save_btn)
        self.hl_clear_btn = QPushButton(tr("Temizle"))
        self.hl_clear_btn.setObjectName("secondary")
        self.hl_clear_btn.clicked.connect(self.clear_staged_highlights)
        hl_lay.addWidget(self.hl_clear_btn)
        self.hl_close_btn = QPushButton(tr("Kapat"))
        self.hl_close_btn.setObjectName("secondary")
        self.hl_close_btn.clicked.connect(lambda: self.set_highlighter_mode(False))
        hl_lay.addWidget(self.hl_close_btn)
        self.highlighter_bar.hide()

        self.form_edit_bar = QFrame()
        self.form_edit_bar.setObjectName("formEditBar")
        fb_lay = QHBoxLayout(self.form_edit_bar)
        fb_lay.setContentsMargins(12, 5, 12, 5)
        fb_lay.setSpacing(8)
        self.form_edit_bar_label = QLabel(tr("Form düzenlendi"))
        fb_lay.addWidget(self.form_edit_bar_label, 1)
        self.form_save_btn = QPushButton(tr("Formu Kaydet"))
        self.form_save_btn.clicked.connect(self.inline_form_save_requested.emit)
        fb_lay.addWidget(self.form_save_btn)
        self.form_clear_btn = QPushButton(tr("Vazgeç"))
        self.form_clear_btn.setObjectName("secondary")
        self.form_clear_btn.clicked.connect(self.clear_pending_form_updates)
        fb_lay.addWidget(self.form_clear_btn)
        self.form_edit_bar.hide()

        self.ink_bar = QFrame()
        self.ink_bar.setObjectName("inkDrawBar")
        ink_lay = QHBoxLayout(self.ink_bar)
        ink_lay.setContentsMargins(12, 5, 12, 5)
        ink_lay.setSpacing(6)
        self.ink_bar_label = QLabel(tr("Serbest çizim kalemi"))
        ink_lay.addWidget(self.ink_bar_label)
        self._ink_swatch_btns: dict[str, QToolButton] = {}
        for key, label, hx in (
            ("red", "Kırmızı", "#f87171"),
            ("blue", "Mavi", "#60a5fa"),
            ("black", "Siyah", "#94a3b8"),
            ("green", "Yeşil", "#4ade80"),
        ):
            btn = QToolButton()
            btn.setObjectName("swatchBtn")
            btn.setCheckable(True)
            btn.setChecked(key == self.ink_color)
            btn.setText(tr(label))
            btn.setStyleSheet(f"QToolButton#swatchBtn {{ background: {hx}; }}")
            btn.clicked.connect(lambda _c=False, k=key: self.set_ink_color(k))
            self._ink_swatch_btns[key] = btn
            ink_lay.addWidget(btn)
        self.ink_width_combo = QComboBox()
        for lbl, val in (("1.5 pt", 1.5), ("2.5 pt", 2.5), ("4.5 pt", 4.5)):
            self.ink_width_combo.addItem(lbl, val)
        self.ink_width_combo.setCurrentIndex(1)
        self.ink_width_combo.currentIndexChanged.connect(
            lambda _i: self.set_ink_width(float(self.ink_width_combo.currentData() or 2.5))
        )
        ink_lay.addWidget(self.ink_width_combo)
        ink_lay.addStretch(1)
        self.ink_undo_btn = QPushButton(tr("Geri al"))
        self.ink_undo_btn.setObjectName("secondary")
        self.ink_undo_btn.clicked.connect(self.undo_last_ink_stroke)
        ink_lay.addWidget(self.ink_undo_btn)
        self.ink_save_btn = QPushButton(tr("Kaydet"))
        self.ink_save_btn.clicked.connect(self.ink_save_requested.emit)
        ink_lay.addWidget(self.ink_save_btn)
        self.ink_clear_btn = QPushButton(tr("Temizle"))
        self.ink_clear_btn.setObjectName("secondary")
        self.ink_clear_btn.clicked.connect(self.clear_staged_ink)
        ink_lay.addWidget(self.ink_clear_btn)
        ink_close_btn = QPushButton(tr("Kapat"))
        ink_close_btn.setObjectName("secondary")
        ink_close_btn.clicked.connect(lambda: self.set_ink_draw_mode(False))
        ink_lay.addWidget(ink_close_btn)
        self.ink_bar.hide()

        self.search_results_panel = QFrame()
        self.search_results_panel.setObjectName("searchResultsPanel")
        self.search_results_panel.setMinimumWidth(220)
        self.search_results_panel.setMaximumWidth(320)
        sr_lay = QVBoxLayout(self.search_results_panel)
        sr_lay.setContentsMargins(8, 8, 8, 8)
        sr_lay.setSpacing(6)
        sr_hdr = QHBoxLayout()
        sr_hdr.setContentsMargins(0, 0, 0, 0)
        self.search_results_title = QLabel(tr("Arama sonuçları"))
        self.search_results_title.setObjectName("searchResultsTitle")
        sr_hdr.addWidget(self.search_results_title, 1)
        sr_close = QPushButton(tr("Kapat"))
        sr_close.setObjectName("secondary")
        sr_close.setStyleSheet("padding: 3px 8px; font-size: 11px;")
        sr_close.clicked.connect(self.search_results_panel.hide)
        sr_hdr.addWidget(sr_close)
        sr_lay.addLayout(sr_hdr)
        self.search_results_list = QListWidget()
        self.search_results_list.setObjectName("searchResultsList")
        self.search_results_list.setAccessibleName(tr("Arama sonuçları"))
        self.search_results_list.setProperty("interfaceUserItems", True)
        self.search_results_list.setWordWrap(True)
        self.search_results_list.itemClicked.connect(self._on_search_result_activated)
        self.search_results_list.itemActivated.connect(self._on_search_result_activated)
        sr_lay.addWidget(self.search_results_list, 1)
        self.search_results_panel.hide()

        self.splitter = QSplitter()
        self.splitter.addWidget(self.sidebar)
        self.splitter.addWidget(self.scroll)
        self.splitter.addWidget(self.search_results_panel)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setCollapsible(2, True)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self.signed_banner)
        lay.addWidget(self.ocr_banner)
        lay.addWidget(self.form_limit_bar)
        lay.addWidget(self.highlighter_bar)
        lay.addWidget(self.ink_bar)
        lay.addWidget(self.form_edit_bar)
        lay.addWidget(self.redaction_bar)
        lay.addWidget(self.splitter, 1)

        self._make_thumbs()
        self._create_pages()
        self.refresh_sidebar_panels()
        self._check_complex_form_limits()
        self._check_signed_status()
        self._check_scanned_status()
        self.set_dark_mode(bool(getattr(parent, "dark_mode", False)))
        QTimer.singleShot(0, self._render_visible)

    def set_dark_mode(self, enabled: bool):
        """Synchronize PDF canvas viewport background with the active app theme."""
        bg = "#0b1220" if enabled else "#e5ebf3"
        self.scroll.setStyleSheet(f"QScrollArea {{background:{bg}; border:0;}}")
        self.stack.setStyleSheet(f"background:{bg};")

    def _on_search_result_activated(self, item):
        if item is None:
            return
        idx = item.data(Qt.ItemDataRole.UserRole)
        if idx is not None:
            self.search_result_selected.emit(int(idx))

    def update_search_results_panel(self, term: str, matches: list, snippets: list[str] | None = None):
        """Populate and toggle the contextual search drawer without altering sidebar tabs."""
        self.search_results_list.blockSignals(True)
        self.search_results_list.clear()
        clean_term = (term or "").strip()
        if not clean_term or not matches:
            self.search_results_title.setText(tr("Arama sonuçları"))
            self.search_results_list.blockSignals(False)
            self.search_results_panel.hide()
            return
        snips = snippets if snippets is not None else []
        for idx, (page_num, _rect) in enumerate(matches):
            excerpt = str(snips[idx]).strip() if idx < len(snips) and snips[idx] else clean_term
            row_text = f"{tr('Sayfa')} {page_num + 1} — {excerpt}"
            it = QListWidgetItem(row_text)
            it.setData(Qt.ItemDataRole.UserRole, idx)
            it.setToolTip(row_text)
            self.search_results_list.addItem(it)
        self.search_results_title.setText(f"{tr('Arama sonuçları')} ({len(matches)})")
        if 0 <= self.match_index < len(matches):
            self.search_results_list.setCurrentRow(self.match_index)
        self.search_results_list.blockSignals(False)
        self.search_results_panel.show()

    def _check_signed_status(self):
        try:
            from certificate_tools import inspect_signed_status
            st = inspect_signed_status(self.path, self.password)
            self.signed_status = st
            if not st.get("is_signed"):
                self.signed_banner.hide()
                return
            invalid = (not st.get("all_intact", True)) or bool(st.get("any_modified", False))
            if invalid:
                self.signed_banner.setStyleSheet(
                    "QFrame#signedStatusBanner { background: #fef2f2; border-bottom: 1px solid #fecaca; }"
                    "QFrame#signedStatusBanner QLabel { color: #991b1b; font-weight: 600; }"
                )
            else:
                self.signed_banner.setStyleSheet(
                    "QFrame#signedStatusBanner { background: #eff6ff; border-bottom: 1px solid #bfdbfe; }"
                    "QFrame#signedStatusBanner QLabel { color: #1e3a8a; font-weight: 500; }"
                )
            self.signed_banner_label.setText(tr(st.get("summary") or "Dijital imza mevcut"))
            self.signed_banner.show()
        except Exception:
            self.signed_banner.hide()

    def mark_dirty(self, reason: str):
        if reason:
            self._dirty_reasons.add(str(reason))
        self._emit_dirty_if_changed()

    def clear_dirty(self, reason: str | None = None):
        if reason is None:
            self._dirty_reasons.clear()
        else:
            self._dirty_reasons.discard(str(reason))
        self._emit_dirty_if_changed()

    def _check_scanned_status(self):
        """Show a non-blocking banner if sampled leading pages have images and no text layer."""
        try:
            import fitz
            with fitz.open(self.path) as doc:
                if doc.needs_pass and not doc.authenticate(self.password or ""):
                    self.ocr_banner.hide()
                    return
                sample_count = min(3, len(doc))
                if sample_count <= 0:
                    self.ocr_banner.hide()
                    return
                has_struct = doc.xref_get_key(doc.pdf_catalog(), "StructTreeRoot")[0] != "null"
                all_scanned = True
                for i in range(sample_count):
                    page = doc[i]
                    if (page.get_text("text") or "").strip():
                        all_scanned = False
                        break
                    if not page.get_images(full=False):
                        all_scanned = False
                        break
                    if has_struct and words_on_page(self.path, i, self.password, smart_columns=False):
                        all_scanned = False
                        break
            self.ocr_banner.setVisible(all_scanned)
        except Exception:
            self.ocr_banner.hide()

    def dirty_reasons(self) -> list[str]:
        reasons = list(self._dirty_reasons)
        if self.has_unsaved_thumb_order():
            reasons.append(tr("Sayfa sıralaması kaydedilmedi"))
        cnt = self.pending_redaction_count()
        if cnt > 0:
            reasons.append(f"{tr('Bekleyen redaksiyon işaretleri')} ({cnt})")
        hl_cnt = self.pending_highlight_count()
        if hl_cnt > 0:
            reasons.append(f"{tr('Bekleyen vurgular')} ({hl_cnt})")
        fm_cnt = len(self.pending_form_updates)
        if fm_cnt > 0:
            reasons.append(f"{tr('Bekleyen form düzenlemeleri')} ({fm_cnt})")
        ink_cnt = self.pending_ink_count()
        if ink_cnt > 0:
            reasons.append(f"{tr('Bekleyen çizimler')} ({ink_cnt})")
        return reasons

    def is_dirty(self) -> bool:
        if not getattr(self.pdf, "raw", None):
            return False
        return (
            bool(self._dirty_reasons)
            or self.has_unsaved_thumb_order()
            or self.pending_redaction_count() > 0
            or self.pending_highlight_count() > 0
            or self.pending_ink_count() > 0
            or bool(self.pending_form_updates)
        )

    def _emit_dirty_if_changed(self):
        cur = self.is_dirty()
        if cur != self._last_dirty_state:
            self._last_dirty_state = cur
            self.dirty_changed.emit(cur)

    def _check_complex_form_limits(self):
        try:
            from advanced_pdf_tools import inspect_form_capabilities
            caps = inspect_form_capabilities(self.path, self.password)
            self.form_capabilities = caps
            unsupported = caps.get("unsupported_features") or []
            if not unsupported:
                self.form_limit_bar.hide()
                return
            parts = []
            if "xfa_dynamic" in unsupported:
                parts.append(tr("Dinamik XFA formu algılandı (desteklenmiyor)"))
            elif "xfa_hybrid" in unsupported:
                parts.append(tr("Karma XFA katmanı (XFA XML güncellenmez)"))
            if "calculated_fields" in unsupported:
                parts.append(tr("Otomatik hesaplamalı form alanları (çalıştırılmaz)"))
            if "form_javascript" in unsupported or "document_javascript" in unsupported:
                parts.append(tr("PDF içi JavaScript betiği (çalıştırılmaz)"))
            self.form_limit_bar_label.setText(tr("Uyarı") + ": " + " • ".join(parts))
            self.form_limit_bar.show()
        except Exception:
            pass

    def _on_bookmark_clicked(self, item: QTreeWidgetItem, _col: int):
        page_num = item.data(0, Qt.ItemDataRole.UserRole)
        if isinstance(page_num, int) and page_num >= 1:
            self.goto(page_num - 1)

    def _on_comment_clicked(self, item: QListWidgetItem):
        data = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(data, dict) and "page" in data:
            self._highlight_annotation(data)

    def _on_comment_double_clicked(self, item: QListWidgetItem):
        data = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(data, dict) and "page" in data:
            self._open_annotation_popup(data)

    def _on_comment_context_menu(self, pos):
        item = self.comments_list.itemAt(pos)
        if item is None:
            return
        data = item.data(Qt.ItemDataRole.UserRole)
        if not isinstance(data, dict) or "xref" not in data:
            return
        self.comments_list.setCurrentItem(item)
        menu = QMenu(self)
        act_open = menu.addAction(command_icon("note"), tr("Aç / Görüntüle…"))
        act_reply = menu.addAction(command_icon("note"), tr("Yanıtla…"))
        act_edit = menu.addAction(command_icon("edit"), tr("Düzenle…"))
        status_menu = menu.addMenu(tr("İnceleme Durumu"))
        status_actions = {}
        cur_status = str(data.get("review_status") or "None")
        for code in REVIEW_STATES:
            sa = status_menu.addAction(tr(REVIEW_STATE_LABELS[code]))
            sa.setCheckable(True)
            sa.setChecked(code == cur_status)
            status_actions[sa] = code
        menu.addSeparator()
        act_del = menu.addAction(command_icon("delete"), tr("Sil"))
        chosen = menu.exec(self.comments_list.viewport().mapToGlobal(pos))
        if chosen is act_open:
            self._open_annotation_popup(data)
        elif chosen is act_reply:
            self.annotation_reply_requested.emit(int(data["page"]), int(data["xref"]), "")
        elif chosen is act_edit:
            self.annotation_edit_requested.emit(int(data["page"]), int(data["xref"]), str(data.get("content", "")))
        elif chosen in status_actions:
            self.annotation_status_requested.emit(int(data["page"]), int(data["xref"]), status_actions[chosen])
        elif chosen is act_del:
            self.annotation_delete_requested.emit(int(data["page"]), int(data["xref"]))

    def page_annotations(self, index: int) -> list[dict]:
        return list(self._annotations_by_page.get(int(index), ()))

    def jump_to_quote(self, page_index: int, quote: str = "") -> bool:
        """Navigate to `page_index` and highlight the quoted snippet on the PDF canvas if found."""
        if not (0 <= int(page_index) < len(self.page_labels)):
            return False
        p_idx = int(page_index)
        self.goto(p_idx)
        clean = " ".join(str(quote or "").strip("“”\"' ").split())
        if not clean:
            return False
        words = clean.split()
        candidates = []
        for cand in (clean[:90], " ".join(words[:7]), " ".join(words[:4])):
            cand = cand.strip()
            if len(cand) >= 8 and cand not in candidates:
                candidates.append(cand)
        hit_rect: tuple[float, float, float, float] | None = None
        try:
            with fitz.open(self.path) as doc:
                if doc.needs_pass and not doc.authenticate(self.password or ""):
                    return False
                page = doc[p_idx]
                for cand in candidates:
                    hits = page.search_for(cand)
                    if not hits:
                        continue
                    union_r = fitz.Rect(hits[0])
                    for hr in hits[1:]:
                        if hr.y0 <= union_r.y1 + 18.0 and hr.y1 >= union_r.y0 - 4.0:
                            union_r |= hr
                    hit_rect = (float(union_r.x0), float(union_r.y0), float(union_r.x1), float(union_r.y1))
                    break
        except Exception:
            hit_rect = None
        if hit_rect is None:
            return False
        self._highlight_annotation({"page": p_idx, "rect": hit_rect})
        return True

    def _highlight_annotation(self, annot: dict):
        page_idx = int(annot.get("page", 0))
        rect = annot.get("rect")
        for i, label in enumerate(self.page_labels):
            target = tuple(rect) if (i == page_idx and rect and len(rect) == 4) else None
            if label.active_annot_rect != target:
                label.active_annot_rect = target
                label.update()
        if 0 <= page_idx < len(self.page_labels):
            self.goto(page_idx)
            if rect and len(rect) == 4:
                lbl = self.page_labels[page_idx]
                y_top = lbl.y() + int(float(rect[1]) * self.zoom)
                vbar = self.scroll.verticalScrollBar()
                vp_h = self.scroll.viewport().height()
                if y_top < vbar.value() + 24 or y_top > vbar.value() + vp_h - 48:
                    vbar.setValue(max(0, y_top - 90))
                    self._schedule_visible()

    def _open_annotation_popup(self, annot: dict):
        if not isinstance(annot, dict) or "xref" not in annot:
            return
        self._highlight_annotation(annot)
        xref = int(annot["xref"])
        for row in range(self.comments_list.count()):
            it = self.comments_list.item(row)
            data = it.data(Qt.ItemDataRole.UserRole)
            if isinstance(data, dict) and int(data.get("xref", -1)) == xref:
                self.comments_list.setCurrentRow(row)
                break
        dlg = StickyNoteDialog(
            annot,
            dark_mode=bool(getattr(self.owner, "dark_mode", False)),
            parent=self,
        )
        try:
            if dlg.exec() == QDialog.DialogCode.Accepted:
                if dlg.action_taken == "save":
                    self.annotation_update_requested.emit(int(annot["page"]), xref, dlg.updated_text())
                elif dlg.action_taken == "reply":
                    self.annotation_reply_requested.emit(int(annot["page"]), xref, dlg.reply_text())
                elif dlg.action_taken == "status":
                    self.annotation_status_requested.emit(int(annot["page"]), xref, dlg.selected_status())
                elif dlg.action_taken == "delete":
                    self.annotation_delete_requested.emit(int(annot["page"]), xref)
        finally:
            dlg.deleteLater()

    def refresh_opened_fingerprint(self):
        """Record current disk stat and SHA-256 digest to detect concurrent external edits."""
        try:
            p = Path(self.path)
            st = p.stat()
            self.opened_stat = (int(st.st_size), int(st.st_mtime_ns))
            from production_recovery import digest
            self.opened_digest = digest(p)
        except OSError:
            self.opened_stat = None
            self.opened_digest = ""

    def has_external_modification(self) -> bool:
        """Return True if the file on disk changed after this tab was opened."""
        if not self.opened_digest:
            return False
        try:
            p = Path(self.path)
            if not p.is_file():
                return True
            st = p.stat()
            if self.opened_stat == (int(st.st_size), int(st.st_mtime_ns)):
                return False
            from production_recovery import digest
            return digest(p) != self.opened_digest
        except OSError:
            return True

    def refresh_theme_icons(self):
        for idx, key in enumerate(("pages", "bookmark", "note", "paperclip")):
            if idx < self.sidebar.count():
                self.sidebar.setTabIcon(idx, command_icon(key))
        if hasattr(self, "thumbs_save_btn"):
            self.thumbs_save_btn.setIcon(command_icon("save"))

    def has_unsaved_thumb_order(self) -> bool:
        if not getattr(self.pdf, "raw", None):
            return False
        if self.thumbs.count() != len(self.pdf):
            return False
        order = [int(self.thumbs.item(i).data(Qt.ItemDataRole.UserRole))
                 for i in range(self.thumbs.count())]
        return order != list(range(len(self.pdf)))

    def selected_thumb_pages(self) -> list[int]:
        total = len(self.pdf)
        selected = sorted({
            int(item.data(Qt.ItemDataRole.UserRole))
            for item in self.thumbs.selectedItems()
            if item.data(Qt.ItemDataRole.UserRole) is not None
            and 0 <= int(item.data(Qt.ItemDataRole.UserRole)) < total
        })
        if selected:
            return selected
        return [int(self.index)] if 0 <= self.index < total else []

    def _sync_thumb_save_button(self):
        if not hasattr(self, "thumbs_save_btn"):
            return
        if self.has_unsaved_thumb_order():
            self.thumbs_save_btn.setText(tr("Sıralamayı kaydet"))
            self.thumbs_save_btn.setObjectName("")
            self.thumbs_save_btn.setToolTip(tr("Sürüklenen yeni sayfa sırasını kaydet"))
        else:
            self.thumbs_save_btn.setText(tr("Kaydet"))
            self.thumbs_save_btn.setObjectName("secondary")
            self.thumbs_save_btn.setToolTip(tr("Sayfaları kaydet (sürüklenen sırayı kaydet veya farklı kaydet)"))
        style = self.thumbs_save_btn.style()
        if style is not None:
            style.unpolish(self.thumbs_save_btn)
            style.polish(self.thumbs_save_btn)

    def _on_thumbs_reordered(self, *_args):
        self._sync_thumb_save_button()
        self._emit_dirty_if_changed()

    def _emit_thumb_save(self):
        self.thumb_action_requested.emit("save", int(self.index), self.selected_thumb_pages())

    def _build_thumb_context_menu(self, clicked_page: int | None, pages: list[int]) -> QMenu:
        menu = QMenu(self.thumbs)
        target_page = -1 if clicked_page is None else int(clicked_page)
        target_pages = list(pages)
        save_label = "Sıralamayı kaydet" if self.has_unsaved_thumb_order() else "Kaydet"

        def _add(label: str, action_key: str, icon_key: str | None = None, enabled: bool = True):
            act = QAction(tr(label), menu)
            act.setData(action_key)
            act.setEnabled(enabled)
            if icon_key:
                act.setIcon(command_icon(icon_key))
            act.triggered.connect(
                lambda _chk=False, k=action_key: self.thumb_action_requested.emit(k, target_page, list(target_pages))
            )
            menu.addAction(act)
            return act

        if clicked_page is not None:
            header_text = (
                f"{tr('Sayfa')} {clicked_page + 1}"
                if len(target_pages) <= 1
                else f"{len(target_pages)} {tr('sayfa seçili')}"
            )
            header = QAction(header_text, menu)
            header.setEnabled(False)
            menu.addAction(header)
            menu.addSeparator()

            _add("90° sağa döndür", "rotate_right", "rotate")
            _add("90° sola döndür", "rotate_left", "rotate")
            _add("180° döndür", "rotate_180", "rotate")
            menu.addSeparator()
            _add("Öncesine boş sayfa ekle", "insert_blank_before", "plus")
            _add("Sonrasına boş sayfa ekle", "insert_blank_after", "plus")
            _add("Başka PDF’den sayfa ekle…", "insert_from_pdf_after", "merge")
            _add("Sayfayı çoğalt", "duplicate", "copy")
            menu.addSeparator()
            _add("Seçili sayfaları dışa aktar…", "extract", "export")
            _add("Yan bölmede aç", "open_in_split", "split")
            _add("Sayfa düzenleyici…", "organize_pages", "pages")
            if self.owner is not None and hasattr(self.owner, "other_document_tabs"):
                others = self.owner.other_document_tabs(self)
                if others:
                    copy_menu = menu.addMenu(command_icon("copy"), tr("Başka sekmeye kopyala"))
                    for dst in others:
                        act = copy_menu.addAction(command_icon("file"), Path(dst.path).name)
                        act.triggered.connect(
                            lambda _c=False, d=dst, ps=list(target_pages): self.owner.transfer_pages_between_tabs(
                                self, d, ps, move=False
                            )
                        )
                    move_menu = menu.addMenu(command_icon("move"), tr("Başka sekmeye taşı"))
                    move_menu.setEnabled(len(target_pages) < len(self.pdf))
                    for dst in others:
                        act = move_menu.addAction(command_icon("file"), Path(dst.path).name)
                        act.triggered.connect(
                            lambda _c=False, d=dst, ps=list(target_pages): self.owner.transfer_pages_between_tabs(
                                self, d, ps, move=True
                            )
                        )
            menu.addSeparator()
            del_label = "Seçili sayfaları sil" if len(target_pages) > 1 else "Sayfayı sil"
            _add(del_label, "delete", "trash", enabled=len(target_pages) < len(self.pdf))
            menu.addSeparator()
            _add(save_label, "save", "save")
            _add("Farklı kaydet…", "save_as", "export")
        else:
            _add("Boş sayfa ekle…", "insert_blank", "plus")
            _add("Başka PDF’den sayfa ekle…", "insert_from_pdf", "merge")
            _add("Sayfa düzenleyici…", "organize_pages", "pages")
            menu.addSeparator()
            _add(save_label, "save", "save")
            _add("Farklı kaydet…", "save_as", "export")
        return menu

    def _on_thumb_context_menu(self, pos):
        item = self.thumbs.itemAt(pos)
        if item is not None:
            if not item.isSelected():
                self.thumbs.clearSelection()
                self.thumbs.setCurrentItem(item)
                item.setSelected(True)
            clicked_page = int(item.data(Qt.ItemDataRole.UserRole))
            pages = self.selected_thumb_pages()
            if clicked_page not in pages:
                pages = sorted(set(pages) | {clicked_page})
        else:
            clicked_page = None
            pages = []
        menu = self._build_thumb_context_menu(clicked_page, pages)
        menu.exec(self.thumbs.viewport().mapToGlobal(pos))

    def _emit_edit_comment(self):
        item = self.comments_list.currentItem()
        if item:
            data = item.data(Qt.ItemDataRole.UserRole)
            if isinstance(data, dict):
                self.annotation_edit_requested.emit(int(data["page"]), int(data["xref"]), str(data.get("content", "")))

    def _emit_delete_comment(self):
        item = self.comments_list.currentItem()
        if item:
            data = item.data(Qt.ItemDataRole.UserRole)
            if isinstance(data, dict):
                self.annotation_delete_requested.emit(int(data["page"]), int(data["xref"]))

    def _emit_extract_attachment(self):
        item = self.attachments_list.currentItem()
        if item:
            name = item.data(Qt.ItemDataRole.UserRole)
            if name:
                self.attachment_extract_requested.emit(str(name))

    def _emit_delete_attachment(self):
        item = self.attachments_list.currentItem()
        if item:
            name = item.data(Qt.ItemDataRole.UserRole)
            if name:
                self.attachment_delete_requested.emit(str(name))

    def refresh_sidebar_panels(self):
        """Populate Bookmarks, Comments, and Attachments tabs from the active PDF."""
        self.bookmarks_tree.clear()
        self.comments_list.clear()
        self.attachments_list.clear()
        try:
            with fitz.open(self.path) as doc:
                if doc.needs_pass and not doc.authenticate(self.password or ""):
                    return
                # Bookmarks
                toc = doc.get_toc(simple=True)
                stack: list[tuple[int, QTreeWidgetItem]] = []
                for lvl, title, page in toc:
                    node = QTreeWidgetItem([f"{title}  (s.{page})"])
                    node.setData(0, Qt.ItemDataRole.UserRole, int(page))
                    while stack and stack[-1][0] >= lvl:
                        stack.pop()
                    if stack:
                        stack[-1][1].addChild(node)
                    else:
                        self.bookmarks_tree.addTopLevelItem(node)
                    stack.append((lvl, node))
                self.bookmarks_tree.expandAll()
                if not toc:
                    empty = QTreeWidgetItem(["Yer imi yok"])
                    empty.setDisabled(True)
                    self.bookmarks_tree.addTopLevelItem(empty)

                # Comments / Annotations (threaded ISO 32000-1 /IRT replies & /State folded into roots)
                self._annotations_by_page = {}
                annot_items = list_annotations(self.path, password=self.password, doc=doc)
                for entry in annot_items:
                    page_idx = int(entry["page"])
                    self._annotations_by_page.setdefault(page_idx, []).append(entry)
                    label = entry["type_label"]
                    author = entry["author"]
                    content = entry["content"]
                    badges = []
                    if entry.get("review_status", "None") != "None":
                        badges.append(f"[{tr(entry['review_status_label'])}]")
                    rep_cnt = int(entry.get("reply_count", 0))
                    if rep_cnt > 0:
                        badges.append(f"({tr('Yanıtlar')}: {rep_cnt})")
                    badge_str = (" " + " ".join(badges)) if badges else ""
                    head = f"S.{page_idx + 1} · {label}" + (f" ({author})" if author else "") + badge_str
                    snippet = content[:90] + ("…" if len(content) > 90 else "")
                    it = QListWidgetItem(f"{head}\n{snippet}" if snippet else head)
                    it.setData(Qt.ItemDataRole.UserRole, entry)
                    self.comments_list.addItem(it)
                if not annot_items:
                    empty_c = QListWidgetItem("Yorum veya açıklama yok")
                    empty_c.setFlags(Qt.ItemFlag.NoItemFlags)
                    self.comments_list.addItem(empty_c)

                # Attachments
                emb_names = list(doc.embfile_names())
                for name in emb_names:
                    info = doc.embfile_info(name) or {}
                    fname = str(info.get("filename") or name)
                    size = int(info.get("size", 0) or 0)
                    kb = max(1, round(size / 1024)) if size else 0
                    it = QListWidgetItem(f"{fname}" + (f" ({kb} KB)" if kb else ""))
                    it.setData(Qt.ItemDataRole.UserRole, str(name))
                    self.attachments_list.addItem(it)
                if not emb_names:
                    empty_a = QListWidgetItem("Gömülü ek dosya yok")
                    empty_a.setFlags(Qt.ItemFlag.NoItemFlags)
                    self.attachments_list.addItem(empty_a)
        except Exception:
            pass

    def toggle_sidebar(self):
        self.sidebar.setVisible(not self.sidebar.isVisible())

    def set_interaction_mode(self, mode: str):
        self.interaction_mode = "hand" if mode == "hand" else "select"
        if self.interaction_mode == "hand":
            self._drag_scroll_timer.stop()
            self._drag_active = False
            self.selection = None
            self.selection_pages = {}
            self._selection_anchor = None
            self._selection_end_page = None
            self.hide_floating_bar()
            if hasattr(self, "translation_popover"):
                self.translation_popover.hide()
        for label in self.page_labels:
            label.set_interaction_mode(self.interaction_mode)

    def set_facing_mode(self, enabled: bool):
        enabled = bool(enabled)
        if self.facing_mode == enabled:
            return
        self.facing_mode = enabled
        self._rebuild_page_grid()
        self._resize_pages()

    def set_smart_column_selection(self, enabled: bool):
        enabled = bool(enabled)
        self.smart_column_selection = enabled
        self._words_cache.clear()
        for label in self.page_labels:
            label.smart_column_selection = enabled
        self.clear_selection()

    def _rebuild_page_grid(self):
        while self.pages_layout.count():
            self.pages_layout.takeAt(0)
        cols = 2 if self.facing_mode else 1
        for idx, label in enumerate(self.page_labels):
            self.pages_layout.addWidget(label, idx // cols, idx % cols, Qt.AlignmentFlag.AlignCenter)

    def _pan_by(self, dx: int, dy: int):
        hbar = self.scroll.horizontalScrollBar()
        vbar = self.scroll.verticalScrollBar()
        hbar.setValue(hbar.value() - dx)
        vbar.setValue(vbar.value() - dy)

    def _handle_link_click(self, link: dict):
        kind = link.get("kind")
        if kind == fitz.LINK_GOTO and link.get("page") is not None:
            target_page = int(link["page"])
            if 0 <= target_page < len(self.page_labels):
                self.goto(target_page)
        elif kind == fitz.LINK_URI and link.get("uri"):
            self.external_link_requested.emit(str(link["uri"]))

    def _wheel_zoom(self, multiplier):
        value = max(.25, min(4, self.zoom * multiplier))
        if abs(value - self.zoom) < 1e-9:
            return
        self.zoom = value
        self.render()
        self.zoom_changed.emit(value)

    def _make_thumbs(self):
        placeholder = _thumb_placeholder_icon()
        total = len(self.pdf)
        self.thumbs.blockSignals(True)
        for i in range(total):
            item = QListWidgetItem(f'Sayfa {i + 1}')
            item.setData(Qt.ItemDataRole.UserRole, i)
            item.setIcon(placeholder)
            self.thumbs.addItem(item)
        self.thumbs.blockSignals(False)
        self._sync_thumb_save_button()
        if total > 0:
            self.thumb_status_label.setText(f"{tr('Küçük resimler yükleniyor')}: 0/{total}")
            self.thumb_status_label.show()
            self._start_thumb_worker()

    def _prioritize_thumbs(self, page_indices):
        total = self.thumbs.count()
        with self._thumb_lock:
            for idx in reversed(list(page_indices)):
                if isinstance(idx, int) and 0 <= idx < total and idx not in self._thumbs_loaded:
                    self._thumb_priority.appendleft(idx)

    def _prioritize_visible_thumbs(self, *_args):
        vp = self.thumbs.viewport()
        if vp is None:
            return
        top_idx = self.thumbs.indexAt(QPoint(8, 8))
        bot_idx = self.thumbs.indexAt(QPoint(8, max(8, vp.height() - 8)))
        if top_idx.isValid():
            start_row = top_idx.row()
            end_row = bot_idx.row() if bot_idx.isValid() else min(self.thumbs.count() - 1, start_row + 10)
            pages = []
            for row in range(max(0, start_row - 1), min(self.thumbs.count(), end_row + 2)):
                it = self.thumbs.item(row)
                if it is not None:
                    pages.append(int(it.data(Qt.ItemDataRole.UserRole)))
            if pages:
                self._prioritize_thumbs(pages)
        else:
            self._prioritize_thumbs([self.index, self.index + 1, self.index - 1])

    def _start_thumb_worker(self):
        if self._thumb_thread is not None and self._thumb_thread.is_alive():
            return
        total = len(self.pdf)
        self._thumb_stop.clear()
        self._thumb_worker_done = False
        self._prioritize_thumbs(range(min(12, total)))
        self._thumb_thread = threading.Thread(
            target=self._thumb_worker_loop,
            args=(self.path, self.password, total),
            daemon=True,
            name="quantoria-thumb-worker",
        )
        self._thumb_thread.start()
        self._thumb_drain_timer.start()

    def _thumb_worker_loop(self, path: str, password: str | None, total: int):
        doc = None
        try:
            doc = fitz.open(path)
            if doc.needs_pass and not doc.authenticate(password or ""):
                return
            pending = set(range(min(total, len(doc))))
            while pending and not self._thumb_stop.is_set():
                with self._thumb_lock:
                    if len(self._thumb_ready_queue) > 24:
                        throttled = True
                        next_idx = None
                    else:
                        throttled = False
                        next_idx = None
                        while self._thumb_priority:
                            cand = self._thumb_priority.popleft()
                            if cand in pending:
                                next_idx = cand
                                break
                        if next_idx is None:
                            next_idx = min(pending)
                if throttled:
                    self._thumb_stop.wait(0.01)
                    continue
                pending.discard(next_idx)
                try:
                    page = doc[next_idx]
                    rect = page.rect
                    scale = min(90.0 / max(1.0, rect.width), 124.0 / max(1.0, rect.height))
                    pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
                    qimg = QImage(
                        pix.samples, pix.width, pix.height, pix.stride, QImage.Format.Format_RGB888
                    ).copy()
                    with self._thumb_lock:
                        self._thumb_ready_queue.append((next_idx, qimg))
                except Exception:
                    continue
        except Exception:
            pass
        finally:
            if doc is not None:
                try:
                    doc.close()
                except Exception:
                    pass
            self._thumb_worker_done = True

    def _drain_ready_thumbs(self):
        if self._thumb_stop.is_set():
            self._thumb_drain_timer.stop()
            return
        total = self.thumbs.count()
        batch: list[tuple[int, QImage]] = []
        with self._thumb_lock:
            while self._thumb_ready_queue and len(batch) < 6:
                batch.append(self._thumb_ready_queue.popleft())
            queue_empty = not self._thumb_ready_queue
        for idx, qimg in batch:
            item = self.thumbs.item(self.row_for_page(idx))
            if item is not None:
                item.setIcon(QIcon(QPixmap.fromImage(qimg)))
            self._thumbs_loaded.add(idx)
        if batch:
            self.thumb_status_label.setText(
                f"{tr('Küçük resimler yükleniyor')}: {len(self._thumbs_loaded)}/{total}"
            )
        if len(self._thumbs_loaded) >= total or (self._thumb_worker_done and queue_empty):
            self._thumb_drain_timer.stop()
            self.thumb_status_label.hide()

    def _create_pages(self):
        for i in range(len(self.pdf)):
            page = self.pdf[i]
            try:
                width, height = page.get_size()
            finally:
                page.close()
            self.page_sizes.append((width, height))
            label = ClickablePage(
                i, self.page_words, self.page_links, self.page_annotations, self.page_form_fields
            )
            label.zoom = self.zoom
            label.appearance = self.preferences.appearance
            label.smart_column_selection = self.smart_column_selection
            label._managed_selection = True
            label._has_document_selection = lambda: bool(self.selection)
            label.set_interaction_mode(self.interaction_mode)
            label.set_direct_textbox_mode(self.direct_textbox_mode)
            label.textbox_place_requested.connect(self.open_inline_textbox)
            label.form_checkbox_toggled.connect(self._toggle_form_checkbox)
            label.form_field_edit_requested.connect(self._open_inline_form_editor)
            label.ink_stroke_finished.connect(self.add_ink_stroke)
            label.set_ink_draw_mode(self.ink_draw_mode)
            label.double_clicked.connect(self._clicked)
            label.selected.connect(self._set_selection)
            label.drag_started.connect(self._on_page_drag_started)
            label.drag_moved.connect(self._on_page_drag_moved)
            label.drag_finished.connect(self._on_page_drag_finished)
            label.selection_finished.connect(self._show_floating_bar_for_page)
            label.copied.connect(self.copy_requested.emit)
            label.changed.connect(self.edit_requested.emit)
            label.removed.connect(self.remove_requested.emit)
            label.pasted.connect(self.paste_requested.emit)
            label.context_action.connect(self.context_requested.emit)
            label.pan_requested.connect(self._pan_by)
            label.annot_clicked.connect(self._open_annotation_popup)
            label.link_clicked.connect(self._handle_link_click)
            label.link_hovered.connect(self.link_hovered.emit)
            label.setText(f'Sayfa {i + 1} yükleniyor…')
            label.setFixedSize(max(1, int(width * self.zoom)), max(1, int(height * self.zoom)))
            self.page_labels.append(label)
        self._rebuild_page_grid()

    def page_words(self, index):
        if index not in self._words_cache:
            self._words_cache[index] = words_on_page(
                self.path, index, self.password, smart_columns=self.smart_column_selection
            )
        self._words_cache.move_to_end(index)
        while len(self._words_cache) > 64:
            self._words_cache.popitem(last=False)
        return self._words_cache[index]

    def page_links(self, index):
        if index not in self._links_cache:
            links = []
            try:
                with fitz.open(self.path) as doc:
                    if not doc.needs_pass or doc.authenticate(self.password or ""):
                        if 0 <= index < len(doc):
                            for lnk in doc[index].get_links():
                                r = lnk.get("from")
                                links.append({
                                    "kind": lnk.get("kind"),
                                    "page": lnk.get("page"),
                                    "uri": lnk.get("uri"),
                                    "from": (r.x0, r.y0, r.x1, r.y1) if r is not None else None,
                                })
            except Exception:
                links = []
            self._links_cache[index] = links
        self._links_cache.move_to_end(index)
        while len(self._links_cache) > 128:
            self._links_cache.popitem(last=False)
        return self._links_cache[index]

    def _set_selection(self, page, text, payload, *, full_page: bool = False):
        self.selection = (page, text, payload) if text and payload else None
        self.selection_pages = {page: payload} if text and payload else {}
        self._selection_end_page = page if text and payload else None
        self._selection_is_full_page = bool(full_page and text and payload)
        if text and payload and payload[0] is not None:
            bx = payload[0]
            self._selection_anchor = (page, (bx[0], (bx[1] + bx[3]) / 2.0))
        elif not text:
            self._selection_anchor = None
        if self.selection is None:
            self.hide_floating_bar()
        for i, label in enumerate(self.page_labels):
            changed = False
            if label._external_rects:
                label._external_rects = []
                changed = True
            if i != page and (label.start is not None or label._fixed_rects):
                label.start = label.end = None
                label._fixed_rects = []
                changed = True
            if changed:
                label.update()
        self.text_selected.emit(page, text, payload)

    def select_all_on_page(self, page_index: int | None = None) -> bool:
        """Select every selectable word on the target page with visible high-contrast rects."""
        if not self.page_labels:
            return False
        idx = self.index if page_index is None else int(page_index)
        if not 0 <= idx < len(self.page_labels):
            return False
        words = self.page_words(idx)
        if not words:
            return False
        rects = [(float(w[0]), float(w[1]), float(w[2]), float(w[3])) for w in words]
        box = (
            min(r[0] for r in rects),
            min(r[1] for r in rects),
            max(r[2] for r in rects),
            max(r[3] for r in rects),
        )
        lines: list[list[str]] = []
        last_line_key = None
        for w in words:
            token = str(w[4])
            line_key = (w[5], w[6]) if len(w) >= 7 else None
            if not lines or (line_key is not None and line_key != last_line_key):
                lines.append([token])
            else:
                lines[-1].append(token)
            last_line_key = line_key
        text = "\n".join(" ".join(tokens) for tokens in lines)
        label = self.page_labels[idx]
        label._fixed_rects = list(rects)
        label._external_rects = []
        label.start = (box[0], box[1])
        label.end = (box[2], box[3])
        self._set_selection(idx, text, (box, rects), full_page=True)
        label.update()
        if self.scroll.viewport().isVisible():
            self._show_floating_bar_for_page(idx)
        return True

    def clear_selection(self) -> bool:
        """Clear any active text selection and remove all painted highlight rectangles."""
        had_any = bool(
            self.selection
            or self.selection_pages
            or any(lbl._fixed_rects or lbl._external_rects for lbl in self.page_labels)
        )
        if not had_any:
            return False
        self.selection = None
        self.selection_pages = {}
        self._selection_anchor = None
        self._selection_end_page = None
        self._selection_is_full_page = False
        self.hide_floating_bar()
        for label in self.page_labels:
            label.start = label.end = None
            label._fixed_rects = []
            label._external_rects = []
            label.update()
        self.text_selected.emit(self.index, '', None)
        return True

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape and self.clear_selection():
            event.accept()
            return
        super().keyPressEvent(event)

    def _global_pos_to_page_point(self, global_pos) -> tuple[int, tuple[float, float]] | None:
        if not self.page_labels:
            return None
        g_pt = global_pos.toPoint() if hasattr(global_pos, "toPoint") else global_pos
        stack_pt = self.stack.mapFromGlobal(g_pt)
        sx, sy = stack_pt.x(), stack_pt.y()

        best_idx = 0
        best_dist = float("inf")
        for i, label in enumerate(self.page_labels):
            geom = label.geometry()
            if geom.contains(stack_pt):
                best_idx = i
                break
            dx = max(geom.left() - sx, 0, sx - geom.right())
            dy = max(geom.top() - sy, 0, sy - geom.bottom())
            dist = dx * dx + dy * dy
            if dist < best_dist:
                best_dist = dist
                best_idx = i

        target_label = self.page_labels[best_idx]
        local_pt = target_label.mapFrom(self.stack, stack_pt)
        lx = max(0, min(target_label.width(), local_pt.x()))
        ly = max(0, min(target_label.height(), local_pt.y()))
        zoom = max(0.05, float(target_label.zoom))
        return best_idx, (lx / zoom, ly / zoom)

    def _apply_multipage_selection(
        self,
        start_page: int,
        start_pt: tuple[float, float],
        end_page: int,
        end_pt: tuple[float, float],
    ):
        text, per_page = selected_word_range_multipage(
            self.page_words, start_page, start_pt, end_page, end_pt
        )
        self.selection_pages = per_page
        self._selection_is_full_page = False
        for i, label in enumerate(self.page_labels):
            new_rects = per_page[i][1] if i in per_page else []
            if label._external_rects != new_rects or label._fixed_rects:
                label._external_rects = list(new_rects)
                label._fixed_rects = []
                label.update()

        if text and per_page:
            first_page = min(per_page)
            self.selection = (first_page, text, per_page[first_page])
            self._selection_end_page = end_page if end_page in per_page else max(per_page)
            self.text_selected.emit(first_page, text, per_page[first_page])
        else:
            self.selection = None
            self.selection_pages = {}
            self._selection_end_page = None
            self.hide_floating_bar()
            self.text_selected.emit(start_page, '', None)

    def _on_page_drag_started(self, page_index: int, x: float, y: float, shift_held: bool):
        self.hide_floating_bar()
        if hasattr(self, "translation_popover"):
            self.translation_popover.hide()
        self._drag_scroll_timer.stop()
        self._drag_active = True
        self._drag_was_shift = bool(shift_held)
        self._drag_scroll_dx = 0
        self._drag_scroll_dy = 0
        if shift_held and self._selection_anchor is not None:
            self._apply_multipage_selection(
                self._selection_anchor[0], self._selection_anchor[1], page_index, (x, y)
            )
            return

        self._selection_anchor = (page_index, (x, y))
        self.selection = None
        self.selection_pages = {}
        self._selection_end_page = None
        self._selection_is_full_page = False
        for i, label in enumerate(self.page_labels):
            changed = bool(label._external_rects or label._fixed_rects)
            label._external_rects = []
            label._fixed_rects = []
            if i != page_index:
                label.start = label.end = None
            if changed:
                label.update()
        self.text_selected.emit(page_index, '', None)

    def _update_drag_autoscroll(self, global_pos):
        vp = self.scroll.viewport()
        g_pt = global_pos.toPoint() if hasattr(global_pos, "toPoint") else global_pos
        vp_pt = vp.mapFromGlobal(g_pt)
        margin = 36
        dx = 0
        dy = 0
        if vp_pt.y() < margin:
            dy = -max(10, min(42, margin - vp_pt.y()))
        elif vp_pt.y() > vp.height() - margin:
            dy = max(10, min(42, vp_pt.y() - (vp.height() - margin)))
        if vp_pt.x() < margin:
            dx = -max(8, min(32, margin - vp_pt.x()))
        elif vp_pt.x() > vp.width() - margin:
            dx = max(8, min(32, vp_pt.x() - (vp.width() - margin)))
        self._drag_scroll_dx = dx
        self._drag_scroll_dy = dy
        if (dx or dy) and self._drag_active:
            if not self._drag_scroll_timer.isActive():
                self._drag_scroll_timer.start()
        else:
            self._drag_scroll_timer.stop()

    def _on_drag_auto_scroll(self):
        if not self._drag_active or self._drag_last_global is None or self._selection_anchor is None:
            self._drag_scroll_timer.stop()
            return
        vbar = self.scroll.verticalScrollBar()
        hbar = self.scroll.horizontalScrollBar()
        moved = False
        if self._drag_scroll_dy:
            old_v = vbar.value()
            vbar.setValue(old_v + self._drag_scroll_dy)
            moved = moved or (vbar.value() != old_v)
        if self._drag_scroll_dx:
            old_h = hbar.value()
            hbar.setValue(old_h + self._drag_scroll_dx)
            moved = moved or (hbar.value() != old_h)
        if not moved:
            self._drag_scroll_timer.stop()
            return
        mapped = self._global_pos_to_page_point(self._drag_last_global)
        if mapped is not None:
            target_page, target_pt = mapped
            self._apply_multipage_selection(
                self._selection_anchor[0], self._selection_anchor[1], target_page, target_pt
            )

    def _on_page_drag_moved(self, _origin_page: int, global_pos):
        if not self._drag_active or self._selection_anchor is None:
            return
        self._drag_last_global = global_pos
        mapped = self._global_pos_to_page_point(global_pos)
        if mapped is None:
            return
        target_page, target_pt = mapped
        anc_page, anc_pt = self._selection_anchor
        zoom = max(0.05, float(self.page_labels[anc_page].zoom))
        if (
            not self._drag_was_shift
            and target_page == anc_page
            and (abs(target_pt[0] - anc_pt[0]) + abs(target_pt[1] - anc_pt[1])) < 3.0 / zoom
        ):
            self._drag_scroll_timer.stop()
            return
        self._apply_multipage_selection(anc_page, anc_pt, target_page, target_pt)
        self._update_drag_autoscroll(global_pos)

    def _on_page_drag_finished(self, origin_page: int, global_pos):
        self._drag_scroll_timer.stop()
        was_active = self._drag_active
        self._drag_active = False
        if not was_active or self._selection_anchor is None:
            return
        mapped = self._global_pos_to_page_point(global_pos)
        if mapped is None:
            return
        target_page, target_pt = mapped
        anc_page, anc_pt = self._selection_anchor
        zoom = max(0.05, float(self.page_labels[anc_page].zoom))
        was_click = (
            not self._drag_was_shift
            and target_page == anc_page
            and (abs(target_pt[0] - anc_pt[0]) + abs(target_pt[1] - anc_pt[1])) < 3.0 / zoom
        )
        if was_click:
            self.hide_floating_bar()
            if 0 <= origin_page < len(self.page_labels):
                annot = self.page_labels[origin_page]._annot_at(target_pt)
                if annot:
                    self._open_annotation_popup(annot)
                    return
                link = self.page_labels[origin_page]._link_at(target_pt)
                if link:
                    self._handle_link_click(link)
            return

        self._apply_multipage_selection(anc_page, anc_pt, target_page, target_pt)
        if self.highlighter_mode and self.selection:
            self.stage_highlight_selection()
            self.hide_floating_bar()
            return
        if self.selection:
            anchor_page = self._selection_end_page if self._selection_end_page is not None else self.selection[0]
            self._show_floating_bar_for_page(anchor_page)

    def hide_floating_bar(self, *_):
        if hasattr(self, "floating_bar"):
            self.floating_bar.hide()

    def selection_viewport_rect(self) -> QRect | None:
        """Return viewport coordinates bounding the current selection end page."""
        if not self.selection:
            return None
        page = self._selection_end_page if self._selection_end_page is not None else self.selection[0]
        payload = self.selection_pages.get(page)
        if payload is None and self.selection[0] == page:
            payload = self.selection[2]
        rects = payload[1] if payload and len(payload) > 1 else []
        if not rects or not (0 <= page < len(self.page_labels)):
            return None
        page_label = self.page_labels[page]
        zoom = page_label.zoom
        min_x = min(r[0] for r in rects)
        min_y = min(r[1] for r in rects)
        max_x = max(r[2] for r in rects)
        max_y = max(r[3] for r in rects)
        viewport = self.scroll.viewport()
        top_left = page_label.mapTo(viewport, QPoint(int(min_x * zoom), int(min_y * zoom)))
        bot_right = page_label.mapTo(viewport, QPoint(int(max_x * zoom), int(max_y * zoom)))
        return QRect(top_left, bot_right).normalized()

    def _show_floating_bar_for_page(self, page: int):
        if not self.selection or not self.selection[1].strip():
            self.hide_floating_bar()
            return
        payload = self.selection_pages.get(page)
        if payload is None:
            if self.selection[0] == page:
                payload = self.selection[2]
            else:
                self.hide_floating_bar()
                return
        rects = payload[1] if payload and len(payload) > 1 else []
        if not rects or not (0 <= page < len(self.page_labels)):
            self.hide_floating_bar()
            return
        page_label = self.page_labels[page]
        zoom = page_label.zoom
        min_x = min(r[0] for r in rects)
        min_y = min(r[1] for r in rects)
        max_x = max(r[2] for r in rects)
        max_y = max(r[3] for r in rects)
        viewport = self.scroll.viewport()
        top_left = page_label.mapTo(viewport, QPoint(int(min_x * zoom), int(min_y * zoom)))
        bot_right = page_label.mapTo(viewport, QPoint(int(max_x * zoom), int(max_y * zoom)))
        self.floating_bar.adjustSize()
        bar_w, bar_h = self.floating_bar.width(), self.floating_bar.height()
        vp_w, vp_h = viewport.width(), viewport.height()
        x = max(8, min(vp_w - bar_w - 8, (top_left.x() + bot_right.x() - bar_w) // 2))
        y = top_left.y() - bar_h - 8
        if y < 8:
            y = min(vp_h - bar_h - 8, bot_right.y() + 8)
        self.floating_bar.move(x, max(8, y))
        self.floating_bar.raise_()
        self.floating_bar.show()

    def _on_floating_action(self, action_key: str):
        self.hide_floating_bar()
        if not self.selection:
            return
        page, _text, payload = self.selection
        rects = payload[1] if payload and len(payload) > 1 else []
        cx, cy = ((rects[0][0] + rects[0][2]) / 2, (rects[0][1] + rects[0][3]) / 2) if rects else (50.0, 50.0)
        self.context_requested.emit(action_key, page, cx, cy)

    def _clicked(self, page_idx, x, y):
        self.word_double_clicked.emit(page_idx, x, y)

    def row_for_page(self, page_index):
        for row in range(self.thumbs.count()):
            if self.thumbs.item(row).data(Qt.ItemDataRole.UserRole) == page_index:
                return row
        return page_index

    def _selected_thumb(self, i):
        # Non-blocking: prioritize the active page and immediate neighbors in the background worker.
        self._prioritize_thumbs([i, i + 1, i - 1])

    def goto_row(self, row):
        item = self.thumbs.item(row)
        if item and not self._updating:
            self.goto(int(item.data(Qt.ItemDataRole.UserRole)))

    def goto(self, i):
        if not 0 <= i < len(self.pdf):
            return
        self.index = i
        self.stack.layout().activate()
        y = self.page_labels[i].y()
        self.scroll.verticalScrollBar().setValue(y)
        self._sync_active(i)
        self._schedule_visible()

    def _sync_active(self, i):
        if self.index != i:
            self.index = i
        self._updating = True
        try:
            self.thumbs.setCurrentRow(self.row_for_page(i))
            self._selected_thumb(i)
        finally:
            self._updating = False
        self.active_page_changed.emit(i)

    def event(self, event):
        if event.type() == QEvent.Type.DevicePixelRatioChange and hasattr(self, '_timer'):
            self._schedule_visible()
        return super().event(event)

    def _schedule_visible(self, *_):
        self._timer.start()

    def _render_visible(self):
        if not getattr(self.pdf, 'raw', None):
            return
        if len(self.page_labels) > 1 and self.page_labels[1].y() < self.page_labels[0].y() + max(1, self.page_labels[0].height() // 2) and self.stack.layout() is not None:
            self.stack.layout().activate()
        top = self.scroll.verticalScrollBar().value()
        bottom = top + self.scroll.viewport().height()
        visible = []
        current = self.index
        # Before the scroll area expands stack height on first show, Qt overlaps every page
        # into 0..480px. Avoid synchronously rasterizing the entire document in that transient state.
        step = 2 if self.facing_mode else 1
        unexpanded = (
            len(self.page_labels) > step
            and self.page_labels[step].y()
            < self.page_labels[0].y() + max(1, self.page_labels[0].height() // 2)
        )
        if unexpanded:
            visible = [i for i in range(self.index, min(len(self.page_labels), self.index + step))]
        else:
            for i, label in enumerate(self.page_labels):
                y = label.y()
                h = label.height()
                if y <= top + 60 < y + h:
                    current = i
                if y + h >= top - 400 and y <= bottom + 400:
                    visible.append(i)
        if current != self.index:
            self._sync_active(current)
        # Memory bound: unload offscreen pixmaps. Text placeholders retain page geometry.
        keep = set(visible)
        render_fn = getattr(sys.modules.get("main"), "_pixmap_from_page", _pixmap_from_page)
        for i, label in enumerate(self.page_labels):
            label.appearance = self.preferences.appearance
            if i in keep:
                pixel_ratio = label.devicePixelRatioF()
                render_key = (round(self.zoom, 6), round(pixel_ratio, 4), self.preferences.render_quality, self.preferences.appearance)
                if (label.pixmap() is None or label.pixmap().isNull()
                        or getattr(label, '_render_key', None) != render_key):
                    cache_key = (i, render_key)
                    cached_pm = self._pixmap_cache.get(cache_key)
                    if cached_pm is not None and not cached_pm.isNull():
                        self._pixmap_cache.move_to_end(cache_key)
                        label.setPixmap(cached_pm)
                        label._render_key = render_key
                    else:
                        page = self.pdf[i]
                        try:
                            pm = render_fn(
                                page, self.zoom, device_pixel_ratio=pixel_ratio,
                                quality=self.preferences.render_quality, appearance=self.preferences.appearance)
                            self._pixmap_cache[cache_key] = pm
                            self._pixmap_cache.move_to_end(cache_key)
                            while len(self._pixmap_cache) > self._MAX_PIXMAP_CACHE:
                                self._pixmap_cache.popitem(last=False)
                            label.setPixmap(pm)
                            label._render_key = render_key
                        finally:
                            page.close()
            elif label.pixmap() is not None and not label.pixmap().isNull():
                label.clear()
                label.setText(f'Sayfa {i + 1}')

    def show_search_hits(self):
        by_page = {}
        for i, rect in self.matches:
            by_page.setdefault(i, []).append(rect)
        current = self.matches[self.match_index] if 0 <= self.match_index < len(self.matches) else None
        for i, label in enumerate(self.page_labels):
            label.search_rects = by_page.get(i, [])
            label.current_search_rect = current[1] if current and current[0] == i else None
            label.update()

    def jump_to_match(self, index):
        page_num, rect = self.matches[index]
        self.goto(page_num)
        page_label = self.page_labels[page_num]
        scroll_pos = page_label.y() + int(rect[1] * self.zoom) - 90
        self.scroll.verticalScrollBar().setValue(max(0, scroll_pos))
        self._schedule_visible()
        self.show_search_hits()
        if hasattr(self, "search_results_list") and 0 <= index < self.search_results_list.count():
            self.search_results_list.blockSignals(True)
            self.search_results_list.setCurrentRow(index)
            self.search_results_list.scrollToItem(self.search_results_list.item(index))
            self.search_results_list.blockSignals(False)

    def set_speech_highlight(self, page_index, rects):
        for i, label in enumerate(self.page_labels):
            new_rects = list(rects) if i == page_index else []
            if label.speech_rects != new_rects:
                label.speech_rects = new_rects
                label.update()
        if 0 <= page_index < len(self.page_labels) and rects:
            page_label = self.page_labels[page_index]
            y_top = page_label.y() + int(rects[0][1] * self.zoom)
            y_bot = page_label.y() + int(rects[-1][3] * self.zoom)
            vbar = self.scroll.verticalScrollBar()
            vp_h = self.scroll.viewport().height()
            if y_top < vbar.value() + 24 or y_bot > vbar.value() + vp_h - 24:
                vbar.setValue(max(0, y_top - 90))
                self._schedule_visible()
            if self.index != page_index:
                self.index = page_index
                if self.owner is not None and hasattr(self.owner, 'refresh'):
                    self.owner.refresh()

    def clear_speech_highlight(self):
        for label in self.page_labels:
            if label.speech_rects:
                label.speech_rects = []
                label.update()

    def pending_redaction_count(self) -> int:
        return sum(len(items) for items in self.pending_redactions.values())

    def pending_redaction_rects_map(self) -> dict[int, list[tuple[float, float, float, float]]]:
        return {
            int(p): [tuple(item["rect"]) for item in items]
            for p, items in sorted(self.pending_redactions.items())
            if items
        }

    def add_redaction_marks(
        self,
        page_rects_map: dict[int, list],
        texts_map: dict[int, str] | None = None,
    ) -> int:
        added = 0
        for p, rects in sorted(page_rects_map.items()):
            idx = int(p)
            if not 0 <= idx < len(self.page_labels):
                continue
            bucket = self.pending_redactions.setdefault(idx, [])
            existing = {tuple(round(v, 2) for v in it["rect"]) for it in bucket}
            label_text = (texts_map or {}).get(idx, "")
            for r in rects:
                tup = (float(r[0]), float(r[1]), float(r[2]), float(r[3]))
                key = tuple(round(v, 2) for v in tup)
                if key in existing:
                    continue
                existing.add(key)
                bucket.append({"rect": tup, "text": str(label_text).strip()[:80]})
                added += 1
        self._sync_redaction_overlays()
        return added

    def remove_redaction_mark(self, page_index: int, mark_index: int) -> bool:
        idx = int(page_index)
        bucket = self.pending_redactions.get(idx)
        if not bucket or not 0 <= int(mark_index) < len(bucket):
            return False
        bucket.pop(int(mark_index))
        if not bucket:
            self.pending_redactions.pop(idx, None)
        self._sync_redaction_overlays()
        return True

    def clear_redaction_marks(self, page_index: int | None = None):
        if page_index is None:
            self.pending_redactions.clear()
            self.redaction_preview_mode = False
        else:
            self.pending_redactions.pop(int(page_index), None)
            if not self.pending_redactions:
                self.redaction_preview_mode = False
        self._sync_redaction_overlays()

    def set_redaction_preview(self, enabled: bool):
        self.redaction_preview_mode = bool(enabled)
        self._sync_redaction_overlays()

    def _sync_redaction_overlays(self):
        for i, label in enumerate(self.page_labels):
            marks = [item["rect"] for item in self.pending_redactions.get(i, ())]
            label.redaction_marks = marks
            label.redaction_preview_mode = self.redaction_preview_mode
            label.update()
        total = self.pending_redaction_count()
        if total > 0:
            pages = len(self.pending_redactions)
            self.redaction_bar_label.setText(
                tr(f"Redaksiyon işaretlendi: {total} alan ({pages} sayfa)")
            )
            self.redaction_preview_btn.blockSignals(True)
            self.redaction_preview_btn.setChecked(self.redaction_preview_mode)
            self.redaction_preview_btn.blockSignals(False)
            self.redaction_bar.show()
        else:
            self.redaction_preview_btn.blockSignals(True)
            self.redaction_preview_btn.setChecked(False)
            self.redaction_preview_btn.blockSignals(False)
            self.redaction_bar.hide()
        self.redaction_marks_changed.emit(total)
        self._emit_dirty_if_changed()

    def set_highlighter_color(self, color: str):
        from pro_tools import HIGHLIGHT_PALETTE
        if color not in HIGHLIGHT_PALETTE:
            color = "yellow"
        self.highlighter_color = color
        for key, btn in self._highlight_swatch_btns.items():
            btn.blockSignals(True)
            btn.setChecked(key == color)
            btn.blockSignals(False)

    def set_highlighter_mode(self, enabled: bool, color: str | None = None):
        if color is not None:
            self.set_highlighter_color(color)
        self.highlighter_mode = bool(enabled)
        if self.highlighter_mode:
            self.hide_floating_bar()
        self._sync_highlighter_overlays()

    def pending_highlight_count(self) -> int:
        return sum(len(items) for items in self.pending_highlights.values())

    def pending_highlights_map(self) -> dict[int, list[dict]]:
        return {
            int(p): [{"rect": tuple(it["rect"]), "color": it["rgb"]} for it in items]
            for p, items in sorted(self.pending_highlights.items())
            if items
        }

    def stage_highlight_selection(self) -> int:
        """Stage current drag selection rects into pending_highlights using active swatch color."""
        from pro_tools import HIGHLIGHT_PALETTE
        if not self.selection:
            return 0
        rgb = HIGHLIGHT_PALETTE.get(self.highlighter_color, HIGHLIGHT_PALETTE["yellow"])
        pages = self.selection_pages or {}
        if len(pages) > 1:
            page_rects = {int(p): list(pr[1]) for p, pr in pages.items() if pr and pr[1]}
        else:
            page_idx, _text, payload = self.selection
            rects = payload[1] if payload and len(payload) > 1 else []
            page_rects = {int(page_idx): list(rects)} if rects else {}
        added: list[tuple[int, dict]] = []
        for p_idx, rects in page_rects.items():
            bucket = self.pending_highlights.setdefault(p_idx, [])
            for r in rects:
                item = {"rect": tuple(float(v) for v in r), "color": self.highlighter_color, "rgb": rgb}
                bucket.append(item)
                added.append((p_idx, item))
        if added:
            self._highlight_history.append(added)
            self.clear_selection()
            self._sync_highlighter_overlays()
        return len(added)

    def undo_last_staged_highlight(self) -> bool:
        if not self._highlight_history:
            return False
        batch = self._highlight_history.pop()
        for p_idx, item in reversed(batch):
            bucket = self.pending_highlights.get(p_idx)
            if bucket and item in bucket:
                bucket.remove(item)
            if not bucket:
                self.pending_highlights.pop(p_idx, None)
        self._sync_highlighter_overlays()
        return True

    def clear_staged_highlights(self):
        self.pending_highlights.clear()
        self._highlight_history.clear()
        self._sync_highlighter_overlays()

    def _sync_highlighter_overlays(self):
        for i, label in enumerate(self.page_labels):
            label.pending_highlights = list(self.pending_highlights.get(i, ()))
            label.update()
        total = self.pending_highlight_count()
        if self.highlighter_mode or total > 0:
            if total > 0:
                self.highlighter_bar_label.setText(f"{tr('Vurgulayıcı etkin')} ({total})")
            else:
                self.highlighter_bar_label.setText(tr("Metni sürükleyerek art arda vurgulayın"))
            self.hl_undo_btn.setEnabled(bool(self._highlight_history))
            self.hl_save_btn.setEnabled(total > 0)
            self.hl_clear_btn.setEnabled(total > 0)
            self.highlighter_bar.show()
        else:
            self.highlighter_bar.hide()
        self._emit_dirty_if_changed()

    # ---- Stage 3: Canvas-native direct text box & inline form editing ----

    def set_direct_textbox_mode(self, enabled: bool):
        self.direct_textbox_mode = bool(enabled)
        for label in self.page_labels:
            label.set_direct_textbox_mode(self.direct_textbox_mode)
            label._suppress_form_click = self.direct_textbox_mode

    def open_inline_textbox(self, page_index: int, pdf_x: float, pdf_y: float):
        if not (0 <= page_index < len(self.page_labels)):
            return
        if self._active_textbox_overlay is not None:
            try:
                self._active_textbox_overlay._cancel()
            except RuntimeError:
                pass
            self._active_textbox_overlay = None
        page_label = self.page_labels[page_index]
        page_size = self.page_sizes[page_index]
        overlay = InlineTextBoxOverlay(page_index, (pdf_x, pdf_y), page_size, parent=page_label)
        px = max(4, min(max(4, page_label.width() - overlay.width() - 4), int(pdf_x * page_label.zoom)))
        py = max(4, min(max(4, page_label.height() - overlay.height() - 4), int(pdf_y * page_label.zoom)))
        overlay.move(px, py)
        overlay.committed.connect(self._on_inline_textbox_committed)
        overlay.cancelled.connect(self._clear_inline_textbox_ref)
        self._active_textbox_overlay = overlay
        overlay.show()
        overlay.raise_()
        overlay.editor.setFocus()

    def _clear_inline_textbox_ref(self):
        self._active_textbox_overlay = None

    def _on_inline_textbox_committed(self, page_index: int, rect: tuple, text: str, fontsize: int, rgb: tuple):
        self._active_textbox_overlay = None
        self.direct_textbox_committed.emit(page_index, rect, text, fontsize, rgb)

    def page_form_fields(self, index: int) -> list[dict]:
        """Return editable PDF form widgets ordered naturally top-to-bottom, left-to-right."""
        if index not in self._form_fields_cache:
            items: list[dict] = []
            try:
                with fitz.open(self.path) as doc:
                    if doc.needs_pass and not doc.authenticate(self.password or ""):
                        self._form_fields_cache[index] = []
                        return []
                    if 0 <= index < len(doc):
                        page = doc[index]
                        editable = {
                            fitz.PDF_WIDGET_TYPE_TEXT,
                            fitz.PDF_WIDGET_TYPE_CHECKBOX,
                            fitz.PDF_WIDGET_TYPE_COMBOBOX,
                            fitz.PDF_WIDGET_TYPE_LISTBOX,
                        }
                        for w in (page.widgets() or ()):
                            if w.field_type not in editable:
                                continue
                            if getattr(w, "field_flags", 0) & fitz.PDF_FIELD_IS_READ_ONLY:
                                continue
                            rect = tuple(float(v) for v in w.rect)
                            if w.field_type == fitz.PDF_WIDGET_TYPE_CHECKBOX:
                                val = str(w.field_value or "").lower() not in ("", "off", "0", "false")
                            else:
                                val = str(w.field_value or "")
                            items.append({
                                "page": index,
                                "xref": int(w.xref),
                                "name": str(w.field_name or ""),
                                "type": int(w.field_type),
                                "value": val,
                                "rect": rect,
                                "choices": list(w.choice_values or []),
                                "maxlen": int(w.text_maxlen or 0),
                            })
            except Exception:
                items = []
            items.sort(key=lambda f: (round(f["rect"][1] / 6.0), f["rect"][0]))
            self._form_fields_cache[index] = items
        return self._form_fields_cache[index]

    def pending_form_updates_list(self) -> list[dict]:
        return list(self.pending_form_updates.values())

    def clear_pending_form_updates(self):
        self._close_inline_form_editor(commit=False)
        self.pending_form_updates.clear()
        self._sync_form_overlays()

    def _toggle_form_checkbox(self, page_index: int, field: dict):
        key = (int(page_index), int(field["xref"]))
        cur = self.pending_form_updates[key]["value"] if key in self.pending_form_updates else bool(field["value"])
        new_val = not bool(cur)
        self.pending_form_updates[key] = {
            "page": int(page_index),
            "xref": int(field["xref"]),
            "name": str(field["name"]),
            "value": bool(new_val),
        }
        self._sync_form_overlays()

    def _open_inline_form_editor(self, page_index: int, field: dict):
        self._close_inline_form_editor(commit=True)
        if not (0 <= page_index < len(self.page_labels)):
            return
        page_label = self.page_labels[page_index]
        key = (int(page_index), int(field["xref"]))
        current_val = self.pending_form_updates[key]["value"] if key in self.pending_form_updates else field["value"]
        x0, y0, x1, y1 = field["rect"]
        rx, ry = int(x0 * page_label.zoom), int(y0 * page_label.zoom)
        rw = max(60, int((x1 - x0) * page_label.zoom))
        rh = max(24, int((y1 - y0) * page_label.zoom))

        if field["type"] in (fitz.PDF_WIDGET_TYPE_COMBOBOX, fitz.PDF_WIDGET_TYPE_LISTBOX) and field["choices"]:
            editor = QComboBox(page_label)
            editor.addItems([str(c) for c in field["choices"]])
            idx = editor.findText(str(current_val))
            if idx >= 0:
                editor.setCurrentIndex(idx)
        else:
            editor = QLineEdit(page_label)
            editor.setText(str(current_val))
            if field["maxlen"] > 0:
                editor.setMaxLength(field["maxlen"])
            editor.returnPressed.connect(lambda: self._close_inline_form_editor(commit=True))

        editor.setGeometry(rx, ry, rw, rh)
        editor.installEventFilter(self)
        self._active_form_editor = editor
        self._active_form_meta = (int(page_index), field)
        editor.show()
        editor.raise_()
        editor.setFocus()
        if isinstance(editor, QLineEdit):
            editor.selectAll()

    def _close_inline_form_editor(self, *, commit: bool):
        editor = self._active_form_editor
        meta = self._active_form_meta
        self._active_form_editor = None
        self._active_form_meta = None
        if editor is None or meta is None:
            return
        page_index, field = meta
        if commit:
            val = editor.currentText() if isinstance(editor, QComboBox) else editor.text()
            key = (int(page_index), int(field["xref"]))
            self.pending_form_updates[key] = {
                "page": int(page_index),
                "xref": int(field["xref"]),
                "name": str(field["name"]),
                "value": str(val),
            }
        try:
            editor.removeEventFilter(self)
            editor.hide()
            editor.deleteLater()
        except RuntimeError:
            pass
        if commit:
            self._sync_form_overlays()

    def _advance_inline_form_field(self, step: int):
        meta = self._active_form_meta
        if meta is None:
            return
        page_index, cur_field = meta
        fields = [
            f for f in self.page_form_fields(page_index)
            if f["type"] != fitz.PDF_WIDGET_TYPE_CHECKBOX
        ]
        if not fields:
            self._close_inline_form_editor(commit=True)
            return
        cur_xref = int(cur_field["xref"])
        idx = next((i for i, f in enumerate(fields) if int(f["xref"]) == cur_xref), 0)
        next_field = fields[(idx + step) % len(fields)]
        self._close_inline_form_editor(commit=True)
        self._open_inline_form_editor(page_index, next_field)

    def eventFilter(self, obj, event):
        if obj is self._active_form_editor and event.type() == QEvent.Type.KeyPress:
            if event.key() == Qt.Key.Key_Tab:
                self._advance_inline_form_field(1)
                return True
            if event.key() == Qt.Key.Key_Backtab:
                self._advance_inline_form_field(-1)
                return True
            if event.key() == Qt.Key.Key_Escape:
                self._close_inline_form_editor(commit=False)
                return True
        return super().eventFilter(obj, event)

    def _sync_form_overlays(self):
        for i, label in enumerate(self.page_labels):
            label.pending_form_values = {
                xref: data["value"]
                for (p, xref), data in self.pending_form_updates.items()
                if p == i
            }
            label.update()
        total = len(self.pending_form_updates)
        if total > 0:
            self.form_edit_bar_label.setText(f"{tr('Form düzenlendi')} ({total} {tr('alan')})")
            self.form_edit_bar.show()
        else:
            self.form_edit_bar.hide()
        self._emit_dirty_if_changed()

    # ---- Freehand ink drawing mode ----

    def set_ink_color(self, color: str):
        from pro_tools import INK_PALETTE
        if color not in INK_PALETTE:
            color = "red"
        self.ink_color = color
        rgb = INK_PALETTE[color]
        for key, btn in self._ink_swatch_btns.items():
            btn.blockSignals(True)
            btn.setChecked(key == color)
            btn.blockSignals(False)
        for label in self.page_labels:
            label.ink_color_rgb = rgb

    def set_ink_width(self, width: float):
        self.ink_width = max(0.5, min(16.0, float(width)))
        for label in self.page_labels:
            label.ink_width = self.ink_width

    def set_ink_draw_mode(self, enabled: bool):
        from pro_tools import INK_PALETTE
        self.ink_draw_mode = bool(enabled)
        rgb = INK_PALETTE.get(self.ink_color, INK_PALETTE["red"])
        for label in self.page_labels:
            label.ink_color_rgb = rgb
            label.ink_width = self.ink_width
            label.set_ink_draw_mode(self.ink_draw_mode)
            label._suppress_form_click = self.ink_draw_mode or self.direct_textbox_mode
        if self.ink_draw_mode:
            self.hide_floating_bar()
        self._sync_ink_overlays()

    def pending_ink_count(self) -> int:
        return sum(len(items) for items in self.pending_ink.values())

    def pending_ink_map(self) -> dict[int, list[dict]]:
        return {
            int(p): [
                {"points": list(it["points"]), "color": it["rgb"], "width": it["width"], "opacity": 1.0}
                for it in items
            ]
            for p, items in sorted(self.pending_ink.items())
            if items
        }

    def add_ink_stroke(self, page_index: int, points: list):
        from pro_tools import INK_PALETTE
        if len(points) < 2:
            return
        rgb = INK_PALETTE.get(self.ink_color, INK_PALETTE["red"])
        stroke = {
            "points": [(float(p[0]), float(p[1])) for p in points],
            "color": self.ink_color,
            "rgb": rgb,
            "width": float(self.ink_width),
        }
        self.pending_ink.setdefault(int(page_index), []).append(stroke)
        self._ink_history.append((int(page_index), stroke))
        self._sync_ink_overlays()

    def undo_last_ink_stroke(self) -> bool:
        if not self._ink_history:
            return False
        p_idx, stroke = self._ink_history.pop()
        bucket = self.pending_ink.get(p_idx)
        if bucket and stroke in bucket:
            bucket.remove(stroke)
        if not bucket:
            self.pending_ink.pop(p_idx, None)
        self._sync_ink_overlays()
        return True

    def clear_staged_ink(self):
        self.pending_ink.clear()
        self._ink_history.clear()
        self._sync_ink_overlays()

    def _sync_ink_overlays(self):
        for i, label in enumerate(self.page_labels):
            label.pending_ink_strokes = list(self.pending_ink.get(i, ()))
            label.update()
        total = self.pending_ink_count()
        if self.ink_draw_mode or total > 0:
            self.ink_bar_label.setText(
                f"{tr('Serbest çizim kalemi')} ({total})" if total > 0 else tr("Sayfa üzerinde sürükleyerek çizin")
            )
            self.ink_undo_btn.setEnabled(bool(self._ink_history))
            self.ink_save_btn.setEnabled(total > 0)
            self.ink_clear_btn.setEnabled(total > 0)
            self.ink_bar.show()
        else:
            self.ink_bar.hide()
        self._emit_dirty_if_changed()

    def render(self):
        self._resize_pages()

    def _resize_pages(self):
        self.hide_floating_bar()
        center = self.scroll.verticalScrollBar().value() + self.scroll.viewport().height() / 2
        old_i = self.index
        old_y = self.page_labels[old_i].y()
        offset = (center - old_y) / max(1, self.page_labels[old_i].height())
        for i, label in enumerate(self.page_labels):
            label.clear()
            label.zoom = self.zoom
            label.appearance = self.preferences.appearance
            label.setText(f'Sayfa {i + 1}')
            w, h = self.page_sizes[i]
            label.setFixedSize(max(1, int(w * self.zoom)), max(1, int(h * self.zoom)))
        self.stack.layout().activate()
        self.scroll.verticalScrollBar().setValue(int(self.page_labels[old_i].y() + self.page_labels[old_i].height() * offset - self.scroll.viewport().height() / 2))
        self._render_visible()

    def fit_width(self):
        width = self.page_sizes[self.index][0]
        if self.facing_mode:
            self.zoom = max(.25, min(4, (self.scroll.viewport().width() - 88) / max(1.0, width * 2)))
        else:
            self.zoom = max(.25, min(4, (self.scroll.viewport().width() - 68) / max(1.0, width)))
        self._resize_pages()

    def fit_page(self):
        width, height = self.page_sizes[self.index]
        vp = self.scroll.viewport()
        w_avail = (vp.width() - 88) / max(1.0, width * (2 if self.facing_mode else 1))
        h_avail = (vp.height() - 48) / max(1.0, height)
        self.zoom = max(.25, min(4, min(w_avail, h_avail)))
        self._resize_pages()

    def close(self):
        if hasattr(self, "_timer"):
            self._timer.stop()
        if hasattr(self, "_drag_scroll_timer"):
            self._drag_scroll_timer.stop()
        if hasattr(self, "_thumb_drain_timer"):
            self._thumb_drain_timer.stop()
        if hasattr(self, "_thumb_stop"):
            self._thumb_stop.set()
        if getattr(self, "_thumb_thread", None) is not None and self._thumb_thread.is_alive():
            self._thumb_thread.join(timeout=2.0)
        if hasattr(self, "_thumb_lock") and hasattr(self, "_thumb_ready_queue"):
            with self._thumb_lock:
                self._thumb_ready_queue.clear()
        if hasattr(self, "translation_popover"):
            self.translation_popover.shutdown()
        if hasattr(self, "_pixmap_cache"):
            self._pixmap_cache.clear()
        if getattr(self.pdf, "raw", None):
            self.pdf.close()
        return super().close()
