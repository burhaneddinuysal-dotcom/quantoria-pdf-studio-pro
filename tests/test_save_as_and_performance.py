"""Tests for one-click Save As / Save, all features unlocked, and high-performance rendering/open."""
from __future__ import annotations

import json
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import subprocess
import sys
from pathlib import Path

import fitz
import pypdfium2 as pdfium
from PySide6.QtWidgets import QApplication

from export_dialog import ExportDialog
from pdf_rendering import render_page_pixmap
from ui_document_tab import DocumentTab


def _app() -> QApplication:
    return QApplication.instance() or QApplication([])


def _make_sample_pdf(path: Path, pages: int = 3) -> Path:
    with fitz.open() as doc:
        for i in range(pages):
            p = doc.new_page(width=400, height=500)
            p.insert_text((40, 60), f"PAGE_{i + 1}_CONTENT", fontsize=14)
        doc.save(str(path))
    return path


def test_export_dialog_autofills_unique_path_saves_one_click_and_preserves_order(tmp_path: Path):
    _app()
    src = _make_sample_pdf(tmp_path / "rapor.pdf", pages=3)
    existing = tmp_path / "rapor_kopya.pdf"
    existing.write_bytes(b"KEEP_EXISTING")

    dlg = ExportDialog(str(src), 3, 0, page_order=[2, 0, 1])
    try:
        assert not dlg.destination.isReadOnly()
        assert Path(dlg.destination.text()) == tmp_path / "rapor_kopya_2.pdf"
        assert dlg.save_button.text() == "Farklı kaydet"
        assert not dlg.open_folder_button.isEnabled()

        dlg.start_export()
        for _ in range(20):
            if dlg.steps is None:
                break
            dlg.export_next()

        assert dlg.result is not None
        out_path = tmp_path / "rapor_kopya_2.pdf"
        assert out_path.is_file()
        assert dlg.open_folder_button.isEnabled()
        assert existing.read_bytes() == b"KEEP_EXISTING"

        with fitz.open(str(out_path)) as saved:
            texts = [pg.get_text("text") for pg in saved]
        assert "PAGE_3_CONTENT" in texts[0]
        assert "PAGE_1_CONTENT" in texts[1]
        assert "PAGE_2_CONTENT" in texts[2]
    finally:
        dlg.reject()
        dlg.deleteLater()


def test_export_dialog_empty_destination_triggers_file_picker(tmp_path: Path, monkeypatch):
    _app()
    src = _make_sample_pdf(tmp_path / "pick.pdf", pages=1)
    chosen = tmp_path / "picked_copy.pdf"
    dlg = ExportDialog(str(src), 1, 0)
    try:
        dlg.destination.clear()
        calls = []

        def fake_choose():
            calls.append(True)
            dlg.destination.setText(str(chosen))

        monkeypatch.setattr(dlg, "choose_destination", fake_choose)
        dlg.start_export()
        for _ in range(20):
            if dlg.steps is None:
                break
            dlg.export_next()
        assert calls == [True]
        assert chosen.is_file()
        assert dlg.result is not None
    finally:
        dlg.reject()
        dlg.deleteLater()


def test_main_window_save_as_save_notice_and_all_features_unlocked(tmp_path: Path, monkeypatch):
    _app()
    import main as m
    import export_dialog

    src = _make_sample_pdf(tmp_path / "main_save.pdf", pages=2)
    win = m.MainWindow()
    try:
        assert win.license_store.free_edition is True
        assert win.ensure_pro() is True
        win.open_path(str(src))
        QApplication.processEvents()

        # Zero disabled menu or ribbon actions with PDF open
        for top in win.menuBar().actions():
            menu = top.menu()
            if menu is None:
                continue
            for act in menu.actions():
                if not act.isSeparator():
                    assert act.isEnabled(), f"Disabled menu action: {top.text()} -> {act.text()}"
        for act in win.ribbon.actions():
            if not act.isSeparator():
                assert act.isEnabled(), f"Disabled ribbon action: {act.text()}"

        # Even if user has custom ribbon omitting 'ocr', 'Diğer' menu must include it
        win.preference_store.settings.setValue("ribbon/custom_groups", json.dumps({"Dosya": ["open", "save_as"]}))
        win._show_workspace("Dosya")
        more_keys = set()
        for act in win.ribbon.actions():
            w = win.ribbon.widgetForAction(act)
            if w is not None and w.objectName() == "ribbonMoreBtn" and w.menu() is not None:
                more_keys = {a.data() for a in w.menu().actions()}
        assert "ocr" in more_keys
        assert "merge" in more_keys

        # Both save_as(False) and save_notice(False) open ExportDialog cleanly
        opened = []
        monkeypatch.setattr(
            export_dialog.ExportDialog,
            "exec",
            lambda self: (opened.append(self.source), 0)[1],
        )
        win.save_as(False)
        win.save_notice(False)
        assert len(opened) == 2
        assert Path(opened[0]) == src.resolve()
        assert Path(opened[1]) == src.resolve()
    finally:
        win.preference_store.settings.remove("ribbon/custom_groups")
        win.close()
        win.deleteLater()
        QApplication.processEvents()


