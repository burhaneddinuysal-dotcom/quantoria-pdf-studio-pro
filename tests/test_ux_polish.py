"""Tests for UX polish: menu fixes, shortcut hygiene, Ctrl+F focus, context-smart menu, middle-mouse pan, universal DnD, and dark-mode dialogs."""
from __future__ import annotations

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path

import fitz
from PIL import Image
from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl
from PySide6.QtGui import QDropEvent, QKeySequence, QMouseEvent
from PySide6.QtWidgets import QApplication

import main as m
from export_dialog import ExportDialog
from preferences_dialog import PreferencesDialog
from studio_preferences import Preferences
from ui_document_tab import ClickablePage


def _app() -> QApplication:
    return QApplication.instance() or QApplication([])


def _menu_by_title(win, title: str):
    for act in win.menuBar().actions():
        if act.text() == title and act.menu() is not None:
            return act.menu()
    raise AssertionError(f"Menu not found: {title}")


def test_menu_shortcuts_no_hijacked_preferences_and_clean_review_submenu():
    _app()
    win = m.MainWindow()
    try:
        file_menu = _menu_by_title(win, "Dosya")
        file_texts = {a.text(): a for a in file_menu.actions() if not a.isSeparator()}
        assert "Kaydet" in file_texts
        assert "Kaydet (otomatik)" not in file_texts
        assert file_texts["Kaydet"].shortcut() == QKeySequence("Ctrl+S")

        edit_menu = _menu_by_title(win, "Düzenle")
        edit_texts = {a.text(): a for a in edit_menu.actions() if not a.isSeparator()}
        assert "Tercihler…" in edit_texts
        assert "Komut Paleti…" not in edit_texts
        assert edit_texts["Tercihler…"].shortcut() == QKeySequence("Ctrl+,")

        tools_menu = _menu_by_title(win, "Araçlar")
        tools_texts = {a.text(): a for a in tools_menu.actions() if not a.isSeparator()}
        assert "Komut Paleti…" in tools_texts
        assert QKeySequence("Ctrl+K") in tools_texts["Komut Paleti…"].shortcuts()

        review_menu = _menu_by_title(win, "İncele")
        first_review_act = next(a for a in review_menu.actions() if not a.isSeparator())
        assert first_review_act.text() == "PDF içinde ara"
        assert first_review_act.shortcut() == QKeySequence("Ctrl+F")
        adv = next(a for a in review_menu.actions() if a.text() == "Gelişmiş inceleme araçları")
        assert adv.menu() is not None
        assert not adv.icon().isNull()

        view_menu = _menu_by_title(win, "Görünüm")
        view_texts = {a.text(): a for a in view_menu.actions() if not a.isSeparator()}
        assert "Gerçek boyut (%100)" in view_texts
        assert view_texts["Gerçek boyut (%100)"].shortcut() == QKeySequence("Ctrl+0")
        assert "Genişliğe sığdır" in view_texts

        # Ctrl+= zoom shortcut present alongside Ctrl++
        assert any(QKeySequence("Ctrl+=") in a.shortcuts() for a in win.actions())
    finally:
        win.close()
        win.deleteLater()
        QApplication.processEvents()


def test_ctrl_f_focus_selects_all_and_ctrl_0_resets_zoom(tmp_path: Path):
    _app()
    pdf = tmp_path / "zoom_search.pdf"
    with fitz.open() as d:
        d.new_page().insert_text((72, 72), "Quantoria search focus test")
        d.save(str(pdf))

    win = m.MainWindow()
    try:
        win.show()
        win.open_path(str(pdf))
        QApplication.processEvents()

        # focus_search_box selects existing query text so user can immediately replace it
        win.search_box.setText("previous query")
        win.focus_search_box()
        assert win.search_box.selectedText() == "previous query"

        # Ctrl+0 resets zoom to 100%
        tab = win.current()
        assert tab is not None
        tab.zoom = 1.65
        win.reset_zoom_action.trigger()
        assert abs(tab.zoom - 1.0) < 0.01
    finally:
        win.close()
        win.deleteLater()
        QApplication.processEvents()


