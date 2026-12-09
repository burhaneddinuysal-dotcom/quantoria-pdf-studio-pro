"""Verify Quantoria duotone section badges, HiDPI command icons, and menu/tab coverage."""
from __future__ import annotations

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path
import fitz
from PySide6.QtCore import QByteArray
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication

import niche_workflows as nw
import original_icons as oi
import ui_theme as ut


def test_section_icons_valid_in_light_and_dark_themes():
    _ = QApplication.instance() or QApplication([])
    assert len(oi.ART) >= 25
    try:
        for key in oi.ART:
            light_svg = oi.section_svg(key, disabled=False, dark=False)
            dark_svg = oi.section_svg(key, disabled=False, dark=True)
            assert light_svg != dark_svg
            assert QSvgRenderer(QByteArray(light_svg.encode("utf-8"))).isValid(), key
            assert QSvgRenderer(QByteArray(dark_svg.encode("utf-8"))).isValid(), key

            oi.set_section_icon_theme(False)
            assert not oi.section_icon(key).isNull()
            oi.set_section_icon_theme(True)
            assert not oi.section_icon(key).isNull()
    finally:
        oi.set_section_icon_theme(False)


def test_all_niche_home_tools_have_section_aliases():
    for profile in nw.NICHE_PROFILES.values():
        for _title, _desc, method_name in profile.home_tools:
            assert method_name in oi.ALIASES, f"Missing ALIASES entry for {method_name}"
            assert oi.ALIASES[method_name] in oi.ART


def test_command_icons_and_mappings_valid_in_both_themes():
    _ = QApplication.instance() or QApplication([])
    for cmd, path_key in ut._COMMANDS.items():
        assert path_key in ut._PATHS, f"_COMMANDS[{cmd!r}] -> missing path {path_key!r}"

    try:
        assert set(ut._PATHS).issubset(set(ut._ICON_PALETTE))
        light_colors = {ut._ICON_PALETTE[k][0] for k in ut._PATHS}
        dark_colors = {ut._ICON_PALETTE[k][1] for k in ut._PATHS}
        assert len(light_colors) >= 8 and len(dark_colors) >= 8

        for dark in (False, True):
            ut.set_icon_theme(dark)
            for name in ut._PATHS:
                assert not ut.command_icon(name).isNull(), name
            for code in ("system", "tr", "en", "fr", "es", "zh-CN", "ja", "pt", "ar"):
                assert not ut.language_badge_icon(code).isNull(), code
        assert "star" in ut._PATHS and not ut.command_icon("star").isNull()
    finally:
        ut.set_icon_theme(False)


def test_main_window_menus_tabs_and_theme_switch_icons(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("QUANTORIA_DEVELOPMENT", "1")
    from main import MainWindow

    app = QApplication.instance() or QApplication([])
    pdf = tmp_path / "icon_check.pdf"
    with fitz.open() as doc:
        doc.new_page().insert_text((72, 72), "Quantoria icon verification.")
        doc.save(str(pdf))

    win = MainWindow()
    try:
        for i in range(win.workspace_tabs.count()):
            assert not win.workspace_tabs.tabIcon(i).isNull(), win.workspace_tabs.tabText(i)

        win.open_path(str(pdf))
        app.processEvents()
        tab = win.current()
        assert tab is not None
        assert tab.sidebar.count() == 4
        for i in range(tab.sidebar.count()):
            assert not tab.sidebar.tabIcon(i).isNull(), tab.sidebar.tabText(i)

        assert win.inspector_panel.tabs.count() == 3
        for i in range(win.inspector_panel.tabs.count()):
            assert not win.inspector_panel.tabs.tabIcon(i).isNull(), win.inspector_panel.tabs.tabText(i)

        for top_act in win.menuBar().actions():
            menu = top_act.menu()
            if menu is None:
                continue
            for act in menu.actions():
                if act.isSeparator():
                    continue
                assert not act.icon().isNull(), f"Missing icon on menu item: {top_act.text()} -> {act.text()}"

        win.toggle_dark_theme(True)
        app.processEvents()
        assert not win.workspace_tabs.tabIcon(0).isNull()
        assert not tab.sidebar.tabIcon(0).isNull()
        assert not win.inspector_panel.tabs.tabIcon(0).isNull()

        win.toggle_dark_theme(False)
        app.processEvents()
        assert not win.workspace_tabs.tabIcon(0).isNull()
    finally:
        win.close()
        win.deleteLater()
        app.processEvents()
