"""Tests for Workspace 2.0 shell, Signature Vault, Merge/Watermark Studios, and AGPL Phase 1."""
from __future__ import annotations

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path

from PIL import Image
from pypdf import PdfReader
import pypdfium2 as pdfium
import pytest
from reportlab.pdfgen import canvas
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from document_insights import compare_documents, inspect_document, search_folder
from pdf_core import add_watermark_advanced, merge_advanced
from signature_vault import SignatureVault
from studio_preferences import Preferences, PreferenceStore
from visual_diff import compare_visual, export_visual_diff_html, export_visual_diff_pdf


def _make_pdf(path: Path, pages_text: list[str]) -> Path:
    c = canvas.Canvas(str(path), pagesize=(595, 842))
    for txt in pages_text:
        c.setFont("Helvetica", 12)
        y = 760
        for line in txt.splitlines():
            c.drawString(56, y, line)
            y -= 18
        c.showPage()
    c.save()
    return path


def _make_png(path: Path, size=(120, 50), color=(25, 70, 160, 220)) -> Path:
    img = Image.new("RGBA", size, color)
    img.save(path, format="PNG")
    img.close()
    return path


def test_preference_store_session_and_pins(tmp_path: Path):
    pdf1 = _make_pdf(tmp_path / "one.pdf", ["Page one"])
    pdf2 = _make_pdf(tmp_path / "two.pdf", ["Page two"])
    missing = tmp_path / "gone.pdf"
    settings = QSettings(str(tmp_path / "prefs.ini"), QSettings.Format.IniFormat)
    store = PreferenceStore(settings)

    assert store.load().restore_session is True
    store.save_session(
        [
            {"path": str(pdf1), "page": 0, "zoom": 1.25, "password": "secret"},
            {"path": str(missing), "page": 2, "zoom": 1.0},
            {"path": str(pdf2), "page": 3, "zoom": 0.9},
        ],
        active_index=2,
    )
    loaded, active = store.load_session()
    assert len(loaded) == 2
    assert loaded[0] == {"path": str(pdf1.resolve()), "page": 0, "zoom": 1.25}
    assert "password" not in loaded[0]
    assert active == 1

    assert store.toggle_pin_file(str(pdf1)) is True
    assert store.is_pinned(str(pdf1)) is True
    assert store.pinned_files() == [str(pdf1.resolve())]
    assert store.toggle_pin_file(str(pdf1)) is False
    assert store.pinned_files() == []

    prefs = store.save(Preferences(restore_session=False))
    assert prefs.restore_session is False
    assert store.load().restore_session is False


def test_signature_vault_roundtrip_and_validation(tmp_path: Path):
    vault = SignatureVault(tmp_path / "vault")
    sig_png = _make_png(tmp_path / "my_sig.png")

    rec = vault.save_signature("Ahmet Yılmaz", str(sig_png))
    assert rec["name"] == "Ahmet Yılmaz"
    assert Path(rec["path"]).is_file()
    assert len(vault.list_signatures()) == 1

    bad_txt = tmp_path / "not_img.txt"
    bad_txt.write_text("hello", encoding="utf-8")
    with pytest.raises(ValueError):
        vault.save_signature("Bad", str(bad_txt))

    assert vault.delete_signature(rec["id"]) is True
    assert vault.list_signatures() == []
    assert not Path(rec["path"]).exists()

    st = vault.save_stamp("ÖDENDİ", "#0f766e")
    assert st["label"] == "ÖDENDİ"
    assert len(vault.list_stamps()) == 1
    assert vault.delete_stamp(st["id"]) is True
    assert vault.list_stamps() == []


def test_merge_advanced_ranges_and_bookmarks(tmp_path: Path):
    a = _make_pdf(tmp_path / "doc_a.pdf", ["A1 content", "A2 content", "A3 content"])
    b = _make_pdf(tmp_path / "doc_b.pdf", ["B1 content", "B2 content"])
    out = tmp_path / "merged.pdf"

    merge_advanced(
        [
            {"path": str(a), "pages": "3,1", "title": "Ekler"},
            {"path": str(b), "pages": "2", "title": "Özet"},
        ],
        str(out),
        add_bookmarks=True,
    )
    reader = PdfReader(str(out))
    assert len(reader.pages) == 3
    titles = [item.title for item in reader.outline if hasattr(item, "title")]
    assert titles == ["Ekler", "Özet"]
    if hasattr(reader, "close"):
        reader.close()


