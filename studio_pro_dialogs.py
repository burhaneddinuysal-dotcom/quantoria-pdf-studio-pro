"""Pro UI dialogs for Content/Vector Editing, Page Engineering, Visual Diff, Enterprise & Forms."""
from __future__ import annotations

import math
from pathlib import Path
from PySide6.QtCore import Qt, QPointF, QRectF, QSettings, QThread, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPolygonF, QPixmap
from PySide6.QtWidgets import (
    QCheckBox, QColorDialog, QComboBox, QDialog, QDoubleSpinBox, QFileDialog,
    QFormLayout, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QScrollArea,
    QSpinBox, QSplitter, QTabWidget, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
)
import fitz

from ui_languages import tr
from ui_theme import STYLE, dialog_stylesheet, is_dark_parent


class _BlockPreviewCanvas(QLabel):
    """Clickable page preview highlighting text blocks and emitting block index on click."""
    block_clicked = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.base_pixmap: QPixmap | None = None
        self.scale_x = 1.0
        self.scale_y = 1.0
        self.blocks: list[dict] = []
        self.selected_idx = -1

    def set_preview(self, pixmap: QPixmap, page_w: float, page_h: float, blocks: list[dict], selected_idx: int = -1):
        self.base_pixmap = pixmap
        self.setFixedSize(pixmap.size())
        self.scale_x = pixmap.width() / max(1.0, page_w)
        self.scale_y = pixmap.height() / max(1.0, page_h)
        self.blocks = blocks
        self.selected_idx = selected_idx
        self._redraw()

    def set_selected(self, idx: int):
        self.selected_idx = idx
        self._redraw()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.base_pixmap is not None:
            px = event.position().x() / max(1e-6, self.scale_x)
            py = event.position().y() / max(1e-6, self.scale_y)
            for idx, b in enumerate(self.blocks):
                x0, y0, x1, y1 = b["bbox"]
                if x0 <= px <= x1 and y0 <= py <= y1:
                    self.block_clicked.emit(idx)
                    event.accept()
                    return
        super().mousePressEvent(event)

    def _redraw(self):
        if self.base_pixmap is None:
            return
        pm = self.base_pixmap.copy()
        painter = QPainter(pm)
        for idx, b in enumerate(self.blocks):
            x0, y0, x1, y1 = b["bbox"]
            rect = QRectF(x0 * self.scale_x, y0 * self.scale_y, (x1 - x0) * self.scale_x, (y1 - y0) * self.scale_y)
            if idx == self.selected_idx:
                painter.setPen(QPen(QColor("#2563eb"), 2.5))
                painter.setBrush(QColor(37, 99, 235, 45))
            else:
                painter.setPen(QPen(QColor(100, 116, 139, 130), 1, Qt.PenStyle.DashLine))
                painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(rect)
        painter.end()
        self.setPixmap(pm)


class BlockEditorDialog(QDialog):
    """Multi-line text block editor with clickable preview, system fonts, and auto background matching."""

    def __init__(self, path: str, page_index: int = 0, password: str | None = None, parent=None, click_point=None):
        super().__init__(parent)
        self.path = path
        self.password = password
        self.click_point = click_point
        self.chosen_color = (0.0, 0.0, 0.0)
        self.blocks = []
        self.setWindowTitle("Quantoria • Akıllı Blok Metin Düzenleyici")
        self.setStyleSheet(dialog_stylesheet(
            parent,
            extra_light="QDialog { background:#f3f5fa; }",
            extra_dark="QDialog { background:#0f172a; }",
        ))
        self.resize(1120, 680)

        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(QLabel("Sayfa:"))
        self.page_spin = QSpinBox()
        with fitz.open(path) as doc:
            if doc.needs_pass and password:
                doc.authenticate(password)
            self.page_spin.setRange(1, max(1, len(doc)))
        self.page_spin.setValue(page_index + 1)
        top.addWidget(self.page_spin)
        refresh_btn = QPushButton("Blokları Yükle")
        refresh_btn.clicked.connect(self._load_blocks)
        top.addWidget(refresh_btn)
        self.match_bg_chk = QCheckBox("Arka plan rengini otomatik eşleştir")
        self.match_bg_chk.setChecked(True)
        top.addWidget(self.match_bg_chk)
        top.addStretch()
        layout.addLayout(top)

        split = QSplitter(Qt.Orientation.Horizontal)
        self.block_list = QListWidget()
        self.block_list.setProperty("interfaceUserItems", True)
        self.block_list.currentRowChanged.connect(self._on_select)
        split.addWidget(self.block_list)

        preview_scroll = QScrollArea()
        preview_scroll.setWidgetResizable(False)
        self.preview_canvas = _BlockPreviewCanvas()
        self.preview_canvas.block_clicked.connect(self.block_list.setCurrentRow)
        preview_scroll.setWidget(self.preview_canvas)
        split.addWidget(preview_scroll)

        right = QWidget()
        rlay = QVBoxLayout(right)
        controls = QHBoxLayout()
        self.font_box = QComboBox()
        self.font_box.setProperty("interfaceUserItems", True)
        from content_editor import discover_system_fonts
        self.font_box.addItems(list(discover_system_fonts().keys()))
        self.size_spin = QDoubleSpinBox()
        self.size_spin.setRange(6.0, 72.0)
        self.size_spin.setValue(11.0)
        self.align_box = QComboBox()
        self.align_box.addItem("Sol", 0)
        self.align_box.addItem("Orta", 1)
        self.align_box.addItem("Sağ", 2)
        self.align_box.addItem("İki yana", 3)
        self.color_btn = QPushButton("Renk")
        self.color_btn.clicked.connect(self._pick_color)
        controls.addWidget(QLabel("Font:"))
        controls.addWidget(self.font_box)
        controls.addWidget(QLabel("Punto:"))
        controls.addWidget(self.size_spin)
        controls.addWidget(QLabel("Hiza:"))
        controls.addWidget(self.align_box)
        controls.addWidget(self.color_btn)
        rlay.addLayout(controls)

        self.editor = QPlainTextEdit()
        self.editor.setPlaceholderText("Düzenlenecek metin bloğunu soldan veya önizlemeden seçin…")
        rlay.addWidget(self.editor, 1)
        split.addWidget(right)
        split.setSizes([250, 400, 450])
        layout.addWidget(split, 1)

        btns = QHBoxLayout()
        btns.addStretch()
        cancel = QPushButton("İptal")
        cancel.setObjectName("secondary")
        cancel.clicked.connect(self.reject)
        apply_btn = QPushButton("Bloğu Güncelle ve Kaydet")
        apply_btn.clicked.connect(self._accept_if_valid)
        btns.addWidget(cancel)
        btns.addWidget(apply_btn)
        layout.addLayout(btns)

        self.page_spin.valueChanged.connect(self._load_blocks)
        self._load_blocks()

    def _load_blocks(self):
        from content_editor import list_text_blocks
        self.block_list.clear()
        self.editor.clear()
        page_idx = self.page_spin.value() - 1
        try:
            self.blocks = list_text_blocks(self.path, page_idx, self.password)
        except Exception as exc:
            QMessageBox.warning(self, "Blok Okuma", str(exc))
            self.blocks = []
            return
        for b in self.blocks:
            preview = " ".join(b["text"].split())[:65]
            tag = " [Tablo]" if b.get("in_table") else ""
            self.block_list.addItem(f"#{b['index'] + 1} ({b['font_size']}pt){tag} — {preview}")
        initial_row = 0
        if self.click_point is not None and self.blocks:
            px, py = float(self.click_point[0]), float(self.click_point[1])
            matched = next(
                (
                    idx for idx, b in enumerate(self.blocks)
                    if (b["bbox"][0] - 4.0) <= px <= (b["bbox"][2] + 4.0)
                    and (b["bbox"][1] - 4.0) <= py <= (b["bbox"][3] + 4.0)
                ),
                None,
            )
            if matched is None:
                matched = min(
                    range(len(self.blocks)),
                    key=lambda i: (
                        ((self.blocks[i]["bbox"][0] + self.blocks[i]["bbox"][2]) / 2.0 - px) ** 2
                        + ((self.blocks[i]["bbox"][1] + self.blocks[i]["bbox"][3]) / 2.0 - py) ** 2
                    ),
                )
            initial_row = matched
            self.click_point = None
        try:
            with fitz.open(self.path) as doc:
                if doc.needs_pass and self.password:
                    doc.authenticate(self.password)
                page = doc[page_idx]
                pix = page.get_pixmap(dpi=85, alpha=False)
                img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format.Format_RGB888).copy()
                self.preview_canvas.set_preview(
                    QPixmap.fromImage(img), page.rect.width, page.rect.height, self.blocks,
                    initial_row if self.blocks else -1,
                )
        except Exception:
            pass
        if self.blocks:
            self.block_list.setCurrentRow(initial_row)

    def _on_select(self, row: int):
        self.preview_canvas.set_selected(row)
        if 0 <= row < len(self.blocks):
            b = self.blocks[row]
            self.editor.setPlainText(b["text"])
            self.size_spin.setValue(max(6.0, min(72.0, float(b["font_size"]))))
            self.chosen_color = tuple(b["color"])
            matched_font = b.get("font_name")
            if matched_font:
                idx = self.font_box.findText(matched_font)
                if idx >= 0:
                    self.font_box.setCurrentIndex(idx)

    def _pick_color(self):
        initial = QColor.fromRgbF(*self.chosen_color)
        col = QColorDialog.getColor(initial, self, "Metin Rengi")
        if col.isValid():
            self.chosen_color = (col.redF(), col.greenF(), col.blueF())

    def _accept_if_valid(self):
        if self.block_list.currentRow() < 0:
            QMessageBox.information(self, "Blok Seçimi", "Önce sol listeden veya önizlemeden bir metin bloğu seçin.")
            return
        self.accept()

    def selected_payload(self) -> dict:
        b = self.blocks[self.block_list.currentRow()]
        return {
            "page_index": self.page_spin.value() - 1,
            "rect": b["bbox"],
            "new_text": self.editor.toPlainText(),
            "font_name": self.font_box.currentText(),
            "font_size": self.size_spin.value(),
            "color": self.chosen_color,
            "align": self.align_box.currentData(),
            "bg_color": "auto" if self.match_bg_chk.isChecked() else None,
        }


