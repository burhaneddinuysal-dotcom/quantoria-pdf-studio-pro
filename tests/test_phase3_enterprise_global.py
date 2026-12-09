"""Tests for Phase 3: Smart Table Extractor, Automated Watch Folder, and Expanded Global Language Catalog."""
from __future__ import annotations

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import json
from pathlib import Path

import fitz
from openpyxl import load_workbook
import pytest
from PySide6.QtWidgets import QApplication

import language_catalog_global as lcg
from phase3_dialogs import TableExtractorDialog, WatchFolderDialog
from table_extractor import export_tables, extract_tables_from_pdf
from watch_folder import WatchFolderEngine


def _make_tables_pdf(path: Path) -> None:
    with fitz.open() as doc:
        # Page 1: drawn grid table
        p1 = doc.new_page(width=595, height=842)
        col_x = [60, 220, 380, 520]
        row_y = [80, 110, 140, 170]
        data_p1 = [
            ["Kalem", "Birim", "Tutar"],
            ["Sunucu Bakım", "Adet", "12.500 TL"],
            ["Danışmanlık", "Saat", "4.200 TL"],
        ]
        for r in range(len(row_y) - 1):
            for c in range(len(col_x) - 1):
                rect = fitz.Rect(col_x[c], row_y[r], col_x[c + 1], row_y[r + 1])
                p1.draw_rect(rect, color=(0, 0, 0), width=1.0)
                p1.insert_text((col_x[c] + 8, row_y[r] + 20), data_p1[r][c], fontsize=10, fontname="helv")

        # Page 2: borderless aligned table
        p2 = doc.new_page(width=595, height=842)
        aligned_rows = [
            ("Urun", "Miktar", "Fiyat"),
            ("Lisans", "10", "1500"),
            ("Destek", "12", "2400"),
            ("Kurulum", "1", "800"),
        ]
        for idx, (a, b, c) in enumerate(aligned_rows):
            y = 100 + idx * 24
            p2.insert_text((60, y), a, fontsize=10)
            p2.insert_text((240, y), b, fontsize=10)
            p2.insert_text((400, y), c, fontsize=10)
        doc.save(str(path))


def test_table_extractor_grid_aligned_and_exports(tmp_path: Path):
    pdf = tmp_path / "tables.pdf"
    _make_tables_pdf(pdf)

    tables = extract_tables_from_pdf(str(pdf))
    assert len(tables) >= 2
    assert any(t["page"] == 1 for t in tables)
    assert any(t["page"] == 2 and t["method"] == "aligned" for t in tables)

    xlsx_path = Path(export_tables(tables, tmp_path / "out.xlsx", fmt="xlsx"))
    assert xlsx_path.is_file()
    wb = load_workbook(xlsx_path)
    assert len(wb.sheetnames) == len(tables)
    ws = wb[wb.sheetnames[0]]
    assert ws.cell(row=1, column=1).value in {"Kalem", "Urun"}

    csv_path = Path(export_tables(tables, tmp_path / "out.csv", fmt="csv"))
    csv_raw = csv_path.read_bytes()
    assert csv_raw.startswith(b"\xef\xbb\xbf")
    assert "Dan" in csv_raw.decode("utf-8-sig")

    json_path = Path(export_tables(tables, tmp_path / "out.json", fmt="json"))
    parsed = json.loads(json_path.read_text(encoding="utf-8"))
    assert isinstance(parsed, list) and len(parsed) == len(tables)
    assert "headers" in parsed[0] and "records" in parsed[0] and "rows" in parsed[0]


def test_watch_folder_engine_processes_once_and_preserves_sources(tmp_path: Path):
    inbox = tmp_path / "inbox"
    outbox = tmp_path / "outbox"
    inbox.mkdir()
    outbox.mkdir()

    with pytest.raises(ValueError):
        WatchFolderEngine(inbox, inbox, ["metadata"])

    src = inbox / "dosya1.pdf"
    with fitz.open() as doc:
        doc.set_metadata({"author": "Gizli Yazar", "title": "Ozel"})
        doc.new_page().insert_text((60, 72), "Iletisim: kisi@ornek.com ve TCKN 10000000146.")
        doc.save(str(src))
    orig_bytes = src.read_bytes()

    engine = WatchFolderEngine(inbox, outbox, ["metadata", "pii_redact"], target_mb=1.0)
    ev1 = engine.scan_once()
    assert len(ev1) == 1 and ev1[0]["status"] == "ok"
    out_file = Path(ev1[0]["output"])
    assert out_file.is_file()
    assert src.read_bytes() == orig_bytes
    with fitz.open(out_file) as check:
        assert not (check.metadata or {}).get("author")
        assert "10000000146" not in check[0].get_text("text")

    # Second scan ignores unchanged source
    ev2 = engine.scan_once()
    assert ev2 == []


def test_phase3_dialogs_and_wiring(tmp_path: Path):
    _ = QApplication.instance() or QApplication([])
    pdf = tmp_path / "dlg_tables.pdf"
    _make_tables_pdf(pdf)

    t_dlg = TableExtractorDialog(pdf, 2)
    try:
        assert len(t_dlg._tables) >= 2
        t_dlg.preview_table.item(1, 0).setText("Guncel Kalem")
        json_out = tmp_path / "edited_tables.json"
        t_dlg.export_current("json", json_out)
        assert "Guncel Kalem" in json_out.read_text(encoding="utf-8")
    finally:
        t_dlg.close()

    inbox = tmp_path / "w_in"
    outbox = tmp_path / "w_out"
    inbox.mkdir()
    with fitz.open() as d:
        d.new_page().insert_text((60, 72), "Watch dialog sample.")
        d.save(str(inbox / "sample.pdf"))

    w_dlg = WatchFolderDialog()
    try:
        w_dlg.inbox_edit.setText(str(inbox))
        w_dlg.outbox_edit.setText(str(outbox))
        events = w_dlg.scan_now()
        assert len(events) == 1 and events[0]["status"] == "ok"
        assert w_dlg.log_list.count() == 1
    finally:
        w_dlg.close()


def test_global_language_catalog_coverage_and_integrity():
    assert len(lcg.CODES) == 6
    expected_flagships = (
        "Studio Panel",
        "Multi-PDF Case Room",
        "Bilingual PDF Translation",
        "Audio Executive Briefing",
        "Smart Table Extractor",
        "Watch Folder Automation",
    )
    for code in lcg.CODES:
        cat = lcg.CATALOGS[code]
        assert len(cat) >= 280
        assert all(isinstance(v, str) and v.strip() for v in cat.values())
        for term in expected_flagships:
            assert term in cat and cat[term] != term
