"""Visual thumbnail grid dialog for reordering, rotating, duplicating, deleting, and inserting PDF pages."""
from __future__ import annotations

from pathlib import Path

import fitz
import pypdfium2 as pdfium
from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPixmap, QTransform
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QFileDialog, QHBoxLayout, QInputDialog, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPushButton, QSlider,
    QVBoxLayout,
)

from page_tools import apply_page_plan
from pdf_core import parse_pages
from ui_theme import STYLE


class OrganizePagesDialog(QDialog):
    """Visual Studio-style page organizer with drag-drop, multi-select, and lazy thumbnails."""

    def __init__(self, source: str, password: str | None = None, parent=None):
        super().__init__(parent)
        self.source = str(Path(source).expanduser().resolve())
        self.password = password
        self._ext_passwords: dict[str, str] = {}
        self._base_pixmaps: dict[tuple[str, int], QPixmap] = {}
        self._page_sizes: list[tuple[float, float]] = []
        self._lazy_index = 0

        self.setWindowTitle("Quantoria • Görsel Sayfa Organizatörü")
        self.setStyleSheet(STYLE + "QDialog { background:#f3f5fa; }")
        self.resize(1280, 860)
        self.setWindowState(self.windowState() | Qt.WindowState.WindowMaximized)

        with fitz.open(self.source) as doc:
            if doc.needs_pass and not doc.authenticate(password or ""):
                raise ValueError("PDF parolası eksik veya hatalı.")
            for page in doc:
                self._page_sizes.append((float(page.rect.width), float(page.rect.height)))

        layout = QVBoxLayout(self)

        bar1 = QHBoxLayout()
        for label, cb in [
            ("90° Sola", lambda: self.rotate_selected(270)),
            ("90° Sağa", lambda: self.rotate_selected(90)),
            ("180°", lambda: self.rotate_selected(180)),
            ("Çoğalt", self.duplicate_selected),
            ("Sil", self.delete_selected),
            ("Boş Sayfa Ekle", self.insert_blank_after),
            ("PDF'den Ekle…", self.insert_from_external_pdf),
            ("Seçiliyi Ayrı PDF Yap…", self.export_selected_to_pdf),
        ]:
            btn = QPushButton(label)
            btn.setObjectName("secondary")
            btn.clicked.connect(cb)
            bar1.addWidget(btn)
        bar1.addStretch()
        layout.addLayout(bar1)

        bar2 = QHBoxLayout()
        for label, cb in [
            ("Ters Çevir", self.reverse_order),
            ("Tekleri Seç", self.select_odd),
            ("Çiftleri Seç", self.select_even),
            ("Sıfırla", self.reset_plan),
        ]:
            btn = QPushButton(label)
            btn.setObjectName("secondary")
            btn.clicked.connect(cb)
            bar2.addWidget(btn)
        bar2.addStretch()
        bar2.addWidget(QLabel("Boyut:"))
        self.size_slider = QSlider(Qt.Orientation.Horizontal)
        self.size_slider.setRange(110, 300)
        self.size_slider.setValue(170)
        self.size_slider.setFixedWidth(130)
        self.size_slider.valueChanged.connect(self._update_grid_size)
        bar2.addWidget(self.size_slider)
        self.count_label = QLabel()
        bar2.addWidget(self.count_label)
        layout.addLayout(bar2)

        self.list_widget = QListWidget()
        self.list_widget.setProperty("interfaceUserItems", True)
        self.list_widget.setViewMode(QListWidget.ViewMode.IconMode)
        self.list_widget.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.list_widget.setMovement(QListWidget.Movement.Snap)
        self.list_widget.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.list_widget.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.list_widget.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.list_widget.setSpacing(14)
        self.list_widget.setWordWrap(True)
        layout.addWidget(self.list_widget, 1)

        bottom = QHBoxLayout()
        bottom.addWidget(QLabel("Sürükleyerek sayfaları sıralayın; Ctrl/Shift ile çoklu seçim yapın."))
        bottom.addStretch()
        cancel_btn = QPushButton("İptal")
        cancel_btn.setObjectName("secondary")
        cancel_btn.clicked.connect(self.reject)
        apply_btn = QPushButton("Değişiklikleri Uygula ve Kaydet")
        apply_btn.clicked.connect(self._accept_plan)
        bottom.addWidget(cancel_btn)
        bottom.addWidget(apply_btn)
        layout.addLayout(bottom)

        self._lazy_timer = QTimer(self)
        self._lazy_timer.setInterval(12)
        self._lazy_timer.timeout.connect(self._load_thumb_batch)

        self._update_grid_size(170)
        self.reset_plan()
        from PySide6.QtGui import QKeySequence, QShortcut
        for seq, cb in (
            ("Delete", self.delete_selected),
            ("Ctrl+R", lambda: self.rotate_selected(90)),
            ("Ctrl+Shift+R", lambda: self.rotate_selected(270)),
            ("Ctrl+D", self.duplicate_selected),
        ):
            sc = QShortcut(QKeySequence(seq), self.list_widget)
            sc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            sc.activated.connect(cb)

    def _update_grid_size(self, val: int):
        h = int(val * 1.32)
        self.list_widget.setIconSize(QSize(val, h))
        self.list_widget.setGridSize(QSize(val + 26, h + 42))

    def _blank_pixmap(self) -> QPixmap:
        pm = QPixmap(180, 240)
        pm.fill(QColor("#ffffff"))
        p = QPainter(pm)
        p.setPen(QColor("#cbd5e1"))
        p.drawRect(0, 0, 179, 239)
        p.setPen(QColor("#64748b"))
        p.drawText(pm.rect(), Qt.AlignmentFlag.AlignCenter, "Boş Sayfa")
        p.end()
        return pm

    def _item_label(self, data: dict) -> str:
        kind = data["kind"]
        rot = int(data.get("rotate", 0)) % 360
        suffix = f" ({rot}°)" if rot else ""
        if kind == "source":
            return f"Sayfa {data['page'] + 1}{suffix}"
        if kind == "blank":
            return f"Boş Sayfa{suffix}"
        name = Path(data["path"]).name
        return f"{name[:14]} s.{data['page'] + 1}{suffix}"

    def _apply_item_icon(self, item: QListWidgetItem):
        data = item.data(Qt.ItemDataRole.UserRole)
        rot = int(data.get("rotate", 0)) % 360
        if data["kind"] == "blank":
            base = self._blank_pixmap()
        else:
            src_key = (self.source if data["kind"] == "source" else data["path"], int(data["page"]))
            base = self._base_pixmaps.get(src_key)
            if base is None:
                return
        if rot:
            pm = base.transformed(QTransform().rotate(rot), Qt.TransformationMode.SmoothTransformation)
        else:
            pm = base
        item.setIcon(QIcon(pm))

    def _make_item(self, data: dict) -> QListWidgetItem:
        item = QListWidgetItem(self._item_label(data))
        item.setData(Qt.ItemDataRole.UserRole, dict(data))
        self._apply_item_icon(item)
        return item

    def _update_count(self):
        self.count_label.setText(f"Toplam: {self.list_widget.count()} sayfa")

    def reset_plan(self):
        self._lazy_timer.stop()
        self.list_widget.clear()
        for idx in range(len(self._page_sizes)):
            self.list_widget.addItem(self._make_item({"kind": "source", "page": idx, "rotate": 0}))
        self._lazy_index = 0
        self._update_count()
        self._lazy_timer.start()

    def _render_pdf_thumbs(self, path: str, password: str | None, indices: list[int]):
        doc = pdfium.PdfDocument(path, password=password)
        try:
            doc.init_forms(config=pdfium.raw.FPDF_FORMFILLINFO(version=2, xfa_disabled=True))
        except Exception:
            pass
        try:
            for idx in indices:
                key = (path, idx)
                if key in self._base_pixmaps or not 0 <= idx < len(doc):
                    continue
                page = doc[idx]
                try:
                    w, h = page.get_size()
                    scale = min(190.0 / max(1.0, w), 250.0 / max(1.0, h))
                    bmp = page.render(scale=max(0.15, scale))
                    try:
                        with bmp.to_pil() as im:
                            rgb = im.convert("RGB")
                            qimg = QImage(
                                rgb.tobytes("raw", "RGB"),
                                rgb.width,
                                rgb.height,
                                rgb.width * 3,
                                QImage.Format.Format_RGB888,
                            ).copy()
                            self._base_pixmaps[key] = QPixmap.fromImage(qimg)
                    finally:
                        bmp.close()
                finally:
                    page.close()
        finally:
            doc.close()

    def _load_thumb_batch(self):
        total = self.list_widget.count()
        if self._lazy_index >= total:
            self._lazy_timer.stop()
            return
        end = min(total, self._lazy_index + 8)
        needed_source = []
        for row in range(self._lazy_index, end):
            data = self.list_widget.item(row).data(Qt.ItemDataRole.UserRole)
            if data["kind"] == "source" and (self.source, data["page"]) not in self._base_pixmaps:
                needed_source.append(int(data["page"]))
        if needed_source:
            try:
                self._render_pdf_thumbs(self.source, self.password, needed_source)
            except Exception:
                pass
        for row in range(self._lazy_index, end):
            self._apply_item_icon(self.list_widget.item(row))
        self._lazy_index = end
        if self._lazy_index >= total:
            self._lazy_timer.stop()

    def _selected_rows(self) -> list[int]:
        return sorted({self.list_widget.row(it) for it in self.list_widget.selectedItems()})

    def rotate_selected(self, delta: int):
        rows = self._selected_rows()
        if not rows:
            QMessageBox.information(self, "Sayfa Seçimi", "Döndürmek için en az bir sayfa seçin.")
            return
        for r in rows:
            item = self.list_widget.item(r)
            data = dict(item.data(Qt.ItemDataRole.UserRole))
            data["rotate"] = (int(data.get("rotate", 0)) + delta) % 360
            item.setData(Qt.ItemDataRole.UserRole, data)
            item.setText(self._item_label(data))
            self._apply_item_icon(item)

    def duplicate_selected(self):
        rows = self._selected_rows()
        if not rows:
            QMessageBox.information(self, "Sayfa Seçimi", "Çoğaltmak için en az bir sayfa seçin.")
            return
        offset = 0
        for r in rows:
            src_item = self.list_widget.item(r + offset)
            data = dict(src_item.data(Qt.ItemDataRole.UserRole))
            clone = self._make_item(data)
            self.list_widget.insertItem(r + offset + 1, clone)
            offset += 1
        self._update_count()

    def delete_selected(self):
        rows = self._selected_rows()
        if not rows:
            QMessageBox.information(self, "Sayfa Seçimi", "Silmek için en az bir sayfa seçin.")
            return
        if len(rows) >= self.list_widget.count():
            QMessageBox.warning(self, "Sayfa Silme", "Belgenin tüm sayfaları silinemez.")
            return
        for r in reversed(rows):
            self.list_widget.takeItem(r)
        self._update_count()

    def insert_blank_after(self):
        rows = self._selected_rows()
        pos = (rows[-1] + 1) if rows else self.list_widget.count()
        w, h = self._page_sizes[0] if self._page_sizes else (595.28, 841.89)
        item = self._make_item({"kind": "blank", "width": w, "height": h, "rotate": 0})
        self.list_widget.insertItem(pos, item)
        self._update_count()

    def insert_from_external_pdf(self):
        picked, _ = QFileDialog.getOpenFileName(self, "Sayfa alınacak PDF", "", "PDF (*.pdf)")
        if not picked:
            return
        ext_path = str(Path(picked).expanduser().resolve())
        pw = self._ext_passwords.get(ext_path)
        try:
            with fitz.open(ext_path) as doc:
                if doc.needs_pass:
                    if not pw or not doc.authenticate(pw):
                        pw, ok = QInputDialog.getText(
                            self, "Kaynak PDF Parolası", "Eklenecek PDF parolası:", QLineEdit.EchoMode.Password
                        )
                        if not ok:
                            return
                        if not doc.authenticate(pw):
                            raise ValueError("Kaynak PDF parolası hatalı.")
                total = len(doc)
        except Exception as exc:
            QMessageBox.warning(self, "PDF Okunamadı", str(exc))
            return

        if pw:
            self._ext_passwords[ext_path] = pw

        spec, ok = QInputDialog.getText(
            self, "Aktarılacak Sayfalar", f"1–{total} arası sayfaları yazın (ör. 1,3-5):", text=f"1-{total}"
        )
        if not ok:
            return
        try:
            indices = parse_pages(spec, total)
        except ValueError as exc:
            QMessageBox.warning(self, "Geçersiz Sayfa Seçimi", str(exc))
            return

        self._render_pdf_thumbs(ext_path, pw, indices)
        rows = self._selected_rows()
        pos = (rows[-1] + 1) if rows else self.list_widget.count()
        for offset, p_idx in enumerate(indices):
            item = self._make_item({"kind": "external", "path": ext_path, "page": p_idx, "rotate": 0})
            self.list_widget.insertItem(pos + offset, item)
        self._update_count()

    def export_selected_to_pdf(self):
        rows = self._selected_rows()
        if not rows:
            QMessageBox.information(self, "Sayfa Seçimi", "Dışa aktarmak için en az bir sayfa seçin.")
            return
        out, _ = QFileDialog.getSaveFileName(
            self,
            "Seçili Sayfaları Ayrı PDF Yap",
            str(Path(self.source).with_stem(Path(self.source).stem + "_secilen")),
            "PDF (*.pdf)",
        )
        if not out:
            return
        plan = [dict(self.list_widget.item(r).data(Qt.ItemDataRole.UserRole)) for r in rows]
        try:
            saved = apply_page_plan(
                self.source,
                out,
                plan,
                password=self.password,
                external_passwords=self._ext_passwords,
            )
            QMessageBox.information(self, "Başarılı", f"{len(plan)} sayfa ayrı PDF olarak kaydedildi:\n{saved}")
        except Exception as exc:
            QMessageBox.warning(self, "Dışa Aktarma Hatası", str(exc))

    def reverse_order(self):
        items = [self.list_widget.takeItem(0) for _ in range(self.list_widget.count())]
        for item in reversed(items):
            self.list_widget.addItem(item)

    def select_odd(self):
        self.list_widget.clearSelection()
        for i in range(0, self.list_widget.count(), 2):
            self.list_widget.item(i).setSelected(True)

    def select_even(self):
        self.list_widget.clearSelection()
        for i in range(1, self.list_widget.count(), 2):
            self.list_widget.item(i).setSelected(True)

    def _accept_plan(self):
        if self.list_widget.count() < 1:
            QMessageBox.warning(self, "Sayfa Planı", "Belgede en az bir sayfa bulunmalıdır.")
            return
        self.accept()

    def page_plan(self) -> list[dict]:
        return [
            dict(self.list_widget.item(i).data(Qt.ItemDataRole.UserRole))
            for i in range(self.list_widget.count())
        ]

    def external_passwords(self) -> dict[str, str]:
        return dict(self._ext_passwords)

    def done(self, result):
        self._lazy_timer.stop()
        super().done(result)