class _VectorCanvas(QLabel):
    """Interactive PDF page canvas for drawing rectangles, circles, lines, arrows, or freehand ink."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.base_pixmap: QPixmap | None = None
        self.scale_x = 1.0
        self.scale_y = 1.0
        self.shape = "rect"
        self.stroke_rgb = (0.85, 0.15, 0.15)
        self.line_width = 2.0
        self.dragging = False
        self.start_pt = QPointF()
        self.end_pt = QPointF()
        self.ink_points: list[QPointF] = []
        self.last_geometry = None

    def set_page_image(self, pixmap: QPixmap, page_w: float, page_h: float):
        self.base_pixmap = pixmap
        self.setFixedSize(pixmap.size())
        self.scale_x = page_w / max(1, pixmap.width())
        self.scale_y = page_h / max(1, pixmap.height())
        self.last_geometry = None
        self.ink_points = []
        self._redraw()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.base_pixmap is not None:
            self.dragging = True
            self.start_pt = event.position()
            self.end_pt = event.position()
            self.ink_points = [event.position()]
            self._redraw()

    def mouseMoveEvent(self, event):
        if self.dragging:
            self.end_pt = event.position()
            if self.shape == "ink":
                self.ink_points.append(event.position())
            self._redraw()

    def mouseReleaseEvent(self, event):
        if self.dragging and event.button() == Qt.MouseButton.LeftButton:
            self.dragging = False
            self.end_pt = event.position()
            if self.shape == "ink":
                self.ink_points.append(event.position())
                self.last_geometry = [[(p.x() * self.scale_x, p.y() * self.scale_y) for p in self.ink_points]]
            elif self.shape in {"rect", "circle"}:
                x0, x1 = sorted((self.start_pt.x(), self.end_pt.x()))
                y0, y1 = sorted((self.start_pt.y(), self.end_pt.y()))
                self.last_geometry = (x0 * self.scale_x, y0 * self.scale_y, x1 * self.scale_x, y1 * self.scale_y)
            else:
                self.last_geometry = (
                    (self.start_pt.x() * self.scale_x, self.start_pt.y() * self.scale_y),
                    (self.end_pt.x() * self.scale_x, self.end_pt.y() * self.scale_y),
                )
            self._redraw()

    def _redraw(self):
        if self.base_pixmap is None:
            return
        pm = self.base_pixmap.copy()
        if self.dragging or self.last_geometry is not None:
            painter = QPainter(pm)
            col = QColor.fromRgbF(*self.stroke_rgb)
            painter.setPen(QPen(col, max(1.0, float(self.line_width))))
            if self.shape == "ink" and len(self.ink_points) >= 2:
                for i in range(1, len(self.ink_points)):
                    painter.drawLine(self.ink_points[i - 1], self.ink_points[i])
            elif self.shape == "rect":
                painter.drawRect(QRectF(self.start_pt, self.end_pt).normalized())
            elif self.shape == "circle":
                painter.drawEllipse(QRectF(self.start_pt, self.end_pt).normalized())
            elif self.shape in {"line", "arrow"}:
                painter.drawLine(self.start_pt, self.end_pt)
                if self.shape == "arrow":
                    dx = self.end_pt.x() - self.start_pt.x()
                    dy = self.end_pt.y() - self.start_pt.y()
                    dist = math.hypot(dx, dy)
                    if dist >= 6.0:
                        angle = math.atan2(dy, dx)
                        head = max(9.0, self.line_width * 4.0)
                        p1 = QPointF(
                            self.end_pt.x() - head * math.cos(angle - math.pi / 6),
                            self.end_pt.y() - head * math.sin(angle - math.pi / 6),
                        )
                        p2 = QPointF(
                            self.end_pt.x() - head * math.cos(angle + math.pi / 6),
                            self.end_pt.y() - head * math.sin(angle + math.pi / 6),
                        )
                        painter.setBrush(col)
                        painter.drawPolygon(QPolygonF([self.end_pt, p1, p2]))
            painter.end()
        self.setPixmap(pm)


class VectorAnnotDialog(QDialog):
    """Draw vector shapes (rect, circle, line, arrow, ink) onto a PDF page."""

    def __init__(self, path: str, page_index: int = 0, password: str | None = None, parent=None):
        super().__init__(parent)
        self.path = path
        self.password = password
        self.stroke_color = (0.85, 0.15, 0.15)
        self.setWindowTitle("Quantoria • Vektör Şekil ve Çizim Aracı")
        self.setStyleSheet(dialog_stylesheet(
            parent,
            extra_light="QDialog { background:#f3f5fa; }",
            extra_dark="QDialog { background:#0f172a; }",
        ))
        self.resize(840, 680)

        layout = QVBoxLayout(self)
        bar = QHBoxLayout()
        self.page_spin = QSpinBox()
        with fitz.open(path) as doc:
            if doc.needs_pass and password:
                doc.authenticate(password)
            self.page_spin.setRange(1, max(1, len(doc)))
        self.page_spin.setValue(page_index + 1)

        self.shape_box = QComboBox()
        for label, key in [("Dikdörtgen", "rect"), ("Daire / Elips", "circle"),
                           ("Ok", "arrow"), ("Çizgi", "line"), ("Serbest Kalem", "ink")]:
            self.shape_box.addItem(label, key)

        self.width_spin = QDoubleSpinBox()
        self.width_spin.setRange(0.5, 16.0)
        self.width_spin.setValue(2.0)

        color_btn = QPushButton("Çizgi Rengi")
        color_btn.clicked.connect(self._pick_color)

        bar.addWidget(QLabel("Sayfa:"))
        bar.addWidget(self.page_spin)
        bar.addWidget(QLabel("Şekil:"))
        bar.addWidget(self.shape_box)
        bar.addWidget(QLabel("Kalınlık:"))
        bar.addWidget(self.width_spin)
        bar.addWidget(color_btn)
        bar.addStretch()
        layout.addLayout(bar)

        scroll = QScrollArea()
        scroll.setWidgetResizable(False)
        self.canvas = _VectorCanvas()
        scroll.setWidget(self.canvas)
        layout.addWidget(scroll, 1)

        btns = QHBoxLayout()
        btns.addWidget(QLabel("Sayfa üzerinde fareyle sürükleyerek çizin."))
        btns.addStretch()
        cancel = QPushButton("İptal")
        cancel.clicked.connect(self.reject)
        ok = QPushButton("Şekli PDF'ye Ekle")
        ok.clicked.connect(self._accept_if_drawn)
        btns.addWidget(cancel)
        btns.addWidget(ok)
        layout.addLayout(btns)

        self.shape_box.currentIndexChanged.connect(self._sync_shape)
        self.width_spin.valueChanged.connect(self._sync_style)
        self.page_spin.valueChanged.connect(self._render_page)
        self._sync_shape()
        self._sync_style()
        self._render_page()

    def _sync_shape(self):
        self.canvas.shape = self.shape_box.currentData()
        self.canvas._redraw()

    def _sync_style(self):
        self.canvas.stroke_rgb = self.stroke_color
        self.canvas.line_width = self.width_spin.value()
        self.canvas._redraw()

    def _pick_color(self):
        col = QColorDialog.getColor(QColor.fromRgbF(*self.stroke_color), self, "Çizgi Rengi")
        if col.isValid():
            self.stroke_color = (col.redF(), col.greenF(), col.blueF())
            self._sync_style()

    def _render_page(self):
        with fitz.open(self.path) as doc:
            if doc.needs_pass and self.password:
                doc.authenticate(self.password)
            page = doc[self.page_spin.value() - 1]
            pix = page.get_pixmap(dpi=100, alpha=False)
            img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format.Format_RGB888).copy()
            self.canvas.set_page_image(QPixmap.fromImage(img), page.rect.width, page.rect.height)

    def _accept_if_drawn(self):
        if self.canvas.last_geometry is None:
            QMessageBox.information(self, "Çizim Gerekli", "Önce sayfa üzerinde fareyle bir şekil çizin.")
            return
        self.accept()

    def payload(self) -> dict:
        return {
            "page_index": self.page_spin.value() - 1,
            "shape": self.shape_box.currentData(),
            "geometry": self.canvas.last_geometry,
            "stroke_color": self.stroke_color,
            "width": self.width_spin.value(),
        }


class BookmarkEditorDialog(QDialog):
    """Interactive PDF Bookmark / Outline editor with auto-generation."""

    def __init__(self, path: str, password: str | None = None, parent=None):
        super().__init__(parent)
        self.path = path
        self.password = password
        self.auto_requested = False
        self.setWindowTitle("Quantoria • Yer İmleri (İçindekiler) Düzenleyici")
        self.setStyleSheet(dialog_stylesheet(
            parent,
            extra_light="QDialog { background:#f3f5fa; }",
            extra_dark="QDialog { background:#0f172a; }",
        ))
        self.resize(680, 520)

        layout = QVBoxLayout(self)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Seviye", "Başlık", "Sayfa"])
        self.table.horizontalHeader().setStretchLastSection(False)
        self.table.setColumnWidth(0, 80)
        self.table.setColumnWidth(1, 420)
        self.table.setColumnWidth(2, 90)
        layout.addWidget(self.table, 1)

        row = QHBoxLayout()
        add_btn = QPushButton("Yer İmi Ekle")
        add_btn.clicked.connect(lambda: self._append_row(1, "Yeni Başlık", 1))
        del_btn = QPushButton("Seçiliyi Sil")
        del_btn.clicked.connect(self._remove_row)
        auto_btn = QPushButton("Başlıklardan Otomatik Oluştur")
        auto_btn.clicked.connect(self._auto_generate)
        row.addWidget(add_btn)
        row.addWidget(del_btn)
        row.addWidget(auto_btn)
        row.addStretch()
        layout.addLayout(row)

        btns = QHBoxLayout()
        btns.addStretch()
        cancel = QPushButton("İptal")
        cancel.clicked.connect(self.reject)
        save_btn = QPushButton("Yer İmlerini Kaydet")
        save_btn.clicked.connect(self.accept)
        btns.addWidget(cancel)
        btns.addWidget(save_btn)
        layout.addLayout(btns)

        from content_editor import get_bookmarks
        for lvl, title, page in get_bookmarks(path, password):
            self._append_row(lvl, title, page)

    def _append_row(self, lvl: int, title: str, page: int):
        r = self.table.rowCount()
        self.table.insertRow(r)
        self.table.setItem(r, 0, QTableWidgetItem(str(lvl)))
        self.table.setItem(r, 1, QTableWidgetItem(title))
        self.table.setItem(r, 2, QTableWidgetItem(str(page)))

    def _remove_row(self):
        r = self.table.currentRow()
        if r >= 0:
            self.table.removeRow(r)

    def _auto_generate(self):
        self.auto_requested = True
        self.accept()

    def entries(self) -> list[list]:
        out = []
        for r in range(self.table.rowCount()):
            lvl = int(self.table.item(r, 0).text().strip())
            title = self.table.item(r, 1).text().strip()
            page = int(self.table.item(r, 2).text().strip())
            out.append([lvl, title, page])
        return out


class PageEngineeringDialog(QDialog):
    """Tabs for Crop, Resize, N-Up, and Booklet imposition."""

    def __init__(self, page_count: int, parent=None):
        super().__init__(parent)
        self.page_count = page_count
        self.setWindowTitle("Quantoria • Sayfa Mühendisliği")
        self.setStyleSheet(dialog_stylesheet(
            parent,
            extra_light="QDialog { background:#f3f5fa; }",
            extra_dark="QDialog { background:#0f172a; }",
        ))
        self.resize(520, 400)

        layout = QVBoxLayout(self)
        self.tabs = QTabWidget()

        # Tab 0: Crop
        crop_w = QWidget()
        cf = QFormLayout(crop_w)
        self.crop_pages = QLineEdit(f"1-{page_count}")
        self.crop_l = QDoubleSpinBox(); self.crop_l.setRange(0, 150); self.crop_l.setValue(10)
        self.crop_t = QDoubleSpinBox(); self.crop_t.setRange(0, 150); self.crop_t.setValue(10)
        self.crop_r = QDoubleSpinBox(); self.crop_r.setRange(0, 150); self.crop_r.setValue(10)
        self.crop_b = QDoubleSpinBox(); self.crop_b.setRange(0, 150); self.crop_b.setValue(10)
        cf.addRow("Sayfa aralığı:", self.crop_pages)
        cf.addRow("Sol kenar (mm):", self.crop_l)
        cf.addRow("Üst kenar (mm):", self.crop_t)
        cf.addRow("Sağ kenar (mm):", self.crop_r)
        cf.addRow("Alt kenar (mm):", self.crop_b)
        self.tabs.addTab(crop_w, "Kırp (Crop)")

        # Tab 1: Resize
        res_w = QWidget()
        rf = QFormLayout(res_w)
        self.res_pages = QLineEdit(f"1-{page_count}")
        self.res_size = QComboBox(); self.res_size.addItems(["A4", "A3", "A5", "Letter", "Legal"])
        self.res_land = QCheckBox("Yatay (Landscape)")
        rf.addRow("Sayfa aralığı:", self.res_pages)
        rf.addRow("Hedef boyut:", self.res_size)
        rf.addRow("", self.res_land)
        self.tabs.addTab(res_w, "Boyutlandır")

        # Tab 2: N-Up
        nup_w = QWidget()
        nf = QFormLayout(nup_w)
        self.nup_count = QComboBox()
        self.nup_count.addItem("Yaprak başına 2 sayfa (2-Up)", 2)
        self.nup_count.addItem("Yaprak başına 4 sayfa (4-Up)", 4)
        self.nup_count.addItem("Yaprak başına 6 sayfa (6-Up)", 6)
        self.nup_size = QComboBox(); self.nup_size.addItems(["A4", "A3", "Letter"])
        self.nup_land = QCheckBox("Yatay yaprak"); self.nup_land.setChecked(True)
        nf.addRow("Yerleşim:", self.nup_count)
        nf.addRow("Kağıt boyutu:", self.nup_size)
        nf.addRow("", self.nup_land)
        self.tabs.addTab(nup_w, "N-Up Yerleşim")

        # Tab 3: Booklet
        bk_w = QWidget()
        bf = QFormLayout(bk_w)
        self.bk_size = QComboBox(); self.bk_size.addItems(["A4", "A3", "Letter"])
        bf.addRow("Kitapçık kağıt boyutu:", self.bk_size)
        bf.addRow(QLabel("Orta dikişli (saddle-stitch) çift yönlü baskı sırasına göre düzenler."))
        self.tabs.addTab(bk_w, "Kitapçık (Booklet)")

        layout.addWidget(self.tabs, 1)
        btns = QHBoxLayout()
        btns.addStretch()
        cancel = QPushButton("İptal"); cancel.clicked.connect(self.reject)
        ok = QPushButton("Uygula ve Kaydet"); ok.clicked.connect(self.accept)
        btns.addWidget(cancel); btns.addWidget(ok)
        layout.addLayout(btns)


class VisualCompareDialog(QDialog):
    """Side-by-side + synchronized scroll + diff navigation PDF comparison viewer."""

    def __init__(self, result: dict, parent=None):
        super().__init__(parent)
        self.result = result
        self._syncing_scroll = False
        self.setWindowTitle("Quantoria • Görsel ve Metin PDF Karşılaştırma")
        self.setStyleSheet(dialog_stylesheet(
            parent,
            extra_light="QDialog { background:#f3f5fa; }",
            extra_dark="QDialog { background:#0f172a; }",
        ))
        self.resize(1160, 760)

        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        summary = QLabel(
            f"Değişen sayfa: {result['changed_pages']} / {result['total_pages']}  |  "
            f"A: {Path(result['path_a']).name} ({result['pages_a']} s.)  •  "
            f"B: {Path(result['path_b']).name} ({result['pages_b']} s.)"
        )
        summary.setObjectName("section")
        top.addWidget(summary, 1)

        self.only_changed_chk = QCheckBox("Yalnızca değişen sayfalar")
        self.only_changed_chk.toggled.connect(self._populate_pages)
        top.addWidget(self.only_changed_chk)

        prev_btn = QPushButton("← Önceki Fark")
        prev_btn.setObjectName("secondary")
        prev_btn.clicked.connect(lambda: self._step_diff(-1))
        next_btn = QPushButton("Sonraki Fark →")
        next_btn.setObjectName("secondary")
        next_btn.clicked.connect(lambda: self._step_diff(1))
        top.addWidget(prev_btn)
        top.addWidget(next_btn)

        top.addWidget(QLabel("Sayfa:"))
        self.page_box = QComboBox()
        self.page_box.setProperty("interfaceUserItems", True)
        self.page_box.currentIndexChanged.connect(self._on_page_combo)
        top.addWidget(self.page_box)

        pdf_btn = QPushButton("PDF Raporu")
        pdf_btn.clicked.connect(self._export_pdf)
        html_btn = QPushButton("HTML Raporu")
        html_btn.clicked.connect(self._export_html)
        top.addWidget(pdf_btn)
        top.addWidget(html_btn)
        layout.addLayout(top)

        self.tabs = QTabWidget()
        side_w = QWidget()
        side_l = QHBoxLayout(side_w)
        self.lbl_a = QLabel(); self.lbl_a.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_b = QLabel(); self.lbl_b.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.sa = QScrollArea(); self.sa.setWidgetResizable(True); self.sa.setWidget(self.lbl_a)
        self.sb = QScrollArea(); self.sb.setWidgetResizable(True); self.sb.setWidget(self.lbl_b)
        self._bind_scroll_sync(self.sa, self.sb)
        side_l.addWidget(self.sa, 1)
        side_l.addWidget(self.sb, 1)
        self.tabs.addTab(side_w, "Yan Yana (A / B)")

        self.lbl_overlay = QLabel(); self.lbl_overlay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        so = QScrollArea(); so.setWidgetResizable(True); so.setWidget(self.lbl_overlay)
        self.tabs.addTab(so, "Görsel Fark Haritası (Overlay)")

        self.text_diff = QPlainTextEdit(); self.text_diff.setReadOnly(True)
        self.tabs.addTab(self.text_diff, "Metin Farkı")

        layout.addWidget(self.tabs, 1)
        self._populate_pages()

    def _bind_scroll_sync(self, sa: QScrollArea, sb: QScrollArea):
        def sync(src_bar, dst_bar):
            if self._syncing_scroll:
                return
            self._syncing_scroll = True
            try:
                dst_bar.setValue(src_bar.value())
            finally:
                self._syncing_scroll = False

        sa.verticalScrollBar().valueChanged.connect(lambda _v: sync(sa.verticalScrollBar(), sb.verticalScrollBar()))
        sb.verticalScrollBar().valueChanged.connect(lambda _v: sync(sb.verticalScrollBar(), sa.verticalScrollBar()))
        sa.horizontalScrollBar().valueChanged.connect(lambda _v: sync(sa.horizontalScrollBar(), sb.horizontalScrollBar()))
        sb.horizontalScrollBar().valueChanged.connect(lambda _v: sync(sb.horizontalScrollBar(), sa.horizontalScrollBar()))

    def _populate_pages(self):
        only_diff = self.only_changed_chk.isChecked()
        self.page_box.blockSignals(True)
        self.page_box.clear()
        for idx, item in enumerate(self.result["pages"]):
            if only_diff and not item["different"]:
                continue
            mark = f"● %{item['diff_percent']}" if item["different"] else "✓ Aynı"
            self.page_box.addItem(f"Sayfa {item['page']} ({mark})", idx)
        self.page_box.blockSignals(False)
        if self.page_box.count():
            self.page_box.setCurrentIndex(0)
            self._show_page(int(self.page_box.currentData()))

    def _step_diff(self, direction: int):
        changed_indices = [i for i, p in enumerate(self.result["pages"]) if p["different"]]
        if not changed_indices:
            return
        cur_page_idx = self.page_box.currentData()
        if cur_page_idx is None:
            target = changed_indices[0]
        else:
            cur_page_idx = int(cur_page_idx)
            if direction > 0:
                later = [i for i in changed_indices if i > cur_page_idx]
                target = later[0] if later else changed_indices[0]
            else:
                earlier = [i for i in changed_indices if i < cur_page_idx]
                target = earlier[-1] if earlier else changed_indices[-1]
        combo_idx = self.page_box.findData(target)
        if combo_idx >= 0:
            self.page_box.setCurrentIndex(combo_idx)

    def _on_page_combo(self, _combo_idx: int):
        data = self.page_box.currentData()
        if data is not None:
            self._show_page(int(data))

    def _to_pixmap(self, png_bytes: bytes) -> QPixmap:
        pm = QPixmap()
        pm.loadFromData(png_bytes, "PNG")
        return pm

    def _show_page(self, idx: int):
        if not 0 <= idx < len(self.result["pages"]):
            return
        item = self.result["pages"][idx]
        self.lbl_a.setPixmap(self._to_pixmap(item["image_a"]).scaledToWidth(480, Qt.TransformationMode.SmoothTransformation))
        self.lbl_b.setPixmap(self._to_pixmap(item["image_b"]).scaledToWidth(480, Qt.TransformationMode.SmoothTransformation))
        self.lbl_overlay.setPixmap(self._to_pixmap(item["image_overlay"]))
        self.text_diff.setPlainText(item["text_diff"] or "Bu sayfada metin farkı yok.")

    def _export_pdf(self):
        out, _ = QFileDialog.getSaveFileName(self, "Görsel Karşılaştırma PDF Raporu", "karsilastirma_raporu.pdf", "PDF (*.pdf)")
        if out:
            from visual_diff import export_visual_diff_pdf
            export_visual_diff_pdf(self.result, out)
            QMessageBox.information(self, "Rapor Kaydedildi", f"PDF raporu oluşturuldu:\n{out}")

    def _export_html(self):
        out, _ = QFileDialog.getSaveFileName(self, "Görsel Karşılaştırma HTML Raporu", "karsilastirma_raporu.html", "HTML (*.html)")
        if out:
            from visual_diff import export_visual_diff_html
            export_visual_diff_html(self.result, out)
            QMessageBox.information(self, "Rapor Kaydedildi", f"HTML raporu oluşturuldu:\n{out}")


class BatesHeaderDialog(QDialog):
    """Bates Numbering (single or multi-PDF sequential) & Customizable Headers/Footers."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Quantoria • Bates Numaralandırma ve Üst/Altbilgi")
        self.setStyleSheet(dialog_stylesheet(
            parent,
            extra_light="QDialog { background:#f3f5fa; }",
            extra_dark="QDialog { background:#0f172a; }",
        ))
        self.resize(620, 540)

        layout = QVBoxLayout(self)
        self.tabs = QTabWidget()

        bw = QWidget()
        bf = QFormLayout(bw)
        self.b_prefix = QLineEdit("QNT-")
        self.b_suffix = QLineEdit("")
        self.b_start = QSpinBox(); self.b_start.setRange(0, 9999999); self.b_start.setValue(1)
        self.b_digits = QSpinBox(); self.b_digits.setRange(1, 12); self.b_digits.setValue(6)
        self.b_pos = QComboBox()
        for label, key in [("Sağ Alt", "bottom_right"), ("Sol Alt", "bottom_left"), ("Orta Alt", "bottom_center"),
                           ("Sağ Üst", "top_right"), ("Sol Üst", "top_left"), ("Orta Üst", "top_center")]:
            self.b_pos.addItem(label, key)
        bf.addRow("Ön ek:", self.b_prefix)
        bf.addRow("Son ek:", self.b_suffix)
        bf.addRow("Başlangıç numarası:", self.b_start)
        bf.addRow("Basamak sayısı:", self.b_digits)
        bf.addRow("Konum:", self.b_pos)

        batch_grp = QGroupBox("Çoklu PDF Dosyaları (İsteğe Bağlı — Boşsa Etkin PDF'ye Uygulanır)")
        bl = QVBoxLayout(batch_grp)
        btn_row = QHBoxLayout()
        add_btn = QPushButton("PDF Dosyaları Ekle…")
        add_btn.setObjectName("secondary")
        add_btn.clicked.connect(self._add_batch_files)
        clr_btn = QPushButton("Listeyi Temizle")
        clr_btn.setObjectName("secondary")
        clr_btn.clicked.connect(self._clear_batch_files)
        btn_row.addWidget(add_btn)
        btn_row.addWidget(clr_btn)
        btn_row.addStretch()
        bl.addLayout(btn_row)
        self.batch_list = QListWidget()
        self.batch_list.setProperty("interfaceUserItems", True)
        self.batch_list.setMaximumHeight(95)
        bl.addWidget(self.batch_list)
        out_row = QHBoxLayout()
        self.batch_out = QLineEdit()
        self.batch_out.setReadOnly(True)
        self.batch_out.setPlaceholderText("Çoklu işlem için çıktı klasörü seçin…")
        out_btn = QPushButton("Klasör Seç…")
        out_btn.setObjectName("secondary")
        out_btn.clicked.connect(self._pick_out_dir)
        out_row.addWidget(self.batch_out, 1)
        out_row.addWidget(out_btn)
        bl.addLayout(out_row)
        bf.addRow(batch_grp)

        self.tabs.addTab(bw, "Bates Numaralandırma")

        hw = QWidget()
        hf = QFormLayout(hw)
        self.h_left = QLineEdit("")
        self.h_center = QLineEdit("")
        self.h_right = QLineEdit("{date}")
        self.f_left = QLineEdit("{filename}")
        self.f_center = QLineEdit("")
        self.f_right = QLineEdit("Sayfa {page} / {pages}")
        hf.addRow("Üst Sol:", self.h_left)
        hf.addRow("Üst Orta:", self.h_center)
        hf.addRow("Üst Sağ:", self.h_right)
        hf.addRow("Alt Sol:", self.f_left)
        hf.addRow("Alt Orta:", self.f_center)
        hf.addRow("Alt Sağ:", self.f_right)
        hf.addRow(QLabel("Değişkenler: {page}, {pages}, {date}, {filename}"))
        self.tabs.addTab(hw, "Üstbilgi / Altbilgi")

        layout.addWidget(self.tabs, 1)
        btns = QHBoxLayout()
        btns.addStretch()
        cancel = QPushButton("İptal"); cancel.clicked.connect(self.reject)
        ok = QPushButton("Uygula ve Kaydet"); ok.clicked.connect(self._validate_and_accept)
        btns.addWidget(cancel); btns.addWidget(ok)
        layout.addLayout(btns)

    def _add_batch_files(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Bates Uygulanacak PDF Dosyaları", "", "PDF (*.pdf)")
        existing = {self.batch_list.item(i).text() for i in range(self.batch_list.count())}
        for p in paths:
            if p not in existing:
                self.batch_list.addItem(p)

    def _clear_batch_files(self):
        self.batch_list.clear()

    def _pick_out_dir(self):
        d = QFileDialog.getExistingDirectory(self, "Bates Çıktı Klasörü")
        if d:
            self.batch_out.setText(d)

    def _validate_and_accept(self):
        if self.tabs.currentIndex() == 0 and self.batch_list.count() > 0 and not self.batch_out.text().strip():
            QMessageBox.information(self, "Çıktı Klasörü", "Çoklu PDF listesi için çıktı klasörü seçin.")
            return
        self.accept()

    def batch_paths(self) -> list[str]:
        return [self.batch_list.item(i).text() for i in range(self.batch_list.count())]

    def batch_output_dir(self) -> str:
        return self.batch_out.text().strip()


class PiiRedactDialog(QDialog):
    """One-click Smart PII Auto-Redaction dialog with checksum validation and live count preview."""

    def __init__(self, parent=None, *, source: str | None = None, password: str | None = None):
        super().__init__(parent)
        self.source = source
        self.password = password
        self.setWindowTitle("Quantoria • Akıllı Kişisel Veri (PII) Redaksiyonu")
        self.setStyleSheet(dialog_stylesheet(
            parent,
            extra_light="QDialog { background:#f3f5fa; }",
            extra_dark="QDialog { background:#0f172a; }",
        ))
        self.resize(500, 390)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Seçilen kategorilerdeki tüm eşleşmeler PDF içerik akışından kalıcı olarak silinir:"))
        self.checks = {}
        for key, label in [
            ("tckn", "T.C. Kimlik Numarası (11 hane)"),
            ("iban", "IBAN (TR...)"),
            ("email", "E-posta Adresleri"),
            ("phone", "Telefon Numaraları"),
            ("card", "Kredi Kartı Numaraları"),
        ]:
            cb = QCheckBox(label)
            cb.setChecked(True)
            self.checks[key] = cb
            layout.addWidget(cb)

        self.validate_chk = QCheckBox("Sahte sayıları elemek için sağlama doğrulaması (TCKN / IBAN / Luhn) kullan")
        self.validate_chk.setChecked(True)
        layout.addWidget(self.validate_chk)

        self.preview_lbl = QLabel("")
        self.preview_lbl.setWordWrap(True)
        self.preview_lbl.setObjectName("muted")
        layout.addWidget(self.preview_lbl)
        layout.addStretch()

        btns = QHBoxLayout()
        if self.source:
            prev_btn = QPushButton("Eşleşmeleri Önizle")
            prev_btn.setObjectName("secondary")
            prev_btn.clicked.connect(self._preview)
            btns.addWidget(prev_btn)
        btns.addStretch()
        cancel = QPushButton("İptal"); cancel.clicked.connect(self.reject)
        ok = QPushButton("Kalıcı Olarak Karart"); ok.clicked.connect(self.accept)
        btns.addWidget(cancel); btns.addWidget(ok)
        layout.addLayout(btns)

    def _preview(self):
        cats = self.selected_categories()
        if not cats or not self.source:
            self.preview_lbl.setText("En az bir kategori seçin.")
            return
        try:
            from enterprise_tools import preview_pii_matches
            res = preview_pii_matches(
                self.source,
                categories=cats,
                password=self.password,
                validate_checksums=self.validate_chk.isChecked(),
            )
            parts = [f"{k.upper()}: {v}" for k, v in res["by_category"].items() if v]
            pages = ", ".join(str(p) for p in sorted(res["by_page"].keys())[:10])
            self.preview_lbl.setText(
                f"Toplam {res['total']} eşleşme" + (f" ({', '.join(parts)})" if parts else "")
                + (f" · Sayfalar: {pages}" if pages else "")
            )
        except Exception as exc:
            self.preview_lbl.setText(f"Önizleme hatası: {exc}")

    def selected_categories(self) -> list[str]:
        return [k for k, cb in self.checks.items() if cb.isChecked()]

    def validate_checksums(self) -> bool:
        return self.validate_chk.isChecked()


class PreflightPdfADialog(QDialog):
    """Preflight diagnostics and PDF/A-2b archival export."""

    def __init__(self, report: dict, parent=None):
        super().__init__(parent)
        self.export_pdfa_requested = False
        self.setWindowTitle("Quantoria • Preflight Denetimi ve PDF/A")
        self.setStyleSheet(dialog_stylesheet(
            parent,
            extra_light="QDialog { background:#f3f5fa; }",
            extra_dark="QDialog { background:#0f172a; }",
        ))
        self.resize(620, 440)

        layout = QVBoxLayout(self)
        status_txt = "PDF/A Arşivlemeye Hazır ✓" if report["pdfa_ready"] else "Düzeltme / Düzleştirme Önerilir ⚠"
        lbl = QLabel(status_txt)
        lbl.setObjectName("section")
        layout.addWidget(lbl)

        details = QPlainTextEdit()
        details.setReadOnly(True)
        details.setAccessibleName(tr("Preflight ve erişilebilirlik raporu"))
        lines = [
            f"Toplam sayfa: {report['pages']}",
            f"Şifreli: {'Evet' if report['encrypted'] else 'Hayır'}",
            f"Açıklama sayısı: {report['annotation_count']}",
            f"Form alanı sayısı: {report['widget_count']}",
            f"Karışık sayfa boyutları: {'Evet' if report['mixed_page_sizes'] else 'Hayır'}",
            f"Gömülü olmayan yazı tipleri: {', '.join(report['unembedded_fonts']) or 'Yok'}",
            f"150 DPI altı görseller: {len(report['low_dpi_images'])}",
            "",
            "Tespit Edilen Bulgular:",
        ]
        lines.extend(f"• {item}" for item in (report["issues"] or ["Kritik preflight sorunu bulunamadı."]))
        acc = report.get("accessibility")
        if isinstance(acc, dict):
            title_status = (
                "Var / DisplayDocTitle=true"
                if acc.get("title") and acc.get("display_doc_title")
                else ("Eksik başlık" if not acc.get("title") else "DisplayDocTitle=false")
            )
            lines.extend([
                "",
                "Erişilebilirlik ve PDF/UA Ön Kontrolü (Salt Okunur):",
                f"Etiketli PDF (/StructTreeRoot + /MarkInfo): {'Evet' if acc.get('tagged') else 'Hayır'}",
                f"Belge dili (/Lang): {acc.get('lang') or 'Eksik'}",
                f"Başlık / DisplayDocTitle: {title_status}",
                f"PDF/UA XMP bildirimi: {'Var' if acc.get('has_pdfua_xmp') else 'Yok'}",
                f"Yapı düğümü / Başlık / Görsel (/Alt): "
                f"{acc.get('struct_elem_count', 0)} / {acc.get('heading_count', 0)} / "
                f"{acc.get('figures_with_alt', 0)}/{acc.get('figure_count', 0)}",
            ])
            acc_issues = acc.get("issues") or []
            if acc_issues:
                lines.extend(f"• {item}" for item in acc_issues)
            else:
                lines.append("• Temel PDF/UA ön kontrolleri geçti.")
            if acc.get("boundary_note"):
                lines.append(acc["boundary_note"])
        details.setPlainText("\n".join(lines))
        layout.addWidget(details, 1)

        btns = QHBoxLayout()
        btns.addStretch()
        close_btn = QPushButton("Kapat"); close_btn.clicked.connect(self.reject)
        pdfa_btn = QPushButton("PDF/A-2b Olarak Kaydet (Düzleştir)")
        pdfa_btn.clicked.connect(self._export_pdfa)
        btns.addWidget(close_btn); btns.addWidget(pdfa_btn)
        layout.addLayout(btns)

    def _export_pdfa(self):
        self.export_pdfa_requested = True
        self.accept()


class BatchFormDialog(QDialog):
    """Form data export/import, form flattening, and CSV/JSON batch mail-merge."""

    def __init__(self, source: str, password: str | None = None, parent=None):
        super().__init__(parent)
        self.source = source
        self.password = password
        self.setWindowTitle("Quantoria • Gelişmiş Form Verisi ve Toplu Üretim")
        self.setStyleSheet(dialog_stylesheet(
            parent,
            extra_light="QDialog { background:#f3f5fa; }",
            extra_dark="QDialog { background:#0f172a; }",
        ))
        self.resize(560, 380)

        layout = QVBoxLayout(self)

        grp1 = QGroupBox("Tek Belge Form İşlemleri")
        g1 = QHBoxLayout(grp1)
        exp_json = QPushButton("Veriyi JSON Dışa Aktar")
        exp_json.clicked.connect(lambda: self._export("json"))
        exp_csv = QPushButton("Veriyi CSV Dışa Aktar")
        exp_csv.clicked.connect(lambda: self._export("csv"))
        imp_btn = QPushButton("JSON/CSV'den Doldur")
        imp_btn.clicked.connect(self._import)
        flat_btn = QPushButton("Formu Düzleştir (Flatten)")
        flat_btn.clicked.connect(self._flatten)
        detect_btn = QPushButton("Otomatik Alan Algıla")
        detect_btn.clicked.connect(self._auto_detect)
        g1.addWidget(exp_json); g1.addWidget(exp_csv); g1.addWidget(imp_btn); g1.addWidget(flat_btn); g1.addWidget(detect_btn)
        layout.addWidget(grp1)

        grp2 = QGroupBox("Toplu Form Üretimi (CSV / JSON Mail-Merge)")
        g2 = QFormLayout(grp2)
        self.dataset_edit = QLineEdit()
        ds_btn = QPushButton("Veri Dosyası Seç…")
        ds_btn.clicked.connect(self._pick_dataset)
        ds_row = QHBoxLayout(); ds_row.addWidget(self.dataset_edit, 1); ds_row.addWidget(ds_btn)
        self.col_edit = QLineEdit()
        self.col_edit.setPlaceholderText("İsteğe bağlı (örn: ad_soyad)")
        self.batch_flatten = QCheckBox("Üretilen PDF'lerde form alanlarını düzleştir")
        run_batch = QPushButton("Toplu PDF Üret…")
        run_batch.clicked.connect(self._run_batch)
        g2.addRow("CSV / JSON Veri:", ds_row)
        g2.addRow("Dosya adı sütunu:", self.col_edit)
        g2.addRow("", self.batch_flatten)
        g2.addRow("", run_batch)
        layout.addWidget(grp2)

        btns = QHBoxLayout()
        btns.addStretch()
        close_btn = QPushButton("Kapat"); close_btn.clicked.connect(self.accept)
        btns.addWidget(close_btn)
        layout.addLayout(btns)

    def _export(self, fmt: str):
        ext = "JSON (*.json)" if fmt == "json" else "CSV (*.csv)"
        out, _ = QFileDialog.getSaveFileName(self, "Form Verisini Dışa Aktar", f"form_verisi.{fmt}", ext)
        if not out:
            return
        try:
            from form_engine import export_form_data
            export_form_data(self.source, out, fmt=fmt, password=self.password)
            QMessageBox.information(self, "Başarılı", f"Form verisi kaydedildi:\n{out}")
        except Exception as exc:
            QMessageBox.warning(self, "Hata", str(exc))

    def _import(self):
        data_file, _ = QFileDialog.getOpenFileName(self, "Form Verisi Seç", "", "Veri (*.json *.csv)")
        if not data_file:
            return
        out, _ = QFileDialog.getSaveFileName(self, "Doldurulmuş PDF Kaydet", str(Path(self.source).with_stem(Path(self.source).stem + "_dolu")), "PDF (*.pdf)")
        if not out:
            return
        try:
            from form_engine import import_form_data
            saved, count = import_form_data(self.source, data_file, out, password=self.password)
            QMessageBox.information(self, "Başarılı", f"{count} alan dolduruldu:\n{saved}")
        except Exception as exc:
            QMessageBox.warning(self, "Hata", str(exc))

    def _flatten(self):
        out, _ = QFileDialog.getSaveFileName(self, "Düzleştirilmiş PDF Kaydet", str(Path(self.source).with_stem(Path(self.source).stem + "_duz")), "PDF (*.pdf)")
        if not out:
            return
        try:
            from form_engine import flatten_forms
            saved = flatten_forms(self.source, out, password=self.password)
            QMessageBox.information(self, "Başarılı", f"Form alanları kalıcı olarak düzleştirildi:\n{saved}")
        except Exception as exc:
            QMessageBox.warning(self, "Hata", str(exc))

    def _auto_detect(self):
        dlg = FormDetectionPreviewDialog(self.source, 0, self.password, self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        chosen = dlg.selected_fields()
        if not chosen:
            return
        out, _ = QFileDialog.getSaveFileName(self, "Otomatik Form PDF Kaydet", str(Path(self.source).with_stem(Path(self.source).stem + "_form")), "PDF (*.pdf)")
        if not out:
            return
        try:
            from form_engine import apply_detected_form_fields
            saved, count = apply_detected_form_fields(self.source, out, chosen, password=self.password)
            QMessageBox.information(self, "Otomatik Form Algılama", f"{count} adet form alanı otomatik oluşturuldu:\n{saved}")
        except Exception as exc:
            QMessageBox.warning(self, "Hata", str(exc))

    def _pick_dataset(self):
        path, _ = QFileDialog.getOpenFileName(self, "CSV veya JSON Veri Kümesi Seç", "", "Veri (*.csv *.json)")
        if path:
            self.dataset_edit.setText(path)

    def _run_batch(self):
        ds = self.dataset_edit.text().strip()
        if not ds:
            QMessageBox.information(self, "Veri Gerekli", "Önce bir CSV veya JSON dosyası seçin.")
            return
        out_dir = QFileDialog.getExistingDirectory(self, "Çıktı Klasörünü Seçin")
        if not out_dir:
            return
        try:
            from form_engine import batch_fill_forms
            created = batch_fill_forms(
                self.source,
                ds,
                out_dir,
                filename_column=self.col_edit.text().strip() or None,
                flatten=self.batch_flatten.isChecked(),
                password=self.password,
            )
            QMessageBox.information(self, "Toplu Üretim Tamamlandı", f"{len(created)} adet PDF oluşturuldu:\n{out_dir}")
        except Exception as exc:
            QMessageBox.warning(self, "Hata", str(exc))


class RibbonCustomizeDialog(QDialog):
    """Customize workspace ribbon buttons: add, remove, reorder, or reset to defaults."""

    def __init__(self, group: str, catalog: dict[str, tuple[str, object]], current_keys: list[str], defaults: list[str], parent=None):
        super().__init__(parent)
        self.catalog = catalog
        self.defaults = list(defaults)
        self.setWindowTitle(f"Quantoria • '{group}' Şeridini Özelleştir")
        self.setStyleSheet(dialog_stylesheet(
            parent,
            extra_light="QDialog { background:#f3f5fa; }",
            extra_dark="QDialog { background:#0f172a; }",
        ))
        self.resize(720, 480)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f"'{group}' sekmesinde görünecek araçları seçin, ekleyin veya sırasını değiştirin:"))

        row = QHBoxLayout()
        left_box = QVBoxLayout()
        left_box.addWidget(QLabel("Eklenebilir Özellikler"))
        self.avail_list = QListWidget()
        for key, (label, _) in catalog.items():
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, key)
            self.avail_list.addItem(item)
        left_box.addWidget(self.avail_list, 1)

        mid_box = QVBoxLayout()
        mid_box.addStretch()
        add_btn = QPushButton("Ekle →")
        add_btn.clicked.connect(self._add_selected)
        rem_btn = QPushButton("← Çıkar")
        rem_btn.clicked.connect(self._remove_selected)
        up_btn = QPushButton("Yukarı ↑")
        up_btn.clicked.connect(lambda: self._move(-1))
        down_btn = QPushButton("Aşağı ↓")
        down_btn.clicked.connect(lambda: self._move(1))
        for b in (add_btn, rem_btn, up_btn, down_btn):
            mid_box.addWidget(b)
        mid_box.addStretch()

        right_box = QVBoxLayout()
        right_box.addWidget(QLabel(f"'{group}' Şeridindeki Araçlar"))
        self.active_list = QListWidget()
        for key in current_keys:
            if key in catalog:
                item = QListWidgetItem(catalog[key][0])
                item.setData(Qt.ItemDataRole.UserRole, key)
                self.active_list.addItem(item)
        right_box.addWidget(self.active_list, 1)

        row.addLayout(left_box, 1)
        row.addLayout(mid_box)
        row.addLayout(right_box, 1)
        layout.addLayout(row, 1)

        btns = QHBoxLayout()
        reset_btn = QPushButton("Varsayılana Sıfırla")
        reset_btn.clicked.connect(self._reset)
        btns.addWidget(reset_btn)
        btns.addStretch()
        cancel = QPushButton("İptal"); cancel.clicked.connect(self.reject)
        save_btn = QPushButton("Kaydet ve Uygula"); save_btn.clicked.connect(self.accept)
        btns.addWidget(cancel); btns.addWidget(save_btn)
        layout.addLayout(btns)

    def _add_selected(self):
        cur = self.avail_list.currentItem()
        if not cur:
            return
        key = cur.data(Qt.ItemDataRole.UserRole)
        existing = {self.active_list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.active_list.count())}
        if key in existing:
            return
        item = QListWidgetItem(self.catalog[key][0])
        item.setData(Qt.ItemDataRole.UserRole, key)
        self.active_list.addItem(item)

    def _remove_selected(self):
        row = self.active_list.currentRow()
        if row >= 0:
            self.active_list.takeItem(row)

    def _move(self, delta: int):
        row = self.active_list.currentRow()
        target = row + delta
        if row < 0 or not (0 <= target < self.active_list.count()):
            return
        item = self.active_list.takeItem(row)
        self.active_list.insertItem(target, item)
        self.active_list.setCurrentRow(target)

    def _reset(self):
        self.active_list.clear()
        for key in self.defaults:
            if key in self.catalog:
                item = QListWidgetItem(self.catalog[key][0])
                item.setData(Qt.ItemDataRole.UserRole, key)
                self.active_list.addItem(item)

    def selected_keys(self) -> list[str]:
        return [self.active_list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.active_list.count())]


