"""Phase 3 enterprise & automation dialogs: Smart Table Extractor and Automated Watch Folder."""
from __future__ import annotations

from pathlib import Path
import re

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QDialog, QDoubleSpinBox, QFileDialog, QFormLayout, QGroupBox,
    QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
    QPushButton, QSpinBox, QSplitter, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
)

from action_wizard import ACTIONS
from speech_studio_ui import parse_pages
from table_extractor import export_tables, extract_tables_from_pdf
from ui_languages import tr
from ui_theme import DARK_STYLE, STYLE
from watch_folder import WatchFolderEngine


def _dialog_style(owner) -> str:
    return DARK_STYLE if getattr(owner, "dark_mode", False) else STYLE


class TableExtractorDialog(QDialog):
    """Detect, edit, and export PDF tables into Excel (.xlsx), CSV, or JSON."""

    def __init__(self, pdf_path: str | Path, page_count: int, password: str | None = None, parent=None):
        super().__init__(parent)
        self._pdf_path = Path(pdf_path)
        self._page_count = max(1, int(page_count))
        self._password = password
        self._tables: list[dict] = []
        self._loading_table = False

        self.setWindowTitle(tr("Quantoria • Akıllı Tablo Çıkarıcı"))
        self.setStyleSheet(_dialog_style(parent))
        self.resize(920, 620)

        root = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(QLabel(tr(f"Sayfa aralığı (1-{self._page_count}):")))
        self.range_edit = QLineEdit(f"1-{self._page_count}")
        self.range_edit.setMaximumWidth(160)
        top.addWidget(self.range_edit)
        self.btn_scan = QPushButton(tr("Tabloları Tara"))
        self.btn_scan.clicked.connect(self.scan_tables)
        top.addWidget(self.btn_scan)
        top.addStretch(1)
        self.status_lbl = QLabel(tr("Hazır"))
        self.status_lbl.setObjectName("muted")
        top.addWidget(self.status_lbl)
        root.addLayout(top)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        self.table_list = QListWidget()
        self.table_list.setProperty("interfaceUserItems", True)
        self.table_list.setMinimumWidth(220)
        self.table_list.setMaximumWidth(320)
        self.table_list.currentRowChanged.connect(self._show_table)
        splitter.addWidget(self.table_list)

        right_pane = QWidget()
        right_lay = QVBoxLayout(right_pane)
        right_lay.setContentsMargins(0, 0, 0, 0)
        title_row = QHBoxLayout()
        title_row.addWidget(QLabel(tr("Tablo adı:")))
        self.title_edit = QLineEdit()
        self.title_edit.setPlaceholderText(tr("Otomatik algılanan tablo adı (isteğe bağlı düzenlenebilir)"))
        self.title_edit.textEdited.connect(self._on_title_edited)
        title_row.addWidget(self.title_edit, 1)
        self.method_badge = QLabel("")
        self.method_badge.setObjectName("muted")
        title_row.addWidget(self.method_badge)
        right_lay.addLayout(title_row)

        self.preview_table = QTableWidget()
        self.preview_table.setProperty("interfaceUserItems", True)
        self.preview_table.itemChanged.connect(self._on_cell_edited)
        right_lay.addWidget(self.preview_table, 1)

        self.footnote_lbl = QLabel("")
        self.footnote_lbl.setObjectName("muted")
        self.footnote_lbl.setWordWrap(True)
        self.footnote_lbl.hide()
        right_lay.addWidget(self.footnote_lbl)

        splitter.addWidget(right_pane)
        splitter.setStretchFactor(1, 1)
        root.addWidget(splitter, 1)

        btns = QHBoxLayout()
        for label, fmt in (
            ("Excel (.xlsx) Kaydet…", "xlsx"),
            ("CSV Kaydet…", "csv"),
            ("JSON Kaydet…", "json"),
        ):
            btn = QPushButton(tr(label))
            btn.clicked.connect(lambda _c=False, f=fmt: self._pick_and_export(f))
            btns.addWidget(btn)
        self.btn_copy_tsv = QPushButton(tr("Tabloyu Kopyala (TSV)"))
        self.btn_copy_tsv.setObjectName("secondary")
        self.btn_copy_tsv.clicked.connect(self.copy_current_tsv)
        btns.addWidget(self.btn_copy_tsv)
        self.chk_include_titles = QCheckBox(tr("Dışa aktarmada tablo adını dahil et"))
        self.chk_include_titles.setChecked(True)
        btns.addWidget(self.chk_include_titles)
        btns.addStretch(1)
        close_btn = QPushButton(tr("Kapat"))
        close_btn.setObjectName("secondary")
        close_btn.clicked.connect(self.accept)
        btns.addWidget(close_btn)
        root.addLayout(btns)

        self.scan_tables()

    def _method_label(self, method: str) -> str:
        mapping = {
            "apa_rules": tr("APA 7 / Çizgili"),
            "grid": tr("Izgara"),
            "aligned": tr("Hizalı"),
        }
        return mapping.get(method, str(method or ""))

    def _format_table_list_item(self, idx: int, t: dict) -> tuple[str, str]:
        title = " ".join(str(t.get("title") or "").split())
        page = t["page"]
        dims = f"{t['row_count']}×{t['col_count']}"
        m_label = self._method_label(t.get("method", ""))
        if title:
            short = (title[:42].rstrip() + "…") if len(title) > 43 else title
            text = f"{short} (S.{page}) • {dims}"
            tip = f"{title}\nS.{page} • {dims} • {m_label}"
        else:
            text = f"Tablo {idx} (S.{page}) • {dims}"
            tip = f"Tablo {idx} • S.{page} • {dims} • {m_label}"
        return text, tip

    def scan_tables(self) -> list[dict]:
        try:
            pages = [p + 1 for p in parse_pages(self.range_edit.text(), self._page_count)]
            self._tables = extract_tables_from_pdf(str(self._pdf_path), page_numbers=pages, password=self._password)
        except Exception as exc:
            QMessageBox.warning(self, tr("Akıllı Tablo Çıkarıcı"), str(exc))
            return []

        self.table_list.blockSignals(True)
        self.table_list.clear()
        for idx, t in enumerate(self._tables, 1):
            label, tip = self._format_table_list_item(idx, t)
            item = QListWidgetItem(label)
            item.setToolTip(tip)
            self.table_list.addItem(item)
        self.table_list.blockSignals(False)

        if self._tables:
            self.table_list.setCurrentRow(0)
            self._show_table(0)
            self.status_lbl.setText(f"{len(self._tables)} {tr('tablo bulundu')} • {tr('%100 Yerel / Çevrimdışı')}")
        else:
            self.title_edit.clear()
            self.method_badge.clear()
            self.footnote_lbl.clear()
            self.footnote_lbl.hide()
            self.preview_table.setRowCount(0)
            self.preview_table.setColumnCount(0)
            self.status_lbl.setText(tr("Tablo bulunamadı."))
        return self._tables

    def _show_table(self, idx: int):
        if not (0 <= idx < len(self._tables)):
            return
        table = self._tables[idx]
        self.title_edit.blockSignals(True)
        self.title_edit.setText(str(table.get("title") or ""))
        self.title_edit.blockSignals(False)
        self.method_badge.setText(self._method_label(table.get("method", "")))
        fn_text = str(table.get("footnotes") or "").strip()
        if fn_text:
            self.footnote_lbl.setText(fn_text)
            self.footnote_lbl.show()
        else:
            self.footnote_lbl.clear()
            self.footnote_lbl.hide()

        rows = table["rows"]
        max_cols = max((len(r) for r in rows), default=0)
        self._loading_table = True
        try:
            self.preview_table.setRowCount(len(rows))
            self.preview_table.setColumnCount(max_cols)
            for r_i, row in enumerate(rows):
                for c_i in range(max_cols):
                    val = row[c_i] if c_i < len(row) else ""
                    self.preview_table.setItem(r_i, c_i, QTableWidgetItem(val))
        finally:
            self._loading_table = False

    def _on_title_edited(self, text: str):
        idx = self.table_list.currentRow()
        if not (0 <= idx < len(self._tables)):
            return
        self._tables[idx]["title"] = " ".join(text.split())
        item = self.table_list.item(idx)
        if item is not None:
            label, tip = self._format_table_list_item(idx + 1, self._tables[idx])
            item.setText(label)
            item.setToolTip(tip)

    def _on_cell_edited(self, item: QTableWidgetItem):
        if self._loading_table:
            return
        idx = self.table_list.currentRow()
        if not (0 <= idx < len(self._tables)):
            return
        r, c = item.row(), item.column()
        rows = self._tables[idx]["rows"]
        if 0 <= r < len(rows) and 0 <= c < len(rows[r]):
            rows[r][c] = item.text()

    def copy_current_tsv(self) -> str:
        idx = self.table_list.currentRow()
        if not (0 <= idx < len(self._tables)):
            return ""
        rows = self._tables[idx].get("rows", [])
        tsv = "\n".join("\t".join(str(c) for c in row) for row in rows)
        QApplication.clipboard().setText(tsv)
        self.status_lbl.setText(tr("Tablo panoya kopyalandı (TSV)"))
        return tsv

    def export_current(self, fmt: str, out_path: str | Path) -> str:
        return export_tables(
            self._tables,
            out_path,
            fmt=fmt,
            include_titles=self.chk_include_titles.isChecked(),
        )

    def _pick_and_export(self, fmt: str):
        if not self._tables:
            QMessageBox.information(self, tr("Akıllı Tablo Çıkarıcı"), tr("Dışa aktarılacak tablo bulunamadı."))
            return
        suffix_name = "tablolar"
        if len(self._tables) == 1:
            raw_title = str(self._tables[0].get("label") or self._tables[0].get("title") or "").strip()
            slug = re.sub(r"[^\w\- ]+", "", raw_title, flags=re.UNICODE).strip()
            slug = re.sub(r"\s+", "_", slug)[:40].strip("_-")
            if slug:
                suffix_name = slug
        suggested = str(self._pdf_path.with_name(f"{self._pdf_path.stem}_{suffix_name}.{fmt}"))
        out, _ = QFileDialog.getSaveFileName(self, tr("Tabloları Kaydet"), suggested, f"*.{fmt}")
        if not out:
            return
        try:
            saved = self.export_current(fmt, out)
            QMessageBox.information(self, tr("Akıllı Tablo Çıkarıcı"), tr("Dosya oluşturuldu:\n") + saved)
        except Exception as exc:
            QMessageBox.warning(self, tr("Akıllı Tablo Çıkarıcı"), str(exc))


