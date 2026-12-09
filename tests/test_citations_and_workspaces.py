"""Tests for 1-click APA 7 / BibTeX / RIS citations, quoted citations, and named Workspace Sessions."""
from __future__ import annotations

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path

import fitz
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QMessageBox

from citation_dialog import CitationDialog
from citation_tools import (
    extract_reference_metadata, format_apa7, format_bibtex, format_quote,
    format_ris, parse_authors, save_overrides,
)
from studio_preferences import PreferenceStore
from workspaces_dialog import WorkspacesDialog


def _make_article_pdf(
    path: Path,
    *,
    title: str = "Yapay Zeka ve Hukuk",
    author: str = "Yılmaz, Ayşe; Kaya, Mehmet",
    text: str = "Bu çalışma 2024 yılında yayınlanmıştır.\nDOI: 10.1234/quantoria.2024.09\nBirinci cümle.",
    pages: int = 4,
) -> Path:
    with fitz.open() as doc:
        doc.set_metadata({"title": title, "author": author})
        for idx in range(pages):
            p = doc.new_page(width=595, height=842)
            p.insert_text((72, 90), text if idx == 0 else f"Page {idx + 1} body words here.", fontsize=11, fontname="helv")
        doc.save(str(path))
    return path


def test_citation_formatting_apa7_bibtex_ris_and_quote(tmp_path: Path):
    assert [a["family"] for a in parse_authors("Yılmaz, Ayşe; Kaya, Mehmet")] == ["Yılmaz", "Kaya"]
    assert [a["family"] for a in parse_authors("Ada Lovelace and Alan Turing")] == ["Lovelace", "Turing"]

    pdf = _make_article_pdf(tmp_path / "article.pdf")
    settings = QSettings(str(tmp_path / "cite.ini"), QSettings.Format.IniFormat)
    meta = extract_reference_metadata(str(pdf), settings=settings)
    assert meta["title"] == "Yapay Zeka ve Hukuk"
    assert meta["doi"] == "10.1234/quantoria.2024.09"
    assert meta["year"] == "2024"
    assert len(meta["authors"]) == 2

    meta["journal"] = "Bilişim Hukuku Dergisi"
    meta["volume"] = "12"
    meta["issue"] = "3"
    meta["pages"] = "45-62"
    save_overrides(settings, str(pdf), meta)

    reloaded = extract_reference_metadata(str(pdf), settings=settings)
    assert reloaded["journal"] == "Bilişim Hukuku Dergisi"
    assert reloaded["volume"] == "12"

    apa_plain = format_apa7(reloaded, html=False)
    apa_html = format_apa7(reloaded, html=True)
    assert "Yılmaz, A., & Kaya, M. (2024)." in apa_plain
    assert "45–62." in apa_plain
    assert "https://doi.org/10.1234/quantoria.2024.09" in apa_plain
    assert "<i>Bilişim Hukuku Dergisi</i>, <i>12</i>(3)" in apa_html

    quote_short = format_quote("Karar destek sistemleri şeffaf olmalıdır.", reloaded, pages=4)
    assert quote_short == "“Karar destek sistemleri şeffaf olmalıdır.” (Yılmaz & Kaya, 2024, s. 4)"

    quote_range = format_quote("Çok sayfalı ifade.", reloaded, pages=(4, 5))
    assert "(Yılmaz & Kaya, 2024, ss. 4–5)" in quote_range

    long_45 = " ".join(["kelime"] * 45)
    quote_block = format_quote(long_45, reloaded, pages=7)
    assert quote_block.startswith("    ") and "\n    (Yılmaz & Kaya, 2024, s. 7)" in quote_block

    bib = format_bibtex(reloaded)
    assert "@article{yilmaz2024" in bib
    assert "journal = {Bilişim Hukuku Dergisi}" in bib
    assert "pages = {45--62}" in bib

    ris = format_ris(reloaded)
    assert "TY  - JOUR" in ris and "SP  - 45" in ris and "EP  - 62" in ris and "ER  - " in ris