class HighlightColorDialog(QDialog):
    """Quick 1-click preset color swatches + custom color picker for text highlights."""

    PRESETS = [
        ("Sarı", "#ffd626", (1.0, 0.84, 0.15)),
        ("Yeşil", "#4ade80", (0.29, 0.87, 0.50)),
        ("Mavi", "#60a5fa", (0.38, 0.65, 0.98)),
        ("Pembe", "#f472b6", (0.96, 0.45, 0.71)),
        ("Turuncu", "#fb923c", (0.98, 0.57, 0.24)),
        ("Mor", "#c084fc", (0.75, 0.52, 0.99)),
    ]

    def __init__(self, initial=(1.0, 0.84, 0.15), parent=None):
        super().__init__(parent)
        self.chosen_color = tuple(initial)
        self.setWindowTitle("Vurgu Rengi Seçin")
        self.setStyleSheet(dialog_stylesheet(
            parent,
            extra_light="QDialog { background:#f3f5fa; }",
            extra_dark="QDialog { background:#0f172a; }",
        ))
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Vurgulama rengini seçin:"))

        row = QHBoxLayout()
        for name, hex_code, rgb in self.PRESETS:
            btn = QPushButton(name)
            btn.setStyleSheet(
                f"QPushButton {{ background:{hex_code}; color:#172135; border:1px solid #cbd5e1;"
                f" border-radius:7px; padding:8px 12px; font-weight:700; }}"
                f"QPushButton:hover {{ border:2px solid #1e3a8a; }}"
            )
            btn.clicked.connect(lambda checked=False, c=rgb: self._pick(c))
            row.addWidget(btn)
        layout.addLayout(row)

        bottom = QHBoxLayout()
        custom_btn = QPushButton("Özel Renk…")
        custom_btn.clicked.connect(self._pick_custom)
        cancel_btn = QPushButton("İptal")
        cancel_btn.clicked.connect(self.reject)
        bottom.addWidget(custom_btn)
        bottom.addStretch()
        bottom.addWidget(cancel_btn)
        layout.addLayout(bottom)

    def _pick(self, rgb):
        self.chosen_color = rgb
        self.accept()

    def _pick_custom(self):
        col = QColorDialog.getColor(QColor.fromRgbF(*self.chosen_color), self, "Özel Vurgu Rengi")
        if col.isValid():
            self.chosen_color = (col.redF(), col.greenF(), col.blueF())
            self.accept()