class WatchFolderDialog(QDialog):
    """Automated Watch Folder pipeline configuration, live runner, and activity log."""

    def __init__(self, settings=None, parent=None):
        super().__init__(parent)
        self.settings = settings
        self._engine: WatchFolderEngine | None = None
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.scan_now)

        self.setWindowTitle(tr("Quantoria • Otomatik İzleme Klasörü"))
        self.setStyleSheet(_dialog_style(parent))
        self.resize(720, 560)

        root = QVBoxLayout(self)
        paths_box = QGroupBox(tr("Klasör Eşleştirmesi"))
        paths_form = QFormLayout(paths_box)

        in_row = QHBoxLayout()
        self.inbox_edit = QLineEdit(str(settings.value("watch_folder/inbox", "")) if settings else "")
        in_row.addWidget(self.inbox_edit, 1)
        in_btn = QPushButton(tr("Gözat…"))
        in_btn.setObjectName("secondary")
        in_btn.clicked.connect(lambda: self._pick_dir(self.inbox_edit))
        in_row.addWidget(in_btn)
        paths_form.addRow(tr("Gelen Klasörü:"), in_row)

        out_row = QHBoxLayout()
        self.outbox_edit = QLineEdit(str(settings.value("watch_folder/outbox", "")) if settings else "")
        out_row.addWidget(self.outbox_edit, 1)
        out_btn = QPushButton(tr("Gözat…"))
        out_btn.setObjectName("secondary")
        out_btn.clicked.connect(lambda: self._pick_dir(self.outbox_edit))
        out_row.addWidget(out_btn)
        paths_form.addRow(tr("Çıktı Klasörü:"), out_row)
        root.addWidget(paths_box)

        act_box = QGroupBox(tr("Otomatik Uygulanacak İşlemler"))
        act_lay = QVBoxLayout(act_box)
        self.action_checks: dict[str, QCheckBox] = {}
        for key in ("pii_redact", "metadata", "compress", "pdfa", "flatten_forms", "watermark", "annotate_ai_traces"):
            chk = QCheckBox(tr(ACTIONS[key]))
            if key in {"pii_redact", "metadata"}:
                chk.setChecked(True)
            self.action_checks[key] = chk
            act_lay.addWidget(chk)

        wm_row = QHBoxLayout()
        wm_row.addWidget(QLabel(tr("Filigran Metni:")))
        self.watermark_edit = QLineEdit("GİZLİ / KONTROLLÜ KOPYA")
        wm_row.addWidget(self.watermark_edit, 1)
        act_lay.addLayout(wm_row)

        opt_row = QHBoxLayout()
        self.target_chk = QCheckBox(tr("Hedef Boyuta Sığdır (UYAP / E-posta)"))
        opt_row.addWidget(self.target_chk)
        self.target_mb_spin = QDoubleSpinBox()
        self.target_mb_spin.setRange(0.2, 200.0)
        self.target_mb_spin.setValue(5.0)
        self.target_mb_spin.setSuffix(" MB")
        opt_row.addWidget(self.target_mb_spin)
        opt_row.addStretch(1)
        opt_row.addWidget(QLabel(tr("İzleme Aralığı:")))
        self.interval_spin = QSpinBox()
        self.interval_spin.setRange(3, 60)
        self.interval_spin.setValue(5)
        self.interval_spin.setSuffix(" s")
        opt_row.addWidget(self.interval_spin)
        act_lay.addLayout(opt_row)
        root.addWidget(act_box)

        ctrl_row = QHBoxLayout()
        self.btn_toggle = QPushButton(tr("İzlemeyi Başlat"))
        self.btn_toggle.clicked.connect(self.toggle_watching)
        ctrl_row.addWidget(self.btn_toggle)
        self.btn_scan_once = QPushButton(tr("Şimdi Bir Kez Tara"))
        self.btn_scan_once.setObjectName("secondary")
        self.btn_scan_once.clicked.connect(self.scan_now)
        ctrl_row.addWidget(self.btn_scan_once)
        ctrl_row.addStretch(1)
        self.status_lbl = QLabel(tr("Beklemede"))
        self.status_lbl.setObjectName("muted")
        ctrl_row.addWidget(self.status_lbl)
        root.addLayout(ctrl_row)

        self.log_list = QListWidget()
        self.log_list.setProperty("interfaceUserItems", True)
        root.addWidget(self.log_list, 1)

        foot = QHBoxLayout()
        foot.addStretch(1)
        close_btn = QPushButton(tr("Kapat"))
        close_btn.setObjectName("secondary")
        close_btn.clicked.connect(self.accept)
        foot.addWidget(close_btn)
        root.addLayout(foot)

    def _pick_dir(self, target_edit: QLineEdit):
        chosen = QFileDialog.getExistingDirectory(self, tr("Klasör Seç"), target_edit.text())
        if chosen:
            target_edit.setText(chosen)

    def _build_engine(self) -> WatchFolderEngine:
        actions = [k for k, chk in self.action_checks.items() if chk.isChecked()]
        target_mb = self.target_mb_spin.value() if self.target_chk.isChecked() else None
        engine = WatchFolderEngine(
            self.inbox_edit.text().strip(),
            self.outbox_edit.text().strip(),
            actions,
            watermark=self.watermark_edit.text(),
            target_mb=target_mb,
        )
        if self.settings is not None:
            self.settings.setValue("watch_folder/inbox", str(engine.inbox_dir))
            self.settings.setValue("watch_folder/outbox", str(engine.outbox_dir))
            self.settings.sync()
        return engine

    def scan_now(self) -> list[dict]:
        try:
            if self._engine is None:
                self._engine = self._build_engine()
            events = self._engine.scan_once()
        except Exception as exc:
            self.stop_watching()
            QMessageBox.warning(self, tr("Otomatik İzleme Klasörü"), str(exc))
            return []
        for ev in events:
            prefix = "[OK]" if ev["status"] == "ok" else "[HATA]"
            self.log_list.addItem(f"{prefix} {ev['message']}")
        if events:
            self.log_list.scrollToBottom()
        self.status_lbl.setText(tr("İzleme aktif") if self._timer.isActive() else tr("Tarama tamamlandı"))
        return events

    def toggle_watching(self):
        if self._timer.isActive():
            self.stop_watching()
            return
        try:
            self._engine = self._build_engine()
        except Exception as exc:
            QMessageBox.warning(self, tr("Otomatik İzleme Klasörü"), str(exc))
            return
        self._timer.start(self.interval_spin.value() * 1000)
        self.btn_toggle.setText(tr("İzlemeyi Durdur"))
        self.status_lbl.setText(tr("İzleme aktif"))
        self.scan_now()

    def stop_watching(self):
        self._timer.stop()
        self.btn_toggle.setText(tr("İzlemeyi Başlat"))
        self.status_lbl.setText(tr("Durduruldu"))

    def closeEvent(self, event):
        self.stop_watching()
        super().closeEvent(event)
