"""Interactive PDF page canvas, 4-tab Quantoria Studio sidebar, hand/facing modes, clickable links."""
from __future__ import annotations

from pathlib import Path
from collections import OrderedDict
import sys
import time

import fitz
import pypdfium2 as pdfium
from PySide6.QtCore import QEvent, QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QFrame, QGridLayout, QHBoxLayout, QLabel, QListWidget,
    QListWidgetItem, QMenu, QPushButton, QSplitter, QTabWidget, QToolButton, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout, QWidget,
)

from annotation_manager import _ANNOT_LABELS
from pdf_core import selected_word_range, selected_word_range_multipage, words_on_page
from pdf_rendering import render_page_pixmap as _pixmap_from_page
from pdf_scroll_area import PdfScrollArea
from selection_gestures import select_line_at, select_paragraph_at, select_word_at
from studio_preferences import Preferences
from translation_popover import TranslationPopover
from ui_languages import tr
from ui_theme import command_icon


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
    link_hovered = Signal(str)
    pan_requested = Signal(int, int)
    drag_started = Signal(int, float, float, bool)
    drag_moved = Signal(int, object)
    drag_finished = Signal(int, object)

    def __init__(self, page_index, words_provider, links_provider=None):
        super().__init__()
        self.page_index = page_index
        self.words_provider = words_provider
        self.links_provider = links_provider
        self.zoom = 1.0
        self.interaction_mode = "select"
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
        self._hovered_link_hint = ""
        self.search_rects = []
        self.current_search_rect = None
        self.speech_rects = []
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setCursor(Qt.CursorShape.IBeamCursor)
        self.setMouseTracking(True)
        self.setStyleSheet('background:white; border:1px solid #d3dae5;')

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
        if event.button() == Qt.MouseButton.LeftButton:
            if self.interaction_mode == "hand":
                self._pan_last = event.globalPosition()
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
                event.accept()
                return
            point = self._pdf_point(event.position())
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
        if (event.buttons() & Qt.MouseButton.LeftButton):
            if self.interaction_mode == "hand" and self._pan_last is not None:
                delta = event.globalPosition() - self._pan_last
                self._pan_last = event.globalPosition()
                self.pan_requested.emit(int(round(delta.x())), int(round(delta.y())))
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
        elif self.interaction_mode == "select" and self.links_provider is not None:
            link = self._link_at(self._pdf_point(event.position()))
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
        if event.button() == Qt.MouseButton.LeftButton:
            if self.interaction_mode == "hand":
                self._pan_last = None
                self.setCursor(Qt.CursorShape.OpenHandCursor)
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
            painter.setBrush(QColor(50, 120, 255, 90))
            for x0, y0, x1, y1 in rects:
                painter.drawRect(int(x0 * self.zoom), int(y0 * self.zoom), max(1, int((x1 - x0) * self.zoom)), max(1, int((y1 - y0) * self.zoom)))
        if self.speech_rects:
            painter.setBrush(QColor(16, 185, 129, 85))
            painter.setPen(QPen(QColor(5, 150, 105, 190), 1.5))
            for x0, y0, x1, y1 in self.speech_rects:
                painter.drawRect(int(x0 * self.zoom) - 2, int(y0 * self.zoom) - 1, max(1, int((x1 - x0) * self.zoom)) + 4, max(1, int((y1 - y0) * self.zoom)) + 2)
        painter.end()

    def _context_menu(self):
        menu = QMenu(self)
        actions = [
            ('Kopyala', 'copy'),
            ('Biçimlendirmeyle birlikte kopyala', 'copy_rich'),
            ('Alıntı olarak kopyala (APA 7)', 'quote'),
            ('Kaynakça ve Alıntı (APA 7 / BibTeX / RIS)…', 'citation'),
            ('Seçimi dışa aktar…', 'export_selection'),
            ('Buradan sesli oku', 'read_from_here'),
            ('---', ''),
            ('Metni düzenle…', 'edit'),
            ('Bu bloğu düzenle…', 'edit_block'),
            ('Metni vurgula', 'highlight'),
            ('Metnin üstünü çiz', 'strikeout'),
            ('Metni değiştirmek için not ekle…', 'replacement_note'),
            ('Metne not ekle…', 'comment'),
            ('---', ''),
            ('Yer imi ekle…', 'bookmark'),
            ('Bağlantı oluştur…', 'link'),
            ('---', ''),
            ('Akıllı düzeltme öner…', 'smart_fix'),
            ('Türkçe yazımı kontrol et…', 'spellcheck'),
            ('Seçili metni çevir…', 'translate'),
            ('DOI / kaynak kontrolü…', 'source_check'),
            ('---', ''),
            ('Seçili metni sil', 'delete'),
            ('Panodaki metni ekle', 'paste'),
        ]
        for title, key in actions:
            if title == '---':
                menu.addSeparator()
                continue
            action = menu.addAction(command_icon(key), title)
            # Bookmark, paste, read-from-here, block edit, and citation dialog work without text selection.
            enabled = bool(self._selection_available()) or key in {'bookmark', 'paste', 'read_from_here', 'edit_block', 'citation'}
            action.setEnabled(enabled)
            action.triggered.connect(lambda checked=False, k=key: self.context_action.emit(k, self.page_index, *self.last_click))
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
    annotation_delete_requested = Signal(int, int)
    annotations_export_requested = Signal()
    attachment_add_requested = Signal()
    attachment_extract_requested = Signal(str)
    attachment_delete_requested = Signal(str)
    external_link_requested = Signal(str)
    link_hovered = Signal(str)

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
        self.interaction_mode = "select"
        self.facing_mode = False
        self.selection = None
        self.selection_pages = {}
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

        self.thumbs = QListWidget()
        self.thumbs.setIconSize(QSize(90, 124))
        self.thumbs.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.thumbs.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.thumbs.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.thumbs.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.thumbs.customContextMenuRequested.connect(self._on_thumb_context_menu)
        self.thumbs.model().rowsMoved.connect(self._on_thumbs_reordered)
        self.thumbs.currentRowChanged.connect(self.goto_row)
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
        cm_btns.addWidget(cm_edit)
        cm_btns.addWidget(cm_del)
        cm_btns.addWidget(cm_exp)
        cm_l.addLayout(cm_btns)
        self.comments_list = QListWidget()
        self.comments_list.setProperty("interfaceUserItems", True)
        self.comments_list.setWordWrap(True)
        self.comments_list.itemClicked.connect(self._on_comment_clicked)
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
        self.attachments_list.setProperty("interfaceUserItems", True)
        self.attachments_list.setWordWrap(True)
        at_l.addWidget(self.attachments_list, 1)
        self.sidebar.addTab(at_w, command_icon("paperclip"), "Ekler")

        self.scroll = PdfScrollArea()
        self.scroll.zoom_requested.connect(self._wheel_zoom)
        self.scroll.setWidgetResizable(True)
        self.scroll.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        self.scroll.setStyleSheet('QScrollArea {background:#dfe6f0; border:0;}')
        self.stack = QWidget()
        self.stack.setStyleSheet('background:#dfe6f0;')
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

        self.splitter = QSplitter()
        self.splitter.addWidget(self.sidebar)
        self.splitter.addWidget(self.scroll)
        self.splitter.setStretchFactor(1, 1)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.splitter)

        self._make_thumbs()
        self._create_pages()
        self.refresh_sidebar_panels()
        QTimer.singleShot(0, self._render_visible)

    def _on_bookmark_clicked(self, item: QTreeWidgetItem, _col: int):
        page_num = item.data(0, Qt.ItemDataRole.UserRole)
        if isinstance(page_num, int) and page_num >= 1:
            self.goto(page_num - 1)

    def _on_comment_clicked(self, item: QListWidgetItem):
        data = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(data, dict) and "page" in data:
            self.goto(int(data["page"]))

    def refresh_theme_icons(self):
        for idx, key in enumerate(("pages", "bookmark", "note", "paperclip")):
            if idx < self.sidebar.count():
                self.sidebar.setTabIcon(idx, command_icon(key))
        if hasattr(self, "thumbs_save_btn"):
            self.thumbs_save_btn.setIcon(command_icon("save"))

    def has_unsaved_thumb_order(self) -> bool:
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

                # Comments / Annotations
                annot_count = 0
                for page_idx, page in enumerate(doc):
                    for annot in page.annots() or ():
                        annot_count += 1
                        kind_id = int(annot.type[0]) if annot.type else -1
                        kind_name = annot.type[1] if annot.type and len(annot.type) > 1 else "Açıklama"
                        label = _ANNOT_LABELS.get(kind_id, kind_name)
                        info = annot.info or {}
                        author = str(info.get("title") or "").strip()
                        content = str(info.get("content") or "").strip()
                        head = f"S.{page_idx + 1} · {label}" + (f" ({author})" if author else "")
                        snippet = content[:90] + ("…" if len(content) > 90 else "")
                        it = QListWidgetItem(f"{head}\n{snippet}" if snippet else head)
                        it.setData(Qt.ItemDataRole.UserRole, {
                            "page": page_idx,
                            "xref": int(annot.xref),
                            "content": content,
                        })
                        self.comments_list.addItem(it)
                if not annot_count:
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
        self.thumbs.blockSignals(True)
        for i in range(len(self.pdf)):
            item = QListWidgetItem(f'Sayfa {i + 1}')
            item.setData(Qt.ItemDataRole.UserRole, i)
            self.thumbs.addItem(item)
        self.thumbs.blockSignals(False)
        self._sync_thumb_save_button()

    def _create_pages(self):
        for i in range(len(self.pdf)):
            page = self.pdf[i]
            try:
                width, height = page.get_size()
            finally:
                page.close()
            self.page_sizes.append((width, height))
            label = ClickablePage(i, self.page_words, self.page_links)
            label.zoom = self.zoom
            label._managed_selection = True
            label._has_document_selection = lambda: bool(self.selection)
            label.set_interaction_mode(self.interaction_mode)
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
            label.link_clicked.connect(self._handle_link_click)
            label.link_hovered.connect(self.link_hovered.emit)
            label.setText(f'Sayfa {i + 1} yükleniyor…')
            label.setFixedSize(max(1, int(width * self.zoom)), max(1, int(height * self.zoom)))
            self.page_labels.append(label)
        self._rebuild_page_grid()

    def page_words(self, index):
        if index not in self._words_cache:
            self._words_cache[index] = words_on_page(self.path, index, self.password)
        self._words_cache.move_to_end(index)
        while len(self._words_cache) > 32:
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
        while len(self._links_cache) > 64:
            self._links_cache.popitem(last=False)
        return self._links_cache[index]

    def _set_selection(self, page, text, payload):
        self.selection = (page, text, payload) if text and payload else None
        self.selection_pages = {page: payload} if text and payload else {}
        self._selection_end_page = page if text and payload else None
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
                link = self.page_labels[origin_page]._link_at(target_pt)
                if link:
                    self._handle_link_click(link)
            return

        self._apply_multipage_selection(anc_page, anc_pt, target_page, target_pt)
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
        item = self.thumbs.item(self.row_for_page(i))
        if item and item.icon().isNull():
            render_fn = getattr(sys.modules.get("main"), "_pixmap_from_page", _pixmap_from_page)
            page = self.pdf[i]
            try:
                width, height = page.get_size()
                item.setIcon(QIcon(render_fn(page, min(90 / width, 124 / height))))
            finally:
                page.close()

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
        top = self.scroll.verticalScrollBar().value()
        bottom = top + self.scroll.viewport().height()
        visible = []
        current = self.index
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
            if i in keep:
                pixel_ratio = label.devicePixelRatioF()
                render_key = (round(self.zoom, 6), round(pixel_ratio, 4), self.preferences.render_quality, self.preferences.appearance)
                if (label.pixmap() is None or label.pixmap().isNull()
                        or getattr(label, '_render_key', None) != render_key):
                    page = self.pdf[i]
                    try:
                        label.setPixmap(render_fn(
                            page, self.zoom, device_pixel_ratio=pixel_ratio,
                            quality=self.preferences.render_quality, appearance=self.preferences.appearance))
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
        if hasattr(self, "translation_popover"):
            self.translation_popover.shutdown()
        if getattr(self.pdf, "raw", None):
            self.pdf.close()
        return super().close()
