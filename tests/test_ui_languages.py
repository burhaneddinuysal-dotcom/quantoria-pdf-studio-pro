import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import hashlib

import fitz
import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QLineEdit, QPlainTextEdit, QInputDialog

from ui_languages import InterfaceLanguages, tr, source_text


@pytest.fixture
def languages(tmp_path):
    app = QApplication.instance() or QApplication([])
    previous = getattr(app, "_ui_languages", None)
    if previous:
        app.removeEventFilter(previous)
    settings = QSettings(str(tmp_path / "language.ini"), QSettings.Format.IniFormat)
    service = InterfaceLanguages(app, settings)
    app._ui_languages = service
    yield app, service, settings
    service.code = "tr"
    service.apply()
    app.removeEventFilter(service)
    if previous:
        app._ui_languages = previous
        app.installEventFilter(previous)
    else:
        del app._ui_languages
    service.deleteLater()


def test_language_persistence_and_validation(languages):
    app, service, settings = languages
    service.set_language("en")
    assert tr("Dosya") == "File"
    assert tr("Sayfa 12") == "Page 12"
    assert tr("Sayfa 12 yükleniyor…") == "Loading page 12…"
    assert tr("unknown.pdf") == "unknown.pdf"
    assert source_text("Rotate 90° counterclockwise") == "90° sola döndür"
    copy = QSettings(settings.fileName(), QSettings.Format.IniFormat)
    restored = InterfaceLanguages(app, copy)
    assert restored.code == "en"
    app.removeEventFilter(restored)
    restored.deleteLater()
    with pytest.raises(ValueError):
        service.set_language("unsupported")
    assert service.code == "en"


def test_live_language_switch_preserves_pdf_and_workspace(languages, tmp_path):
    from main import MainWindow
    app, service, _ = languages
    path = tmp_path / "document.pdf"
    with fitz.open() as pdf:
        pdf.new_page().insert_text((50, 70), "Document text: Dosya")
        pdf.save(path)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    window = MainWindow()
    try:
        window.open_path(str(path))
        tab = window.current()
        service.set_language("en")
        assert "File" in [a.text() for a in window.menuBar().actions()]
        assert window.tabs.tabText(0) == "Home"
        assert window.current() is tab
        assert window.language_actions["en"].isChecked()
        window.workspace_tabs.setCurrentIndex(2)
        app.processEvents()
        service.apply()
        assert window.workspace_tabs.tabData(2) == "Sayfalar"
        assert any(a.text() == "Rotate" for a in window.ribbon.actions())
        window._help_workspace("İncele")
        assert window.workspace_tabs.currentIndex() == 3
        service.set_language("tr")
        assert "Dosya" in [a.text() for a in window.menuBar().actions()]
        assert window.tabs.tabText(0) == "Başlangıç"
        assert window.current() is tab
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest
    finally:
        window.close()


def test_new_dialog_and_user_text_are_preserved(languages, tmp_path):
    from export_dialog import ExportDialog
    app, service, _ = languages
    service.set_language("en")
    dialog = ExportDialog(tmp_path / "file.pdf", 5, initial_format="docx")
    editable = QLineEdit("Dosya", dialog)
    document_text = QPlainTextEdit("Dosya\nSayfa 1", dialog)
    try:
        dialog.show()
        app.processEvents()
        service.apply()
        assert dialog.word_mode.currentText() == "Layout and tables (editable)"
        assert dialog.word_mode.currentData() == "layout"
        assert "5 pages total" in dialog.range_box.placeholderText()
        assert dialog.paths.placeholderText() == "Saved files will appear here."
        assert editable.text() == "Dosya"
        assert document_text.toPlainText() == "Dosya\nSayfa 1"
        dialog.word_mode.setCurrentIndex(1)
        app.processEvents()
        service.apply()
        assert "cannot be edited" in dialog.description.text()
        service.set_language("tr")
        assert dialog.word_mode.currentText() == "Görünümü koru (sayfa görüntüsü)"
        assert "düzenlenemez" in dialog.description.text()
    finally:
        dialog.close()