class _LlmWorker(QThread):
    """Background worker for optional OpenAI-compatible / Ollama calls."""
    finished_text = Signal(str)
    failed_text = Signal(str)

    def __init__(
        self,
        endpoint: str,
        api_key: str,
        model: str,
        context_text: str,
        question: str,
        parent=None,
        *,
        allow_remote: bool = False,
        mask_pii: bool = True,
    ):
        super().__init__(parent)
        self.endpoint = endpoint
        self.api_key = api_key
        self.model = model
        self.context_text = context_text
        self.question = question
        self.allow_remote = bool(allow_remote)
        self.mask_pii = bool(mask_pii)

    def run(self):
        try:
            from ai_assistant import ask_openai_compatible
            ans = ask_openai_compatible(
                self.endpoint,
                self.api_key,
                self.model,
                self.context_text,
                self.question,
                allow_remote=self.allow_remote,
                mask_pii=self.mask_pii,
            )
            self.finished_text.emit(ans)
        except Exception as exc:
            self.failed_text.emit(str(exc))


class AiAssistantDialog(QDialog):
    """Offline-first AI Document Assistant (summary, Turkish Q&A, contract risk radar, non-blocking LLM)."""
    page_requested = Signal(int)
    citation_requested = Signal(int, str)

    def __init__(self, path: str, password: str | None = None, parent=None):
        super().__init__(parent)
        self.path = path
        self.password = password
        self._worker: _LlmWorker | None = None
        self._qa_history: list[str] = []
        self._summary_security_notes: list[str] = []
        self._pending_llm_citations: list[dict] = []
        self._pending_llm_processing: dict = {}
        self.settings = QSettings(QSettings.defaultFormat(), QSettings.Scope.UserScope, "Quantoria", "PDF Studio")
        self.setWindowTitle("Quantoria • AI Belge Asistanı (Yerel / Hibrit)")
        self.setStyleSheet(dialog_stylesheet(
            parent,
            extra_light="QDialog { background:#f3f5fa; }",
            extra_dark="QDialog { background:#0f172a; }",
        ))
        self.resize(920, 690)

        layout = QVBoxLayout(self)
        self.security_banner = QLabel(tr("Veri İşleme: %100 Yerel / Çevrimdışı (veriler cihazdan çıkmaz)"))
        self.security_banner.setObjectName("inspectorBadge")
        self.security_banner.setWordWrap(True)
        layout.addWidget(self.security_banner)
        tabs = QTabWidget()

        # Tab 1: Offline Summary & Key Clauses
        sum_w = QWidget()
        sum_l = QVBoxLayout(sum_w)
        self.summary_out = QPlainTextEdit()
        self.summary_out.setReadOnly(True)
        sum_l.addWidget(self.summary_out, 1)
        sum_exp = QPushButton("Özeti ve Risk Raporunu Dışa Aktar (.md / .txt)…")
        sum_exp.setObjectName("secondary")
        sum_exp.clicked.connect(self._export_report)
        sum_l.addWidget(sum_exp)
        tabs.addTab(sum_w, "Akıllı Özet & Kritik Maddeler")

        # Tab 2: Local + Optional LLM Q&A
        qa_w = QWidget()
        qa_l = QVBoxLayout(qa_w)
        chips_row = QHBoxLayout()
        chips_row.setSpacing(6)
        self.quick_prompt_buttons: list[QPushButton] = []
        for chip_label in (
            "Özetle",
            "Kritik riskler",
            "Ödeme ve tutarlar",
            "Tarih ve süreler",
            "Fesih şartları",
            "Kişisel veri / KVKK",
        ):
            chip = QPushButton(tr(chip_label))
            chip.setObjectName("secondary")
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.setStyleSheet("padding: 4px 9px; font-size: 11px;")
            chip.clicked.connect(lambda _c=False, txt=chip.text(): self._run_quick_prompt(txt))
            chips_row.addWidget(chip)
            self.quick_prompt_buttons.append(chip)
        chips_row.addStretch(1)
        clear_qa_btn = QPushButton(tr("Sohbeti Temizle"))
        clear_qa_btn.setObjectName("secondary")
        clear_qa_btn.setStyleSheet("padding: 4px 9px; font-size: 11px;")
        clear_qa_btn.clicked.connect(self._clear_qa_history)
        chips_row.addWidget(clear_qa_btn)
        qa_l.addLayout(chips_row)

        q_row = QHBoxLayout()
        self.q_input = QLineEdit()
        self.q_input.setPlaceholderText("Belge hakkında soru sorun (ör. fesih şartları nelerdir?)…")
        self.q_input.returnPressed.connect(self._ask_local)
        ask_local = QPushButton("Yerel Yanıtla (Çevrimdışı)")
        ask_local.clicked.connect(self._ask_local)
        q_row.addWidget(self.q_input, 1)
        q_row.addWidget(ask_local)
        qa_l.addLayout(q_row)

        llm_grp = QGroupBox("İsteğe Bağlı Yerel Ollama / OpenAI-Uyumlu LLM (API Anahtarı Kaydedilmez)")
        lf = QFormLayout(llm_grp)
        saved_url = str(self.settings.value("ai/endpoint", "http://localhost:11434/v1") or "http://localhost:11434/v1")
        saved_model = str(self.settings.value("ai/model", "llama3.1") or "llama3.1")
        self.llm_url = QLineEdit(saved_url)
        self.llm_model = QLineEdit(saved_model)
        self.llm_key = QLineEdit()
        self.llm_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.local_only_chk = QCheckBox(tr("Yalnızca yerel sunucuya izin ver (localhost / 127.0.0.1)"))
        self.local_only_chk.setChecked(True)
        self.mask_pii_chk = QCheckBox(
            tr("LLM'e göndermeden önce kişisel verileri otomatik maskele (TCKN, IBAN, kart, e-posta, telefon)")
        )
        self.mask_pii_chk.setChecked(True)
        self.local_only_chk.toggled.connect(self._refresh_processing_banner)
        self.mask_pii_chk.toggled.connect(self._refresh_processing_banner)
        self.llm_url.textChanged.connect(self._refresh_processing_banner)
        self.ask_llm_btn = QPushButton("LLM ile Yanıtla")
        self.ask_llm_btn.clicked.connect(self._ask_llm)
        lf.addRow("Endpoint URL:", self.llm_url)
        lf.addRow("Model:", self.llm_model)
        lf.addRow("API Anahtarı (boş bırakılabilir):", self.llm_key)
        lf.addRow("", self.local_only_chk)
        lf.addRow("", self.mask_pii_chk)
        lf.addRow("", self.ask_llm_btn)
        qa_l.addWidget(llm_grp)

        qa_l.addWidget(QLabel("Eşleşen Bölümler (Sayfaya gitmek için tıklayın):"))
        self.qa_hits_list = QListWidget()
        self.qa_hits_list.setProperty("interfaceUserItems", True)
        self.qa_hits_list.setWordWrap(True)
        self.qa_hits_list.setMaximumHeight(140)
        self.qa_hits_list.itemClicked.connect(self._jump_list_item)
        qa_l.addWidget(self.qa_hits_list)

        self.qa_out = QPlainTextEdit()
        self.qa_out.setReadOnly(True)
        qa_l.addWidget(self.qa_out, 1)
        tabs.addTab(qa_w, "Belgeye Soru Sor (Q&A)")

        # Tab 3: Contract & Risk Radar
        risk_w = QWidget()
        risk_l = QVBoxLayout(risk_w)
        self.risk_summary_lbl = QLabel()
        self.risk_summary_lbl.setObjectName("section")
        self.risk_summary_lbl.setWordWrap(True)
        risk_l.addWidget(self.risk_summary_lbl)
        self.risk_list = QListWidget()
        self.risk_list.setProperty("interfaceUserItems", True)
        self.risk_list.setWordWrap(True)
        self.risk_list.itemClicked.connect(self._jump_list_item)
        risk_l.addWidget(self.risk_list, 1)
        tabs.addTab(risk_w, "Sözleşme & Risk Radarı")

        # Tab 4: AI Trace & Authorship Forensics
        trace_w = QWidget()
        trace_l = QVBoxLayout(trace_w)
        self.trace_summary_lbl = QLabel()
        self.trace_summary_lbl.setObjectName("section")
        self.trace_summary_lbl.setWordWrap(True)
        trace_l.addWidget(self.trace_summary_lbl)
        self.trace_list = QListWidget()
        self.trace_list.setProperty("interfaceUserItems", True)
        self.trace_list.setWordWrap(True)
        self.trace_list.itemClicked.connect(self._jump_list_item)
        trace_l.addWidget(self.trace_list, 1)
        open_trace_btn = QPushButton("Detaylı Yapay Zeka İzi Denetçisini Aç / PDF Üzerinde Vurgula…")
        open_trace_btn.setObjectName("secondary")
        open_trace_btn.clicked.connect(self._open_full_trace_dialog)
        trace_l.addWidget(open_trace_btn)
        tabs.addTab(trace_w, "Yapay Zeka İzi Kontrolü")

        layout.addWidget(tabs, 1)
        btns = QHBoxLayout()
        note = QLabel(tr("Belge üzerinde otomatik değişiklik yapılmaz • API anahtarı kaydedilmez"))
        note.setObjectName("muted")
        btns.addWidget(note)
        btns.addStretch()
        close_btn = QPushButton("Kapat"); close_btn.clicked.connect(self.accept)
        btns.addWidget(close_btn)
        layout.addLayout(btns)

        self._load_summary()
        self._load_risks()
        self._load_ai_traces()

    def _jump_list_item(self, item: QListWidgetItem):
        data = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(data, dict) and isinstance(data.get("page"), int) and data["page"] >= 1:
            pg = int(data["page"])
            quote = str(data.get("quote") or "")
            self.page_requested.emit(pg)
            if quote:
                self.citation_requested.emit(pg, quote)
        elif isinstance(data, int) and data >= 1:
            self.page_requested.emit(data)

    def _refresh_processing_banner(self):
        from ai_assistant import describe_ai_processing
        allow_remote = not self.local_only_chk.isChecked()
        mask_pii = self.mask_pii_chk.isChecked()
        endpoint = self.llm_url.text().strip()
        if allow_remote and endpoint:
            proc = describe_ai_processing("llm", endpoint_url=endpoint, allow_remote=allow_remote, mask_pii=mask_pii)
        else:
            proc = describe_ai_processing("local_offline")
        parts = [tr(proc["label"])] + list(self._summary_security_notes)
        self.security_banner.setText("  •  ".join(parts))

    def _load_summary(self):
        try:
            from ai_assistant import summarize_document_offline
            res = summarize_document_offline(self.path, password=self.password)
            pii = res.get("pii_summary", {})
            pii_total = int(pii.get("total", 0))
            inj = res.get("prompt_injection_warnings", [])
            self._summary_security_notes = []
            if pii_total:
                self._summary_security_notes.append(f"{tr('Kişisel veri (KVKK) adayı:')} {pii_total}")
            if inj:
                self._summary_security_notes.append(f"{tr('Prompt-injection uyarısı:')} {len(inj)}")
            self._refresh_processing_banner()

            lines = [
                f"Toplam Sayfa: {res['pages']}",
                f"Anahtar Kelimeler: {', '.join(res['keywords'])}",
                f"Taraflar / Kurumlar: {', '.join(res.get('parties_or_orgs') or []) or 'Belirgin kurum tespit edilmedi'}",
                f"Tespit Edilen Tutarlar: {', '.join(res['amounts']) or 'Yok'}",
                f"Tespit Edilen Tarihler: {', '.join(res['dates']) or 'Yok'}",
                (
                    f"KVKK / Kişisel Veri Sayımı (yalnız sayı): Toplam {pii_total} "
                    f"(TCKN:{pii.get('tckn', 0)}, IBAN:{pii.get('iban', 0)}, "
                    f"E-posta:{pii.get('email', 0)}, Tel:{pii.get('phone', 0)}, Kart:{pii.get('card', 0)})"
                ),
            ]
            if inj:
                lines.append("")
                lines.append("=== GÜVENLİK UYARISI (PROMPT INJECTION İZİ) ===")
                for w in inj:
                    lines.append(f"[Sayfa {w['page']} · {w['pattern']}] {w['excerpt']}")
            lines.extend(["", "=== ÖNE ÇIKAN ÖZET ==="])
            for s in res["summary"]:
                lines.append(f"[Sayfa {s['page']}] {s['text']}")
            if res.get("obligations"):
                lines.append("")
                lines.append("=== EYLEM VE YÜKÜMLÜLÜKLER ===")
                for ob in res["obligations"]:
                    lines.append(f"[Sayfa {ob['page']}] {ob['text']}")
            if res["clauses"]:
                lines.append("")
                lines.append("=== KRİTİK MADDELER / YÜKÜMLÜLÜKLER ===")
                for c in res["clauses"]:
                    lines.append(f"[Sayfa {c['page']}] {c['text']}")
            self.summary_out.setPlainText("\n".join(lines))
        except Exception as exc:
            self.summary_out.setPlainText(f"Özet oluşturulamadı: {exc}")

    def _load_risks(self):
        self.risk_list.clear()
        try:
            from ai_assistant import analyze_contract_risks
            res = analyze_contract_risks(self.path, password=self.password)
            c = res["counts"]
            self.risk_summary_lbl.setText(
                f"Risk Skoru: {res['risk_score']} / 100  •  "
                f"Yüksek: {c['high']}  |  Orta: {c['medium']}  |  Bilgi: {c['low']}"
            )
            sev_tr = {"high": "YÜKSEK", "medium": "ORTA", "low": "BİLGİ"}
            for f in res["findings"]:
                it = QListWidgetItem(f"[{sev_tr[f['severity']]}] Sayfa {f['page']} · {f['category']}\n{f['excerpt']}")
                it.setData(Qt.ItemDataRole.UserRole, int(f["page"]))
                self.risk_list.addItem(it)
            if not res["findings"]:
                empty = QListWidgetItem("Belirgin hukuki/mali risk kalıbı tespit edilmedi.")
                empty.setFlags(Qt.ItemFlag.NoItemFlags)
                self.risk_list.addItem(empty)
        except Exception as exc:
            self.risk_summary_lbl.setText(f"Risk analizi yapılamadı: {exc}")

    def _load_ai_traces(self):
        self.trace_list.clear()
        try:
            from ai_detector import analyze_ai_traces
            res = analyze_ai_traces(self.path, password=self.password)
            cs = res["category_scores"]
            self.trace_summary_lbl.setText(
                f"Yapay Zeka İzi Olasılığı: %{res['overall_score']} / 100  •  {res['verdict']}\n"
                f"Güven: {res['confidence']}  |  Üstveri: %{cs['metadata']}  •  Biçim: %{cs['formatting']}  •  "
                f"Ritim (Burstiness): %{cs['linguistics']}  •  Klişe: %{cs['discourse']}  •  Görsel: %{cs['images']}"
            )
            sev_tr = {"high": "YÜKSEK", "medium": "ORTA", "low": "DÜŞÜK", "info": "BİLGİ"}
            for s in res["signals"]:
                loc = f"Sayfa {s['page']}" if s["page"] else "Belge Geneli"
                ev = f"\nKanıt: {s['evidence']}" if s["evidence"] else ""
                it = QListWidgetItem(f"[{sev_tr.get(s['severity'], 'BİLGİ')}] {loc} · {s['title']}\n{s['detail']}{ev}")
                if s["page"]:
                    it.setData(Qt.ItemDataRole.UserRole, int(s["page"]))
                self.trace_list.addItem(it)
            if not res["signals"]:
                empty = QListWidgetItem("Belirgin bir yapay zeka üretim izi veya anomalisi tespit edilmedi.")
                empty.setFlags(Qt.ItemFlag.NoItemFlags)
                self.trace_list.addItem(empty)
        except Exception as exc:
            self.trace_summary_lbl.setText(f"Yapay zeka izi analizi yapılamadı: {exc}")

    def _open_full_trace_dialog(self):
        dlg = AiTraceDialog(self.path, self.password, self)
        dlg.page_requested.connect(self.page_requested.emit)
        dlg.exec()

    def _run_quick_prompt(self, prompt_text: str):
        self.q_input.setText(prompt_text)
        self._ask_local()

    def _clear_qa_history(self):
        self._qa_history.clear()
        self.qa_hits_list.clear()
        self.qa_out.clear()

    def _ask_local(self):
        q = self.q_input.text().strip()
        if not q:
            return
        self.qa_hits_list.clear()
        try:
            from ai_assistant import answer_question_structured_offline
            res = answer_question_structured_offline(self.path, q, password=self.password)
            hits = res["hits"]
            if not hits:
                self.qa_out.setPlainText(res["direct_answer"])
                return
            proc = res.get("processing") or {}
            parts = []
            if proc.get("label"):
                parts.append(tr(proc["label"]))
            parts.extend([
                f"Soru: {q}",
                f"Doğrudan Yanıt (Güven: {res['confidence']}):",
                res["direct_answer"],
            ])
            if res.get("citations"):
                parts.append("\nDayanak Sayfa ve Alıntılar:")
                for cit in res["citations"]:
                    parts.append(f"• [Sayfa {cit['page']}] “{cit['quote']}”")
            if res["related_amounts"]:
                parts.append(f"İlgili Tutarlar: {', '.join(res['related_amounts'])}")
            if res["related_dates"]:
                parts.append(f"İlgili Tarihler: {', '.join(res['related_dates'])}")
            if res["injection_warnings"]:
                parts.append(
                    f"[Güvenlik Notu] Belgede {len(res['injection_warnings'])} adet prompt-injection kalıbı tespit edildi."
                )
            if res.get("hypothesis_notice"):
                parts.append(f"Not: {tr(res['hypothesis_notice'])}")
            parts.append("\nKaynak Pasajlar:")
            for h in hits:
                quote = str(h.get("quote") or h["excerpt"][:140])
                it = QListWidgetItem(f"[Sayfa {h['page']} · Skor {h['score']}] “{quote[:140]}”")
                it.setData(Qt.ItemDataRole.UserRole, {"page": int(h["page"]), "quote": quote})
                self.qa_hits_list.addItem(it)
                parts.append(f"[Sayfa {h['page']} · Skor {h['score']}]\n{h['excerpt']}")
            entry = "\n".join(parts)
            self._qa_history.append(entry)
            self.qa_out.setPlainText("\n\n════════════════════\n\n".join(reversed(self._qa_history[-5:])))
        except Exception as exc:
            self.qa_out.setPlainText(f"Hata: {exc}")

    def _ask_llm(self):
        q = self.q_input.text().strip()
        if not q or self._worker is not None:
            return
        endpoint = self.llm_url.text().strip()
        model = self.llm_model.text().strip()
        allow_remote = not self.local_only_chk.isChecked()
        mask_pii = self.mask_pii_chk.isChecked()
        try:
            from urllib.parse import urlparse
            from ai_assistant import (
                answer_question_offline,
                describe_ai_processing,
                mask_pii_for_llm,
                validate_llm_endpoint,
            )

            normalized_url, is_local = validate_llm_endpoint(endpoint, allow_remote=allow_remote)
            try:
                hits = answer_question_offline(self.path, q, top_k=6, password=self.password)
                ctx = "\n\n".join(f"[Sayfa {h['page']}] {h['excerpt']}" for h in hits) or self.summary_out.toPlainText()
            except Exception:
                hits = []
                ctx = self.summary_out.toPlainText()

            self._pending_llm_citations = [
                {"page": int(h["page"]), "quote": str(h.get("quote") or h["excerpt"][:180]), "score": float(h["score"])}
                for h in hits[:4]
            ]
            self._pending_llm_processing = describe_ai_processing(
                "llm", endpoint_url=normalized_url, allow_remote=allow_remote, mask_pii=mask_pii
            )
            self.qa_hits_list.clear()
            for cit in self._pending_llm_citations:
                it = QListWidgetItem(f"[Sayfa {cit['page']} · Skor {cit['score']}] “{cit['quote'][:140]}”")
                it.setData(Qt.ItemDataRole.UserRole, {"page": cit["page"], "quote": cit["quote"]})
                self.qa_hits_list.addItem(it)

            masked_ctx, pii_counts = mask_pii_for_llm(ctx) if mask_pii else (ctx, {"total": 0})
            if not is_local:
                host = urlparse(normalized_url).hostname or normalized_url
                msg = (
                    f"Bu işlem seçili pasajları ({len(masked_ctx)} karakter) uzak LLM sunucusuna gönderecektir:\n"
                    f"Hedef: {host}\n"
                    f"Maskelenen kişisel veri sayısı: {pii_counts.get('total', 0)}\n\n"
                    "Gönderimi onaylıyor musunuz?"
                )
                if QMessageBox.question(
                    self,
                    "Uzak LLM Veri Aktarımı Onayı",
                    msg,
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                ) != QMessageBox.StandardButton.Yes:
                    return
        except Exception as exc:
            QMessageBox.warning(self, "LLM Güvenlik Engeli", str(exc))
            return

        self.settings.setValue("ai/endpoint", normalized_url)
        self.settings.setValue("ai/model", model)
        self.ask_llm_btn.setEnabled(False)
        self.qa_out.setPlainText("LLM yanıtı güvenli bağlam ile hazırlanıyor…")
        self._worker = _LlmWorker(
            normalized_url,
            self.llm_key.text(),
            model,
            ctx,
            q,
            self,
            allow_remote=allow_remote,
            mask_pii=mask_pii,
        )
        self._worker.finished_text.connect(self._on_llm_done)
        self._worker.failed_text.connect(self._on_llm_error)
        self._worker.start()

    def _on_llm_done(self, ans: str):
        self.ask_llm_btn.setEnabled(True)
        self._worker = None
        proc = self._pending_llm_processing or {}
        lines = []
        if proc.get("label"):
            lines.append(tr(proc["label"]))
        lines.append("[LLM Yanıtı]")
        lines.append(ans)
        if self._pending_llm_citations:
            lines.append("\nDayanak Sayfa ve Alıntılar:")
            for cit in self._pending_llm_citations:
                lines.append(f"• [Sayfa {cit['page']}] “{cit['quote']}”")
        self._qa_history.append("\n".join(lines))
        self.qa_out.setPlainText("\n\n════════════════════\n\n".join(reversed(self._qa_history[-5:])))

    def _on_llm_error(self, err: str):
        self.ask_llm_btn.setEnabled(True)
        self._worker = None
        self.qa_out.setPlainText(f"LLM bağlantı hatası: {err}")

    def _export_report(self):
        out, _ = QFileDialog.getSaveFileName(
            self, "AI Analiz Raporunu Kaydet", str(Path(self.path).with_suffix(".analiz.md")),
            "Markdown (*.md);;Metin (*.txt)"
        )
        if not out:
            return
        risk_lines = [self.risk_summary_lbl.text(), ""] + [
            self.risk_list.item(i).text() for i in range(self.risk_list.count())
        ]
        content = (
            f"# Quantoria AI Belge Analiz Raporu — {Path(self.path).name}\n\n"
            + self.summary_out.toPlainText()
            + "\n\n=== SÖZLEŞME & RİSK RADARI ===\n"
            + "\n\n".join(risk_lines)
        )
        if self.mask_pii_chk.isChecked():
            from ai_assistant import mask_pii_for_llm
            content, _ = mask_pii_for_llm(content)
        Path(out).write_text(content, encoding="utf-8")
        QMessageBox.information(self, "Rapor Kaydedildi", f"Analiz raporu kaydedildi:\n{out}")

    def done(self, result):
        if self._worker is not None and self._worker.isRunning():
            self._worker.quit()
            self._worker.wait(500)
        self.llm_key.clear()
        self._qa_history.clear()
        super().done(result)


