import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path
from types import SimpleNamespace

import fitz
import pypdfium2 as pdfium
import pytest
from PySide6.QtCore import QRectF, QSettings
from PySide6.QtPrintSupport import QPrinter
from PySide6.QtWidgets import QApplication

from licensing import LicenseStore
from print_dialog import (
    PrintPreviewDialog,
    compute_target_rect,
    print_pdf_document,
    render_print_image,
    resolve_print_pages,
)
from store_controller import StoreController


class _FakeOp:
    def __init__(self, result=None, status=1):
        self.status = status
        self.result = result
        self.cancelled = False

    def get_results(self):
        return self.result

    def cancel(self):
        self.cancelled = True


class _FakeStoreBackend:
    def __init__(self, is_active=True):
        self.is_active = is_active
        self.product = SimpleNamespace(store_id="FAKE-ID", price=SimpleNamespace(formatted_price="₺0,00"))

    def add_offline_licenses_changed(self, handler):
        return 1

    def remove_offline_licenses_changed(self, token):
        pass

    def get_app_license_async(self):
        return _FakeOp(SimpleNamespace(is_active=self.is_active, is_trial=False, expiration_date=None))

    def get_store_product_for_current_app_async(self):
        return _FakeOp(SimpleNamespace(extended_error=0, product=self.product))


def _make_sample_pdf(path: Path, count: int = 3) -> Path:
    with fitz.open() as doc:
        for i in range(count):
            # Mix portrait and landscape to exercise auto-orientation
            if i == 1:
                p = doc.new_page(width=842, height=595)
            else:
                p = doc.new_page(width=595, height=842)
            p.draw_rect(fitz.Rect(60, 60, 320, 180), color=(0.1, 0.25, 0.7), fill=(0.15, 0.35, 0.85))
            p.insert_text((80, 130), f"QUANTORIA PRINT TEST PAGE {i + 1}", fontsize=18, color=(1, 1, 1))
            p.insert_text((70, 260), f"Dark ink verification content #{i + 1}", fontsize=14, color=(0, 0, 0))
        doc.save(str(path))
    return path


