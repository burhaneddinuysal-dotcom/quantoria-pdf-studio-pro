"""Capture crisp 1920x1080 Microsoft Store listing screenshots in TR and EN."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys
import tempfile


def _flush(app, ms: int = 250) -> None:
    from PySide6.QtCore import QEventLoop, QTimer

    app.processEvents()
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()
    app.processEvents()


def _save_grab(pixmap, out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    ok = pixmap.save(str(out_path), "PNG")
    if not ok or not out_path.is_file():
        raise RuntimeError(f"Failed to save screenshot: {out_path}")
    size = out_path.stat().st_size
    w, h = pixmap.width(), pixmap.height()
    if (w, h) != (1920, 1080) or size <= 2_000:
        raise RuntimeError(f"Invalid screenshot {out_path}: {w}x{h}, {size} bytes")
    print(f"OK  {out_path}  ({w}x{h}, {size / 1024:.1f} KiB)")


def _composite_dialog(base_pm, dlg_pm):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor, QPainter, QPixmap

    composed = QPixmap(base_pm)
    painter = QPainter(composed)
    painter.fillRect(composed.rect(), QColor(15, 23, 42, 115))
    x = max(0, (composed.width() - dlg_pm.width()) // 2)
    y = max(0, (composed.height() - dlg_pm.height()) // 2)
    painter.drawPixmap(x, y, dlg_pm)
    painter.end()
    return composed


def capture_all(root: Path, languages: tuple[str, ...] = ("tr", "en")) -> list[Path]:
    root = root.resolve()
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))

    os.environ["QUANTORIA_DEVELOPMENT"] = "1"
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication

    saved: list[Path] = []
    with tempfile.TemporaryDirectory(prefix="quantoria-store-shots-") as tmp_dir:
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, tmp_dir)

        app = QApplication.instance() or QApplication([])
        from main import MainWindow
        from tool_center import ToolCenter

        contract_pdf = root / "demo_paket" / "01_sozlesme_v1.pdf"
        catalog_pdf = root / "demo_paket" / "04_gorsel_katalog_buyuk.pdf"
        if not contract_pdf.is_file() or not catalog_pdf.is_file():
            raise FileNotFoundError("demo_paket PDFs not found for Store screenshot capture")

        win = MainWindow()
        win.resize(1920, 1080)
        win.show()
        _flush(app, 350)

        for lang in languages:
            out_dir = root / "store" / "listing" / "screenshots" / lang
            while win.tabs.count() > 1:
                extra = win.tabs.widget(1)
                win.tabs.removeTab(1)
                if extra is not None:
                    extra.deleteLater()
            _flush(app, 150)

            win.interface_languages.set_language(lang)
            if lang != "tr":
                win.interface_languages.apply()
            _flush(app, 350)

            # Reset baseline visual state
            if getattr(win, "dark_mode", False):
                win.toggle_dark_theme(False)
            if hasattr(win, "speech_bar") and win.speech_bar.isVisible():
                win.speech_bar.hide()
            if hasattr(win, "inspector_panel") and win.inspector_panel.isVisible():
                win.inspector_panel.hide()

            # 1. Home dashboard
            win.tabs.setCurrentIndex(0)
            if lang != "tr":
                win.interface_languages.apply()
            _flush(app, 300)
            _save_grab(win.grab(), out_dir / "01_home_dashboard.png")
            saved.append(out_dir / "01_home_dashboard.png")

            # 2. Document workspace + Inspector panel
            tab_contract = win.open_path(str(contract_pdf))
            _flush(app, 650)
            if hasattr(win, "inspector_panel") and not win.inspector_panel.isVisible():
                win.toggle_inspector_panel()
            if lang != "tr":
                win.interface_languages.apply()
            _flush(app, 450)
            _save_grab(win.grab(), out_dir / "02_document_workspace_contract.png")
            saved.append(out_dir / "02_document_workspace_contract.png")

            # 3. Offline Read Aloud / Speech bar
            if hasattr(win, "inspector_panel") and win.inspector_panel.isVisible():
                win.inspector_panel.hide()
            if hasattr(win, "speech_bar") and not win.speech_bar.isVisible():
                win.toggle_speech_bar()
            if lang != "tr":
                win.interface_languages.apply()
            _flush(app, 450)
            _save_grab(win.grab(), out_dir / "03_read_aloud_speech_bar.png")
            saved.append(out_dir / "03_read_aloud_speech_bar.png")

            # 4. Dark theme + visual catalog PDF
            if hasattr(win, "speech_bar") and win.speech_bar.isVisible():
                win.speech_bar.hide()
            tab_catalog = win.open_path(str(catalog_pdf))
            win.toggle_dark_theme(True)
            if lang != "tr":
                win.interface_languages.apply()
            _flush(app, 700)
            _save_grab(win.grab(), out_dir / "04_dark_theme_visual_catalog.png")
            saved.append(out_dir / "04_dark_theme_visual_catalog.png")

            # 5. Tool Center overlay on clean light workspace
            win.toggle_dark_theme(False)
            if tab_contract is not None:
                win.tabs.setCurrentWidget(tab_contract)
            _flush(app, 350)
            base_pm = win.grab()

            dlg = ToolCenter(win, win.preference_store.settings)
            dlg.resize(1240, 820)
            dlg.show()
            if lang != "tr":
                win.interface_languages.apply()
            _flush(app, 350)
            dlg_pm = dlg.grab()
            dlg.close()
            dlg.deleteLater()
            _flush(app, 100)

            _save_grab(_composite_dialog(base_pm, dlg_pm), out_dir / "05_tool_center.png")
            saved.append(out_dir / "05_tool_center.png")

            # Close catalog tab cleanly before next language pass
            if tab_catalog is not None:
                idx = win.tabs.indexOf(tab_catalog)
                if idx > 0:
                    win.tabs.removeTab(idx)
                    tab_catalog.deleteLater()
            if tab_contract is not None:
                idx = win.tabs.indexOf(tab_contract)
                if idx > 0:
                    win.tabs.removeTab(idx)
                    tab_contract.deleteLater()
            _flush(app, 150)

        win.close()
        win.deleteLater()
        _flush(app, 100)
    return saved


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Capture 1920x1080 Microsoft Store screenshots")
    parser.add_argument("--root", default=str(Path(__file__).resolve().parents[1]))
    args = parser.parse_args(argv)
    capture_all(Path(args.root))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