class _AreaCanvas(QLabel):
    """Click 3+ vertices on a PDF page to measure polygon area and perimeter."""

    def __init__(self, on_change, parent=None):
        super().__init__(parent)
        self.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.on_change = on_change
        self.base_pixmap: QPixmap | None = None
        self.scale_x = 1.0
        self.scale_y = 1.0
        self.view_points: list[QPointF] = []

    def set_page_image(self, pixmap: QPixmap, page_w: float, page_h: float):
        self.base_pixmap = pixmap
        self.setFixedSize(pixmap.size())
        self.scale_x = page_w / max(1, pixmap.width())
        self.scale_y = page_h / max(1, pixmap.height())
        self.view_points = []
        self._redraw()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.base_pixmap is not None:
            self.view_points.append(event.position())
            self._redraw()
            self.on_change()
        elif event.button() == Qt.MouseButton.RightButton and self.view_points:
            self.view_points.pop()
            self._redraw()
            self.on_change()

    def pdf_points(self) -> list[tuple[float, float]]:
        return [(p.x() * self.scale_x, p.y() * self.scale_y) for p in self.view_points]

    def _redraw(self):
        if self.base_pixmap is None:
            return
        pm = self.base_pixmap.copy()
        if self.view_points:
            painter = QPainter(pm)
            painter.setPen(QPen(QColor("#1d4ed8"), 2))
            for i in range(len(self.view_points)):
                p = self.view_points[i]
                painter.drawEllipse(p, 4, 4)
                if i > 0:
                    painter.drawLine(self.view_points[i - 1], p)
            if len(self.view_points) >= 3:
                painter.drawLine(self.view_points[-1], self.view_points[0])
            painter.end()
        self.setPixmap(pm)


