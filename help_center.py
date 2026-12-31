"""Offline help UI; diagnostics contain versions only, never PDF/user paths."""
from html import escape
from importlib import metadata
import platform
import sys

import PySide6
from PySide6.QtCore import Qt, Signal, QUrl, qVersion, QRect, QSize
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QComboBox, QDialog, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit, QPushButton,
    QSplitter, QTabWidget, QTableWidget, QTableWidgetItem, QTextBrowser,
    QVBoxLayout, QWidget, QAbstractItemView,
)

from help_content import get_articles, search_articles
from ui_languages import install_languages, tr
from ui_theme import STYLE, dialog_stylesheet, command_icon
from original_icons import section_icon


def system_summary() -> str:
    lines = [
        "Quantoria PDF Studio — Workspace 2.0",
        f"İşletim sistemi: {platform.system()} {platform.release()}",
        f"Mimari: {platform.machine()}",
        f"Python: {sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        f"Qt: {qVersion()}",
        f"PySide6: {PySide6.__version__}",
    ]
    for package in ("PyMuPDF", "pypdf", "pypdfium2", "Pillow", "argostranslate", "deep-translator"):
        try:
            version = metadata.version(package)
        except metadata.PackageNotFoundError:
            version = "Kurulu değil"
        lines.append(f"{package}: {version}")
    lines.extend(("", "Argos dil modellerinin durumu bu özette kontrol edilmez.",
                  "Bu özet belge içeriği, dosya yolları veya kullanıcı adı içermez.",
                  "Hiçbir bilgi otomatik olarak gönderilmez."))
    return "\n".join(lines)


def live_shortcuts(owner):
    rows = {}
    if owner is not None:
        for action in owner.findChildren(QAction):
            sequence = action.shortcut().toString(QKeySequence.SequenceFormat.NativeText)
            if sequence and not action.isSeparator():
                rows.setdefault(sequence, action.text().replace("&", ""))
    return sorted(((name, key) for key, name in rows.items()), key=lambda row: row[0].casefold())


class HelpTopicList(QListWidget):
    """Keep complete topic titles readable when the help splitter is narrowed."""

    def update_item_heights(self):
        width = max(60, self.viewport().width() - 40)
        for index in range(self.count()):
            item = self.item(index)
            font = item.font() if item.font().family() else self.font()
            from PySide6.QtGui import QFontMetrics
            bounds = QFontMetrics(font).boundingRect(
                QRect(0, 0, width, 10000), Qt.TextWordWrap, item.text())
            item.setSizeHint(QSize(0, max(44, bounds.height() + 26)))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.update_item_heights()


