"""Tests for all 4 'Beyond the Best' pillars: Ink Draw, Colorizer+QR, PDF/UA Accessibility, Local NL Command."""
from __future__ import annotations

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import fitz
import pytest
from PySide6.QtWidgets import QApplication

from accessibility_auditor import audit_pdf_accessibility, remediate_pdf_accessibility
from main import MainWindow
from pdf_color_and_qr import (
    add_qr_stamp,
    build_verification_qr_payload,
    colorize_pdf,
    encode_qr_matrix,
)
from pro_tools import INK_PALETTE, apply_ink_drawings
from prompt_command_engine import parse_natural_command
from studio_beyond_dialogs import (
    AccessibilityDialog,
    ColorizePdfDialog,
    PromptCommandDialog,
    QrStampDialog,
)
from ui_theme import DARK_STYLE, STYLE


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


def _make_sample_pdf(path, *, with_form=False):
    with fitz.open() as doc:
        p1 = doc.new_page()
        p1.insert_text((72, 90), "Quantoria Color Test Header", fontsize=18, color=(0.8, 0.1, 0.1))
        p1.insert_text((72, 130), "Searchable content phrase alfa beta", fontsize=12, color=(0.1, 0.3, 0.8))
        if with_form:
            w = fitz.Widget()
            w.field_name = "applicant_name"
            w.field_type = fitz.PDF_WIDGET_TYPE_TEXT
            w.rect = fitz.Rect(72, 180, 260, 204)
            w.field_value = ""
            p1.add_widget(w)
        p2 = doc.new_page()
        p2.insert_text((72, 90), "Second Page Summary", fontsize=16, color=(0.0, 0.5, 0.2))
        p2.insert_text((72, 130), "More body text for testing.", fontsize=12)
        doc.save(str(path))


def test_pillar1_apply_ink_drawings_and_staging(qapp, tmp_path):
    src = tmp_path / "ink_src.pdf"
    out = tmp_path / "ink_out.pdf"
    _make_sample_pdf(src)

    strokes = {
        0: [
            {"points": [(50, 50), (120, 80), (180, 60)], "color": "red", "width": 3.0, "opacity": 1.0},
            {"points": [(60, 200), (140, 210)], "color": "blue", "width": 2.0, "opacity": 0.9},
        ]
    }
    apply_ink_drawings(str(src), str(out), strokes, author="Reviewer")
    with fitz.open(str(out)) as doc:
        page = doc[0]
        annots = list(page.annots())
        assert len(annots) == 2
        assert all(a.type[0] == fitz.PDF_ANNOT_INK for a in annots)
        red = tuple(round(c, 2) for c in INK_PALETTE["red"])
        colors = [tuple(round(c, 2) for c in a.colors["stroke"]) for a in annots]
        assert red in colors

    win = MainWindow()
    try:
        tab = win.open_path(str(src))
        win.toggle_ink_draw_mode(True)
        assert tab.ink_draw_mode
        assert not tab.is_dirty()

        tab.add_ink_stroke(0, [(10, 10), (40, 50), (90, 40)])
        assert tab.pending_ink_count() == 1
        assert tab.is_dirty()

        assert tab.undo_last_ink_stroke() is True
        assert tab.pending_ink_count() == 0
        assert not tab.is_dirty()

        tab.add_ink_stroke(0, [(20, 20), (60, 60)])
        tab.clear_staged_ink()
        assert tab.pending_ink_count() == 0
        assert not tab.is_dirty()
    finally:
        win.close()
        win.deleteLater()
        qapp.processEvents()


def test_pillar2_colorize_pdf_preserves_searchable_text(tmp_path):
    src = tmp_path / "col_src.pdf"
    out_gray = tmp_path / "col_gray.pdf"
    out_ink = tmp_path / "col_ink.pdf"
    _make_sample_pdf(src)

    colorize_pdf(str(src), str(out_gray), "grayscale", dpi=120, preserve_text=True)
    colorize_pdf(str(src), str(out_ink), "ink_saver", pages=[0], dpi=120, preserve_text=True)

    for out_file in (out_gray, out_ink):
        with fitz.open(str(out_file)) as doc:
            assert len(doc) == 2
            hits = doc[0].search_for("Searchable")
            assert len(hits) >= 1