class AreaMeasureDialog(QDialog):
    """Interactive 2D polygon Area and Perimeter measurement dialog."""

    UNIT_FACTORS = {"mm": 25.4 / 72.0, "cm": 2.54 / 72.0, "m": 0.0254 / 72.0, "in": 1.0 / 72.0}

    def __init__(self, path: str, page_index: int = 0, password: str | None = None, parent=None):
        super().__init__(parent)
        self.path = path
        self.password = password
        self.setWindowTitle("Quantoria • 2D Alan ve Çevre Ölçümü")
        self.setStyleSheet(dialog_stylesheet(
            parent,
            extra_light="QDialog { background:#f3f5fa; }",
            extra_dark="QDialog { background:#0f172a; }",
        ))
        self.resize(840, 680)

        layout = QVBoxLayout(self)
        bar = QHBoxLayout()
        self.page_spin = QSpinBox()
        with fitz.open(path) as doc:
            if doc.needs_pass and password:
                doc.authenticate(password)
            self.page_spin.setRange(1, max(1, len(doc)))
        self.page_spin.setValue(page_index + 1)

        self.unit_box = QComboBox()
        self.unit_box.addItems(["cm", "mm", "m", "in"])
        self.scale_spin = QDoubleSpinBox()
        self.scale_spin.setRange(0.01, 10000.0)
        self.scale_spin.setValue(1.0)
        self.result_lbl = QLabel("Sol tık ile en az 3 köşe seçin (Sağ tık: son noktayı geri al)")
        clear_btn = QPushButton("Temizle")
        clear_btn.clicked.connect(self._clear)

        bar.addWidget(QLabel("Sayfa:")); bar.addWidget(self.page_spin)
        bar.addWidget(QLabel("Birim:")); bar.addWidget(self.unit_box)
        bar.addWidget(QLabel("Ölçek çarpanı:")); bar.addWidget(self.scale_spin)
        bar.addWidget(clear_btn)
        bar.addStretch()
        layout.addLayout(bar)
        layout.addWidget(self.result_lbl)

        scroll = QScrollArea(); scroll.setWidgetResizable(False)
        self.canvas = _AreaCanvas(self._update_metrics)
        scroll.setWidget(self.canvas)
        layout.addWidget(scroll, 1)

        btns = QHBoxLayout()
        btns.addStretch()
        cancel = QPushButton("İptal"); cancel.clicked.connect(self.reject)
        ok = QPushButton("Ölçümü PDF'ye Kaydet"); ok.clicked.connect(self._accept_if_ready)
        btns.addWidget(cancel); btns.addWidget(ok)
        layout.addLayout(btns)

        self.page_spin.valueChanged.connect(self._render_page)
        self.unit_box.currentIndexChanged.connect(self._update_metrics)
        self.scale_spin.valueChanged.connect(self._update_metrics)
        self._render_page()

    def _render_page(self):
        with fitz.open(self.path) as doc:
            if doc.needs_pass and self.password:
                doc.authenticate(self.password)
            page = doc[self.page_spin.value() - 1]
            pix = page.get_pixmap(dpi=100, alpha=False)
            img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format.Format_RGB888).copy()
            self.canvas.set_page_image(QPixmap.fromImage(img), page.rect.width, page.rect.height)
        self._update_metrics()

    def _clear(self):
        self.canvas.view_points = []
        self.canvas._redraw()
        self._update_metrics()

    def _update_metrics(self):
        pts = self.canvas.pdf_points()
        if len(pts) < 3:
            self.result_lbl.setText(f"Seçilen nokta: {len(pts)} / en az 3 (Sağ tık son noktayı siler)")
            return
        from page_engineering import compute_polygon_metrics
        unit = self.unit_box.currentText()
        factor = self.UNIT_FACTORS[unit] * self.scale_spin.value()
        area, perim = compute_polygon_metrics(pts, unit=unit, scale_per_pt=factor)
        self.result_lbl.setText(f"Alan: {area} {unit}²   |   Çevre: {perim} {unit}   ({len(pts)} köşe)")

    def _accept_if_ready(self):
        if len(self.canvas.view_points) < 3:
            QMessageBox.information(self, "Nokta Gerekli", "Ölçüm için en az 3 köşe noktası tıklayın.")
            return
        self.accept()

    def payload(self) -> dict:
        unit = self.unit_box.currentText()
        return {
            "page_index": self.page_spin.value() - 1,
            "points": self.canvas.pdf_points(),
            "unit": unit,
            "scale_per_pt": self.UNIT_FACTORS[unit] * self.scale_spin.value(),
        }