def test_context_smart_right_click_menu_and_middle_mouse_panning():
    _app()
    page_lbl = ClickablePage(0, lambda _p: [(10, 10, 80, 30, "Hello", 0, 0, 0)])
    try:
        # Without selection: zero disabled actions
        menu_empty = page_lbl._context_menu()
        acts_empty = [a for a in menu_empty.actions() if not a.isSeparator()]
        assert all(a.isEnabled() for a in acts_empty)
        empty_texts = {a.text() for a in acts_empty}
        assert "Buradan sesli oku" in empty_texts
        assert "Metin kutusu ekle…" in empty_texts
        assert "Bu sayfayı 90° sağa döndür" in empty_texts
        assert "Sayfadaki tüm metni seç" in empty_texts
        assert "Sütun düzenine göre metin seç" in empty_texts
        assert "Kopyala" not in empty_texts
        menu_empty.deleteLater()

        # With selection: primary actions at root + 'Diğer seçim araçları' submenu
        page_lbl._fixed_rects = [(10.0, 10.0, 80.0, 30.0)]
        menu_sel = page_lbl._context_menu()
        sel_texts = {a.text() for a in menu_sel.actions() if not a.isSeparator()}
        assert "Kopyala" in sel_texts
        assert "Metni vurgula" in sel_texts
        assert "Kalıcı karart…" in sel_texts
        assert "Diğer seçim araçları" in sel_texts
        menu_sel.deleteLater()

        # Middle-mouse drag pans in select mode and restores IBeamCursor
        pans = []
        page_lbl.pan_requested.connect(lambda dx, dy: pans.append((dx, dy)))
        press = QMouseEvent(
            QMouseEvent.Type.MouseButtonPress,
            QPointF(50, 50),
            QPointF(150, 150),
            Qt.MouseButton.MiddleButton,
            Qt.MouseButton.MiddleButton,
            Qt.KeyboardModifier.NoModifier,
        )
        move = QMouseEvent(
            QMouseEvent.Type.MouseMove,
            QPointF(70, 80),
            QPointF(170, 180),
            Qt.MouseButton.NoButton,
            Qt.MouseButton.MiddleButton,
            Qt.KeyboardModifier.NoModifier,
        )
        release = QMouseEvent(
            QMouseEvent.Type.MouseButtonRelease,
            QPointF(70, 80),
            QPointF(170, 180),
            Qt.MouseButton.MiddleButton,
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
        )
        page_lbl.mousePressEvent(press)
        assert page_lbl._middle_panning is True
        page_lbl.mouseMoveEvent(move)
        assert pans == [(20, 30)]
        page_lbl.mouseReleaseEvent(release)
        assert page_lbl._middle_panning is False
        assert page_lbl.cursor().shape() == Qt.CursorShape.IBeamCursor
    finally:
        page_lbl.close()
        page_lbl.deleteLater()


def test_universal_drag_and_drop_converts_txt_md_and_png(tmp_path: Path):
    _app()
    txt_file = tmp_path / "note.txt"
    txt_file.write_text("Plain dropped text document.", encoding="utf-8")
    md_file = tmp_path / "readme_drop.md"
    md_file.write_text("# Baslik\n\nMarkdown govde metni.", encoding="utf-8")
    img_file = tmp_path / "photo.png"
    Image.new("RGB", (120, 90), (40, 120, 200)).save(img_file)

    win = m.MainWindow()
    try:
        mime = QMimeData()
        mime.setUrls([
            QUrl.fromLocalFile(str(txt_file)),
            QUrl.fromLocalFile(str(md_file)),
            QUrl.fromLocalFile(str(img_file)),
        ])
        drop_ev = QDropEvent(
            QPointF(100, 100),
            Qt.DropAction.CopyAction,
            mime,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        win.dropEvent(drop_ev)
        QApplication.processEvents()

        # Home + 3 converted PDF tabs opened
        assert win.tabs.count() == 4
        assert (tmp_path / "note.pdf").is_file()
        assert (tmp_path / "readme_drop.pdf").is_file()
        assert (tmp_path / "photo.pdf").is_file()
        # Original source files untouched
        assert txt_file.is_file() and md_file.is_file() and img_file.is_file()
    finally:
        win.close()
        win.deleteLater()
        QApplication.processEvents()


def test_dark_mode_parity_and_smart_column_pref(tmp_path: Path):
    _app()
    pdf = tmp_path / "dm.pdf"
    with fitz.open() as d:
        d.new_page().insert_text((72, 72), "Dark mode dialog test")
        d.save(str(pdf))

    from PySide6.QtWidgets import QWidget

    class _DarkOwner(QWidget):
        dark_mode = True

    owner = _DarkOwner()
    pref_dlg = PreferencesDialog(Preferences(), ["Voice A"], parent=owner)
    exp_dlg = ExportDialog(str(pdf), 1, 0, parent=owner)
    try:
        assert "#f3f5fa" not in pref_dlg.styleSheet()
        assert "#f3f5fa" not in exp_dlg.styleSheet()
        assert "smart_column_selection" in pref_dlg.fields
        assert pref_dlg.values().smart_column_selection is True
        pref_dlg.fields["smart_column_selection"].setChecked(False)
        assert pref_dlg.values().smart_column_selection is False
    finally:
        pref_dlg.reject()
        exp_dlg.reject()
        pref_dlg.deleteLater()
        exp_dlg.deleteLater()
        owner.deleteLater()
