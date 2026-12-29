"""Interactive Add/Edit/Move/Delete Text Box Studio dialog with live transparent preview."""
from __future__ import annotations

from pathlib import Path
import sys

import pypdfium2 as pdfium
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontDatabase, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from pdf_core import list_text_boxes
from ui_languages import tr
from ui_theme import DARK_STYLE, STYLE

TEXT_COLORS: list[tuple[str, tuple[float, float, float]]] = [
    ("Lacivert", (0.09, 0.19, 0.37)),
    ("Siyah", (0.07, 0.09, 0.13)),
    ("Kırmızı", (0.72, 0.11, 0.11)),
    ("Zümrüt", (0.02, 0.45, 0.31)),
]

TINT_BG = (1.0, 0.97, 0.85)


def _preview_font_family() -> str:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    ttf = base / "assets" / "DejaVuSans.ttf"
    if ttf.is_file():
        fid = QFontDatabase.addApplicationFont(str(ttf))
        fams = QFontDatabase.applicationFontFamilies(fid) if fid >= 0 else []
        if fams:
            return fams[0]
    return "Segoe UI"


class TextBoxPreviewCanvas(QLabel):
    """PDF page canvas supporting click/drag box creation, drag move, and live text preview."""

    rect_changed = Signal(tuple)
    box_selected = Signal(str)

    def __init__(self, page_image: QImage, page_size_pt: tuple[float, float], parent=None):
        super().__init__(parent)
        self.page_image = page_image
        self.page_w_pt = max(1.0, float(page_size_pt[0]))
        self.page_h_pt = max(1.0, float(page_size_pt[1]))
        self.zoom = 1.0
        self.existing_boxes: list[dict] = []
        self.selected_box_id: str | None = None
        self.active_rect: tuple[float, float, float, float] = (
            min(72.0, self.page_w_pt * 0.10),
            min(72.0, self.page_h_pt * 0.12),
            min(self.page_w_pt - 24.0, min(72.0, self.page_w_pt * 0.10) + min(300.0, self.page_w_pt * 0.65)),
            min(self.page_h_pt - 24.0, min(72.0, self.page_h_pt * 0.12) + 84.0),
        )
        self.preview_text = ""
        self.preview_fontsize = 13.0
        self.preview_color = (0.09, 0.19, 0.37)
        self.preview_transparent = True
        self._font_family = _preview_font_family()
        self._drag_mode: str | None = None  # "move" | "draw"
        self._drag_origin: QPointF | None = None
        self._drag_rect_start: tuple[float, float, float, float] | None = None
        self.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self._rebuild_pixmap()

    def set_zoom(self, zoom: float):
        self.zoom = max(0.4, min(2.5, float(zoom)))
        self._rebuild_pixmap()

    def _rebuild_pixmap(self):
        pw = max(1, int(round(self.page_w_pt * self.zoom)))
        ph = max(1, int(round(self.page_h_pt * self.zoom)))
        scaled = self.page_image.scaled(
            pw,
            ph,
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.setPixmap(QPixmap.fromImage(scaled))
        self.setFixedSize(pw, ph)
        self.update()

    def _pt_from_pos(self, pos: QPointF) -> tuple[float, float]:
        x = max(4.0, min(self.page_w_pt - 4.0, float(pos.x()) / self.zoom))
        y = max(4.0, min(self.page_h_pt - 4.0, float(pos.y()) / self.zoom))
        return x, y

    def _rect_to_px(self, r: tuple[float, float, float, float]) -> QRectF:
        return QRectF(
            r[0] * self.zoom,
            r[1] * self.zoom,
            max(8.0, (r[2] - r[0]) * self.zoom),
            max(8.0, (r[3] - r[1]) * self.zoom),
        )

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return
        pt = self._pt_from_pos(event.position())
        ax0, ay0, ax1, ay1 = self.active_rect
        if ax0 <= pt[0] <= ax1 and ay0 <= pt[1] <= ay1:
            self._drag_mode = "move"
            self._drag_origin = QPointF(pt[0], pt[1])
            self._drag_rect_start = self.active_rect
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            return
        for box in reversed(self.existing_boxes):
            bx0, by0, bx1, by1 = box["rect"]
            if bx0 <= pt[0] <= bx1 and by0 <= pt[1] <= by1:
                self.box_selected.emit(box["id"])
                self._drag_mode = "move"
                self._drag_origin = QPointF(pt[0], pt[1])
                self._drag_rect_start = box["rect"]
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
                return
        self._drag_mode = "draw"
        self._drag_origin = QPointF(pt[0], pt[1])
        self._drag_rect_start = (pt[0], pt[1], min(self.page_w_pt - 4.0, pt[0] + 120.0), min(self.page_h_pt - 4.0, pt[1] + 40.0))

    def mouseMoveEvent(self, event):
        if not self._drag_mode or self._drag_origin is None or self._drag_rect_start is None:
            return
        pt = self._pt_from_pos(event.position())
        if self._drag_mode == "move":
            dx = pt[0] - self._drag_origin.x()
            dy = pt[1] - self._drag_origin.y()
            x0, y0, x1, y1 = self._drag_rect_start
            bw, bh = x1 - x0, y1 - y0
            nx0 = max(4.0, min(self.page_w_pt - bw - 4.0, x0 + dx))
            ny0 = max(4.0, min(self.page_h_pt - bh - 4.0, y0 + dy))
            self.active_rect = (nx0, ny0, nx0 + bw, ny0 + bh)
            self.rect_changed.emit(self.active_rect)
            self.update()
        else:
            ox, oy = self._drag_origin.x(), self._drag_origin.y()
            nx0, nx1 = sorted((ox, pt[0]))
            ny0, ny1 = sorted((oy, pt[1]))
            if (nx1 - nx0) >= 20.0 and (ny1 - ny0) >= 16.0:
                self.active_rect = (nx0, ny0, nx1, ny1)
                self.rect_changed.emit(self.active_rect)
                self.update()

    def mouseReleaseEvent(self, event):
        if not self._drag_mode or self._drag_origin is None:
            return
        if self._drag_mode == "draw":
            pt = self._pt_from_pos(event.position())
            dist = abs(pt[0] - self._drag_origin.x()) + abs(pt[1] - self._drag_origin.y())
            if dist < 12.0:
                # Single click places a comfortable default box anchored at click point
                bw = min(300.0, max(120.0, self.page_w_pt * 0.55))
                bh = 84.0
                nx0 = max(4.0, min(self.page_w_pt - bw - 4.0, pt[0]))
                ny0 = max(4.0, min(self.page_h_pt - bh - 4.0, pt[1]))
                self.active_rect = (nx0, ny0, nx0 + bw, ny0 + bh)
                self.rect_changed.emit(self.active_rect)
        self._drag_mode = None
        self._drag_origin = None
        self._drag_rect_start = None
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        # Highlight existing managed text boxes with subtle dashed outlines
        for box in self.existing_boxes:
            if box["id"] == self.selected_box_id:
                continue
            r = self._rect_to_px(box["rect"])
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(59, 130, 246, 175), 1.2, Qt.PenStyle.DashLine))
            painter.drawRect(r)

        # Draw active box preview (transparent background by default!)
        ar = self._rect_to_px(self.active_rect)
        if not self.preview_transparent:
            painter.setBrush(QColor(255, 247, 217, 175))
        else:
            painter.setBrush(QColor(37, 99, 235, 16))
        painter.setPen(QPen(QColor(37, 99, 235, 230), 1.6, Qt.PenStyle.DashLine))
        painter.drawRect(ar)

        txt = self.preview_text.strip()
        if txt:
            qcolor = QColor.fromRgbF(
                max(0.0, min(1.0, self.preview_color[0])),
                max(0.0, min(1.0, self.preview_color[1])),
                max(0.0, min(1.0, self.preview_color[2])),
            )
            font = QFont(self._font_family)
            font.setPixelSize(max(6, int(round(self.preview_fontsize * self.zoom))))
            painter.setFont(font)
            painter.setPen(qcolor)
            painter.drawText(
                ar.adjusted(2, 1, -2, -1),
                int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap),
                txt,
            )
        painter.end()


