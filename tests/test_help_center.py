import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import re
import sys

import pytest
from PySide6.QtCore import QUrl
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QApplication

from help_content import ARTICLES, search_articles
from help_center import system_summary


def test_search_turkish_ascii_and_category():
    assert any(a.key == "audit" for a in search_articles("KIMLIK"))
    assert any(a.key == "audit" for a in search_articles("kimlik"))
    assert any(a.key == "translation" for a in search_articles("ceviri", "Çeviri"))
    assert not search_articles("ceviri", "Sayfalar")
    assert not search_articles("xyz-no-match-567")


def test_article_links_resolve():
    keys = {a.key for a in ARTICLES}
    assert len(keys) == len(ARTICLES)
    for article in ARTICLES:
        assert all(key in keys for key in re.findall(r'href="help:([^"]+)"', article.body))


def test_diagnostics_exclude_document_and_interpreter_paths(monkeypatch):
    monkeypatch.setattr(sys, "executable", "C:/PrivatePerson/secret-runtime/python.exe")
    monkeypatch.setattr(sys, "argv", ["main.py", "C:/PrivatePerson/private-client.pdf"])
    result = system_summary()
    assert "Python:" in result and "PyMuPDF:" in result
    assert "PrivatePerson" not in result
    assert "private-client" not in result
    assert "secret-runtime" not in result


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app):
    from main import MainWindow
    instance = MainWindow()
    yield instance
    instance.close()


def test_help_menu_f1_and_reuse(window):
    menu = next(a.menu() for a in window.menuBar().actions() if a.text() == "Yardım")
    action = next(a for a in menu.actions() if a.shortcut() == QKeySequence("F1"))
    action.trigger()
    help_window = window._help_center
    assert help_window.isVisible()
    assert help_window.current_article.key == "start"
    window.show_help("shortcuts")
    assert window._help_center is help_window
    assert help_window.tabs.currentIndex() == 1
    assert help_window.shortcut_table.rowCount() > 10
    help_window.close()
    window.show_help("about")
    assert help_window.isVisible()
    assert help_window.current_article.key == "about"
    window.close()
    assert not help_window.isVisible()


def test_filter_empty_state_and_internal_navigation(window):
    window.show_help()
    help_window = window._help_center
    help_window.search.setText("xyz-no-match-567")
    assert help_window.topics.count() == 0
    empty_text = help_window.article.toPlainText()
    assert ("Sonuç bulunamadı" in empty_text) or ("No results" in empty_text)
    assert not help_window.workspace_button.isVisible()
    help_window.follow_link(QUrl("help:audit"))
    assert help_window.current_article.key == "audit"
    assert help_window.workspace_button.isVisible()
    help_window.workspace_button.click()
    assert window.workspace_tabs.tabText(window.workspace_tabs.currentIndex()) in {"Güvenlik", "Security"}
    assert not help_window.isVisible()


def test_troubleshooting_and_dynamic_shortcuts(window):
    window.show_help("troubleshooting")
    help_window = window._help_center
    assert help_window.category.currentText() in {"Sorun giderme", "Troubleshooting"}
    assert help_window.topics.count() == len(search_articles(category="Sorun giderme"))
    action = QAction("Deneme komutu", window)
    action.setShortcut(QKeySequence("Ctrl+Alt+9"))
    window.addAction(action)
    window.show_help("shortcuts")
    labels = [help_window.shortcut_table.item(i, 0).text()
              for i in range(help_window.shortcut_table.rowCount())]
    assert "Deneme komutu" in labels
    window.show_help("system")
    assert help_window.tabs.currentIndex() == 2
    assert "Python:" in help_window.system_text.toPlainText()