def test_pillar2_qr_matrix_and_vector_stamp(tmp_path):
    for length, expected_size in ((10, 21), (25, 25), (45, 29), (70, 33), (95, 37), (125, 41)):
        mat = encode_qr_matrix("A" * length)
        assert len(mat) == expected_size
        assert all(len(row) == expected_size for row in mat)
        # Top-left finder corners and center must be dark
        assert mat[0][0] is True and mat[3][3] is True and mat[6][6] is True
        # Dark module check
        version = (expected_size - 17) // 4
        assert mat[4 * version + 9][8] is True

    src = tmp_path / "qr_src.pdf"
    out = tmp_path / "qr_out.pdf"
    _make_sample_pdf(src)
    payload, digest16 = build_verification_qr_payload(str(src))
    assert digest16 in payload
    assert len(digest16) == 16

    add_qr_stamp(str(src), str(out), 0, payload, corner="bottom_right", size_pt=72.0, caption=f"SHA256: {digest16}")
    with fitz.open(str(out)) as doc:
        assert len(doc) == 2
        total_items = sum(len(d["items"]) for d in doc[0].get_drawings())
        assert total_items >= 50
        assert digest16 in doc[0].get_text("text")


def test_pillar3_accessibility_audit_and_safe_remediation(tmp_path):
    src = tmp_path / "acc_src.pdf"
    out = tmp_path / "acc_out.pdf"
    _make_sample_pdf(src, with_form=True)

    before = audit_pdf_accessibility(str(src))
    assert before.score < 85
    keys_status = {c.key: c.status for c in before.checks}
    assert keys_status["title"] == "fail"
    assert keys_status["language"] == "fail"
    assert keys_status["display_doc_title"] == "warn"
    assert keys_status["form_tooltips"] == "warn"

    res = remediate_pdf_accessibility(
        str(src),
        str(out),
        title="Quantoria Erişilebilir Belge",
        lang="tr-TR",
        display_doc_title=True,
        auto_bookmarks=True,
        fix_form_tooltips=True,
    )
    assert res["after_score"] > res["before_score"]

    after = audit_pdf_accessibility(str(out))
    after_status = {c.key: c.status for c in after.checks}
    assert after_status["title"] == "pass"
    assert after_status["language"] == "pass"
    assert after_status["display_doc_title"] == "pass"
    assert after_status["form_tooltips"] == "pass"


@pytest.mark.parametrize(
    "prompt,expected_intent,check_fn",
    [
        ("2. sayfayı 90 derece sağa döndür", "rotate", lambda p: p.params["pages"] == [1] and p.params["angle"] == 90),
        ("rotate page 1 left", "rotate", lambda p: p.params["pages"] == [0] and p.params["angle"] == 270),
        ("sayfa 2-3 sil", "delete_pages", lambda p: p.params["pages"] == [1, 2]),
        ("'GİZLİ' filigran ekle", "watermark", lambda p: p.params["text"] == "GİZLİ"),
        ("tüm sayfaları gri tonlamaya çevir", "colorize", lambda p: p.params["mode"] == "grayscale"),
        ("mürekkep tasarrufu moduna dönüştür", "colorize", lambda p: p.params["mode"] == "ink_saver"),
        ("doğrulama QR damgası ekle", "qr_stamp", lambda p: p.params["verify_mode"] is True),
        ("erişilebilirlik denetimi yap", "accessibility_audit", lambda p: p.supported),
        ("odak okuma modunu aç", "focus_mode", lambda p: not p.requires_document),
        ("blablabla bilinmeyen komut xyz", "unknown", lambda p: not p.supported),
    ],
)
def test_pillar4_local_prompt_command_parser(prompt, expected_intent, check_fn):
    plan = parse_natural_command(prompt, page_count=5, current_page=0)
    assert plan.intent == expected_intent
    assert check_fn(plan)


def test_unified_dialogs_dark_mode_and_invariants(qapp, tmp_path):
    src = tmp_path / "dlg.pdf"
    _make_sample_pdf(src)

    win = MainWindow()
    try:
        win.toggle_dark_theme(True)
        assert win.styleSheet() == DARK_STYLE
        tab = win.open_path(str(src))
        assert tab.sidebar.count() == 4
        assert win.inspector_panel.tabs.count() == 3

        for dlg in (
            PromptCommandDialog(win, parent=win),
            ColorizePdfDialog(2, 0, parent=win),
            QrStampDialog(str(src), 2, 0, parent=win),
            AccessibilityDialog(str(src), parent=win),
        ):
            assert DARK_STYLE in dlg.styleSheet()
            dlg.close()
            dlg.deleteLater()

        win.toggle_dark_theme(False)
        assert win.styleSheet() == STYLE
    finally:
        win.close()
        win.deleteLater()
        qapp.processEvents()