def _has_non_white_ink(img) -> bool:
    w, h = img.width(), img.height()
    step_x = max(1, w // 60)
    step_y = max(1, h // 60)
    dark = 0
    for y in range(0, h, step_y):
        for x in range(0, w, step_x):
            c = img.pixelColor(x, y)
            if c.red() < 220 or c.green() < 220 or c.blue() < 220:
                dark += 1
                if dark >= 10:
                    return True
    return False


def test_store_startup_defers_restore_and_cli_without_showing_license_dialog(tmp_path: Path, monkeypatch):
    from main import MainWindow

    monkeypatch.delenv("QUANTORIA_DEVELOPMENT", raising=False)
    app = QApplication.instance() or QApplication([])
    pdf_path = _make_sample_pdf(tmp_path / "startup.pdf", count=1)

    win = MainWindow()
    license_prompts = []
    monkeypatch.setattr(win, "show_license", lambda: license_prompts.append(True))

    settings = QSettings(str(tmp_path / "store.ini"), QSettings.Format.IniFormat)
    store = LicenseStore(settings, store_enabled=True)
    backend = _FakeStoreBackend(is_active=True)
    controller = StoreController(store, win, backend=backend)
    controller.changed.connect(win._check_access)
    win.license_store = store
    win.store_controller = controller
    try:
        assert not store.access().allowed
        # Both restore_last_session and CLI startup queue must NOT pop LicenseDialog
        win.restore_last_session()
        win.queue_startup_path(str(pdf_path))
        app.processEvents()
        assert license_prompts == []
        assert win.tabs.count() == 1
        assert win._pending_startup_paths == [str(pdf_path)]

        # Complete Store verification asynchronously
        controller.start()
        controller._poll()  # license reply -> unlocks & queues _flush_pending_startup
        controller._poll()  # product reply
        app.processEvents()
        app.processEvents()

        assert store.access().allowed
        assert license_prompts == []
        assert win.tabs.count() == 2
        assert Path(win.current().path).resolve() == pdf_path.resolve()
    finally:
        controller.close()
        win.close()


def test_resolve_print_pages_and_target_rect():
    assert resolve_print_pages(5, mode="all") == [0, 1, 2, 3, 4]
    assert resolve_print_pages(5, mode="current", current_page=2) == [2]
    assert resolve_print_pages(5, mode="custom", range_text="1, 3-4") == [0, 2, 3]
    assert resolve_print_pages(5, mode="all", subset="odd") == [0, 2, 4]
    assert resolve_print_pages(5, mode="all", subset="even") == [1, 3]
    assert resolve_print_pages(5, mode="custom", range_text="1-4", reverse=True) == [3, 2, 1, 0]

    with pytest.raises(ValueError):
        resolve_print_pages(5, mode="custom", range_text="")
    with pytest.raises(ValueError):
        resolve_print_pages(1, mode="all", subset="even")

    vp = QRectF(0.0, 0.0, 2400.0, 3200.0)
    fit_rect = compute_target_rect(595.0, 842.0, vp, 300.0, scale_mode="fit")
    assert fit_rect.width() <= vp.width() + 0.01
    assert fit_rect.height() <= vp.height() + 0.01
    assert abs((fit_rect.width() / fit_rect.height()) - (595.0 / 842.0)) < 0.01

    actual_rect = compute_target_rect(595.0, 842.0, vp, 300.0, scale_mode="actual")
    expected_w = 595.0 * 300.0 / 72.0
    assert abs(actual_rect.width() - expected_w) < 0.5

    shrink_rect = compute_target_rect(595.0, 842.0, vp, 300.0, scale_mode="shrink")
    assert shrink_rect.width() <= vp.width() + 0.01
    assert shrink_rect.height() <= vp.height() + 0.01

    small_page_shrink = compute_target_rect(200.0, 300.0, vp, 150.0, scale_mode="shrink")
    assert abs(small_page_shrink.width() - (200.0 * 150.0 / 72.0)) < 0.5


def test_print_pdf_document_produces_non_blank_pages(tmp_path: Path):
    app = QApplication.instance() or QApplication([])
    src = _make_sample_pdf(tmp_path / "src.pdf", count=3)
    out_pdf = tmp_path / "printed.pdf"

    pdf_doc = pdfium.PdfDocument(str(src))
    try:
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        printer.setOutputFileName(str(out_pdf))

        count = print_pdf_document(
            pdf_doc,
            printer,
            [0, 2],
            scale_mode="fit",
            orientation="auto",
            grayscale=True,
            dpi=150,
        )
        assert count == 2
    finally:
        pdf_doc.close()

    assert out_pdf.is_file() and out_pdf.stat().st_size > 1000
    with fitz.open(str(out_pdf)) as doc:
        assert len(doc) == 2
        for p in doc:
            pix = p.get_pixmap(dpi=72, alpha=False)
            samples = pix.samples
            # Must contain non-white ink pixels (not blank white)
            non_white = sum(1 for i in range(0, len(samples), 3 * 13) if samples[i] < 220 or samples[i + 1] < 220 or samples[i + 2] < 220)
            assert non_white >= 15


def test_print_preview_dialog_renders_live_preview_and_reacts_to_controls(tmp_path: Path):
    app = QApplication.instance() or QApplication([])
    src = _make_sample_pdf(tmp_path / "preview.pdf", count=2)
    pdf_doc = pdfium.PdfDocument(str(src))
    dlg = PrintPreviewDialog(str(src), pdf_doc, current_page=0, dark_mode=False)
    try:
        img1 = dlg.preview_canvas.preview_image()
        assert img1 is not None and not img1.isNull()
        assert _has_non_white_ink(img1)
        assert "Sayfa 1 (1 / 2)" in dlg.page_label.text()

        # Navigate to landscape page 2
        dlg.next_btn.click()
        app.processEvents()
        assert "Sayfa 2 (2 / 2)" in dlg.page_label.text()
        assert "Yatay" in dlg.info_bar.text()

        # Toggle grayscale
        dlg.color_combo.setCurrentIndex(1)
        app.processEvents()
        assert "Gri Tonlama" in dlg.info_bar.text()
        img_gray = dlg.preview_canvas.preview_image()
        assert img_gray is not None and _has_non_white_ink(img_gray)

        # Custom range
        dlg.rb_custom.setChecked(True)
        dlg.range_edit.setText("2")
        app.processEvents()
        assert "1 sayfa" in dlg.range_status.text()
        assert "Sayfa 2 (1 / 1)" in dlg.page_label.text()

        # Invalid range disables print button cleanly
        dlg.range_edit.setText("99")
        app.processEvents()
        assert not dlg.print_btn.isEnabled()
        assert dlg.preview_canvas.preview_image() is None
    finally:
        dlg.close()
        dlg.deleteLater()
        pdf_doc.close()


def test_print_preview_dialog_translates_in_english_french_and_returns_to_turkish(tmp_path: Path):
    from PySide6.QtWidgets import QCheckBox, QComboBox, QGroupBox, QLabel, QPushButton, QRadioButton, QWidget
    from ui_languages import InterfaceLanguages

    app = QApplication.instance() or QApplication([])
    previous = getattr(app, "_ui_languages", None)
    if previous:
        app.removeEventFilter(previous)
    settings = QSettings(str(tmp_path / "print_lang.ini"), QSettings.Format.IniFormat)
    service = InterfaceLanguages(app, settings)
    app._ui_languages = service

    src = _make_sample_pdf(tmp_path / "i18n_print.pdf", count=2)
    pdf_doc = pdfium.PdfDocument(str(src))
    try:
        for lang_code, expected_heading in (("en", "Print Settings"), ("fr", "Paramètres d’impression")):
            service.set_language(lang_code)
            dlg = PrintPreviewDialog(str(src), pdf_doc, current_page=0, dark_mode=False)
            try:
                dlg.show()
                app.processEvents()
                service.apply()
                untranslated = []
                for w in dlg.findChildren(QWidget):
                    if isinstance(w, QGroupBox):
                        t = w.title()
                        if any(ch in t for ch in "çğıöşüÇĞİÖŞÜ") or t == "Yazıcı":
                            untranslated.append(("GroupBox", t))
                    elif isinstance(w, (QLabel, QPushButton, QRadioButton, QCheckBox)):
                        t = w.text()
                        if any(ch in t for ch in "çğıöşüÇĞİÖŞÜ") or t in ("Yazdır", "Harmanla", "Kopya:", "Renk:", "Kalite:"):
                            untranslated.append((type(w).__name__, t))
                    elif isinstance(w, QComboBox) and not w.property("interfaceUserItems"):
                        for i in range(w.count()):
                            t = w.itemText(i)
                            if any(ch in t for ch in "çğıöşüÇĞİÖŞÜ") or t in ("Tümü", "Renkli", "Dikey", "Yatay"):
                                untranslated.append(("ComboItem", t))
                # Ignore printer names/titles that might be OS-localized
                untranslated = [(k, v) for (k, v) in untranslated if "Canon" not in v and "Microsoft" not in v]
                assert not untranslated, f"Untranslated under {lang_code}: {untranslated}"
                assert any(lbl.text() == expected_heading for lbl in dlg.findChildren(QLabel))
            finally:
                dlg.close()
                dlg.deleteLater()
                app.processEvents()

        service.set_language("tr")
        dlg_tr = PrintPreviewDialog(str(src), pdf_doc, current_page=0, dark_mode=False)
        try:
            dlg_tr.show()
            app.processEvents()
            service.apply()
            assert any(lbl.text() == "Yazdırma Ayarları" for lbl in dlg_tr.findChildren(QLabel))
            assert dlg_tr.print_btn.text() == "Yazdır"
        finally:
            dlg_tr.close()
            dlg_tr.deleteLater()
            app.processEvents()
    finally:
        service.code = "tr"
        service.apply()
        app.removeEventFilter(service)
        if previous:
            app._ui_languages = previous
            app.installEventFilter(previous)
        else:
            del app._ui_languages
        service.deleteLater()
        pdf_doc.close()


def test_free_edition_main_window_never_shows_store_purchase_popup(monkeypatch):
    from license_dialog import LicenseDialog
    from main import MainWindow

    monkeypatch.delenv("QUANTORIA_DEVELOPMENT", raising=False)
    app = QApplication.instance() or QApplication([])
    win = MainWindow()
    prompts = []
    monkeypatch.setattr(win, "show_license", lambda *a, **kw: prompts.append(True))
    try:
        assert win.license_store.free_edition is True
        assert win.license_store.store_mode is False
        assert win.store_controller is None
        assert win.license_store.access().allowed is True
        assert win.license_store.current().pro is True
        assert win.ensure_pro() is True
        assert win.license_status.isHidden() is True
        assert prompts == []

        dlg = LicenseDialog(win.license_store, win)
        try:
            assert "AGPL-3.0-or-later" in dlg.status.text()
            assert dlg.buy.isHidden() is True
            assert dlg.restore.isHidden() is True
            assert dlg.price.isHidden() is True
            assert dlg.sale.isHidden() is True
        finally:
            dlg.close()
            dlg.deleteLater()
            app.processEvents()
    finally:
        win.close()


def test_store_mode_busy_and_auto_close_on_unlock(tmp_path: Path, monkeypatch):
    from license_dialog import LicenseDialog
    from main import MainWindow
    from store_licensing import StoreLicense

    monkeypatch.delenv("QUANTORIA_DEVELOPMENT", raising=False)
    app = QApplication.instance() or QApplication([])
    win = MainWindow()
    prompts = []
    monkeypatch.setattr(win, "show_license", lambda *a, **kw: prompts.append((a, kw)))
    settings = QSettings(str(tmp_path / "store_busy.ini"), QSettings.Format.IniFormat)
    store = LicenseStore(settings, store_enabled=True)
    backend = _FakeStoreBackend(is_active=True)
    controller = StoreController(store, win, backend=backend)
    win.license_store = store
    win.store_controller = controller
    try:
        # Mark operation in-flight: ensure_pro must NOT pop LicenseDialog
        controller.operation = _FakeOp(status=0)
        controller.operation_kind = "license"
        assert controller.busy is True
        assert win.ensure_pro() is False
        assert prompts == []

        # Auto-close LicenseDialog once Store verification unlocks access
        controller.operation = None
        dlg = LicenseDialog(store, win, auto_close_on_unlock=True)
        accepted = []
        monkeypatch.setattr(dlg, "accept", lambda: accepted.append(True))
        try:
            dlg.show()
            app.processEvents()
            store.store_license = StoreLicense(active=True, trial=False)
            dlg.refresh()
            assert accepted == [True]
        finally:
            dlg.close()
            dlg.deleteLater()
            app.processEvents()
    finally:
        controller.close()
        win.close()


def test_print_pdf_document_resets_stale_viewport_on_orientation_change(tmp_path: Path):
    from PySide6.QtCore import QRect
    from print_dialog import _painter_page_area

    class _FakePainter:
        def __init__(self, vp: QRect):
            self._vp = vp
            self.viewport_calls = []
            self.window_calls = []

        def viewport(self):
            return self._vp

        def setViewport(self, x, y, w, h):
            self.viewport_calls.append((x, y, w, h))
            self._vp = QRect(x, y, w, h)

        def setWindow(self, x, y, w, h):
            self.window_calls.append((x, y, w, h))

    class _FakePrinter:
        def __init__(self, pr: QRectF):
            self._pr = pr

        def pageRect(self, _unit):
            return self._pr

    fp = _FakePainter(QRect(0, 0, 2395, 3424))
    pr = _FakePrinter(QRectF(42.0, 42.0, 3424.0, 2395.0))
    area = _painter_page_area(pr, fp)
    assert area == QRectF(0.0, 0.0, 3424.0, 2395.0)
    assert fp.viewport_calls == [(0, 0, 3424, 2395)]
    assert fp.window_calls == [(0, 0, 3424, 2395)]

    # End-to-end mixed Portrait + Landscape PDF print check
    app = QApplication.instance() or QApplication([])
    src = _make_sample_pdf(tmp_path / "mixed_orient.pdf", count=2)
    out_pdf = tmp_path / "mixed_out.pdf"
    pdf_doc = pdfium.PdfDocument(str(src))
    try:
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        printer.setOutputFileName(str(out_pdf))
        count = print_pdf_document(pdf_doc, printer, [0, 1], scale_mode="fit", orientation="auto", dpi=150)
        assert count == 2
    finally:
        pdf_doc.close()

    with fitz.open(str(out_pdf)) as doc:
        assert len(doc) == 2
        assert doc[0].rect.height > doc[0].rect.width
        assert doc[1].rect.width > doc[1].rect.height
        for p in doc:
            pix = p.get_pixmap(dpi=72, alpha=False)
            samples = pix.samples
            non_white = sum(
                1 for i in range(0, len(samples), 3 * 13)
                if samples[i] < 220 or samples[i + 1] < 220 or samples[i + 2] < 220
            )
            assert non_white >= 15


def test_print_pdf_document_software_copies_and_lazy_on_started(tmp_path: Path, monkeypatch):
    import print_dialog

    app = QApplication.instance() or QApplication([])
    src = _make_sample_pdf(tmp_path / "copies.pdf", count=2)
    pdf_doc = pdfium.PdfDocument(str(src))
    try:
        # 1) Inactive + Aborted printer returns 0 without firing on_started
        started_calls = []

        class _AbortedPainter:
            def __init__(self, _printer):
                pass

            def isActive(self):
                return False

        class _AbortedPrinter:
            def copyCount(self):
                return 1

            def supportsMultipleCopies(self):
                return True

            def setColorMode(self, _m):
                pass

            def setPageOrientation(self, _o):
                pass

            def printerState(self):
                return QPrinter.PrinterState.Aborted

        monkeypatch.setattr(print_dialog, "QPainter", _AbortedPainter)
        assert print_pdf_document(
            pdf_doc, _AbortedPrinter(), [0], on_started=lambda n: started_calls.append(n)
        ) == 0
        assert started_calls == []

        # 2) Software multi-copy fallback for collated and uncollated orders
        monkeypatch.undo()
        for collated, expected_order in ((True, [0, 1, 0, 1]), (False, [0, 0, 1, 1])):
            rendered_order = []
            orig_render = print_dialog.render_print_image

            def _track_render(doc, idx, **kw):
                rendered_order.append(idx)
                return orig_render(doc, idx, **kw)

            monkeypatch.setattr(print_dialog, "render_print_image", _track_render)
            out_pdf = tmp_path / f"sw_copy_{collated}.pdf"
            printer = QPrinter(QPrinter.PrinterMode.HighResolution)
            printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
            printer.setOutputFileName(str(out_pdf))
            printer.setCopyCount(2)
            printer.setCollateCopies(collated)
            monkeypatch.setattr(printer, "supportsMultipleCopies", lambda: False)

            started = []
            progress = []
            count = print_pdf_document(
                pdf_doc,
                printer,
                [0, 1],
                dpi=72,
                on_started=lambda total: started.append(total),
                progress_cb=lambda done, total: progress.append((done, total)),
            )
            assert count == 4
            assert started == [4]
            assert progress == [(1, 4), (2, 4), (3, 4), (4, 4)]
            assert printer.copyCount() == 2
            # Because images are cached during software multi-copy, each page renders once
            assert rendered_order == [0, 1]
            with fitz.open(str(out_pdf)) as doc:
                assert len(doc) == 4
            monkeypatch.setattr(print_dialog, "render_print_image", orig_render)
    finally:
        pdf_doc.close()


def test_print_preview_dialog_never_blocks_gui_for_printer_caps_and_disables_unsupported_duplex(tmp_path: Path, monkeypatch):
    import print_dialog
    from PySide6.QtGui import QPageSize
    from PySide6.QtPrintSupport import QPrinterInfo

    app = QApplication.instance() or QApplication([])
    print_dialog.clear_printer_caps_cache()
    src = _make_sample_pdf(tmp_path / "caps.pdf", count=1)
    pdf_doc = pdfium.PdfDocument(str(src))

    fake_info = SimpleNamespace(
        printerName=lambda: "Mock Mono Printer",
        isNull=lambda: False,
        defaultPageSize=lambda: (_ for _ in ()).throw(AssertionError("defaultPageSize must not run on GUI thread")),
    )
    monkeypatch.setattr(QPrinterInfo, "availablePrinters", staticmethod(lambda: [fake_info]))
    monkeypatch.setattr(QPrinterInfo, "defaultPrinterName", staticmethod(lambda: "Mock Mono Printer"))

    probe_calls = []

    def _fake_probe(name: str):
        probe_calls.append(name)
        return (QPageSize(QPageSize.PageSizeId.Letter), (QPrinter.DuplexMode.DuplexNone,))

    monkeypatch.setattr(print_dialog, "_probe_printer_caps", _fake_probe)

    dlg = PrintPreviewDialog(str(src), pdf_doc, current_page=0, dark_mode=False)
    try:
        # Allow daemon thread to finish and queued signal to deliver
        import time
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline and dlg.duplex_combo.isEnabled():
            app.processEvents()
            time.sleep(0.01)

        assert probe_calls == ["Mock Mono Printer"]
        assert not dlg.duplex_combo.isEnabled()
        assert dlg.duplex_combo.currentData() == QPrinter.DuplexMode.DuplexNone
        assert "Letter" in dlg.info_bar.text()
    finally:
        dlg.close()
        dlg.deleteLater()
        pdf_doc.close()
        print_dialog.clear_printer_caps_cache()


def test_native_properties_sync_preserves_duplex_color_and_custom_dpi(tmp_path: Path, monkeypatch):
    import print_dialog
    from PySide6.QtPrintSupport import QPrintDialog

    app = QApplication.instance() or QApplication([])
    print_dialog.clear_printer_caps_cache()
    src = _make_sample_pdf(tmp_path / "native_props.pdf", count=1)
    pdf_doc = pdfium.PdfDocument(str(src))

    class _FakeNativeDialog:
        DialogCode = QPrintDialog.DialogCode

        def __init__(self, printer, _parent=None):
            self._printer = printer

        def setWindowTitle(self, _title):
            pass

        def exec(self):
            self._printer.setCopyCount(3)
            self._printer.setCollateCopies(False)
            self._printer.setColorMode(QPrinter.ColorMode.GrayScale)
            self._printer.setDuplex(QPrinter.DuplexMode.DuplexLongSide)
            self._printer.setResolution(600)
            return QPrintDialog.DialogCode.Accepted

    monkeypatch.setattr(print_dialog, "QPrintDialog", _FakeNativeDialog)
    dlg = PrintPreviewDialog(str(src), pdf_doc, current_page=0, dark_mode=False)
    try:
        dlg._open_native_properties()
        assert dlg.copies_spin.value() == 3
        assert dlg.collate_chk.isChecked() is False
        assert dlg.color_combo.currentData() is True
        assert dlg.duplex_combo.currentData() == QPrinter.DuplexMode.DuplexLongSide
        assert dlg._custom_dpi == 600

        rebuilt = dlg._build_printer()
        assert rebuilt.copyCount() == 3
        assert rebuilt.collateCopies() is False
        assert rebuilt.colorMode() == QPrinter.ColorMode.GrayScale
        assert rebuilt.duplex() == QPrinter.DuplexMode.DuplexLongSide
        assert rebuilt.resolution() == 600
    finally:
        dlg.close()
        dlg.deleteLater()
        pdf_doc.close()
