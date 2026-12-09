"""Named Workspace Sessions (Tab Groups) dialog: save multi-PDF tabs and reopen them all in 1 click."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QHBoxLayout, QInputDialog, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QMessageBox, QPushButton, QSplitter,
    QVBoxLayout, QWidget,
)

from studio_preferences import PreferenceStore
from ui_languages import tr
from ui_theme import DARK_STYLE, STYLE, command_icon


class WorkspacesDialog(QDialog):
    """Save, rename, update, delete, and 1-click restore named multi-PDF study/case workspaces."""

    def __init__(
        self,
        owner,
        store: PreferenceStore,
        current_tabs: list[dict],
        active_index: int = 0,
        parent=None,
    ):
        super().__init__(parent or owner)
        self.owner = owner
        self.store = store
        self._current_tabs = list(current_tabs or ())
        self._active_index = int(active_index or 0)
        self.opened_workspace_id: str | None = None

        self.setWindowTitle(tr("Quantoria • Çalışma Oturumları (Sekme Grupları)"))
        is_dark = bool(getattr(owner, "dark_mode", False))
        self.setStyleSheet(DARK_STYLE if is_dark else STYLE)
        self.resize(840, 540)

        root = QVBoxLayout(self)
        root.setSpacing(10)

        save_row = QHBoxLayout()
        save_row.addWidget(QLabel(tr("Oturum adı:")))
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText(tr("Örn. Tez Literatürü, Dava Dosyası, Proje İncelemesi…"))
        save_row.addWidget(self.name_edit, 1)

        self.btn_save_current = QPushButton(tr("Açık Sekmeleri Kaydet") + f" ({len(self._current_tabs)} PDF)")
        self.btn_save_current.setIcon(command_icon("save", color="#ffffff"))
        self.btn_save_current.setEnabled(bool(self._current_tabs))
        self.btn_save_current.clicked.connect(self.save_current_workspace)
        save_row.addWidget(self.btn_save_current)
        root.addLayout(save_row)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        left = QWidget()
        left_lay = QVBoxLayout(left)
        left_lay.setContentsMargins(0, 0, 0, 0)
        left_lay.addWidget(QLabel(tr("Kayıtlı Çalışma Oturumları")))
        self.ws_list = QListWidget()
        self.ws_list.setProperty("interfaceUserItems", True)
        self.ws_list.currentRowChanged.connect(self._show_selected_files)
        self.ws_list.itemDoubleClicked.connect(lambda _it: self.open_selected_workspace())
        left_lay.addWidget(self.ws_list, 1)
        splitter.addWidget(left)

        right = QWidget()
        right_lay = QVBoxLayout(right)
        right_lay.setContentsMargins(0, 0, 0, 0)
        self.detail_hdr = QLabel(tr("Oturumdaki Belgeler ve Kaldığı Sayfalar"))
        right_lay.addWidget(self.detail_hdr)
        self.files_list = QListWidget()
        self.files_list.setProperty("interfaceUserItems", True)
        right_lay.addWidget(self.files_list, 1)
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 1)
        root.addWidget(splitter, 1)

        opts = QHBoxLayout()
        self.chk_replace_tabs = QCheckBox(tr("Açık diğer PDF sekmelerini kapatıp bu oturumu aç"))
        self.chk_replace_tabs.setChecked(False)
        opts.addWidget(self.chk_replace_tabs)
        opts.addStretch(1)
        root.addLayout(opts)

        btns = QHBoxLayout()
        self.btn_open = QPushButton(tr("Çalışma Oturumunu Aç"))
        self.btn_open.setIcon(command_icon("open_file", color="#ffffff"))
        self.btn_open.clicked.connect(self.open_selected_workspace)
        btns.addWidget(self.btn_open)

        self.btn_update = QPushButton(tr("Güncel Sekmelerle Güncelle"))
        self.btn_update.setObjectName("secondary")
        self.btn_update.clicked.connect(self.update_selected_workspace)
        btns.addWidget(self.btn_update)

        self.btn_rename = QPushButton(tr("Yeniden Adlandır"))
        self.btn_rename.setObjectName("secondary")
        self.btn_rename.clicked.connect(self.rename_selected_workspace)
        btns.addWidget(self.btn_rename)

        self.btn_delete = QPushButton(tr("Sil"))
        self.btn_delete.setObjectName("secondary")
        self.btn_delete.clicked.connect(self.delete_selected_workspace)
        btns.addWidget(self.btn_delete)

        btns.addStretch(1)
        close_btn = QPushButton(tr("Kapat"))
        close_btn.setObjectName("secondary")
        close_btn.clicked.connect(self.reject)
        btns.addWidget(close_btn)
        root.addLayout(btns)

        self.refresh_list()

    def refresh_list(self, select_id: str | None = None):
        self.ws_list.blockSignals(True)
        self.ws_list.clear()
        workspaces = self.store.list_workspaces()
        target_row = 0
        for idx, ws in enumerate(workspaces):
            ts = ws.get("updated_at", 0)
            date_str = datetime.fromtimestamp(ts).strftime("%d.%m.%Y %H:%M") if ts else ""
            names = ", ".join(Path(t["path"]).name for t in ws["tabs"][:3])
            if len(ws["tabs"]) > 3:
                names += f" (+{len(ws['tabs']) - 3})"
            item = QListWidgetItem(
                f"{ws['name']}  ({len(ws['tabs'])} PDF)" + (f"  •  {date_str}" if date_str else "") + f"\n{names}"
            )
            item.setData(Qt.ItemDataRole.UserRole, ws["id"])
            item.setIcon(command_icon("layers"))
            self.ws_list.addItem(item)
            if select_id and ws["id"] == select_id:
                target_row = idx
        self.ws_list.blockSignals(False)

        if workspaces:
            self.ws_list.setCurrentRow(target_row)
            self._show_selected_files(target_row)
        else:
            empty = QListWidgetItem(tr("Henüz kayıtlı çalışma oturumu yok."))
            empty.setFlags(Qt.ItemFlag.NoItemFlags)
            self.ws_list.addItem(empty)
            self.files_list.clear()
        self._sync_buttons(bool(workspaces))

    def _sync_buttons(self, has_selection: bool):
        self.btn_open.setEnabled(has_selection)
        self.btn_rename.setEnabled(has_selection)
        self.btn_delete.setEnabled(has_selection)
        self.btn_update.setEnabled(has_selection and bool(self._current_tabs))

    def _selected_id(self) -> str | None:
        item = self.ws_list.currentItem()
        if item is None:
            return None
        val = item.data(Qt.ItemDataRole.UserRole)
        return str(val) if val else None

    def _show_selected_files(self, _row: int):
        self.files_list.clear()
        ws_id = self._selected_id()
        ws = self.store.get_workspace(ws_id) if ws_id else None
        if ws is None:
            self._sync_buttons(False)
            return
        self._sync_buttons(True)
        for idx, entry in enumerate(ws["tabs"]):
            p = Path(entry["path"])
            mark = "★ " if idx == ws.get("active_index", 0) else ""
            pct_zoom = int(round(entry["zoom"] * 100))
            it = QListWidgetItem(
                f"{mark}{p.name}  •  {tr('Sayfa')} {entry['page'] + 1}  •  %{pct_zoom}\n{p.parent}"
            )
            it.setIcon(command_icon("file"))
            self.files_list.addItem(it)

    def save_current_workspace(self):
        name = self.name_edit.text().strip()
        if not name:
            QMessageBox.information(self, tr("Çalışma Oturumları"), tr("Lütfen çalışma oturumu için bir ad yazın."))
            return
        try:
            rec = self.store.save_workspace(name, self._current_tabs, active_index=self._active_index)
            self.name_edit.clear()
            self.refresh_list(select_id=rec["id"])
        except Exception as exc:
            QMessageBox.warning(self, tr("Çalışma Oturumları"), str(exc))

    def update_selected_workspace(self):
        ws_id = self._selected_id()
        ws = self.store.get_workspace(ws_id) if ws_id else None
        if ws is None:
            return
        try:
            rec = self.store.save_workspace(ws["name"], self._current_tabs, active_index=self._active_index)
            self.refresh_list(select_id=rec["id"])
        except Exception as exc:
            QMessageBox.warning(self, tr("Çalışma Oturumları"), str(exc))

    def rename_selected_workspace(self):
        ws_id = self._selected_id()
        ws = self.store.get_workspace(ws_id) if ws_id else None
        if ws is None:
            return
        new_name, ok = QInputDialog.getText(self, tr("Oturumu Yeniden Adlandır"), tr("Yeni ad:"), text=ws["name"])
        if not ok or not new_name.strip():
            return
        try:
            rec = self.store.rename_workspace(ws_id, new_name)
            self.refresh_list(select_id=rec["id"])
        except Exception as exc:
            QMessageBox.warning(self, tr("Çalışma Oturumları"), str(exc))

    def delete_selected_workspace(self):
        ws_id = self._selected_id()
        if not ws_id:
            return
        self.store.delete_workspace(ws_id)
        self.refresh_list()

    def open_selected_workspace(self):
        ws_id = self._selected_id()
        if not ws_id:
            return
        self.opened_workspace_id = ws_id
        if hasattr(self.owner, "open_workspace"):
            self.owner.open_workspace(ws_id, replace_existing=self.chk_replace_tabs.isChecked())
        self.accept()
