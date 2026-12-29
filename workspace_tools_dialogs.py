"""Workspace 2.0 Pro dialogs: Range-aware Merge Studio and Live-Preview Watermark Studio."""
from __future__ import annotations

from pathlib import Path

import pypdfium2 as pdfium
from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
    QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox, QPushButton,
    QRadioButton, QSlider, QSpinBox, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
)

from pdf_core import parse_pages
from ui_languages import tr
from ui_theme import STYLE


class MergeStudioDialog(QDialog):
    """Multi-PDF merge studio with reordering, per-file page ranges, and auto-bookmarks."""

    def __init__(self, open_paths: list[str] | tuple[str, ...] = (), parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Quantoria • Gelişmiş PDF Birleştirme"))
        self.setStyleSheet(STYLE + "QDialog { background:#f3f5fa; }")
        self.resize(860, 560)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)

        intro = QLabel(tr("Birleştirilecek PDF dosyalarını sıralayın; isteğe bağlı sayfa aralığı ve yer imi başlığı belirleyin."))
        intro.setWordWrap(True)
        layout.addWidget(intro)

        top_btns = QHBoxLayout()
        add_btn = QPushButton(tr("PDF Ekle…"))
        add_btn.clicked.connect(self._browse_add)
        top_btns.addWidget(add_btn)

        if open_paths:
            add_open_btn = QPushButton(tr("Açık Sekmeleri Ekle"))
            add_open_btn.setObjectName("secondary")
            add_open_btn.clicked.connect(lambda: self.add_files(open_paths))
            top_btns.addWidget(add_open_btn)

        up_btn = QPushButton(tr("Yukarı ↑"))
        up_btn.setObjectName("secondary")
        up_btn.clicked.connect(lambda: self._move_row(-1))
        top_btns.addWidget(up_btn)

        down_btn = QPushButton(tr("Aşağı ↓"))
        down_btn.setObjectName("secondary")
        down_btn.clicked.connect(lambda: self._move_row(1))
        top_btns.addWidget(down_btn)

        rem_btn = QPushButton(tr("Kaldır"))
        rem_btn.setObjectName("secondary")
        rem_btn.clicked.connect(self._remove_selected)
        top_btns.addWidget(rem_btn)
        top_btns.addStretch()
        layout.addLayout(top_btns)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels([
            tr("Dosya"), tr("Sayfa Sayısı"), tr("Sayfa Aralığı (boş = tümü)"), tr("Yer İmi Başlığı")
        ])
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Interactive)
        self.table.setColumnWidth(2, 165)
        self.table.setColumnWidth(3, 210)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setProperty("interfaceUserItems", True)
        self.table.itemChanged.connect(lambda _it: self._update_summary())
        layout.addWidget(self.table, 1)

        opts = QHBoxLayout()
        self.bookmark_chk = QCheckBox(tr("Her belge için otomatik yer imi ekle"))
        self.bookmark_chk.setChecked(True)
        opts.addWidget(self.bookmark_chk)
        opts.addStretch()
        self.summary_lbl = QLabel()
        self.summary_lbl.setObjectName("muted")
        opts.addWidget(self.summary_lbl)
        layout.addLayout(opts)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr("Birleştir ve Kaydet…"))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("Vazgeç"))
        buttons.accepted.connect(self._validate_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        if open_paths:
            self.add_files(open_paths)
        else:
            self._update_summary()

    def _browse_add(self):
        paths, _ = QFileDialog.getOpenFileNames(self, tr("Birleştirilecek PDF dosyaları"), "", "PDF (*.pdf)")
        if paths:
            self.add_files(paths)

    def add_files(self, paths):
        existing = {
            self.table.item(r, 0).data(Qt.ItemDataRole.UserRole)
            for r in range(self.table.rowCount())
        }
        self.table.blockSignals(True)
        try:
            for raw in paths:
                p = Path(raw).expanduser().resolve()
                if not p.is_file() or p.suffix.lower() != ".pdf" or str(p) in existing:
                    continue
                try:
                    doc = pdfium.PdfDocument(str(p))
                    try:
                        count = len(doc)
                    finally:
                        doc.close()
                except Exception:
                    count = 0
                row = self.table.rowCount()
                self.table.insertRow(row)
                f_item = QTableWidgetItem(p.name)
                f_item.setToolTip(str(p))
                f_item.setData(Qt.ItemDataRole.UserRole, str(p))
                f_item.setData(Qt.ItemDataRole.UserRole + 1, count)
                f_item.setFlags(f_item.flags() & ~Qt.ItemFlag.ItemIsEditable)

                c_item = QTableWidgetItem(str(count) if count else "?")
                c_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                c_item.setFlags(c_item.flags() & ~Qt.ItemFlag.ItemIsEditable)

                range_item = QTableWidgetItem("")
                title_item = QTableWidgetItem(p.stem)

                self.table.setItem(row, 0, f_item)
                self.table.setItem(row, 1, c_item)
                self.table.setItem(row, 2, range_item)
                self.table.setItem(row, 3, title_item)
                existing.add(str(p))
        finally:
            self.table.blockSignals(False)
        self._update_summary()

    def _move_row(self, delta: int):
        row = self.table.currentRow()
        if row < 0:
            return
        target = row + delta
        if not (0 <= target < self.table.rowCount()):
            return
        self.table.blockSignals(True)
        try:
            items_src = [self.table.takeItem(row, col) for col in range(4)]
            items_dst = [self.table.takeItem(target, col) for col in range(4)]
            for col in range(4):
                self.table.setItem(target, col, items_src[col])
                self.table.setItem(row, col, items_dst[col])
            self.table.selectRow(target)
        finally:
            self.table.blockSignals(False)
        self._update_summary()

    def _remove_selected(self):
        row = self.table.currentRow()
        if row >= 0:
            self.table.removeRow(row)
            self._update_summary()

    def _update_summary(self):
        total = 0
        for row in range(self.table.rowCount()):
            count = int(self.table.item(row, 0).data(Qt.ItemDataRole.UserRole + 1) or 0)
            spec = (self.table.item(row, 2).text() or "").strip()
            if spec and count > 0:
                try:
                    total += len(parse_pages(spec, count))
                except ValueError:
                    pass
            else:
                total += count
        self.summary_lbl.setText(f"{self.table.rowCount()} dosya • ~{total} sayfa")

    def _validate_accept(self):
        if self.table.rowCount() < 1:
            QMessageBox.information(self, tr("Birleştir"), tr("Birleştirilecek en az bir PDF dosyası seçin."))
            return
        if self.table.rowCount() == 1 and not (self.table.item(0, 2).text() or "").strip():
            QMessageBox.information(self, tr("Birleştir"), tr("En az iki PDF seçin veya tek dosya için sayfa aralığı girin."))
            return
        for row in range(self.table.rowCount()):
            count = int(self.table.item(row, 0).data(Qt.ItemDataRole.UserRole + 1) or 0)
            spec = (self.table.item(row, 2).text() or "").strip()
            if spec and count > 0:
                try:
                    parse_pages(spec, count)
                except ValueError as exc:
                    QMessageBox.warning(self, tr("Geçersiz sayfa aralığı"), f"{self.table.item(row, 0).text()}: {exc}")
                    return
        self.accept()

    def entries(self) -> list[dict]:
        rows = []
        for row in range(self.table.rowCount()):
            rows.append({
                "path": self.table.item(row, 0).data(Qt.ItemDataRole.UserRole),
                "pages": (self.table.item(row, 2).text() or "").strip(),
                "title": (self.table.item(row, 3).text() or "").strip(),
            })
        return rows

    def add_bookmarks(self) -> bool:
        return self.bookmark_chk.isChecked()


class _WatermarkPreviewCanvas(QWidget):
    """Live raster preview of the current PDF page overlaid with watermark parameters."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(360, 420)
        self.pixmap: QPixmap | None = None
        self.page_size = (595.0, 842.0)
        self.params: dict = {}

    def set_params(self, params: dict):
        self.params = dict(params)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor("#e5eaf2"))
        w, h = self.page_size
        scale = min((self.width() - 24) / max(1.0, w), (self.height() - 24) / max(1.0, h))
        area = QRectF((self.width() - w * scale) / 2.0, (self.height() - h * scale) / 2.0, w * scale, h * scale)
        if self.pixmap is not None:
            painter.drawPixmap(area.toRect(), self.pixmap)
        else:
            painter.fillRect(area, QColor("#ffffff"))

        painter.setClipRect(area)
        p = self.params
        op = max(0.05, min(1.0, float(p.get("opacity", 0.25))))
        angle = float(p.get("angle", 35.0))
        position = p.get("position", "center")

        if position == "tile":
            cols = [area.x() + area.width() * f for f in (0.22, 0.50, 0.78)]
            rows = [area.y() + area.height() * f for f in (0.20, 0.50, 0.80)]
            anchors = [(cx, cy) for cy in rows for cx in cols]
        else:
            mx = max(24.0, area.width() * 0.14)
            my = max(20.0, area.height() * 0.12)
            pos_map = {
                "center": (area.center().x(), area.center().y()),
                "top_left": (area.left() + mx, area.top() + my),
                "top_center": (area.center().x(), area.top() + my),
                "top_right": (area.right() - mx, area.top() + my),
                "bottom_left": (area.left() + mx, area.bottom() - my),
                "bottom_center": (area.center().x(), area.bottom() - my),
                "bottom_right": (area.right() - mx, area.bottom() - my),
            }
            anchors = [pos_map.get(position, (area.center().x(), area.center().y()))]

        img_path = p.get("image_path") or ""
        wm_pix = QPixmap(img_path) if img_path and Path(img_path).is_file() else None
        for ax, ay in anchors:
            painter.save()
            painter.translate(ax, ay)
            painter.rotate(-angle)
            painter.setOpacity(op)
            if p.get("mode") == "image" and wm_pix is not None and not wm_pix.isNull():
                draw_w = min(area.width() * 0.8, max(18.0, area.width() * float(p.get("scale", 0.35))))
                draw_h = draw_w * (wm_pix.height() / max(1, wm_pix.width()))
                painter.drawPixmap(QRectF(-draw_w / 2.0, -draw_h / 2.0, draw_w, draw_h).toRect(), wm_pix)
            else:
                text = (p.get("text") or "").strip()
                if text:
                    rgb = p.get("color", (0.45, 0.50, 0.60))
                    qc = QColor(int(rgb[0] * 255), int(rgb[1] * 255), int(rgb[2] * 255))
                    painter.setPen(qc)
                    px_size = max(7, int(round(float(p.get("font_size", 44)) * scale * (0.62 if position == "tile" else 1.0))))
                    font = QFont("DejaVu Sans", px_size, QFont.Weight.Bold)
                    painter.setFont(font)
                    rect = QRectF(-area.width(), -px_size * 1.4, area.width() * 2.0, px_size * 2.8)
                    painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)
            painter.restore()


class WatermarkStudioDialog(QDialog):
    """Visual watermark designer supporting text/image, opacity, angle, tiling, and page ranges."""

    COLOR_PRESETS = [
        ("Arduvaz Gri", (0.45, 0.50, 0.60)),
        ("Lacivert", (0.12, 0.25, 0.52)),
        ("Kırmızı", (0.76, 0.14, 0.18)),
        ("Koyu Gri", (0.20, 0.23, 0.28)),
        ("Zümrüt", (0.07, 0.45, 0.34)),
    ]

    POSITIONS = [
        ("Merkez", "center"),
        ("Döşeme (Tekrarlı)", "tile"),
        ("Üst Sol", "top_left"),
        ("Üst Orta", "top_center"),
        ("Üst Sağ", "top_right"),
        ("Alt Sol", "bottom_left"),
        ("Alt Orta", "bottom_center"),
        ("Alt Sağ", "bottom_right"),
    ]

    def __init__(self, source_path: str, page_count: int, current_page: int = 0,
                 password: str | None = None, parent=None):
        super().__init__(parent)
        self.source_path = str(source_path)
        self.page_count = max(1, int(page_count))
        self.password = password
        self.image_path = ""
        self.setWindowTitle(tr("Quantoria • Filigran Stüdyosu"))
        self.setStyleSheet(STYLE + "QDialog { background:#f3f5fa; }")
        self.resize(920, 610)

        outer = QHBoxLayout(self)
        outer.setContentsMargins(16, 16, 16, 16)
        outer.setSpacing(16)

        left = QVBoxLayout()
        mode_row = QHBoxLayout()
        self.text_radio = QRadioButton(tr("Metin Filigranı"))
        self.text_radio.setChecked(True)
        self.img_radio = QRadioButton(tr("Görsel Filigran"))
        mode_row.addWidget(self.text_radio)
        mode_row.addWidget(self.img_radio)
        mode_row.addStretch()
        left.addLayout(mode_row)

        form = QFormLayout()
        form.setSpacing(10)

        self.text_edit = QLineEdit("GİZLİ / TASLAK")
        form.addRow(tr("Filigran Metni:"), self.text_edit)

        img_row = QHBoxLayout()
        self.img_lbl = QLineEdit()
        self.img_lbl.setReadOnly(True)
        self.img_lbl.setPlaceholderText(tr("PNG veya JPEG seçin…"))
        self.img_btn = QPushButton(tr("Görsel Seç…"))
        self.img_btn.setObjectName("secondary")
        self.img_btn.clicked.connect(self._choose_image)
        img_row.addWidget(self.img_lbl, 1)
        img_row.addWidget(self.img_btn)
        form.addRow(tr("Görsel:"), img_row)

        self.size_spin = QSpinBox()
        self.size_spin.setRange(10, 140)
        self.size_spin.setValue(44)
        form.addRow(tr("Yazı Boyutu:"), self.size_spin)

        self.color_combo = QComboBox()
        for label, rgb in self.COLOR_PRESETS:
            self.color_combo.addItem(tr(label), rgb)
        form.addRow(tr("Renk:"), self.color_combo)

        self.pos_combo = QComboBox()
        for label, key in self.POSITIONS:
            self.pos_combo.addItem(tr(label), key)
        form.addRow(tr("Konum:"), self.pos_combo)

        ang_row = QHBoxLayout()
        self.angle_slider = QSlider(Qt.Orientation.Horizontal)
        self.angle_slider.setRange(-90, 90)
        self.angle_slider.setValue(35)
        self.angle_val = QLabel("35°")
        self.angle_val.setFixedWidth(40)
        ang_row.addWidget(self.angle_slider, 1)
        ang_row.addWidget(self.angle_val)
        form.addRow(tr("Açı:"), ang_row)

        op_row = QHBoxLayout()
        self.opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self.opacity_slider.setRange(5, 100)
        self.opacity_slider.setValue(24)
        self.opacity_val = QLabel("24%")
        self.opacity_val.setFixedWidth(40)
        op_row.addWidget(self.opacity_slider, 1)
        op_row.addWidget(self.opacity_val)
        form.addRow(tr("Opaklık:"), op_row)

        self.pages_edit = QLineEdit()
        self.pages_edit.setPlaceholderText(tr("Tüm sayfalar (ör. 1,3-5)"))
        form.addRow(tr("Sayfa Aralığı:"), self.pages_edit)

        left.addLayout(form)
        left.addStretch()

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr("Uygula"))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("Vazgeç"))
        buttons.accepted.connect(self._validate_accept)
        buttons.rejected.connect(self.reject)
        left.addWidget(buttons)

        outer.addLayout(left, 4)

        self.preview = _WatermarkPreviewCanvas()
        outer.addWidget(self.preview, 5)

        self._load_preview_page(max(0, min(self.page_count - 1, current_page)))

        for sig in (
            self.text_radio.toggled,
            self.text_edit.textChanged,
            self.size_spin.valueChanged,
            self.color_combo.currentIndexChanged,
            self.pos_combo.currentIndexChanged,
            self.angle_slider.valueChanged,
            self.opacity_slider.valueChanged,
        ):
            sig.connect(self._sync_preview)

        self._sync_preview()

    def _load_preview_page(self, page_index: int):
        try:
            doc = pdfium.PdfDocument(self.source_path, password=self.password)
            try:
                doc.init_forms(config=pdfium.raw.FPDF_FORMFILLINFO(version=2, xfa_disabled=True))
            except Exception:
                pass
            try:
                page = doc[page_index]
                try:
                    w, h = page.get_size()
                    scale = min(1.5, 900.0 / max(1.0, w, h))
                    bmp = page.render(scale=scale)
                    try:
                        with bmp.to_pil() as im:
                            rgb = im.convert("RGB")
                            try:
                                qt_im = QImage(
                                    rgb.tobytes("raw", "RGB"),
                                    rgb.width,
                                    rgb.height,
                                    rgb.width * 3,
                                    QImage.Format.Format_RGB888,
                                ).copy()
                            finally:
                                rgb.close()
                    finally:
                        bmp.close()
                    self.preview.pixmap = QPixmap.fromImage(qt_im)
                    self.preview.page_size = (w, h)
                finally:
                    page.close()
            finally:
                doc.close()
        except Exception:
            self.preview.pixmap = None

    def _choose_image(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("Görsel seç"), "", "PNG / JPEG (*.png *.jpg *.jpeg)")
        if path:
            self.image_path = path
            self.img_lbl.setText(Path(path).name)
            self.img_radio.setChecked(True)
            self._sync_preview()

    def _sync_preview(self):
        is_text = self.text_radio.isChecked()
        self.text_edit.setEnabled(is_text)
        self.size_spin.setEnabled(is_text)
        self.color_combo.setEnabled(is_text)
        self.img_lbl.setEnabled(not is_text)
        self.img_btn.setEnabled(not is_text)
        self.angle_val.setText(f"{self.angle_slider.value()}°")
        self.opacity_val.setText(f"{self.opacity_slider.value()}%")
        self.preview.set_params(self.values())

    def _validate_accept(self):
        if self.text_radio.isChecked() and not self.text_edit.text().strip():
            QMessageBox.information(self, tr("Filigran"), tr("Filigran metni girin."))
            return
        if self.img_radio.isChecked() and (not self.image_path or not Path(self.image_path).is_file()):
            QMessageBox.information(self, tr("Filigran"), tr("Önce bir filigran görseli seçin."))
            return
        spec = self.pages_edit.text().strip()
        if spec:
            try:
                parse_pages(spec, self.page_count)
            except ValueError as exc:
                QMessageBox.warning(self, tr("Geçersiz sayfa aralığı"), str(exc))
                return
        self.accept()

    def values(self) -> dict:
        spec = self.pages_edit.text().strip()
        pages = parse_pages(spec, self.page_count) if spec else None
        return {
            "mode": "text" if self.text_radio.isChecked() else "image",
            "text": self.text_edit.text().strip() if self.text_radio.isChecked() else "",
            "image_path": self.image_path if self.img_radio.isChecked() else "",
            "opacity": round(self.opacity_slider.value() / 100.0, 2),
            "angle": float(self.angle_slider.value()),
            "font_size": int(self.size_spin.value()),
            "color": self.color_combo.currentData() or (0.45, 0.50, 0.60),
            "position": self.pos_combo.currentData() or "center",
            "pages": pages,
        }