def test_english_help_search_categories_and_return_to_turkish(languages):
    from help_center import HelpCenter
    from help_content import ARTICLES, get_articles, search_articles
    app, service, _ = languages
    service.set_language("en")
    assert len(get_articles()) == len(ARTICLES)
    assert search_articles("backup")
    help_dialog = HelpCenter()
    try:
        help_dialog.show()
        app.processEvents()
        service.apply()
        help_dialog.category.setCurrentIndex(help_dialog.category.findData("İnceleme"))
        assert help_dialog.topics.count() == 1
        assert help_dialog.current_article.key == "search"
        help_dialog.open_section("guide")
        assert "Start with your first PDF" in help_dialog.article.toPlainText()
        service.set_language("tr")
        assert "İlk PDF" in help_dialog.article.toPlainText()
    finally:
        help_dialog.close()


def test_rotation_item_keeps_semantics_in_english(languages, monkeypatch):
    from main import MainWindow
    _, service, _ = languages
    window = MainWindow()
    try:
        service.set_language("en")
        calls = []
        window._edit = lambda *args: calls.append(args)
        monkeypatch.setattr(QInputDialog, "getItem", lambda *args: ("Rotate 90° counterclockwise", True))
        window.rotate_selected()
        assert calls[-1][-1] == 270
    finally:
        window.close()


def test_translated_insertion_position_keeps_page_index(languages, monkeypatch):
    from main import MainWindow
    from types import SimpleNamespace
    _, service, _ = languages
    window = MainWindow()
    try:
        service.set_language("en")
        monkeypatch.setattr(QInputDialog, "getItem", lambda *args: ("Before page 2", True))
        assert window._insertion_position(SimpleNamespace(index=1, pdf=[1,2,3])) == 1
    finally:
        window.close()


def test_no_turkish_leaks_in_english_mode(languages, tmp_path):
    """Ensure English UI mode translates core workspace, ribbon, home, speech bar, and key dialogs."""
    import re
    from PySide6.QtGui import QAction
    from PySide6.QtWidgets import (
        QLabel, QAbstractButton, QGroupBox, QLineEdit, QPlainTextEdit,
        QTextEdit, QComboBox, QTabBar, QProgressBar,
    )
    from main import MainWindow
    from speech_languages import SPEECH_LANGUAGE_LABELS
    from studio_preferences import Preferences
    from preferences_dialog import PreferencesDialog
    from speech_studio_ui import AudiobookExportDialog
    from studio_shell_dialogs import CommandPaletteDialog, PlaybookDialog
    from studio_pro_dialogs import AiTraceDialog, AiAssistantDialog
    from tool_center import ToolCenter
    import ui_languages as ul

    app, service, _ = languages
    service.set_language("en")
    allowed_native = set(ul.LANGUAGES.values()) | set(SPEECH_LANGUAGE_LABELS.values()) | {
        "Türkçe + English", "Turkish + English", "Dil / Language"
    }
    tr_chars = set("çğıöşüÇĞİÖŞÜ")
    tr_words = re.compile(
        r"\b(?:sayfa|belge|dosya|düzenle|görüntü|seç|kapat|kaydet|yardım|yazdır|tema|"
        r"stüdyo|sesli|kitap|önceki|sonraki|oynat|hazır|araç|hata|tamam|iptal|vazgeç|"
        r"şifre|parola|imza|karart|ekle|sil|taşı|döndür|böl|birleştir|karşılaştır|"
        r"rapor|klasör|tercih|güvenlik|incele|oluştur|uygula|seçili|otomatik|metin|"
        r"görsel|boyut|kalite|varsayılan|yeniden|kopyala|yapıştır|vurgula|üstveri|bulgu)\b",
        re.I,
    )

    pdf_p = tmp_path / "en_audit.pdf"
    with fitz.open() as d:
        d.new_page().insert_text((72, 72), "Sample English PDF content.")
        d.save(str(pdf_p))

    window = MainWindow()
    window.speech_bar.show()
    dialogs = []
    try:
        for tab_idx in range(window.workspace_tabs.count()):
            window.workspace_tabs.setCurrentIndex(tab_idx)
            app.processEvents()
        for prof in ("legal", "academic", "technical", "general"):
            window.set_niche_profile(prof)
        dialogs = [
            ToolCenter(window, window.preference_store.settings),
            PreferencesDialog(Preferences(), ["Voice A"], window),
            CommandPaletteDialog(window, window),
            PlaybookDialog(window, "contract_audit", str(pdf_p), parent=window),
            AudiobookExportDialog(pdf_p, 1, Preferences(), ["Voice A"], parent=window),
            AiTraceDialog(str(pdf_p), parent=window),
            AiAssistantDialog(str(pdf_p), parent=window),
        ]
        app.processEvents()
        service.apply()

        leaks = []
        for obj in app.allWidgets():
            for prop in ("windowTitle", "toolTip", "statusTip"):
                val = getattr(obj, prop)() if hasattr(obj, prop) else ""
                if val and val not in allowed_native and (any(c in tr_chars for c in val) or tr_words.search(val)):
                    leaks.append((type(obj).__name__, prop, val))
            if isinstance(obj, (QLabel, QAbstractButton)):
                val = obj.text()
                if val and val not in allowed_native and (any(c in tr_chars for c in val) or tr_words.search(val)):
                    leaks.append((type(obj).__name__, "text", val))
            if isinstance(obj, QProgressBar):
                val = obj.format()
                if val and (any(c in tr_chars for c in val) or tr_words.search(val)):
                    leaks.append(("QProgressBar", "format", val))
            if isinstance(obj, QGroupBox):
                val = obj.title()
                if val and (any(c in tr_chars for c in val) or tr_words.search(val)):
                    leaks.append(("QGroupBox", "title", val))
            if isinstance(obj, (QLineEdit, QPlainTextEdit, QTextEdit)):
                val = obj.placeholderText()
                if val and (any(c in tr_chars for c in val) or tr_words.search(val)):
                    leaks.append((type(obj).__name__, "placeholder", val))
            if isinstance(obj, QComboBox):
                for i in range(obj.count()):
                    val = obj.itemText(i)
                    if val and val not in allowed_native and (any(c in tr_chars for c in val) or tr_words.search(val)):
                        leaks.append(("QComboBox", f"item[{i}]", val))
            if isinstance(obj, QTabBar):
                for i in range(obj.count()):
                    val = obj.tabText(i)
                    if val and (any(c in tr_chars for c in val) or tr_words.search(val)):
                        leaks.append(("QTabBar", f"tab[{i}]", val))
        for act in app.findChildren(QAction):
            for prop in ("text", "toolTip"):
                val = getattr(act, prop)()
                if val and val not in allowed_native and (any(c in tr_chars for c in val) or tr_words.search(val)):
                    leaks.append(("QAction", prop, val))
        assert leaks == []
    finally:
        for dlg in dialogs:
            dlg.close()
            dlg.deleteLater()
        window.close()
        window.deleteLater()
        app.processEvents()


