"""Comprehensive tests for APA 7 / horizontal-rule table detection and table caption awareness."""
from __future__ import annotations

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import json
from pathlib import Path

import fitz
from openpyxl import load_workbook
from PySide6.QtWidgets import QApplication

from phase3_dialogs import TableExtractorDialog
from table_extractor import export_tables, extract_tables_from_pdf


def test_apa7_three_rule_table_caption_empty_cells_and_footnote(tmp_path: Path):
    pdf = tmp_path / "apa7_three_rule.pdf"
    with fitz.open() as doc:
        p = doc.new_page(width=595, height=842)
        p.insert_text((72, 92), "Table 1", fontsize=11, fontname="hebo")
        p.insert_text(
            (72, 108),
            "Descriptive Statistics and Correlations for Study Variables",
            fontsize=11,
            fontname="heit",
        )
        # Top rule (stroked line)
        p.draw_line((72, 118), (520, 118), color=(0, 0, 0), width=0.8)
        # Header row
        p.insert_text((72, 134), "Variable", fontsize=10, fontname="helv")
        p.insert_text((240, 134), "n", fontsize=10, fontname="heit")
        p.insert_text((310, 134), "M", fontsize=10, fontname="heit")
        p.insert_text((380, 134), "SD", fontsize=10, fontname="heit")
        p.insert_text((455, 134), "1", fontsize=10, fontname="helv")
        # Mid rule (thin filled rectangle)
        p.draw_rect(fitz.Rect(72, 142, 520, 142.8), fill=(0, 0, 0), color=None)
        # Body rows with intentional blank cell in col 4 on first row
        p.insert_text((72, 160), "1. Autonomy", fontsize=10, fontname="helv")
        p.insert_text((235, 160), "420", fontsize=10, fontname="helv")
        p.insert_text((305, 160), "4.12", fontsize=10, fontname="helv")
        p.insert_text((375, 160), "0.68", fontsize=10, fontname="helv")

        p.insert_text((72, 180), "2. Satisfaction", fontsize=10, fontname="helv")
        p.insert_text((235, 180), "420", fontsize=10, fontname="helv")
        p.insert_text((305, 180), "3.85", fontsize=10, fontname="helv")
        p.insert_text((375, 180), "0.74", fontsize=10, fontname="helv")
        p.insert_text((450, 180), ".42**", fontsize=10, fontname="helv")

        p.insert_text((72, 200), "3. Burnout", fontsize=10, fontname="helv")
        p.insert_text((235, 200), "418", fontsize=10, fontname="helv")
        p.insert_text((305, 200), "2.41", fontsize=10, fontname="helv")
        p.insert_text((375, 200), "0.89", fontsize=10, fontname="helv")
        p.insert_text((447, 200), "-.31**", fontsize=10, fontname="helv")

        # Bottom rule
        p.draw_line((72, 212), (520, 212), color=(0, 0, 0), width=0.8)
        # Note below bottom rule must NOT be included
        p.insert_text((72, 228), "Note. N = 420. **p < .01.", fontsize=9, fontname="heit")
        doc.save(str(pdf))

    tables = extract_tables_from_pdf(str(pdf))
    assert len(tables) == 1
    t = tables[0]
    assert t["method"] == "apa_rules"
    assert t["label"] == "Table 1"
    assert t["title"] == "Table 1 — Descriptive Statistics and Correlations for Study Variables"
    assert t["row_count"] == 4
    assert t["col_count"] == 5
    assert t["rows"][0] == ["Variable", "n", "M", "SD", "1"]
    assert t["rows"][1] == ["1. Autonomy", "420", "4.12", "0.68", ""]
    assert t["rows"][2] == ["2. Satisfaction", "420", "3.85", "0.74", ".42**"]
    flat = " ".join(c for r in t["rows"] for c in r)
    assert "Note." not in flat
    assert "Descriptive Statistics" not in flat