class TextBoxStudioDialog(QDialog):
    """Add, position, preview, edit, move, or delete transparent PDF text boxes."""

    def __init__(self, path: str, page_index: int, password: str | None = None, parent=None):
        super().__init__(parent)
        self.path = str(Path(path).resolve())
        self.page_index = int(page_index)
        self.password = password
        self.action_result: dict | None = None
        self._selected_id: str | None = None
        self._boxes = list_text_boxes(self.path, self.page_index, password=password)

        self.setWindowTitle(f"{tr('Metin Ekle Stüdyosu')} — {tr('Sayfa')} {self.page_index + 1}")
        self.setStyleSheet(DARK_STYLE if getattr(parent, "dark_mode", False) else STYLE)
        self.resize(980, 680)

        # Render current page once with PDFium (respects page rotation automatically)
        pdoc = pdfium.PdfDocument(self.path, password=password)
        try:
            page = pdoc[self.page_index]
            w_pt, h_pt = float(page.get_width()), float(page.get_height())
            bm = page.render(scale=1.5)
            try:
                pil_img = bm.to_pil().convert("RGBA")
                raw = pil_img.tobytes("raw", "RGBA")
                qimg = QImage(raw, pil_img.width, pil_img.height, QImage.Format.Format_RGBA8888).copy()
            finally:
                bm.close()
        finally:
            pdoc.close()

        root = QHBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(12)

        # Left preview column
        left = QVBoxLayout()
        top_bar = QHBoxLayout()
        hint = QLabel(tr("Sayfaya tıklayarak konum seçin veya sürükleyerek kutu çizin / taşıyın."))
        hint.setWordWrap(True)
        top_bar.addWidget(hint, 1)
        top_bar.addWidget(QLabel(tr("Yakınlaştır:")))
        self.zoom_combo = QComboBox()
        for pct in (75, 100, 125, 150, 200):
            self.zoom_combo.addItem(f"%{pct}", pct / 100.0)
        self.zoom_combo.setCurrentIndex(1)
        self.zoom_combo.currentIndexChanged.connect(
            lambda _i: self.canvas.set_zoom(float(self.zoom_combo.currentData() or 1.0))
        )
        top_bar.addWidget(self.zoom_combo)
        left.addLayout(top_bar)

        scroll = QScrollArea()
        scroll.setWidgetResizable(False)
        self.canvas = TextBoxPreviewCanvas(qimg, (w_pt, h_pt), self)
        self.canvas.existing_boxes = list(self._boxes)
        self.canvas.rect_changed.connect(self._on_rect_changed)
        self.canvas.box_selected.connect(self._select_box_by_id)
        scroll.setWidget(self.canvas)
        left.addWidget(scroll, 1)

        self.coord_label = QLabel()
        self.coord_label.setObjectName("muted")
        left.addWidget(self.coord_label)
        root.addLayout(left, 3)

        # Right inspector column
        right = QVBoxLayout()
        right.setSpacing(10)

        if self._boxes:
            grp_ex = QGroupBox(tr("Mevcut metin kutuları"))
            ex_l = QVBoxLayout(grp_ex)
            self.box_list = QListWidget()
            self.box_list.setProperty("interfaceUserItems", True)
            self.box_list.setMaximumHeight(120)
            for b in self._boxes:
                preview = " ".join(b["text"].split())[:48]
                item = QListWidgetItem(preview or b["id"])
                item.setData(Qt.ItemDataRole.UserRole, b["id"])
                self.box_list.addItem(item)
            self.box_list.itemClicked.connect(lambda it: self._select_box_by_id(str(it.data(Qt.ItemDataRole.UserRole))))
            ex_l.addWidget(self.box_list)
            ex_btns = QHBoxLayout()
            btn_new = QPushButton(tr("Yeni Ekle"))
            btn_new.setObjectName("secondary")
            btn_new.clicked.connect(self._switch_to_new)
            btn_del = QPushButton(tr("Seçiliyi Sil"))
            btn_del.setObjectName("secondary")
            btn_del.clicked.connect(self._on_delete)
            ex_btns.addWidget(btn_new)
            ex_btns.addWidget(btn_del)
            ex_l.addLayout(ex_btns)
            right.addWidget(grp_ex)
        else:
            self.box_list = None

        grp_txt = QGroupBox(tr("Metin"))
        tl = QVBoxLayout(grp_txt)
        self.text_edit = QPlainTextEdit()
        self.text_edit.setPlaceholderText(tr("Eklenecek metni yazın (Türkçe ve çok satırlı destekli)…"))
        self.text_edit.textChanged.connect(self._sync_preview)
        tl.addWidget(self.text_edit, 1)
        right.addWidget(grp_txt, 1)

        grp_style = QGroupBox(tr("Konum ve Boyut"))
        sl = QVBoxLayout(grp_style)
        row_fs = QHBoxLayout()
        row_fs.addWidget(QLabel(tr("Yazı boyutu") + ":"))
        self.size_spin = QSpinBox()
        self.size_spin.setRange(8, 48)
        self.size_spin.setValue(13)
        self.size_spin.setSuffix(" pt")
        self.size_spin.valueChanged.connect(self._sync_preview)
        row_fs.addWidget(self.size_spin)
        sl.addLayout(row_fs)

        row_col = QHBoxLayout()
        row_col.addWidget(QLabel(tr("Metin rengi") + ":"))
        self.color_combo = QComboBox()
        for label, rgb in TEXT_COLORS:
            self.color_combo.addItem(tr(label), rgb)
        self.color_combo.currentIndexChanged.connect(self._sync_preview)
        row_col.addWidget(self.color_combo)
        sl.addLayout(row_col)

        self.chk_transparent = QCheckBox(tr("Şeffaf zemin (alttaki içeriği örtmez)"))
        self.chk_transparent.setChecked(True)
        self.chk_transparent.toggled.connect(self._sync_preview)
        sl.addWidget(self.chk_transparent)
        right.addWidget(grp_style)

        btns = QHBoxLayout()
        self.cancel_btn = QPushButton(tr("İptal"))
        self.cancel_btn.setObjectName("secondary")
        self.cancel_btn.clicked.connect(self.reject)
        self.apply_btn = QPushButton(tr("Kaydet"))
        self.apply_btn.setDefault(True)
        self.apply_btn.clicked.connect(self._on_apply)
        btns.addStretch(1)
        btns.addWidget(self.apply_btn)
        btns.addWidget(self.cancel_btn)
        right.addLayout(btns)

        root.addLayout(right, 2)
        self._on_rect_changed(self.canvas.active_rect)
        self._sync_preview()

    def _on_rect_changed(self, rect: tuple[float, float, float, float]):
        x0, y0, x1, y1 = rect
        self.coord_label.setText(
            f"X: {x0:.0f} pt  •  Y: {y0:.0f} pt  •  {x1 - x0:.0f} × {y1 - y0:.0f} pt"
        )

    def _sync_preview(self):
        self.canvas.preview_text = self.text_edit.toPlainText()
        self.canvas.preview_fontsize = float(self.size_spin.value())
        self.canvas.preview_color = tuple(self.color_combo.currentData() or (0.09, 0.19, 0.37))
        self.canvas.preview_transparent = self.chk_transparent.isChecked()
        self.canvas.update()

    def _switch_to_new(self):
        self._selected_id = None
        self.canvas.selected_box_id = None
        if self.box_list is not None:
            self.box_list.clearSelection()
        self.apply_btn.setText(tr("Kaydet"))
        self.canvas.update()

    def _select_box_by_id(self, box_id: str):
        found = next((b for b in self._boxes if b["id"] == box_id), None)
        if found is None:
            return
        self._selected_id = box_id
        self.canvas.selected_box_id = box_id
        self.canvas.active_rect = tuple(float(v) for v in found["rect"])
        self.text_edit.setPlainText(found["text"])
        self.size_spin.setValue(max(8, min(48, int(round(found["fontsize"])))))
        self.chk_transparent.setChecked(not found.get("bg_color") or float(found.get("bg_opacity", 0.0)) <= 0.0)
        self.apply_btn.setText(tr("Seçiliyi Güncelle"))
        self._on_rect_changed(self.canvas.active_rect)
        self._sync_preview()

    def _on_delete(self):
        if not self._selected_id:
            QMessageBox.information(self, tr("Metin Ekle Stüdyosu"), tr("Önce silinecek metin kutusunu seçin."))
            return
        self.action_result = {"action": "delete", "box_id": self._selected_id}
        self.accept()

    def _on_apply(self):
        txt = self.text_edit.toPlainText().strip()
        if not txt:
            QMessageBox.warning(self, tr("Metin Ekle Stüdyosu"), tr("Metin boş olamaz."))
            return
        color = tuple(self.color_combo.currentData() or (0.09, 0.19, 0.37))
        transparent = self.chk_transparent.isChecked()
        self.action_result = {
            "action": "update" if self._selected_id else "add",
            "box_id": self._selected_id,
            "text": txt,
            "rect": tuple(float(v) for v in self.canvas.active_rect),
            "fontsize": float(self.size_spin.value()),
            "color": color,
            "bg_color": None if transparent else TINT_BG,
            "bg_opacity": 0.0 if transparent else 0.72,
        }
        self.accept()

    def result_payload(self) -> dict | None:
        return self.action_result