def test_add_watermark_advanced_text_and_image(tmp_path: Path):
    src = _make_pdf(tmp_path / "src.pdf", ["First page", "Second page"])
    out_txt = tmp_path / "wm_text.pdf"
    add_watermark_advanced(
        str(src),
        str(out_txt),
        text="GİZLİ ŞİRKET",
        opacity=0.25,
        angle=40.0,
        font_size=40,
        position="tile",
        pages=[0],
    )
    assert out_txt.is_file() and out_txt.stat().st_size > 500
    doc = pdfium.PdfDocument(str(out_txt))
    try:
        assert len(doc) == 2
    finally:
        doc.close()

    logo = _make_png(tmp_path / "logo.png")
    out_img = tmp_path / "wm_img.pdf"
    add_watermark_advanced(
        str(src),
        str(out_img),
        image_path=str(logo),
        opacity=0.35,
        angle=-15.0,
        position="top_right",
    )
    assert out_img.is_file() and out_img.stat().st_size > 500


def test_agpl_phase1_visual_diff_and_document_insights(tmp_path: Path):
    a = _make_pdf(tmp_path / "v1.pdf", ["Contract Clause 100 TL\nAlpha"])
    b = _make_pdf(tmp_path / "v2.pdf", ["Contract Clause 250 TL\nAlpha"])

    diff = compare_visual(str(a), str(b), dpi=90)
    assert diff["different"] is True
    assert diff["changed_pages"] == 1
    assert "100 TL" in diff["pages"][0]["text_diff"]

    diff_pdf = export_visual_diff_pdf(diff, str(tmp_path / "diff_report.pdf"))
    assert diff_pdf.is_file() and len(PdfReader(str(diff_pdf)).pages) == 1

    diff_html = export_visual_diff_html(diff, str(tmp_path / "diff_report.html"))
    assert diff_html.is_file() and "Quantoria PDF" in diff_html.read_text(encoding="utf-8")

    info = inspect_document(str(a))
    assert info["pages"] == 1 and info["text_pages"] == 1 and info["needs_ocr"] is False

    hits = search_folder(str(tmp_path), "Clause")
    assert len(hits) >= 2

    cmp_res = compare_documents(str(a), str(b))
    assert cmp_res["different"] is True and "-Contract Clause 100 TL" in cmp_res["diff"]


def test_workspace2_dialogs_and_main_window_statusbar(tmp_path: Path):
    from main import MainWindow
    from page_placement import PlacementDialog
    from workspace_tools_dialogs import MergeStudioDialog, WatermarkStudioDialog

    app = QApplication.instance() or QApplication([])
    p1 = _make_pdf(tmp_path / "m1.pdf", ["Hello world one", "Page two text"])
    p2 = _make_pdf(tmp_path / "m2.pdf", ["Another document"])
    png = _make_png(tmp_path / "sig.png")

    merge_dlg = MergeStudioDialog(open_paths=[str(p1), str(p2)])
    assert len(merge_dlg.entries()) == 2
    assert merge_dlg.add_bookmarks() is True
    merge_dlg.close()
    merge_dlg.deleteLater()

    wm_dlg = WatermarkStudioDialog(str(p1), 2, 0)
    wm_dlg.text_edit.setText("TASLAK")
    vals = wm_dlg.values()
    assert vals["mode"] == "text" and vals["text"] == "TASLAK"
    wm_dlg.close()
    wm_dlg.deleteLater()

    vault = SignatureVault(tmp_path / "ui_vault")
    vault.save_signature("Kayıtlı İmza", str(png))
    vault.save_stamp("ONAYLI")
    place_sig = PlacementDialog(str(p1), 0, mode="signature", vault=vault)
    assert place_sig.vault_combo.count() == 2
    place_sig.close()
    place_sig.deleteLater()

    place_stamp = PlacementDialog(str(p1), 0, mode="stamp", vault=vault)
    items = [place_stamp.stamp.itemText(i) for i in range(place_stamp.stamp.count())]
    assert "ONAYLI" in items
    place_stamp.close()
    place_stamp.deleteLater()

    win = MainWindow()
    orig_store = win.preference_store
    test_store = PreferenceStore(QSettings(str(tmp_path / "win_sess.ini"), QSettings.Format.IniFormat))
    win.preference_store = test_store
    try:
        win.open_path(str(p1))
        app.processEvents()
        assert "%" in win.doc_stats_label.text()
        assert "dk" in win.doc_stats_label.text()
        assert win.zoom_slider.isEnabled()

        win.zoom_slider.setValue(150)
        app.processEvents()
        assert win.zoom_box.value() == 150

        win.save_current_session()
        saved, active = test_store.load_session()
        assert len(saved) == 1 and saved[0]["path"] == str(p1.resolve()) and active == 0

        # Pinning on HomePage
        test_store.toggle_pin_file(str(p1))
        win.home.refresh_recent()
        assert win.home.recent_list.count() >= 1
        assert win.home.recent_list.item(0).text().startswith("★")

        # Close tab & verify restore_last_session works on isolated store
        win.close_tab(1)
        assert win.tabs.count() == 1
        win.restore_last_session()
        app.processEvents()
        assert win.tabs.count() == 2
    finally:
        win.access_timer.stop()
        win.preference_store = orig_store
        win.close()
        win.deleteLater()
        app.processEvents()