def test_two_rule_turkish_caption_extraction(tmp_path: Path):
    pdf = tmp_path / "turkish_two_rule.pdf"
    font = Path(__file__).resolve().parents[1] / "assets" / "DejaVuSans.ttf"
    with fitz.open() as doc:
        p = doc.new_page(width=595, height=842)
        p.insert_font(fontname="DJ", fontfile=str(font))
        p.insert_text(
            (72, 110),
            "Tablo 1. Katılımcıların Demografik Özellikleri",
            fontsize=11,
            fontname="DJ",
        )
        p.draw_line((72, 120), (510, 120), color=(0, 0, 0), width=1.0)
        rows = [
            ("Grup", "Frekans", "Yüzde"),
            ("Kadın", "145", "%58.0"),
            ("Erkek", "105", "%42.0"),
        ]
        for idx, (a, b, c) in enumerate(rows):
            y = 138 + idx * 20
            p.insert_text((72, y), a, fontsize=10, fontname="DJ")
            p.insert_text((260, y), b, fontsize=10, fontname="DJ")
            p.insert_text((410, y), c, fontsize=10, fontname="DJ")
        p.draw_line((72, 190), (510, 190), color=(0, 0, 0), width=1.0)
        p.insert_text((72, 206), "Not. Toplam 250 kişi.", fontsize=9, fontname="DJ")
        doc.save(str(pdf))

    tables = extract_tables_from_pdf(str(pdf))
    assert len(tables) == 1
    assert tables[0]["method"] == "apa_rules"
    assert tables[0]["label"] == "Tablo 1"
    assert "Katılımcıların Demografik Özellikleri" in tables[0]["title"]
    assert tables[0]["rows"][0] == ["Grup", "Frekans", "Yüzde"]
    assert tables[0]["rows"][1][0] == "Kadın"
    assert len(tables[0]["rows"]) == 3
    assert "Not." not in " ".join(c for r in tables[0]["rows"] for c in r)


def test_multiple_stacked_tables_and_decorative_page_rules(tmp_path: Path):
    pdf = tmp_path / "stacked_apa7.pdf"
    with fitz.open() as doc:
        p = doc.new_page(width=595, height=842)
        # Page header text & decorative rule
        p.insert_text((72, 38), "Journal of Document Engineering", fontsize=9)
        p.draw_line((72, 46), (520, 46), color=(0.3, 0.3, 0.3), width=0.5)

        # Table 1
        p.insert_text((72, 95), "Table 1", fontsize=11, fontname="hebo")
        p.insert_text((72, 111), "Baseline Summary", fontsize=11, fontname="heit")
        p.draw_line((72, 120), (520, 120), color=(0, 0, 0), width=0.8)
        p.insert_text((72, 136), "Condition", fontsize=10)
        p.insert_text((280, 136), "Mean", fontsize=10)
        p.insert_text((420, 136), "SD", fontsize=10)
        p.draw_line((72, 144), (520, 144), color=(0, 0, 0), width=0.6)
        p.insert_text((72, 162), "Control", fontsize=10)
        p.insert_text((280, 162), "10.2", fontsize=10)
        p.insert_text((420, 162), "1.4", fontsize=10)
        p.insert_text((72, 180), "Treatment", fontsize=10)
        p.insert_text((280, 180), "14.8", fontsize=10)
        p.insert_text((420, 180), "1.9", fontsize=10)
        p.draw_line((72, 190), (520, 190), color=(0, 0, 0), width=0.8)
        p.insert_text((72, 206), "Note. Scores ranged from 0 to 20.", fontsize=9)

        # Body paragraph between tables
        p.insert_text(
            (72, 240),
            "As demonstrated in the primary experiment, participants in the treatment arm showed",
            fontsize=10,
        )
        p.insert_text(
            (72, 256),
            "substantially higher accuracy across both follow-up intervals than controls did.",
            fontsize=10,
        )

        # Table 2
        p.insert_text((72, 305), "Table 2", fontsize=11, fontname="hebo")
        p.insert_text((72, 321), "Regression Predictors", fontsize=11, fontname="heit")
        p.draw_line((72, 330), (520, 330), color=(0, 0, 0), width=0.8)
        p.insert_text((72, 346), "Predictor", fontsize=10)
        p.insert_text((280, 346), "Beta", fontsize=10)
        p.insert_text((420, 346), "p", fontsize=10)
        p.draw_line((72, 354), (520, 354), color=(0, 0, 0), width=0.6)
        p.insert_text((72, 372), "Age", fontsize=10)
        p.insert_text((280, 372), "0.18", fontsize=10)
        p.insert_text((420, 372), ".042", fontsize=10)
        p.insert_text((72, 390), "Experience", fontsize=10)
        p.insert_text((280, 390), "0.52", fontsize=10)
        p.insert_text((420, 390), "<.001", fontsize=10)
        p.draw_line((72, 400), (520, 400), color=(0, 0, 0), width=0.8)

        # Decorative footer rule
        p.draw_line((72, 792), (520, 792), color=(0.3, 0.3, 0.3), width=0.5)
        p.insert_text((72, 808), "Page 1", fontsize=9)
        doc.save(str(pdf))

    tables = extract_tables_from_pdf(str(pdf))
    assert len(tables) == 2
    assert tables[0]["label"] == "Table 1"
    assert tables[0]["title"] == "Table 1 — Baseline Summary"
    assert tables[0]["rows"][0] == ["Condition", "Mean", "SD"]
    assert tables[1]["label"] == "Table 2"
    assert tables[1]["title"] == "Table 2 — Regression Predictors"
    assert tables[1]["rows"][0] == ["Predictor", "Beta", "p"]