def test_certificate_tools_lazy_import_skips_pyhanko_on_unsigned_pdf(tmp_path: Path):
    src = _make_sample_pdf(tmp_path / "unsigned.pdf", pages=1)
    root = str(Path(__file__).resolve().parents[1])
    code = (
        "import sys; "
        "from certificate_tools import inspect_signed_status; "
        f"st = inspect_signed_status({str(src)!r}); "
        "assert st['is_signed'] is False; "
        "assert 'pyhanko' not in sys.modules, 'pyhanko was eagerly imported!'; "
        "print('LAZY_OK')"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "LAZY_OK" in proc.stdout


def test_fast_render_channel_order_and_appearance_modes(tmp_path: Path):
    _app()
    pdf = tmp_path / "rgb_test.pdf"
    with fitz.open() as doc:
        page = doc.new_page(width=200, height=200)
        page.draw_rect(fitz.Rect(10, 10, 90, 90), fill=(1, 0, 0), color=None)    # Red
        page.draw_rect(fitz.Rect(110, 10, 190, 90), fill=(0, 1, 0), color=None)  # Green
        page.draw_rect(fitz.Rect(10, 110, 90, 190), fill=(0, 0, 1), color=None)  # Blue
        doc.save(str(pdf))

    with pdfium.PdfDocument(str(pdf)) as doc:
        page = doc[0]
        try:
            for dpr in (1.0, 1.5):
                img = render_page_pixmap(page, 1.0, device_pixel_ratio=dpr, appearance="normal").toImage()
                w, h = img.width(), img.height()
                c_red = img.pixelColor(int(w * 0.25), int(h * 0.25))
                c_green = img.pixelColor(int(w * 0.75), int(h * 0.25))
                c_blue = img.pixelColor(int(w * 0.25), int(h * 0.75))
                c_white = img.pixelColor(int(w * 0.75), int(h * 0.75))
                assert c_red.red() > 220 and c_red.green() < 30 and c_red.blue() < 30
                assert c_green.green() > 220 and c_green.red() < 30 and c_green.blue() < 30
                assert c_blue.blue() > 220 and c_blue.red() < 30 and c_blue.green() < 30
                assert c_white.red() > 240 and c_white.green() > 240 and c_white.blue() > 240

            img_sepia = render_page_pixmap(page, 1.0, appearance="sepia").toImage()
            cs = img_sepia.pixelColor(150, 150)
            assert cs.red() > cs.blue() + 25 and 230 <= cs.red() <= 250

            img_night = render_page_pixmap(page, 1.0, appearance="night").toImage()
            cn = img_night.pixelColor(150, 150)
            assert cn.red() < 45 and cn.green() < 45 and cn.blue() < 45
        finally:
            page.close()


def test_document_tab_pixmap_lru_cache_avoids_redundant_renders(tmp_path: Path, monkeypatch):
    _app()
    import main as m

    pdf = _make_sample_pdf(tmp_path / "cache_test.pdf", pages=2)
    calls = []
    real_fn = m._pixmap_from_page

    def tracked(*args, **kwargs):
        calls.append(kwargs.get("device_pixel_ratio", 1.0))
        return real_fn(*args, **kwargs)

    monkeypatch.setattr(m, "_pixmap_from_page", tracked)
    tab = DocumentTab(str(pdf))
    try:
        tab.resize(600, 600)
        tab.show()
        tab.stack.layout().activate()
        QApplication.processEvents()
        tab._render_visible()
        first_count = len(calls)
        assert first_count >= 1

        # Simulate offscreen label clear on scroll-away and scroll-back
        tab.page_labels[0].clear()
        tab._render_visible()
        assert len(calls) == first_count, "Expected LRU pixmap cache hit without re-rendering"

        # Changing zoom must invalidate render_key and re-render
        tab.zoom = 1.5
        tab._resize_pages()
        assert len(calls) > first_count
    finally:
        tab.close()
        tab.deleteLater()
        QApplication.processEvents()
