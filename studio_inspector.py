"""Docked contextual right-hand Studio Inspector panel (Summary & Risk, AI Trace, Document stats)."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
    QPlainTextEdit, QPushButton, QTabWidget, QVBoxLayout, QWidget,
)

from ui_languages import tr
from ui_theme import command_icon


def _fmt_size(n: int) -> str:
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024:.1f} KB"
    return f"{n / (1024 * 1024):.2f} MB"


class StudioInspectorPanel(QFrame):
    """Collapsible right-side inspector keeping summary, contract risks, AI trace, and stats live beside the PDF."""

    page_jump_requested = Signal(int)

    def __init__(self, owner, parent=None):
        super().__init__(parent or owner)
        self.owner = owner
        self._path: str | None = None
        self._password: str | None = None
        self._page_count: int = 0

        self.setObjectName("studioInspector")
        self.setMinimumWidth(300)
        self.setMaximumWidth(440)
        self.resize(340, 600)

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(8)

        hdr = QHBoxLayout()
        self.title_lbl = QLabel(tr("Stüdyo Paneli"))
        self.title_lbl.setObjectName("inspectorTitle")
        hdr.addWidget(self.title_lbl)
        hdr.addStretch()
        close_btn = QPushButton("✕")
        close_btn.setObjectName("secondary")
        close_btn.setFixedSize(28, 28)
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(self.hide)
        hdr.addWidget(close_btn)
        root.addLayout(hdr)

        self.doc_lbl = QLabel(tr("Açık belge yok"))
        self.doc_lbl.setObjectName("muted")
        self.doc_lbl.setWordWrap(True)
        root.addWidget(self.doc_lbl)

        self.tabs = QTabWidget()
        self.tabs.setIconSize(QSize(15, 15))
        root.addWidget(self.tabs, 1)

        # Tab 0: Özet & Risk
        sum_w = QWidget()
        sum_lay = QVBoxLayout(sum_w)
        sum_lay.setContentsMargins(6, 8, 6, 6)
        sum_lay.setSpacing(8)
        self.btn_scan_summary = QPushButton(tr("Özeti ve Riskleri Tara"))
        self.btn_scan_summary.setIcon(command_icon("ai_assistant_dialog", color="#ffffff"))
        self.btn_scan_summary.clicked.connect(self.scan_summary_and_risks)
        sum_lay.addWidget(self.btn_scan_summary)

        self.summary_text = QPlainTextEdit()
        self.summary_text.setReadOnly(True)
        self.summary_text.setMaximumHeight(165)
        sum_lay.addWidget(self.summary_text)

        self.risk_badge = QLabel()
        self.risk_badge.setObjectName("inspectorBadge")
        self.risk_badge.setWordWrap(True)
        self.risk_badge.hide()
        sum_lay.addWidget(self.risk_badge)

        self.risk_list = QListWidget()
        self.risk_list.setProperty("interfaceUserItems", True)
        self.risk_list.setWordWrap(True)
        self.risk_list.itemClicked.connect(self._jump_from_item)
        sum_lay.addWidget(self.risk_list, 1)

        self.btn_open_ai = QPushButton(tr("Tam AI Asistanı Aç…"))
        self.btn_open_ai.setObjectName("secondary")
        self.btn_open_ai.clicked.connect(self.owner.ai_assistant_dialog)
        sum_lay.addWidget(self.btn_open_ai)
        self.tabs.addTab(sum_w, command_icon("sparkles"), tr("Özet & Risk"))

        # Tab 1: AI İzi
        ai_w = QWidget()
        ai_lay = QVBoxLayout(ai_w)
        ai_lay.setContentsMargins(6, 8, 6, 6)
        ai_lay.setSpacing(8)
        ai_btns = QHBoxLayout()
        self.btn_scan_ai = QPushButton(tr("AI İzini Tara"))
        self.btn_scan_ai.setIcon(command_icon("ai_trace_dialog", color="#ffffff"))
        self.btn_scan_ai.clicked.connect(self.scan_ai_traces)
        ai_btns.addWidget(self.btn_scan_ai, 1)
        self.btn_highlight_ai = QPushButton(tr("Sarıya Boya"))
        self.btn_highlight_ai.setObjectName("secondary")
        self.btn_highlight_ai.clicked.connect(self.owner.highlight_ai_traces)
        ai_btns.addWidget(self.btn_highlight_ai)
        ai_lay.addLayout(ai_btns)

        self.ai_badge = QLabel()
        self.ai_badge.setObjectName("inspectorBadge")
        self.ai_badge.setWordWrap(True)
        self.ai_badge.hide()
        ai_lay.addWidget(self.ai_badge)

        self.ai_list = QListWidget()
        self.ai_list.setProperty("interfaceUserItems", True)
        self.ai_list.setWordWrap(True)
        self.ai_list.itemClicked.connect(self._jump_from_item)
        ai_lay.addWidget(self.ai_list, 1)

        self.btn_open_ai_trace = QPushButton(tr("Detaylı AI Raporu…"))
        self.btn_open_ai_trace.setObjectName("secondary")
        self.btn_open_ai_trace.clicked.connect(self.owner.ai_trace_dialog)
        ai_lay.addWidget(self.btn_open_ai_trace)
        self.tabs.addTab(ai_w, command_icon("ai_scan"), tr("AI İzi"))

        # Tab 2: Belge
        doc_w = QWidget()
        doc_lay = QVBoxLayout(doc_w)
        doc_lay.setContentsMargins(6, 8, 6, 6)
        doc_lay.setSpacing(8)
        self.doc_stats_lbl = QLabel(tr("Açık belge yok"))
        self.doc_stats_lbl.setWordWrap(True)
        doc_lay.addWidget(self.doc_stats_lbl)

        self._doc_action_buttons: list[tuple[QPushButton, str]] = []
        for btn_label, method_name in (
            ("Hedef Boyuta Sıkıştır…", "compress_pdf_dialog"),
            ("Paylaşıma Hazırla (KVKK)…", "sanitize_document_dialog"),
            ("Belge Otopsisi", "audit_active"),
            ("Sesli Stüdyo", "toggle_speech_bar"),
            ("Çoklu PDF Vaka Odası…", "case_room_dialog"),
            ("Çift Dilli PDF Çevirisi…", "bilingual_translate_dialog"),
            ("Doküman Çevirisi…", "document_translator_dialog"),
            ("Sesli Özet Brifing…", "audio_briefing_dialog"),
            ("Tablo → Excel/JSON…", "table_extractor_dialog"),
            ("İzleme Klasörü…", "watch_folder_dialog"),
        ):
            fn = getattr(self.owner, method_name, None)
            if callable(fn):
                btn = QPushButton(tr(btn_label))
                btn.setObjectName("secondary")
                btn.setIcon(command_icon(method_name))
                btn.clicked.connect(fn)
                doc_lay.addWidget(btn)
                self._doc_action_buttons.append((btn, method_name))
        doc_lay.addStretch(1)
        self.tabs.addTab(doc_w, command_icon("info"), tr("Belge"))

    def refresh_theme_icons(self):
        for idx, key in enumerate(("sparkles", "ai_scan", "info")):
            if idx < self.tabs.count():
                self.tabs.setTabIcon(idx, command_icon(key))
        for btn, method_name in getattr(self, "_doc_action_buttons", ()):
            btn.setIcon(command_icon(method_name))

    def _jump_from_item(self, item: QListWidgetItem):
        page_idx = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(page_idx, int) and page_idx >= 0:
            self.page_jump_requested.emit(page_idx)

    def set_document(self, path: str | None, password: str | None = None, page_count: int = 0):
        norm = str(Path(path).resolve()) if path else None
        if norm == self._path and password == self._password:
            self._page_count = page_count
            if norm:
                self.doc_lbl.setText(f"{Path(norm).name}  •  {page_count} " + tr("sayfa"))
            return
        self._path = norm
        self._password = password
        self._page_count = page_count
        self.summary_text.clear()
        self.risk_list.clear()
        self.risk_badge.hide()
        self.ai_list.clear()
        self.ai_badge.hide()
        if not norm:
            self.doc_lbl.setText(tr("Açık belge yok"))
            self.doc_stats_lbl.setText(tr("Açık belge yok"))
            return
        self.doc_lbl.setText(f"{Path(norm).name}  •  {page_count} " + tr("sayfa"))
        if self.isVisible():
            self.refresh_doc_stats()

    def scan_summary_and_risks(self):
        if not self._path:
            return
        from ai_assistant import analyze_contract_risks, summarize_document_offline

        lines: list[str] = []
        try:
            summary = summarize_document_offline(self._path, max_sentences=5, password=self._password)
            for item in summary.get("summary", []):
                lines.append(f"• S{item['page']}: {item['text']}")
            if summary.get("amounts"):
                lines.append("\n" + tr("Tutar") + ": " + ", ".join(summary["amounts"][:5]))
            if summary.get("dates"):
                lines.append(tr("Tarih") + ": " + ", ".join(summary["dates"][:5]))
        except ValueError as exc:
            lines.append(str(exc))
        self.summary_text.setPlainText("\n".join(lines))

        self.risk_list.clear()
        try:
            risk = analyze_contract_risks(self._path, password=self._password)
            score = risk.get("risk_score", 0)
            counts = risk.get("counts", {})
            self.risk_badge.setText(
                f"{tr('Risk Skoru:')} {score}/100  •  H:{counts.get('high', 0)} M:{counts.get('medium', 0)} L:{counts.get('low', 0)}"
            )
            self.risk_badge.show()
            findings = risk.get("findings", [])
            for f in findings:
                it = QListWidgetItem(f"S.{f['page']} [{f['severity'].upper()}] {f['category']}\n{f['excerpt']}")
                it.setData(Qt.ItemDataRole.UserRole, max(0, int(f["page"]) - 1))
                self.risk_list.addItem(it)
            if not findings:
                empty = QListWidgetItem(tr("Risk bulunamadı."))
                empty.setFlags(Qt.ItemFlag.NoItemFlags)
                self.risk_list.addItem(empty)
        except Exception as exc:
            self.risk_badge.setText(tr("Risk analizi yapılamadı: ") + str(exc))
            self.risk_badge.show()

    def scan_ai_traces(self):
        if not self._path:
            return
        from ai_detector import analyze_ai_traces

        self.ai_list.clear()
        try:
            res = analyze_ai_traces(self._path, password=self._password)
            self.ai_badge.setText(f"%{res['overall_score']}  •  {tr(res['verdict'])}")
            self.ai_badge.show()
            passages = res.get("flagged_passages", [])[:30]
            for fp in passages:
                it = QListWidgetItem(f"S.{fp['page']} (%{fp['score']}) — {fp['snippet']}")
                it.setData(Qt.ItemDataRole.UserRole, max(0, int(fp["page"]) - 1))
                self.ai_list.addItem(it)
            if not passages:
                empty = QListWidgetItem(tr("Yapay zeka izi bulgusu yok."))
                empty.setFlags(Qt.ItemFlag.NoItemFlags)
                self.ai_list.addItem(empty)
        except Exception as exc:
            self.ai_badge.setText(tr("Yapay zeka izi analizi yapılamadı: ") + str(exc))
            self.ai_badge.show()

    def refresh_doc_stats(self):
        if not self._path:
            self.doc_stats_lbl.setText(tr("Açık belge yok"))
            return
        from pdf_compressor import analyze_pdf_size

        try:
            info = analyze_pdf_size(self._path, password=self._password)
            total = max(1, info["total_bytes"])
            img_pct = round(info["images_bytes"] / total * 100.0, 1)
            self.doc_stats_lbl.setText(
                f"{tr('Toplam Dosya Boyutu: ')}{_fmt_size(info['total_bytes'])} ({info['pages']} {tr('sayfa')})\n"
                f"{tr('Görseller: ')}{_fmt_size(info['images_bytes'])} (%{img_pct} · {info['image_count']})\n"
                f"{tr('Yazı Tipleri: ')}{info['font_count']}  •  "
                f"{tr('Ek Dosyalar: ')}{info['attachments_count']}\n"
                f"{tr('Açıklamalar: ')}{info['annotations_count']}  •  "
                f"{tr('Form Alanları: ')}{info['widgets_count']}"
            )
        except Exception as exc:
            self.doc_stats_lbl.setText(tr("Boyut analizi okunamadı: ") + str(exc))