def test_multiline_header_spanner_and_prose_reference_guard(tmp_path: Path):
    pdf = tmp_path / "spanner_and_guard.pdf"
    with fitz.open() as doc:
        p = doc.new_page(width=595, height=842)
        # Prose sentence starting with "Table 1 shows..." must NOT be mistaken for a caption
        p.insert_text(
            (72, 80),
            "Table 1 shows that baseline accuracy was lower across both tested cohorts in trial one.",
            fontsize=10,
            fontname="helv",
        )
        p.draw_line((72, 102), (520, 102), color=(0, 0, 0), width=0.8)
        # Multi-line wrapped headers with spanner sub-rule
        p.insert_text((285, 116), "Pre-Test", fontsize=10, fontname="hebo")
        p.draw_line((235, 122), (410, 122), color=(0, 0, 0), width=0.6)
        p.insert_text((72, 136), "Measure", fontsize=10)
        p.insert_text((240, 136), "Mean", fontsize=10)
        p.insert_text((350, 136), "SD", fontsize=10)
        p.insert_text((455, 136), "Alpha", fontsize=10)
        p.draw_line((72, 144), (520, 144), color=(0, 0, 0), width=0.6)
        p.insert_text((72, 162), "Fluency", fontsize=10)
        p.insert_text((240, 162), "52.4", fontsize=10)
        p.insert_text((350, 162), "6.1", fontsize=10)
        p.insert_text((455, 162), ".88", fontsize=10)
        p.insert_text((72, 180), "Comprehension", fontsize=10)
        p.insert_text((240, 180), "61.0", fontsize=10)
        p.insert_text((350, 180), "7.3", fontsize=10)
        p.insert_text((455, 180), ".91", fontsize=10)
        p.draw_line((72, 190), (520, 190), color=(0, 0, 0), width=0.8)
        doc.save(str(pdf))

    tables = extract_tables_from_pdf(str(pdf))
    assert len(tables) == 1
    assert tables[0]["title"] == ""
    assert tables[0]["label"] == ""
    assert any("Fluency" in r for r in tables[0]["rows"])