def test_dedicated_speech_menu_localized_in_all_languages(languages):
    from main import MainWindow

    app, service, _ = languages
    expected_titles = {
        "tr": "Seslendirme",
        "en": "Speech",
        "fr": "Lecture vocale",
        "es": "Lectura de voz",
        "zh-CN": "语音朗读",
        "ja": "音声読み上げ",
        "pt": "Leitura de Voz",
        "ar": "القراءة الصوتية",
    }
    tr_chars = set("çğıöşüÇĞİÖŞÜ")
    window = MainWindow()
    try:
        # Capture EN texts first to ensure non-EN/non-TR languages do not fall back to English.
        service.set_language("en")
        service.apply()
        en_menu = next(a.menu() for a in window.menuBar().actions() if a.text() == "Speech")
        en_items = [a.text() for a in en_menu.actions() if not a.isSeparator()]

        for code, title in expected_titles.items():
            service.set_language(code)
            service.apply()
            top_titles = [a.text() for a in window.menuBar().actions()]
            assert title in top_titles

            view_title = {"tr": "Görünüm", "en": "View"}.get(code)
            if view_title:
                view_menu = next(a.menu() for a in window.menuBar().actions() if a.text() == view_title)
                assert all(sub.menu() is None for sub in view_menu.actions())

            speech_menu = next(a.menu() for a in window.menuBar().actions() if a.text() == title)
            items = [a.text() for a in speech_menu.actions() if not a.isSeparator()]
            assert len(items) >= 10
            assert all(text.strip() for text in items)
            if code != "tr":
                assert not any(c in tr_chars for text in items for c in text), (code, items)
            if code not in ("tr", "en"):
                for text, en_text in zip(items, en_items):
                    assert text != en_text, (code, text)
    finally:
        window.close()
        window.deleteLater()
        app.processEvents()