class HelpCenter(QDialog):
    workspace_requested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Quantoria • Yardım merkezi")
        self.setStyleSheet(dialog_stylesheet(
            parent,
            extra_light="""
            QDialog { background: #f3f5fa; }
            QListWidget#helpTopics { border: 1px solid #e0e6f0; border-radius: 8px; }
            QListWidget#helpTopics::item { padding: 10px; margin: 2px 4px; border-radius: 5px; }
            QTextBrowser#helpArticle { background: white; border: 1px solid #e0e6f0;
                                      border-radius: 8px; padding: 16px; }
            QTableWidget { background: white; gridline-color: #e7edf6; border: 1px solid #e0e6f0; }
            QHeaderView::section { background: #edf2fc; color: #344e79; padding: 9px; border: 0; }
            """,
            extra_dark="""
            QDialog { background: #0f172a; }
            QListWidget#helpTopics { border: 1px solid #293548; border-radius: 8px; background: #162033; }
            QListWidget#helpTopics::item { padding: 10px; margin: 2px 4px; border-radius: 5px; }
            QTextBrowser#helpArticle { background: #162033; color: #e2e8f0; border: 1px solid #293548;
                                      border-radius: 8px; padding: 16px; }
            QTableWidget { background: #162033; color: #e2e8f0; gridline-color: #293548; border: 1px solid #293548; }
            QHeaderView::section { background: #1e293b; color: #cbd5e1; padding: 9px; border: 0; }
            """,
        ))
        self.resize(1000, 690)
        self.setMinimumSize(720, 480)
        self.current_article = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        title = QLabel("Size nasıl yardımcı olabiliriz?")
        title.setObjectName("brand")
        title.setWordWrap(True)
        layout.addWidget(title)
        subtitle = QLabel("Kullanım rehberi, pratik çözümler ve kısayollar • Çevrim dışı erişim")
        subtitle.setObjectName("muted")
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, 1)
        self._build_guide()
        self._build_shortcuts()
        self._build_system()
        bottom = QHBoxLayout()
        self.status = QLabel("İpucu: Aramada Türkçe harfler yerine düz harfler de kullanabilirsiniz.")
        self.status.setObjectName("muted")
        self.status.setWordWrap(True)
        bottom.addWidget(self.status, 1)
        close = QPushButton("Kapat")
        close.clicked.connect(self.close)
        bottom.addWidget(close)
        layout.addLayout(bottom)
        self.filter_topics()
        install_languages().changed.connect(self.language_changed)

    def language_changed(self, *_):
        self.shortcut_table.setHorizontalHeaderLabels([tr("İşlem"), tr("Kısayol")])
        self.filter_topics()
        self.refresh_shortcuts()
        self.refresh_system()

    def _build_guide(self):
        pane = QWidget()
        layout = QVBoxLayout(pane)
        layout.setContentsMargins(0, 12, 0, 0)
        row = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setAccessibleName("Yardım konularında ara")
        self.search.setPlaceholderText("Bir konu veya sorun arayın…")
        self.search.setClearButtonEnabled(True)
        self.search.addAction(command_icon("search"), QLineEdit.ActionPosition.LeadingPosition)
        self.search.textChanged.connect(self.filter_topics)
        row.addWidget(self.search, 1)
        self.category = QComboBox()
        self.category.setAccessibleName("Yardım kategorisi")
        for value in ["Tümü"] + list(dict.fromkeys(a.category for a in get_articles())):
            self.category.addItem(value, value)
        self.category.currentTextChanged.connect(self.filter_topics)
        row.addWidget(self.category)
        layout.addLayout(row)
        self.results = QLabel()
        self.results.setObjectName("muted")
        layout.addWidget(self.results)
        splitter = QSplitter()
        self.topics = HelpTopicList()
        self.topics.setObjectName("helpTopics")
        self.topics.setWordWrap(True)
        self.topics.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.topics.setTextElideMode(Qt.TextElideMode.ElideNone)
        self.topics.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.topics.setMinimumWidth(210)
        self.topics.setAccessibleName("Yardım konuları")
        self.topics.currentItemChanged.connect(self.show_article)
        splitter.addWidget(self.topics)
        content = QWidget()
        column = QVBoxLayout(content)
        column.setContentsMargins(0, 0, 0, 0)
        self.article = QTextBrowser()
        self.article.setObjectName("helpArticle")
        self.article.setAccessibleName("Konu açıklaması")
        self.article.setOpenLinks(False)
        self.article.setOpenExternalLinks(False)
        self.article.anchorClicked.connect(self.follow_link)
        column.addWidget(self.article, 1)
        self.workspace_button = QPushButton()
        self.workspace_button.setObjectName("secondary")
        self.workspace_button.clicked.connect(self.go_to_workspace)
        column.addWidget(self.workspace_button)
        splitter.addWidget(content)
        splitter.setSizes([280, 660])
        splitter.setChildrenCollapsible(False)
        layout.addWidget(splitter, 1)
        self.tabs.addTab(pane, section_icon("guide"), "Kullanım rehberi")

    def _build_shortcuts(self):
        pane = QWidget()
        layout = QVBoxLayout(pane)
        note = QLabel("Kısayollar uygulamanın etkin komutlarından alınır. Metin kutusu odaktayken "
                      "kopyalama, yapıştırma ve geri alma o kutuya uygulanabilir.")
        note.setWordWrap(True)
        layout.addWidget(note)
        self.shortcut_table = QTableWidget(0, 2)
        self.shortcut_table.setHorizontalHeaderLabels([tr("İşlem"), tr("Kısayol")])
        self.shortcut_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.shortcut_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.shortcut_table.verticalHeader().hide()
        self.shortcut_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.shortcut_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self.shortcut_table)
        self.tabs.addTab(pane, section_icon("settings"), "Klavye kısayolları")

    def refresh_shortcuts(self):
        rows = live_shortcuts(self.parent())
        self.shortcut_table.setRowCount(len(rows))
        for row, (name, key) in enumerate(rows):
            self.shortcut_table.setItem(row, 0, QTableWidgetItem(tr(name)))
            self.shortcut_table.setItem(row, 1, QTableWidgetItem(key))
        self.shortcut_table.resizeRowsToContents()

    def _build_system(self):
        pane = QWidget()
        layout = QVBoxLayout(pane)
        note = QLabel("Destek için ortam özetini kopyalayabilirsiniz. Belge içeriği, dosya yolları ve "
                      "kullanıcı adı eklenmez; otomatik gönderim yapılmaz.")
        note.setWordWrap(True)
        layout.addWidget(note)
        self.system_text = QPlainTextEdit()
        self.system_text.setReadOnly(True)
        layout.addWidget(self.system_text, 1)
        row = QHBoxLayout()
        refresh = QPushButton("Bilgileri yenile")
        refresh.setObjectName("secondary")
        refresh.clicked.connect(self.refresh_system)
        row.addWidget(refresh)
        copy = QPushButton("Sistem bilgilerini kopyala")
        copy.clicked.connect(self.copy_system)
        row.addWidget(copy)
        row.addStretch()
        layout.addLayout(row)
        self.tabs.addTab(pane, section_icon("tools"), "Sistem bilgileri")

    def filter_topics(self, *_):
        previous = self.current_article.key if self.current_article else None
        rows = search_articles(self.search.text(), self.category.currentData())
        self.topics.clear()
        selected = 0
        for index, article in enumerate(rows):
            item = QListWidgetItem(article.title + "\n" + tr(article.category))
            item.setData(Qt.ItemDataRole.UserRole, article.key)
            item.setToolTip(article.title)
            self.topics.addItem(item)
            if article.key == previous:
                selected = index
        self.topics.update_item_heights()
        self.results.setText(f"{len(rows)} konu")
        if rows:
            self.topics.setCurrentRow(selected)
        else:
            self.current_article = None
            self.workspace_button.hide()
            self.article.setHtml(tr("<h2>Sonuç bulunamadı</h2><p>Aramayı kısaltın veya kategoriyi Tümü olarak değiştirin.</p>"))

    def show_article(self, item, *_):
        if item is None:
            return
        key = item.data(Qt.ItemDataRole.UserRole)
        article = next(a for a in get_articles() if a.key == key)
        self.current_article = article
        self.article.setHtml(
            '<style>body { color:#23324b; font-size:13px; } '
            'h1 { font-size:23px; color:#173d77; } p, li { line-height:150%; } '
            'a { color:#245ac7; }</style>'
            f'<p style="color:#586780;">{escape(tr(article.category).upper())}</p>'
            f'<h1>{escape(article.title)}</h1>{article.body}')
        self.article.verticalScrollBar().setValue(0)
        self.workspace_button.setVisible(bool(article.workspace))
        self.workspace_button.setText(f"{article.workspace} araçlarını göster" if article.workspace else "")

    def follow_link(self, url: QUrl):
        if url.scheme() != "help":
            return
        key = url.path()
        if not any(a.key == key for a in get_articles()):
            return
        self.search.clear()
        self.category.setCurrentIndex(0)
        for row in range(self.topics.count()):
            if self.topics.item(row).data(Qt.ItemDataRole.UserRole) == key:
                self.topics.setCurrentRow(row)
                break

    def go_to_workspace(self):
        if self.current_article and self.current_article.workspace:
            self.workspace_requested.emit(self.current_article.workspace)
            self.hide()

    def refresh_system(self):
        self.system_text.setPlainText("\n".join(tr(line) for line in system_summary().splitlines()))

    def copy_system(self):
        QApplication.clipboard().setText(self.system_text.toPlainText())
        self.status.setText("Sistem bilgileri panoya kopyalandı. Hiçbir yere gönderilmedi.")

    def open_section(self, section="guide"):
        self.status.setText("İpucu: Aramada Türkçe harfler yerine düz harfler de kullanabilirsiniz.")
        self.refresh_shortcuts()
        self.refresh_system()
        self.tabs.setCurrentIndex({"shortcuts": 1, "system": 2}.get(section, 0))
        if section in {"guide", "troubleshooting", "about"}:
            self.search.clear()
            self.category.setCurrentIndex(self.category.findData("Sorun giderme" if section == "troubleshooting" else "Tümü"))
            if section == "about":
                self.follow_link(QUrl("help:about"))
            elif section == "guide":
                self.follow_link(QUrl("help:start"))
        self.show()
        self.raise_()
        self.activateWindow()
        if self.tabs.currentIndex() == 0:
            self.search.setFocus()
