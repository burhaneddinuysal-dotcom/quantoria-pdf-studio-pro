import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pytest
from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import QApplication, QLabel, QLineEdit, QComboBox
from ui_languages import InterfaceLanguages, LANGUAGES, tr, source_text
from language_catalog_global import CATALOGS


@pytest.mark.parametrize("code, label", [
    ("fr","Fichier"), ("es","Archivo"), ("zh-CN","文件"),
    ("ja","ファイル"), ("pt","Arquivo"), ("ar","ملف"),
])
def test_switch_persistence_user_values_and_reverse(tmp_path, code, label):
    app = QApplication.instance() or QApplication([])
    old = getattr(app, "_ui_languages", None)
    if old:
        app.removeEventFilter(old)
    settings = QSettings(str(tmp_path / "language.ini"), QSettings.IniFormat)
    service = InterfaceLanguages(app, settings)
    app._ui_languages = service
    heading, value, choice = QLabel("Dosya"), QLineEdit("Müşteri 中文 العربية"), QComboBox()
    choice.setProperty("interfaceUserItems", True)
    choice.addItem("Dosya", "stable-id")
    try:
        service.set_language(code)
        assert heading.text() == label
        assert tr("Dosya") == label
        assert source_text(label) == "Dosya"
        assert value.text() == "Müşteri 中文 العربية"
        assert choice.currentText() == "Dosya" and choice.currentData() == "stable-id"
        assert app.layoutDirection() == (Qt.RightToLeft if code == "ar" else Qt.LeftToRight)
        assert settings.value("interface/language") == code
        assert InterfaceLanguages(app, settings).code == code
        # Labels constructed with tr() must still switch back correctly.
        dynamic = QLabel(tr("Düzenle"))
        service.apply()
        service.set_language("tr")
        assert heading.text() == "Dosya"
        assert dynamic.text() == "Düzenle"
        dynamic.close()
    finally:
        for widget in (heading, value, choice):
            widget.close()
        for child in app.findChildren(InterfaceLanguages):
            if child is not old:
                app.removeEventFilter(child)
                child.deleteLater()
        if old:
            app._ui_languages = old
            app.installEventFilter(old)
            old.apply()
        else:
            del app._ui_languages
            app.setLayoutDirection(Qt.LeftToRight)


def test_catalogs_have_matching_keys_and_template_placeholders():
    from string import Formatter
    keys = set(next(iter(CATALOGS.values())))
    assert len(LANGUAGES) == 8
    for catalog in CATALOGS.values():
        assert set(catalog) == keys
        for source, target in catalog.items():
            assert target.strip()
            fields = lambda text: {field for _, field, _, _ in Formatter().parse(text) if field}
            assert fields(source) == fields(target)


def test_arabic_keeps_document_layout_left_to_right(tmp_path):
    import fitz
    from main import DocumentTab
    app = QApplication.instance() or QApplication([])
    path = tmp_path / "test.pdf"
    with fitz.open() as doc:
        doc.new_page()
        doc.save(path)
    old = app.layoutDirection()
    app.setLayoutDirection(Qt.RightToLeft)
    tab = DocumentTab(str(path))
    try:
        assert tab.layoutDirection() == Qt.LeftToRight
    finally:
        tab.close()
        app.setLayoutDirection(old)


def test_all_workspace_ribbons_translate_without_english_fallback(tmp_path):
    from PySide6.QtWidgets import QAbstractButton
    from main import MainWindow
    import ui_languages

    app = QApplication.instance() or QApplication([])
    old = getattr(app, "_ui_languages", None)
    if old:
        app.removeEventFilter(old)
    settings = QSettings(str(tmp_path / "ribbon_language.ini"), QSettings.IniFormat)
    svc = InterfaceLanguages(app, settings)
    app._ui_languages = svc
    svc.set_language("tr")
    window = MainWindow()
    app.processEvents()
    groups = ("Dosya", "Düzenle", "Sayfalar", "İncele", "Güvenlik")
    global_codes = ("fr", "es", "zh-CN", "ja", "pt", "ar")
    try:
        tr_by_group = {}
        en_by_group = {}
        svc.set_language("tr")
        app.processEvents()
        for group in groups:
            window._show_workspace(group)
            app.processEvents()
            tr_by_group[group] = [b.text() for b in window.ribbon.findChildren(QAbstractButton) if b.text()]

        svc.set_language("en")
        app.processEvents()
        for group in groups:
            window._show_workspace(group)
            app.processEvents()
            en_by_group[group] = [b.text() for b in window.ribbon.findChildren(QAbstractButton) if b.text()]

        for code in global_codes:
            svc.set_language(code)
            app.processEvents()
            for group in groups:
                window._show_workspace(group)
                app.processEvents()
                loc_buttons = [b.text() for b in window.ribbon.findChildren(QAbstractButton) if b.text()]
                en_buttons = en_by_group[group]
                tr_buttons = tr_by_group[group]
                assert len(loc_buttons) == len(en_buttons)
                for tr_lbl, en_lbl, loc_lbl in zip(tr_buttons, en_buttons, loc_buttons):
                    assert loc_lbl != en_lbl, f"{group}/{code}: '{tr_lbl}' stayed English ('{en_lbl}')"

            # Also ensure every optional item in _ribbon_catalog() translates away from English
            for key, (tr_lbl, _cb) in window._ribbon_catalog().items():
                en_lbl = ui_languages.EN[tr_lbl]
                loc_lbl = ui_languages.tr(tr_lbl)
                assert loc_lbl != en_lbl, f"Catalog '{key}'/{code}: '{tr_lbl}' stayed English ('{en_lbl}')"

        svc.set_language("tr")
        app.processEvents()
        for group in groups:
            window._show_workspace(group)
            app.processEvents()
            restored = [b.text() for b in window.ribbon.findChildren(QAbstractButton) if b.text()]
            assert restored == tr_by_group[group]
    finally:
        window.access_timer.stop()
        window.close()
        window.deleteLater()
        app.removeEventFilter(svc)
        svc.deleteLater()
        if old:
            app._ui_languages = old
            app.installEventFilter(old)
            old.apply()
        else:
            del app._ui_languages
            app.setLayoutDirection(Qt.LeftToRight)
        app.processEvents()


def test_no_duplicate_keys_in_global_catalog():
    import language_catalog_global as lcg

    keys = [line.split("|")[0] for line in lcg.ROWS.strip().splitlines() if line.strip()]
    duplicates = sorted({k for k in keys if keys.count(k) > 1})
    assert duplicates == [], f"Duplicate English keys in language_catalog_global.ROWS: {duplicates}"
    assert lcg.CATALOGS["zh-CN"]["Pages"] == "页面"
    assert lcg.CATALOGS["ja"]["Pages"] == "ページ"
