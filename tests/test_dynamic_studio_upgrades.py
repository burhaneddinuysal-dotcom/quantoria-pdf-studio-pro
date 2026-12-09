"""Tests for Ctrl+K Command Palette aliases/ranking, 1-click TranslationPopover, and Resume Reading progress."""
from __future__ import annotations

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path
import time

import fitz
from PySide6.QtCore import QRect, QSettings, Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QApplication, QWidget

from studio_preferences import PreferenceStore
from studio_shell_dialogs import CommandPaletteDialog
from translation_popover import TranslationPopover


def _make_pdf(path: Path, pages: int = 6) -> None:
    with fitz.open() as doc:
        for idx in range(pages):
            p = doc.new_page(width=595, height=842)
            p.insert_text((72, 100), f"Sample document page {idx + 1} content.", fontsize=12, fontname="helv")
        doc.save(str(path))


def _pump_until(app: QApplication, predicate, timeout_s: float = 3.0) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        app.processEvents()
        if predicate():
            return
        time.sleep(0.02)
    raise AssertionError("Timed out waiting for async UI update")


def test_command_palette_ctrl_k_aliases_and_ranking(monkeypatch):
    monkeypatch.setenv("QUANTORIA_DEVELOPMENT", "1")
    from main import MainWindow

    app = QApplication.instance() or QApplication([])
    win = MainWindow()
    try:
        shortcuts = [sc.toString(QKeySequence.SequenceFormat.PortableText) for sc in win.palette_shortcut_act.shortcuts()]
        assert "Ctrl+K" in shortcuts
        assert "Ctrl+Shift+P" in shortcuts

        dlg = CommandPaletteDialog(win, win)
        try:
            # Verify Turkish/English aliases rank expected tools cleanly
            assert dlg.filter_items("apa") >= 1
            apa_top = [dlg.list_widget.item(i).text() for i in range(min(4, dlg.list_widget.count()))]
            assert any("Tablo" in t for t in apa_top)
            assert any("APA 7" in t for t in apa_top)

            assert dlg.filter_items("tablo") >= 1
            assert "Tablo" in dlg.list_widget.item(0).text()

            assert dlg.filter_items("uyap") >= 1
            assert "sıkıştır" in dlg.list_widget.item(0).text().casefold()

            assert dlg.filter_items("imza") >= 1
            first_titles = [dlg.list_widget.item(i).text().casefold() for i in range(min(3, dlg.list_widget.count()))]
            assert any("imza" in t or "sertifika" in t for t in first_titles)

            assert dlg.filter_items("karart") >= 1
            assert dlg.filter_items("cevir") >= 1
        finally:
            dlg.close()
    finally:
        win.access_timer.stop()
        win.close()
        app.processEvents()


def test_translation_popover_consent_translate_swap_copy_and_note():
    app = QApplication.instance() or QApplication([])
    host = QWidget()
    host.resize(700, 500)
    pop = TranslationPopover(host)
    calls: list[tuple[str, str, str, str]] = []
    notes_emitted: list[str] = []
    pop.add_note_requested.connect(notes_emitted.append)

    def fake_tr(text: str, src: str, dst: str, prov: str) -> str:
        calls.append((text, src, dst, prov))
        return f"[{src}->{dst}@{prov}] {text}"

    try:
        # 1. Declining online consent must block translation & network calls
        pop.consent_checker = lambda _prov: False
        started = pop.show_for_selection(
            "Good morning world",
            QRect(120, 80, 180, 24),
            source="en",
            target="tr",
            provider="google",
            translator_fn=fake_tr,
        )
        assert started is False
        assert calls == []
        assert not pop.isVisible()

        # 2. Approving consent starts worker and populates result_view
        pop.consent_checker = lambda _prov: True
        started = pop.show_for_selection(
            "Good morning world",
            QRect(120, 80, 180, 24),
            source="en",
            target="tr",
            provider="google",
            translator_fn=fake_tr,
        )
        assert started is True
        _pump_until(app, lambda: pop._translated_text != "")
        assert pop.result_view.toPlainText() == "[en->tr@google] Good morning world"
        assert calls[-1] == ("Good morning world", "en", "tr", "google")

        # 3. Copy & Add Note actions
        pop.copy_btn.click()
        assert QApplication.clipboard().text() == "[en->tr@google] Good morning world"
        pop.note_btn.click()
        assert notes_emitted == ["[en->tr@google] Good morning world"]

        # 4. Swap languages re-translates cleanly
        prev_len = len(calls)
        pop.swap_btn.click()
        _pump_until(app, lambda: len(calls) > prev_len and "[tr->en@" in pop._translated_text)
        assert pop.source_combo.currentData() == "tr"
        assert pop.target_combo.currentData() == "en"
    finally:
        pop.shutdown()
        host.close()
        host.deleteLater()
        app.processEvents()


def test_reading_progress_persistence_home_bar_and_resume(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("QUANTORIA_DEVELOPMENT", "1")
    from main import MainWindow

    pdf = tmp_path / "long_study.pdf"
    _make_pdf(pdf, pages=10)

    store = PreferenceStore(QSettings(str(tmp_path / "prog.ini"), QSettings.Format.IniFormat))
    store.remember_view(str(pdf), 4, 1.4, page_count=10)
    assert store.restore_view(str(pdf), 10) == (4, 1.4)
    prog = store.reading_progress(str(pdf))
    assert prog is not None
    assert prog["page"] == 4
    assert prog["page_count"] == 10
    assert prog["percent"] == 50

    app = QApplication.instance() or QApplication([])
    win = MainWindow()
    orig_store = win.preference_store
    win.preference_store = store
    try:
        win.open_path(str(pdf))
        _pump_until(app, lambda: win.current() is not None and win.current().index == 4)
        tab = win.current()
        assert tab.index == 4
        assert abs(tab.zoom - 1.4) < 0.01

        # Advance to page 8 (index 7, 80%), close tab, and inspect HomePage progress metadata
        tab.goto(7)
        app.processEvents()
        win.close_tab(1)
        app.processEvents()
        assert win.home.recent_list.count() >= 1
        item = win.home.recent_list.item(0)
        item_prog = item.data(Qt.ItemDataRole.UserRole + 2)
        assert isinstance(item_prog, dict)
        assert item_prog["page"] == 7
        assert item_prog["page_count"] == 10
        assert item_prog["percent"] == 80

        # Reopen PDF and confirm automatic resume on page 8 (index 7)
        win.open_path(str(pdf))
        _pump_until(app, lambda: win.current() is not None and win.current().index == 7)
        assert win.current().index == 7
    finally:
        win.access_timer.stop()
        win.preference_store = orig_store
        win.close()
        app.processEvents()