class AiTraceDialog(QDialog):
    """5-Layer Forensic & Stylometric AI-Generated Document Trace Detector Dialog."""
    page_requested = Signal(int)
    annotated_pdf_created = Signal(str)
    highlight_active_requested = Signal()

    def __init__(self, path: str, password: str | None = None, parent=None):
        super().__init__(parent)
        self.path = path
        self.password = password
        self.result: dict | None = None
        self.setWindowTitle("Quantoria • Yapay Zeka İzi ve Belge Orijinallik Denetçisi")
        self.setStyleSheet(dialog_stylesheet(
            parent,
            extra_light="QDialog { background:#f3f5fa; }",
            extra_dark="QDialog { background:#0f172a; }",
        ))
        self.resize(980, 700)

        layout = QVBoxLayout(self)

        # Header Card
        header_grp = QGroupBox("Yapay Zeka Üretim İzi Özeti")
        hl = QVBoxLayout(header_grp)
        top_row = QHBoxLayout()
        self._dark = is_dark_parent(parent)
        self.verdict_lbl = QLabel("Analiz ediliyor…")
        _vcol = "#93c5fd" if self._dark else "#163e78"
        self.verdict_lbl.setStyleSheet(f"font-size:16px; font-weight:700; color:{_vcol};")
        self.verdict_lbl.setWordWrap(True)
        self.conf_lbl = QLabel("")
        _ccol = "#cbd5e1" if self._dark else "#334155"
        self.conf_lbl.setStyleSheet(f"font-weight:600; color:{_ccol};")
        top_row.addWidget(self.verdict_lbl, 1)
        top_row.addWidget(self.conf_lbl)
        hl.addLayout(top_row)

        self.overall_bar = QProgressBar()
        self.overall_bar.setRange(0, 100)
        self.overall_bar.setFormat("Genel Yapay Zeka İzi Olasılığı: %%p")
        hl.addWidget(self.overall_bar)

        cat_grid = QGridLayout()
        self.cat_bars: dict[str, QProgressBar] = {}
        categories = [
            ("metadata", "1. Üstveri / C2PA / Üretici:"),
            ("formatting", "2. Biçim / Markdown / Filigran:"),
            ("linguistics", "3. Dilbilimsel Ritim (Burstiness):"),
            ("discourse", "4. Yapay Zeka Söylem Kalıpları:"),
            ("images", "5. Gömülü Görsel AI İzleri:"),
        ]
        for idx, (key, title) in enumerate(categories):
            r, c = divmod(idx, 2)
            lbl = QLabel(title)
            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setFormat("%%p")
            bar.setMaximumHeight(18)
            self.cat_bars[key] = bar
            cat_grid.addWidget(lbl, r, c * 2)
            cat_grid.addWidget(bar, r, c * 2 + 1)
        hl.addLayout(cat_grid)
        layout.addWidget(header_grp)

        # Main Tabs
        self.tabs = QTabWidget()

        # Tab 1: Findings & Evidence
        f_w = QWidget()
        f_l = QVBoxLayout(f_w)
        flt_row = QHBoxLayout()
        flt_row.addWidget(QLabel("Önem Filtresi:"))
        self.severity_filter = QComboBox()
        for label, val in [("Tümü", ""), ("Yüksek", "high"), ("Orta", "medium"), ("Düşük", "low")]:
            self.severity_filter.addItem(label, val)
        self.severity_filter.currentIndexChanged.connect(self._populate_signals)
        flt_row.addWidget(self.severity_filter)
        flt_row.addStretch()
        f_l.addLayout(flt_row)

        f_split = QSplitter()
        self.signals_list = QListWidget()
        self.signals_list.setProperty("interfaceUserItems", True)
        self.signals_list.setWordWrap(True)
        self.signals_list.currentItemChanged.connect(self._show_signal_detail)
        self.signals_list.itemDoubleClicked.connect(self._goto_selected_signal)
        self.signal_detail = QPlainTextEdit()
        self.signal_detail.setReadOnly(True)
        f_split.addWidget(self.signals_list)
        f_split.addWidget(self.signal_detail)
        f_split.setStretchFactor(0, 3)
        f_split.setStretchFactor(1, 2)
        f_l.addWidget(f_split, 1)
        self.tabs.addTab(f_w, "Tespit Edilen Bulgular & Kanıtlar")

        # Tab 2: Page Heatmap & Flagged Passages
        p_w = QWidget()
        p_l = QVBoxLayout(p_w)
        p_split = QSplitter()
        left_p = QWidget(); lp_l = QVBoxLayout(left_p); lp_l.setContentsMargins(0, 0, 0, 0)
        lp_l.addWidget(QLabel("Sayfa Bazlı Yapay Zeka İzi Skoru (Sayfaya gitmek için tıklayın):"))
        self.pages_list = QListWidget()
        self.pages_list.setProperty("interfaceUserItems", True)
        self.pages_list.itemClicked.connect(self._jump_page_item)
        lp_l.addWidget(self.pages_list, 1)

        right_p = QWidget(); rp_l = QVBoxLayout(right_p); rp_l.setContentsMargins(0, 0, 0, 0)
        rp_l.addWidget(QLabel("Şüpheli Cümleler ve Kalıntılar (Sayfaya gitmek için tıklayın):"))
        self.passages_list = QListWidget()
        self.passages_list.setProperty("interfaceUserItems", True)
        self.passages_list.setWordWrap(True)
        self.passages_list.itemClicked.connect(self._jump_page_item)
        rp_l.addWidget(self.passages_list, 1)

        p_split.addWidget(left_p)
        p_split.addWidget(right_p)
        p_l.addWidget(p_split, 1)
        self.tabs.addTab(p_w, "Sayfa Isı Haritası & Şüpheli Cümleler")

        # Tab 3: Stylometric Metrics & Full Markdown Report
        m_w = QWidget()
        m_l = QVBoxLayout(m_w)
        self.report_text = QPlainTextEdit()
        self.report_text.setReadOnly(True)
        m_l.addWidget(self.report_text, 1)
        self.tabs.addTab(m_w, "Stilometrik Metrikler & Tam Rapor")

        layout.addWidget(self.tabs, 1)

        # Bottom Action Buttons
        btns = QHBoxLayout()
        self.goto_btn = QPushButton("Bulgunun Sayfasına Git")
        self.goto_btn.setObjectName("secondary")
        self.goto_btn.setEnabled(False)
        self.goto_btn.clicked.connect(self._goto_selected_signal)
        btns.addWidget(self.goto_btn)

        self.paint_yellow_btn = QPushButton("Açık Belgeyi Sarıya Boya")
        self.paint_yellow_btn.clicked.connect(self._paint_active_yellow)
        btns.addWidget(self.paint_yellow_btn)

        self.highlight_btn = QPushButton("Sarı Vurgulu Kopya Kaydet…")
        self.highlight_btn.setObjectName("secondary")
        self.highlight_btn.clicked.connect(self._highlight_on_pdf)
        btns.addWidget(self.highlight_btn)

        self.export_btn = QPushButton("Raporu Dışa Aktar (PDF / MD / JSON)…")
        self.export_btn.setObjectName("secondary")
        self.export_btn.clicked.connect(self._export_report)
        btns.addWidget(self.export_btn)

        rescan_btn = QPushButton("Yeniden Analiz Et")
        rescan_btn.setObjectName("secondary")
        rescan_btn.clicked.connect(self.run_analysis)
        btns.addWidget(rescan_btn)

        btns.addStretch()
        close_btn = QPushButton("Kapat")
        close_btn.clicked.connect(self.accept)
        btns.addWidget(close_btn)
        layout.addLayout(btns)

        self.run_analysis()

    def run_analysis(self):
        from ai_detector import analyze_ai_traces, format_ai_trace_markdown
        try:
            self.result = analyze_ai_traces(self.path, password=self.password)
        except Exception as exc:
            self.verdict_lbl.setText(f"Analiz tamamlanamadı: {exc}")
            return

        score = int(self.result["overall_score"])
        self.overall_bar.setValue(score)
        self.verdict_lbl.setText(f"%{score}/100 • {self.result['verdict']}")
        if score >= 68:
            color = "#f87171" if getattr(self, "_dark", False) else "#b91c1c"
        elif score >= 38:
            color = "#fbbf24" if getattr(self, "_dark", False) else "#b45309"
        else:
            color = "#4ade80" if getattr(self, "_dark", False) else "#15803d"
        self.verdict_lbl.setStyleSheet(f"font-size:16px; font-weight:700; color:{color};")
        self.conf_lbl.setText(f"Güven Düzeyi: {self.result['confidence']} ({self.result['metrics']['word_count']} kelime)")

        for key, bar in self.cat_bars.items():
            bar.setValue(int(self.result["category_scores"].get(key, 0)))

        self._populate_signals()

        self.pages_list.clear()
        for ps in self.result["page_scores"]:
            sigs = ", ".join(ps["top_signals"]) if ps["top_signals"] else "Normal dağılım"
            it = QListWidgetItem(f"Sayfa {ps['page']}  •  İz Skoru: %{ps['score']}  ({ps['word_count']} kelime)\n{sigs}")
            it.setData(Qt.ItemDataRole.UserRole, int(ps["page"]))
            self.pages_list.addItem(it)

        self.passages_list.clear()
        for fp in self.result["flagged_passages"]:
            it = QListWidgetItem(f"[Sayfa {fp['page']} · %{fp['score']}] {fp['reason']}\n\"{fp['text'][:200]}\"")
            it.setData(Qt.ItemDataRole.UserRole, int(fp["page"]))
            self.passages_list.addItem(it)
        if not self.result["flagged_passages"]:
            empty = QListWidgetItem("İşaretlenen yüksek şüpheli cümle veya kalıntı bulunmadı.")
            empty.setFlags(Qt.ItemFlag.NoItemFlags)
            self.passages_list.addItem(empty)

        self.report_text.setPlainText(format_ai_trace_markdown(self.result))

    def _populate_signals(self):
        self.signals_list.clear()
        self.signal_detail.clear()
        self.goto_btn.setEnabled(False)
        if not self.result:
            return
        flt = self.severity_filter.currentData()
        sev_tr = {"high": "YÜKSEK", "medium": "ORTA", "low": "DÜŞÜK", "info": "BİLGİ"}
        cat_tr = {
            "metadata": "Üstveri & Teknik",
            "formatting": "Biçim & Görünmez İz",
            "linguistics": "Dilbilimsel Ritim",
            "discourse": "Söylem Kalıbı",
            "images": "Görsel AI İzi",
        }
        for s in self.result["signals"]:
            if flt and s["severity"] != flt:
                continue
            loc = f"Sayfa {s['page']}" if s["page"] else "Belge Geneli"
            it = QListWidgetItem(
                f"[{sev_tr.get(s['severity'], 'BİLGİ')}] {loc} · {cat_tr.get(s['category'], s['category'])}\n{s['title']}"
            )
            it.setData(Qt.ItemDataRole.UserRole, s)
            self.signals_list.addItem(it)
        if self.signals_list.count():
            self.signals_list.setCurrentRow(0)
        else:
            self.signal_detail.setPlainText("Bu filtrede tespit edilen yapay zeka izi bulgusu yok.")

    def _show_signal_detail(self, item: QListWidgetItem | None, *_):
        if not item:
            self.goto_btn.setEnabled(False)
            return
        s = item.data(Qt.ItemDataRole.UserRole)
        if not isinstance(s, dict):
            self.goto_btn.setEnabled(False)
            return
        self.goto_btn.setEnabled(bool(s.get("page")))
        loc = f"Sayfa {s['page']}" if s.get("page") else "Belge Geneli"
        lines = [
            f"Başlık: {s['title']}",
            f"Konum: {loc}",
            "",
            f"Açıklama:\n{s['detail']}",
        ]
        if s.get("evidence"):
            lines.extend(["", f"Tespit Edilen Kanıt / Örnek:\n{s['evidence']}"])
        self.signal_detail.setPlainText("\n".join(lines))

    def _goto_selected_signal(self, *_):
        item = self.signals_list.currentItem()
        if not item:
            return
        s = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(s, dict) and s.get("page"):
            self.page_requested.emit(int(s["page"]))

    def _jump_page_item(self, item: QListWidgetItem):
        page = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(page, int) and page >= 1:
            self.page_requested.emit(page)

    def _paint_active_yellow(self):
        self.highlight_active_requested.emit()
        self.accept()

    def _highlight_on_pdf(self):
        if not self.result:
            return
        default_out = str(Path(self.path).with_name(Path(self.path).stem + "_ai_izleri.pdf"))
        out, _ = QFileDialog.getSaveFileName(self, "Yapay Zeka İzleri Sarıya Boyanmış PDF Kaydet", default_out, "PDF (*.pdf)")
        if not out:
            return
        try:
            from ai_detector import annotate_ai_traces_pdf
            res = annotate_ai_traces_pdf(self.path, out, password=self.password)
            self.annotated_pdf_created.emit(res["output"])
            QMessageBox.information(
                self,
                "Yapay Zeka İzleri Sarıya Boyandı",
                f"Belge üzerinde {res['highlighted_count']} adet şüpheli cümle/kalıntı sarıya boyandı:\n{res['output']}",
            )
        except Exception as exc:
            QMessageBox.warning(self, "Vurgulama Hatası", str(exc))

    def _export_report(self):
        if not self.result:
            return
        default_out = str(Path(self.path).with_suffix(".yapay_zeka_izi.md"))
        out, _ = QFileDialog.getSaveFileName(
            self,
            "Yapay Zeka İzi Raporunu Kaydet",
            default_out,
            "Markdown Raporu (*.md);;PDF Raporu (*.pdf);;JSON Raporu (*.json);;Metin (*.txt)",
        )
        if not out:
            return
        try:
            from ai_detector import export_ai_trace_report
            saved = export_ai_trace_report(self.result, out)
            QMessageBox.information(self, "Rapor Kaydedildi", f"Yapay zeka izi raporu oluşturuldu:\n{saved}")
        except Exception as exc:
            QMessageBox.warning(self, "Dışa Aktarma Hatası", str(exc))