def test_export_uses_sanitized_unique_table_names(tmp_path: Path):
    sample_tables = [
        {
            "id": 1,
            "page": 1,
            "label": "Table 1",
            "title": "Table 1: Very Long Descriptive [Results] / Ratio * Test?",
            "method": "apa_rules",
            "rows": [["Metric", "Value"], ["Accuracy", "95%"]],
            "row_count": 2,
            "col_count": 2,
            "bbox": (0, 0, 100, 100),
        },
        {
            "id": 2,
            "page": 2,
            "label": "Table 1",
            "title": "Table 1: Very Long Descriptive [Results] / Ratio * Test?",
            "method": "apa_rules",
            "rows": [["Metric", "Value"], ["Recall", "92%"]],
            "row_count": 2,
            "col_count": 2,
            "bbox": (0, 0, 100, 100),
        },
    ]

    xlsx_with_title = Path(export_tables(sample_tables, tmp_path / "with_titles.xlsx", fmt="xlsx"))
    wb = load_workbook(xlsx_with_title)
    assert len(wb.sheetnames) == 2
    assert all(len(name) <= 31 for name in wb.sheetnames)
    assert wb.sheetnames[0] != wb.sheetnames[1]
    assert wb.sheetnames[1].endswith("_2")
    ws1 = wb[wb.sheetnames[0]]
    assert "Very Long Descriptive" in str(ws1.cell(row=1, column=1).value)
    assert ws1.cell(row=2, column=1).value == "Metric"
    assert ws1.cell(row=3, column=1).value == "Accuracy"

    xlsx_no_title = Path(
        export_tables(sample_tables, tmp_path / "no_titles.xlsx", fmt="xlsx", include_titles=False)
    )
    wb_no = load_workbook(xlsx_no_title)
    assert wb_no[wb_no.sheetnames[0]].cell(row=1, column=1).value == "Metric"

    csv_path = Path(export_tables(sample_tables, tmp_path / "named.csv", fmt="csv"))
    csv_text = csv_path.read_text(encoding="utf-8-sig")
    assert "Very Long Descriptive" in csv_text

    json_path = Path(export_tables(sample_tables, tmp_path / "named.json", fmt="json"))
    parsed = json.loads(json_path.read_text(encoding="utf-8"))
    assert parsed[0]["label"] == "Table 1"
    assert "Very Long Descriptive" in parsed[0]["title"]


def test_table_extractor_dialog_displays_and_edits_table_title(tmp_path: Path):
    _ = QApplication.instance() or QApplication([])
    pdf = tmp_path / "dlg_apa7.pdf"
    with fitz.open() as doc:
        p = doc.new_page(width=595, height=842)
        p.insert_text((72, 100), "Tablo 1. Performans Özeti", fontsize=11, fontname="hebo")
        p.draw_line((72, 112), (500, 112), color=(0, 0, 0), width=0.8)
        p.insert_text((72, 130), "Ölçüm", fontsize=10)
        p.insert_text((280, 130), "Skor", fontsize=10)
        p.draw_line((72, 138), (500, 138), color=(0, 0, 0), width=0.6)
        p.insert_text((72, 156), "F1", fontsize=10)
        p.insert_text((280, 156), "0.94", fontsize=10)
        p.draw_line((72, 166), (500, 166), color=(0, 0, 0), width=0.8)
        doc.save(str(pdf))

    dlg = TableExtractorDialog(pdf, 1)
    try:
        assert len(dlg._tables) == 1
        assert "Performans Özeti" in dlg.title_edit.text()
        assert "Performans Özeti" in dlg.table_list.item(0).text()

        dlg.title_edit.setText("Tablo 1 — Güncel Performans")
        dlg._on_title_edited("Tablo 1 — Güncel Performans")
        assert dlg._tables[0]["title"] == "Tablo 1 — Güncel Performans"
        assert "Güncel Performans" in dlg.table_list.item(0).text()

        out_json = tmp_path / "dlg_out.json"
        dlg.export_current("json", out_json)
        data = json.loads(out_json.read_text(encoding="utf-8"))
        assert data[0]["title"] == "Tablo 1 — Güncel Performans"

        dlg.chk_include_titles.setChecked(False)
        out_xlsx = tmp_path / "dlg_no_title.xlsx"
        dlg.export_current("xlsx", out_xlsx)
        wb = load_workbook(out_xlsx)
        assert wb[wb.sheetnames[0]].cell(row=1, column=1).value == "Ölçüm"
    finally:
        dlg.close()
