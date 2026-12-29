"""KOMUT 12 — Wrong-password retry flow and TR/EN error/success notification consistency."""
from __future__ import annotations

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path

import fitz
import pytest
from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox

import main as main_mod


def _app() -> QApplication:
    return QApplication.instance() or QApplication([])


def _make_pdf(path: Path, *, password: str | None = None) -> Path:
    with fitz.open() as d:
        p = d.new_page(width=595, height=842)
        p.insert_text((72, 100), "Dil ve hata mesaji testi", fontsize=14, fontname="helv")
        if password:
            d.save(
                str(path),
                encryption=fitz.PDF_ENCRYPT_AES_256,
                user_pw=password,
                owner_pw=password,
            )
        else:
            d.save(str(path))
    return path


def _new_window(monkeypatch):
    _app()
    win = main_mod.MainWindow()
    monkeypatch.setattr(win, "ensure_pro", lambda: True)
    win.interface_languages.set_language("tr")
    return win


def _close_window(win):
    try:
        win.interface_languages.set_language("tr")
    except Exception:
        pass
    for idx in range(win.tabs.count() - 1, 0, -1):
        win.close_tab(idx)
    win.close()
    win.deleteLater()
    QApplication.processEvents()


@pytest.mark.parametrize("lang", ["tr", "en"])
def test_wrong_password_retry_flow_in_turkish_and_english(tmp_path: Path, monkeypatch, lang: str):
    pdf = _make_pdf(tmp_path / f"locked_{lang}.pdf", password="CorrectPassword!")
    win = _new_window(monkeypatch)
    try:
        win.interface_languages.set_language(lang)
        criticals = []
        warnings = []
        monkeypatch.setattr(QMessageBox, "critical", lambda *a, **kw: criticals.append(a))
        monkeypatch.setattr(QMessageBox, "warning", lambda *a, **kw: warnings.append(a))

        # 1) Two wrong passwords then correct password succeeds cleanly
        prompts = []
        answers = iter([("wrong1", True), ("wrong2", True), ("CorrectPassword!", True)])

        def _fake_get_text(_parent, title, label, _mode):
            prompts.append((title, label))
            return next(answers)

        monkeypatch.setattr(QInputDialog, "getText", _fake_get_text)
        tab = win.open_path(str(pdf))
        assert tab is not None
        assert criticals == []
        assert warnings == []
        assert len(prompts) == 3
        assert "(2/5)" in prompts[1][1]
        assert "(3/5)" in prompts[2][1]
        if lang == "tr":
            assert "Parola hatalı" in prompts[1][1]
        else:
            assert "Incorrect password" in prompts[1][1]
            assert "Parola" not in prompts[1][1]
            assert "hatalı" not in prompts[1][1]

        # Close tab to test cancel and exhausted retries
        win.close_tab(1)

        # 2) Cancel on retry exits cleanly with no error modal
        cancel_answers = iter([("wrong", True), ("", False)])
        monkeypatch.setattr(QInputDialog, "getText", lambda *_a: next(cancel_answers))
        assert win.open_path(str(pdf)) is None
        assert criticals == []
        assert warnings == []

        # 3) Exhausting 5 wrong passwords shows localized warning
        monkeypatch.setattr(QInputDialog, "getText", lambda *_a: ("still-wrong", True))
        assert win.open_path(str(pdf)) is None
        assert criticals == []
        assert len(warnings) == 1
        w_title, w_body = warnings[0][1], warnings[0][2]
        if lang == "tr":
            assert "PDF açılamadı" in w_title
            assert "hatalı girildi" in w_body
        else:
            assert "Cannot open PDF" in w_title
            assert "incorrectly too many times" in w_body
            assert "açılamadı" not in w_title
            assert "hatalı" not in w_body
    finally:
        _close_window(win)


def test_notifications_status_and_errors_after_language_switch_tr_and_en(tmp_path: Path, monkeypatch):
    src = _make_pdf(tmp_path / "doc.pdf")
    out_ok = tmp_path / "doc_ok.pdf"
    out_err = tmp_path / "doc_err.pdf"
    win = _new_window(monkeypatch)
    criticals = []
    monkeypatch.setattr(QMessageBox, "critical", lambda *a, **kw: criticals.append(a))

    def _copy_ok(s: str, o: str) -> str:
        Path(o).write_bytes(Path(s).read_bytes())
        return o

    def _fail_op(_s: str, _o: str) -> str:
        raise ValueError("Kaynak PDF üzerine yazılamaz.")

    try:
        win.open_path(str(src))
        QApplication.processEvents()

        # Switch to English and check live status refresh + notifications + error modal
        win.interface_languages.set_language("en")
        assert "Page 1/1" in win.doc_stats_label.text()
        assert "Local" in win.doc_stats_label.text()
        assert "Sayfa" not in win.doc_stats_label.text()
        assert "Yerel" not in win.doc_stats_label.text()

        win.set_page_appearance("sepia")
        assert "Reading mode: Sepia" in win.statusBar().currentMessage()

        win.select_all_page()
        sel_en = win.statusBar().currentMessage()
        assert "full page" in sel_en and "words" in sel_en and "chars" in sel_en
        assert "tüm sayfa" not in sel_en and "kelime" not in sel_en

        win._run_op("PDF notu", _copy_ok, str(src), str(out_ok))
        assert "PDF note" in win.statusBar().currentMessage()
        assert "Completed" in win.statusBar().currentMessage()
        assert "tamamlandı" not in win.statusBar().currentMessage()

        win._run_op("PDF notu", _fail_op, str(src), str(out_err))
        assert len(criticals) == 1
        assert "PDF note — Failed" in criticals[0][1]
        assert "Cannot overwrite source PDF." in criticals[0][2]
        assert "Source file was preserved" in criticals[0][2]
        assert "Kaynak dosya" not in criticals[0][2]

        # Switch back to Turkish and confirm full Turkish consistency
        criticals.clear()
        win.interface_languages.set_language("tr")
        assert "Sayfa 1/1" in win.doc_stats_label.text()
        assert "Yerel" in win.doc_stats_label.text()

        win.set_page_appearance("normal")
        assert "Okuma modu: Normal" in win.statusBar().currentMessage()

        win._run_op("PDF notu", _fail_op, str(src), str(out_err))
        assert len(criticals) == 1
        assert "PDF notu — Başarısız" in criticals[0][1]
        assert "Kaynak PDF üzerine yazılamaz." in criticals[0][2]
        assert "Kaynak dosya korundu" in criticals[0][2]
    finally:
        _close_window(win)