def test_citation_dialog_crossref_and_rich_copy(tmp_path: Path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    pdf = _make_article_pdf(tmp_path / "cr_article.pdf")
    settings = QSettings(str(tmp_path / "dlg_cite.ini"), QSettings.Format.IniFormat)

    monkeypatch.setattr(QMessageBox, "question", lambda *a, **kw: QMessageBox.StandardButton.Yes)

    def fake_crossref(doi: str) -> dict:
        return {
            "title": "AI Governance Review",
            "authors": [{"family": "Turing", "given": "Alan"}, {"family": "Lovelace", "given": "Ada"}],
            "journal": "Computing Quarterly",
            "volume": "8",
            "issue": "2",
            "pages": "101-120",
            "year": "2025",
            "publisher": "Quantoria Press",
            "doi": doi,
            "url": f"https://doi.org/{doi}",
        }

    dlg = CitationDialog(
        pdf,
        settings=settings,
        selected_text="Algorithms require auditability.",
        selected_pages=3,
        crossref_fetcher=fake_crossref,
    )
    try:
        dlg.enrich_from_crossref()
        assert dlg.journal_edit.text() == "Computing Quarterly"
        assert "Computing Quarterly" in dlg.apa_view.toPlainText()

        dlg.copy_apa7()
        mime = QApplication.clipboard().mimeData()
        assert "Computing Quarterly" in mime.text()
        assert "<i>Computing Quarterly</i>" in mime.html()

        dlg.copy_bibtex()
        assert "@article{" in QApplication.clipboard().text()

        dlg.copy_quote()
        assert "(Turing & Lovelace, 2025," in QApplication.clipboard().text()
    finally:
        dlg.close()
        app.processEvents()


def test_named_workspaces_roundtrip_and_main_window_restore(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("QUANTORIA_DEVELOPMENT", "1")
    from main import MainWindow

    p1 = _make_article_pdf(tmp_path / "doc1.pdf", title="Birinci", pages=5)
    p2 = _make_article_pdf(tmp_path / "doc2.pdf", title="İkinci", pages=6)
    p3 = _make_article_pdf(tmp_path / "doc3.pdf", title="Üçüncü", pages=4)

    settings = QSettings(str(tmp_path / "ws.ini"), QSettings.Format.IniFormat)
    store = PreferenceStore(settings)

    ws = store.save_workspace(
        "Tez Literatürü",
        [
            {"path": str(p1), "page": 2, "zoom": 1.3, "password": "secret"},
            {"path": str(p2), "page": 4, "zoom": 1.1},
            {"path": str(p3), "page": 1, "zoom": 1.5},
        ],
        active_index=1,
    )
    assert ws["name"] == "Tez Literatürü"
    assert len(ws["tabs"]) == 3
    assert "password" not in ws["tabs"][0]

    renamed = store.rename_workspace(ws["id"], "Doktora Tezi")
    assert renamed["name"] == "Doktora Tezi"
    assert store.get_workspace(ws["id"])["name"] == "Doktora Tezi"

    app = QApplication.instance() or QApplication([])
    win = MainWindow()
    orig_store = win.preference_store
    win.preference_store = store
    try:
        win.open_workspace(ws["id"], replace_existing=True)
        app.processEvents()
        assert win.tabs.count() == 4  # Home + 3 workspace PDFs
        assert Path(win.current().path).name == "doc2.pdf"
        assert win.current().index == 4
        assert abs(win.current().zoom - 1.1) < 0.01

        # Select text on active tab and test 1-click copy_selection_as_quote
        tab = win.current()
        tab.selection = (4, "Seçilmiş önemli bulgu.", ((72.0, 80.0, 200.0, 95.0), [(72.0, 80.0, 200.0, 95.0)]))
        tab.selection_pages = {4: tab.selection[2]}
        win.copy_selection_as_quote()
        assert "Seçilmiş önemli bulgu." in QApplication.clipboard().text()
        assert "s. 5" in QApplication.clipboard().text()

        # Verify WorkspacesDialog displays and manages the saved workspace
        entries, active_i = win._collect_open_tab_entries()
        ws_dlg = WorkspacesDialog(win, store, entries, active_i, parent=win)
        try:
            assert ws_dlg.ws_list.count() == 1
            assert ws_dlg.files_list.count() == 3
        finally:
            ws_dlg.close()

        assert store.delete_workspace(ws["id"]) is True
        assert store.list_workspaces() == []
    finally:
        win.access_timer.stop()
        win.preference_store = orig_store
        win.close()
        app.processEvents()