def test_custom_turkish_stamp_and_legacy_utf8_watermark(tmp_path: Path):
    from advanced_pdf_tools import add_stamp
    from pdf_core import add_watermark

    src = _make_pdf(tmp_path / "stamp_src.pdf", ["Sample PDF"])
    out_stamp = tmp_path / "stamped.pdf"
    add_stamp(
        str(src),
        str(out_stamp),
        0,
        (40, 40, 220, 95),
        "ÖDENDİ — ŞİRKET",
        author="Denetçi",
        color="#0f766e",
    )
    assert out_stamp.is_file() and len(PdfReader(str(out_stamp)).pages) == 1
    doc = pdfium.PdfDocument(str(out_stamp))
    try:
        page = doc[0]
        try:
            tp = page.get_textpage()
            try:
                assert "ÖDENDİ" in tp.get_text_range()
            finally:
                tp.close()
        finally:
            page.close()
    finally:
        doc.close()

    out_wm = tmp_path / "wm_legacy.pdf"
    add_watermark(str(src), "GİZLİ — ÖZEL ŞİRKET", str(out_wm))
    assert out_wm.is_file() and out_wm.stat().st_size > 500


def test_security_hardening_tsa_html_diff_and_html_to_pdf(tmp_path: Path):
    from pades_timestamp import validate_tsa_url
    from pdf_creator import create_pdf_from_html_file

    assert validate_tsa_url("") == ""
    assert validate_tsa_url("https://timestamp.digicert.com") == "https://timestamp.digicert.com"
    for bad in (
        "http://timestamp.digicert.com",
        "file:///etc/passwd",
        "https://localhost/tsa",
        "https://127.0.0.1/tsa",
        "https://169.254.169.254/latest/meta-data/",
        "https://10.0.0.1/tsa",
        "https://192.168.1.50/tsa",
        "https://[::1]/tsa",
    ):
        with pytest.raises(ValueError):
            validate_tsa_url(bad)

    fake_diff = {
        "changed_pages": 1,
        "total_pages": 1,
        "pages": [{
            "page": 1,
            "diff_percent": 1.0,
            "changed_regions": 1,
            "text_diff": '<script>alert("xss")</script> & > "',
            "image_a": _make_png(tmp_path / "a.png").read_bytes(),
            "image_b": _make_png(tmp_path / "b.png").read_bytes(),
            "image_overlay": _make_png(tmp_path / "o.png").read_bytes(),
        }],
    }
    html_out = export_visual_diff_html(fake_diff, str(tmp_path / "xss_check.html"))
    rendered = html_out.read_text(encoding="utf-8")
    assert '<script>alert("xss")</script>' not in rendered
    assert "&lt;script&gt;alert(&quot;xss&quot;)&lt;/script&gt;" in rendered

    dirty_html = tmp_path / "dirty.html"
    dirty_html.write_text(
        '<html><body><script>evil()</script><iframe src="https://evil.example"></iframe>'
        '<img src=http://evil.example/x.png><p>Safe Content ĞÜŞİÖÇ</p></body></html>',
        encoding="utf-8",
    )
    pdf_out = create_pdf_from_html_file(str(dirty_html), str(tmp_path / "clean_from_html.pdf"))
    assert pdf_out.is_file() and pdf_out.stat().st_size > 400