class _FormDetectPreviewCanvas(QLabel):
    """Interactive page preview displaying detected form fields with kind colors and click selection."""
    candidate_clicked = Signal(int)

    _KIND_COLORS = {
        "text": "#2563eb",
        "checkbox": "#16a34a",
        "signature": "#7c3aed",
    }

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.base_pixmap: QPixmap | None = None
        self.scale_x = 1.0
        self.scale_y = 1.0
        self.page_items: list[tuple[int, dict]] = []
        self.selected_idx = -1

    def set_page_preview(
        self,
        pixmap: QPixmap,
        page_w: float,
        page_h: float,
        page_items: list[tuple[int, dict]],
        selected_idx: int = -1,
    ):
        self.base_pixmap = pixmap
        self.setFixedSize(pixmap.size())
        self.scale_x = pixmap.width() / max(1.0, page_w)
        self.scale_y = pixmap.height() / max(1.0, page_h)
        self.page_items = list(page_items)
        self.selected_idx = selected_idx
        self._redraw()

    def set_items(self, page_items: list[tuple[int, dict]], selected_idx: int = -1):
        self.page_items = list(page_items)
        self.selected_idx = selected_idx
        self._redraw()

    def set_selected(self, idx: int):
        self.selected_idx = idx
        self._redraw()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.base_pixmap is not None:
            px = event.position().x() / max(1e-6, self.scale_x)
            py = event.position().y() / max(1e-6, self.scale_y)
            for global_idx, item in self.page_items:
                x0, y0, x1, y1 = item["rect"]
                if (x0 - 3.0) <= px <= (x1 + 3.0) and (y0 - 3.0) <= py <= (y1 + 3.0):
                    self.candidate_clicked.emit(global_idx)
                    event.accept()
                    return
        super().mousePressEvent(event)

    def _redraw(self):
        if self.base_pixmap is None:
            return
        pm = self.base_pixmap.copy()
        painter = QPainter(pm)
        for global_idx, item in self.page_items:
            x0, y0, x1, y1 = item["rect"]
            rect = QRectF(
                x0 * self.scale_x,
                y0 * self.scale_y,
                max(6.0, (x1 - x0) * self.scale_x),
                max(6.0, (y1 - y0) * self.scale_y),
            )
            enabled = bool(item.get("enabled", True))
            color = (
                QColor(self._KIND_COLORS.get(item.get("kind", "text"), "#2563eb"))
                if enabled else QColor("#94a3b8")
            )
            is_sel = global_idx == self.selected_idx
            style = Qt.PenStyle.SolidLine if enabled else Qt.PenStyle.DashLine
            painter.setPen(QPen(color, 2.5 if is_sel else 1.5, style))
            alpha = 55 if is_sel else (24 if enabled else 12)
            painter.setBrush(QColor(color.red(), color.green(), color.blue(), alpha))
            painter.drawRect(rect)

            badge_w, badge_h = 26.0, 14.0
            bx = max(1.0, rect.left())
            by = max(1.0, rect.top() - badge_h if rect.top() >= badge_h + 2.0 else rect.top())
            badge_rect = QRectF(bx, by, badge_w, badge_h)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)
            painter.drawRect(badge_rect)
            painter.setPen(QColor("#ffffff"))
            painter.drawText(badge_rect, Qt.AlignmentFlag.AlignCenter, f"#{global_idx + 1}")
        painter.end()
        self.setPixmap(pm)


class FormDetectionPreviewDialog(QDialog):
    """Preview, toggle, rename, and re-type auto-detected form fields before adding them to the PDF."""

    def __init__(self, path: str, page_index: int = 0, password: str | None = None, parent=None):
        super().__init__(parent)
        self.path = path
        self.password = password
        self.initial_page = max(0, int(page_index))
        self.candidates: list[dict] = []
        self._page_cache: dict[int, tuple[QPixmap, float, float]] = {}
        self._preview_page = self.initial_page
        self._rendered_page = -1
        self._populating = False

        self.setWindowTitle("Quantoria • Otomatik Form Alanı Önizleme")
        self.setStyleSheet(dialog_stylesheet(
            parent,
            extra_light="QDialog { background:#f3f5fa; }",
            extra_dark="QDialog { background:#0f172a; }",
        ))
        self.resize(1120, 680)

        page_count = 1
        try:
            with fitz.open(path) as doc:
                if doc.needs_pass and password:
                    doc.authenticate(password)
                page_count = max(1, len(doc))
        except Exception:
            pass
        if self.initial_page >= page_count:
            self.initial_page = 0
            self._preview_page = 0

        layout = QVBoxLayout(self)

        top = QHBoxLayout()
        top.addWidget(QLabel("Kapsam:"))
        self.scope_combo = QComboBox()
        self.scope_combo.addItem("Tüm Sayfalar", None)
        for i in range(page_count):
            self.scope_combo.addItem(f"Yalnızca Sayfa {i + 1}", i)
        top.addWidget(self.scope_combo)

        rescan_btn = QPushButton("Yeniden Tara")
        rescan_btn.clicked.connect(self._scan)
        top.addWidget(rescan_btn)

        select_all_btn = QPushButton("Tümünü Seç")
        select_all_btn.setObjectName("secondary")
        select_all_btn.clicked.connect(lambda: self._set_all_checked(True))
        top.addWidget(select_all_btn)

        select_none_btn = QPushButton("Hiçbirini Seçme")
        select_none_btn.setObjectName("secondary")
        select_none_btn.clicked.connect(lambda: self._set_all_checked(False))
        top.addWidget(select_none_btn)

        top.addStretch()
        self.summary_lbl = QLabel()
        top.addWidget(self.summary_lbl)
        layout.addLayout(top)

        split = QSplitter(Qt.Orientation.Horizontal)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Seç", "Sayfa", "Alan Adı", "Etiket", "Tür"])
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setColumnWidth(0, 48)
        self.table.setColumnWidth(1, 56)
        self.table.setColumnWidth(2, 160)
        self.table.setColumnWidth(3, 160)
        self.table.setColumnWidth(4, 130)
        self.table.itemChanged.connect(self._on_item_changed)
        self.table.currentCellChanged.connect(self._on_row_changed)
        split.addWidget(self.table)

        scroll = QScrollArea()
        scroll.setWidgetResizable(False)
        self.canvas = _FormDetectPreviewCanvas()
        self.canvas.candidate_clicked.connect(self._select_candidate_from_canvas)
        scroll.setWidget(self.canvas)
        split.addWidget(scroll)
        split.setSizes([590, 500])
        layout.addWidget(split, 1)

        btns = QHBoxLayout()
        legend = QLabel("Mavi: Metin  •  Yeşil: Onay Kutusu  •  Mor: İmza")
        legend.setObjectName("muted")
        btns.addWidget(legend)
        btns.addStretch()
        cancel_btn = QPushButton("İptal")
        cancel_btn.setObjectName("secondary")
        cancel_btn.clicked.connect(self.reject)
        self.apply_btn = QPushButton("Seçili Alanları PDF'ye Ekle")
        self.apply_btn.clicked.connect(self._accept_if_selected)
        btns.addWidget(cancel_btn)
        btns.addWidget(self.apply_btn)
        layout.addLayout(btns)

        self.scope_combo.currentIndexChanged.connect(self._scan)
        self._scan()

    def _scan(self):
        from form_engine import detect_form_field_candidates
        scope_page = self.scope_combo.currentData()
        targets = None if scope_page is None else [int(scope_page)]
        try:
            self.candidates = detect_form_field_candidates(self.path, page_indices=targets, password=self.password)
        except Exception as exc:
            QMessageBox.warning(self, "Form Tarama Hatası", str(exc))
            self.candidates = []

        self._populating = True
        try:
            self.table.setRowCount(len(self.candidates))
            for row, cand in enumerate(self.candidates):
                chk_item = QTableWidgetItem()
                chk_item.setFlags(
                    Qt.ItemFlag.ItemIsUserCheckable
                    | Qt.ItemFlag.ItemIsEnabled
                    | Qt.ItemFlag.ItemIsSelectable
                )
                chk_item.setCheckState(
                    Qt.CheckState.Checked if cand.get("enabled", True) else Qt.CheckState.Unchecked
                )
                self.table.setItem(row, 0, chk_item)

                page_item = QTableWidgetItem(str(int(cand["page"]) + 1))
                page_item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                self.table.setItem(row, 1, page_item)

                self.table.setItem(row, 2, QTableWidgetItem(str(cand.get("name", ""))))
                self.table.setItem(row, 3, QTableWidgetItem(str(cand.get("label", ""))))

                kind_combo = QComboBox()
                kind_combo.addItem("Metin", "text")
                kind_combo.addItem("Onay Kutusu", "checkbox")
                kind_combo.addItem("İmza", "signature")
                kidx = max(0, kind_combo.findData(cand.get("kind", "text")))
                kind_combo.setCurrentIndex(kidx)
                kind_combo.currentIndexChanged.connect(
                    lambda _ix, r=row, cb=kind_combo: self._on_kind_changed(r, cb)
                )
                self.table.setCellWidget(row, 4, kind_combo)
        finally:
            self._populating = False

        if scope_page is not None:
            self._preview_page = int(scope_page)
        elif self.candidates:
            has_initial = any(c["page"] == self.initial_page for c in self.candidates)
            self._preview_page = self.initial_page if has_initial else int(self.candidates[0]["page"])
        else:
            self._preview_page = self.initial_page

        self._rendered_page = -1
        if self.candidates:
            first_row = next(
                (i for i, c in enumerate(self.candidates) if c["page"] == self._preview_page),
                0,
            )
            self.table.selectRow(first_row)
            self._refresh_canvas(selected_row=first_row)
        else:
            self._refresh_canvas(selected_row=-1)
        self._update_summary()

    def _get_page_pixmap(self, page_idx: int) -> tuple[QPixmap, float, float] | None:
        if page_idx in self._page_cache:
            return self._page_cache[page_idx]
        try:
            with fitz.open(self.path) as doc:
                if doc.needs_pass and self.password:
                    doc.authenticate(self.password)
                if not 0 <= page_idx < len(doc):
                    return None
                page = doc[page_idx]
                pix = page.get_pixmap(dpi=85, alpha=False)
                img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format.Format_RGB888).copy()
                entry = (QPixmap.fromImage(img), float(page.rect.width), float(page.rect.height))
                self._page_cache[page_idx] = entry
                return entry
        except Exception:
            return None

    def _refresh_canvas(self, selected_row: int | None = None):
        if selected_row is None:
            selected_row = self.table.currentRow()
        page_items = [(i, c) for i, c in enumerate(self.candidates) if int(c["page"]) == self._preview_page]
        if self._rendered_page != self._preview_page:
            rendered = self._get_page_pixmap(self._preview_page)
            if rendered is not None:
                pm, pw, ph = rendered
                self._rendered_page = self._preview_page
                self.canvas.set_page_preview(pm, pw, ph, page_items, selected_row)
                return
        self.canvas.set_items(page_items, selected_row)

    def _on_row_changed(self, row: int, _col: int, _prev_row: int, _prev_col: int):
        if self._populating or not 0 <= row < len(self.candidates):
            return
        self._preview_page = int(self.candidates[row]["page"])
        self._refresh_canvas(selected_row=row)

    def _select_candidate_from_canvas(self, global_idx: int):
        if 0 <= global_idx < self.table.rowCount():
            self.table.selectRow(global_idx)
            item = self.table.item(global_idx, 2)
            if item:
                self.table.scrollToItem(item)

    def _on_item_changed(self, item: QTableWidgetItem):
        if self._populating:
            return
        row = item.row()
        if not 0 <= row < len(self.candidates):
            return
        col = item.column()
        if col == 0:
            self.candidates[row]["enabled"] = item.checkState() == Qt.CheckState.Checked
            self._update_summary()
            self._refresh_canvas()
        elif col == 2:
            self.candidates[row]["name"] = item.text().strip()
        elif col == 3:
            self.candidates[row]["label"] = item.text().strip()

    def _on_kind_changed(self, row: int, combo: QComboBox):
        if self._populating or not 0 <= row < len(self.candidates):
            return
        self.candidates[row]["kind"] = combo.currentData() or "text"
        self.table.selectRow(row)
        self._refresh_canvas(selected_row=row)

    def _set_all_checked(self, checked: bool):
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        self._populating = True
        try:
            for row, cand in enumerate(self.candidates):
                cand["enabled"] = checked
                it = self.table.item(row, 0)
                if it is not None:
                    it.setCheckState(state)
        finally:
            self._populating = False
        self._update_summary()
        self._refresh_canvas()

    def _update_summary(self):
        total = len(self.candidates)
        checked = sum(1 for row in range(self.table.rowCount()) if self._is_row_checked(row))
        if total == 0:
            self.summary_lbl.setText("0 / 0 alan seçili (form adayı bulunamadı)")
        else:
            self.summary_lbl.setText(f"{checked} / {total} alan seçili")
        self.apply_btn.setEnabled(checked > 0)

    def _is_row_checked(self, row: int) -> bool:
        it = self.table.item(row, 0)
        return it is not None and it.checkState() == Qt.CheckState.Checked

    def _accept_if_selected(self):
        if not self.selected_fields():
            QMessageBox.information(self, "Alan Seçimi", "En az bir form alanı seçmelisiniz.")
            return
        self.accept()

    def selected_fields(self) -> list[dict]:
        """Return enabled candidate dicts reflecting edits made in the table."""
        out: list[dict] = []
        for row, cand in enumerate(self.candidates):
            if not self._is_row_checked(row):
                continue
            name_it = self.table.item(row, 2)
            label_it = self.table.item(row, 3)
            kind_cb = self.table.cellWidget(row, 4)
            kind = kind_cb.currentData() if isinstance(kind_cb, QComboBox) else cand.get("kind", "text")
            name_val = name_it.text().strip() if name_it is not None else cand.get("name", "")
            label_val = label_it.text().strip() if label_it is not None else cand.get("label", "")
            out.append({
                "page": int(cand["page"]),
                "rect": tuple(cand["rect"]),
                "kind": kind or "text",
                "name": name_val or cand.get("name", ""),
                "label": label_val,
                "source": cand.get("source", ""),
                "enabled": True,
            })
        return out

