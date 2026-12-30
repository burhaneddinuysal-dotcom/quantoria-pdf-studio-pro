"""Tests for multi-column reading-flow text selection and dual-page (facing_mode) selection."""
from __future__ import annotations

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path

import fitz
from PySide6.QtCore import QPoint, QPointF
from PySide6.QtWidgets import QApplication

from pdf_core import (
    _COLUMN_REGION_STRIDE,
    order_words_reading_flow,
    selected_word_range,
    words_on_page,
)
from selection_gestures import select_line_at, select_paragraph_at
from studio_preferences import Preferences
from ui_document_tab import DocumentTab


def _word_center(word) -> tuple[float, float]:
    return ((float(word[0]) + float(word[2])) * 0.5, (float(word[1]) + float(word[3])) * 0.5)


def _find_word(words, token: str):
    return next(w for w in words if token in str(w[4]))


def _make_journal_three_column_pdf(path: Path) -> None:
    """Recreate a 3-column academic journal page: narrow sidebar + 2 main columns."""
    sidebar_top = [
        "Correspondence:",
        "Burhanettin Uysal",
        "Address: Bilecik Seyh",
        "Edebali University,",
        "Turkey",
        "Email: druysal@example.org",
    ]
    sidebar_bottom = [
        "Received: 13.06.2020,",
        "Accepted: 27.07.2020",
        "https://doi.org/10.29333",
    ]
    mid_col = [
        "INTRODUCTION",
        "Halotherapy (HT), which has no",
        "serious side effects, is a natural",
        "and reliable therapy method for",
        "respiratory infections, asthma,",
        "allergic and chronic bronchitis,",
        "short line.",
        "colds, pharyngitis, rhinitis, and",
        "tonsillitis in recent years [1,2].",
        "It encompasses holistic medicine",
        "such as meditation, yoga, well",
        "as chiropractic, homeopathy,",
    ]
    right_col = [
        "acupuncture, biofeedback, herbal",
        "therapy, and massage [4].",
        "The HT is a treatment for",
        "transmitting a fine powder to",
        "the upper part of a person's",
        "lower respiratory tract not only",
        "in common cold and respiratory",
        "ailment symptoms because of",
        "allergies but also general oral",
        "and respiratory hygiene [5].",
        "Besides its benefits for these",
        "ailments, HT reduces stress.",
    ]
    with fitz.open() as doc:
        page = doc.new_page(width=595, height=842)
        for i, line in enumerate(sidebar_top):
            page.insert_text((36, 90 + i * 14), line, fontsize=8.5, fontname="helv")
        for i, line in enumerate(sidebar_bottom):
            page.insert_text((36, 260 + i * 14), line, fontsize=8.5, fontname="helv")
        # Mid column header + justified-like spacing + short line
        page.insert_text((195, 90), mid_col[0], fontsize=10, fontname="hebo")
        for i, line in enumerate(mid_col[1:], start=1):
            page.insert_text((175, 92 + i * 15), line, fontsize=9.5, fontname="helv")
        # Right column starts at the exact same vertical height
        for i, line in enumerate(right_col):
            page.insert_text((395, 92 + i * 15), line, fontsize=9.5, fontname="helv")
        doc.save(str(path))


def _make_two_column_paper_with_title_abstract_footer(path: Path) -> None:
    with fitz.open() as doc:
        page = doc.new_page(width=595, height=842)
        page.insert_text((60, 60), "Full Width Academic Article Title About Pulmonary Therapy", fontsize=14, fontname="hebo")
        page.insert_text((60, 88), "Abstract: This study evaluates natural respiratory therapy across multiple clinical cohorts.", fontsize=10, fontname="helv")
        page.insert_text((60, 104), "Results indicate significant symptom improvement without notable adverse effects observed.", fontsize=10, fontname="helv")
        # Two columns body
        left_lines = [
            "LEFT_START Alpha one two three",
            "Left line two continues here",
            "Left line three keeps going",
            "Left line four in column one",
            "Left line five stays inside",
            "LEFT_END final word left.",
        ]
        right_lines = [
            "RIGHT_START Beta four five six",
            "Right line two continues here",
            "Right line three keeps going",
            "Right line four in column two",
            "Right line five stays inside",
            "RIGHT_END final word right.",
        ]
        for i, line in enumerate(left_lines):
            page.insert_text((60, 145 + i * 16), line, fontsize=10, fontname="helv")
        for i, line in enumerate(right_lines):
            page.insert_text((320, 145 + i * 16), line, fontsize=10, fontname="helv")
        page.insert_text((60, 290), "FOOTER_FULL_WIDTH Copyright 2026 Quantoria Research Journal All Rights Reserved.", fontsize=9, fontname="helv")
        doc.save(str(path))


def _make_single_column_pdf(path: Path) -> None:
    lines = [
        "Normal single column paragraph line one with several words.",
        "Second line flows smoothly left to right across the full page width.",
        "Third line ends early.",
        "Fourth line continues normal reading order without splitting columns.",
    ]
    with fitz.open() as doc:
        page = doc.new_page(width=595, height=842)
        for i, line in enumerate(lines):
            page.insert_text((72, 100 + i * 18), line, fontsize=11, fontname="helv")
        doc.save(str(path))


def test_journal_three_column_selection_and_short_line_clamping(tmp_path: Path):
    pdf = tmp_path / "journal_3col.pdf"
    _make_journal_three_column_pdf(pdf)

    words = words_on_page(str(pdf), 0, smart_columns=True)
    assert len({int(w[5]) // _COLUMN_REGION_STRIDE for w in words}) == 3

    # 1. Drag down inside Middle column: zero bleed from Left sidebar or Right column
    w_start = _find_word(words, "Halotherapy")
    w_end = _find_word(words, "homeopathy,")
    mid_text, mid_rects, _ = selected_word_range(words, _word_center(w_start), _word_center(w_end))
    assert "Halotherapy" in mid_text
    assert "chiropractic," in mid_text
    assert "homeopathy," in mid_text
    for forbidden in ("Correspondence", "Burhanettin", "Received", "acupuncture", "biofeedback", "treatment"):
        assert forbidden not in mid_text
    assert all(165.0 <= r[0] and r[2] <= 385.0 for r in mid_rects)

    # 2. Drag down through trailing whitespace to the right of short line inside Middle column
    w_short = _find_word(words, "line.")
    short_y = (float(w_short[1]) + float(w_short[3])) * 0.5
    ws_text, _ws_rects, _ = selected_word_range(words, _word_center(w_start), (345.0, short_y))
    assert "short line." in ws_text
    assert "colds," not in ws_text
    assert "allergies" not in ws_text
    assert "acupuncture" not in ws_text

    # 3. Cross-column drag from Middle column bottom into Right column top
    w_chiro = _find_word(words, "chiropractic,")
    w_herbal = _find_word(words, "herbal")
    cross_text, _cross_rects, _ = selected_word_range(words, _word_center(w_chiro), _word_center(w_herbal))
    assert "chiropractic, homeopathy,\nacupuncture, biofeedback, herbal" in cross_text
    assert "Received" not in cross_text
    assert "Burhanettin" not in cross_text

    # 4. Left sidebar stays isolated
    w_corr = _find_word(words, "Correspondence:")
    w_acc = _find_word(words, "Accepted:")
    side_text, side_rects, _ = selected_word_range(words, _word_center(w_corr), _word_center(w_acc))
    assert "Correspondence:" in side_text
    assert "Burhanettin Uysal" in side_text
    assert "Accepted:" in side_text
    assert "Halotherapy" not in side_text
    assert "acupuncture" not in side_text
    assert all(r[2] <= 165.0 for r in side_rects)

    # 5. Double/triple click line & paragraph selection stay inside Middle column
    line_text, line_rects, _ = select_line_at(words, _word_center(_find_word(words, "respiratory")))
    assert "respiratory" in line_text
    assert "Received" not in line_text
    assert "acupuncture" not in line_text
    assert all(165.0 <= r[0] and r[2] <= 385.0 for r in line_rects)

    para_text, para_rects, _ = select_paragraph_at(words, _word_center(w_start))
    assert "Halotherapy" in para_text
    assert "short line." in para_text
    assert "Correspondence" not in para_text
    assert "acupuncture" not in para_text
    assert all(165.0 <= r[0] and r[2] <= 385.0 for r in para_rects)

    para2_text, para2_rects, _ = select_paragraph_at(words, _word_center(_find_word(words, "colds,")))
    assert "colds," in para2_text
    assert "homeopathy," in para2_text
    assert "Correspondence" not in para2_text
    assert "Received" not in para2_text
    assert "acupuncture" not in para2_text
    assert all(165.0 <= r[0] and r[2] <= 385.0 for r in para2_rects)

    # 6. Classic linear mode (smart_columns=False) retains row-interleaved order
    raw_words = words_on_page(str(pdf), 0, smart_columns=False)
    classic_text, _, _ = selected_word_range(
        raw_words,
        _word_center(_find_word(raw_words, "Halotherapy")),
        _word_center(_find_word(raw_words, "homeopathy,")),
    )
    assert "therapy, and massage [4]." in classic_text
    assert "Address: Bilecik Seyh" in classic_text


def test_two_column_paper_with_full_width_header_and_footer(tmp_path: Path):
    pdf = tmp_path / "paper_2col.pdf"
    _make_two_column_paper_with_title_abstract_footer(pdf)

    words = words_on_page(str(pdf), 0, smart_columns=True)
    joined = " ".join(w[4] for w in words)

    idx_title = joined.index("Article")
    idx_abs = joined.index("Abstract:")
    idx_l_start = joined.index("LEFT_START")
    idx_l_end = joined.index("LEFT_END")
    idx_r_start = joined.index("RIGHT_START")
    idx_r_end = joined.index("RIGHT_END")
    idx_footer = joined.index("FOOTER_FULL_WIDTH")

    assert idx_title < idx_abs < idx_l_start < idx_l_end < idx_r_start < idx_r_end < idx_footer

    # Selecting inside Left column excludes Right column
    left_text, _, _ = selected_word_range(
        words,
        _word_center(_find_word(words, "LEFT_START")),
        _word_center(_find_word(words, "LEFT_END")),
    )
    assert "LEFT_START" in left_text and "LEFT_END" in left_text
    assert "RIGHT_START" not in left_text and "RIGHT_END" not in left_text

    # Dragging from Abstract into Left column flows smoothly
    abs_to_left, _, _ = selected_word_range(
        words,
        _word_center(_find_word(words, "Abstract:")),
        _word_center(_find_word(words, "LEFT_START")),
    )
    assert "Abstract:" in abs_to_left and "LEFT_START" in abs_to_left
    assert "RIGHT_START" not in abs_to_left


def test_single_column_does_not_falsely_split(tmp_path: Path):
    pdf = tmp_path / "single_col.pdf"
    _make_single_column_pdf(pdf)

    words = words_on_page(str(pdf), 0, smart_columns=True)
    region_ids = {int(w[5]) // _COLUMN_REGION_STRIDE for w in words}
    assert region_ids == {0}

    full_text, _, _ = selected_word_range(words, _word_center(words[0]), _word_center(words[-1]))
    lines = full_text.splitlines()
    assert len(lines) == 4
    assert lines[0].startswith("Normal single column")
    assert lines[2] == "Third line ends early."
    assert lines[3].startswith("Fourth line continues")


def test_order_words_reading_flow_preserves_rotated_vertical_text():
    vertical_words = [
        (100.0, 200.0, 112.0, 260.0, "ALPHA", 0, 0, 0),
        (100.0, 130.0, 112.0, 190.0, "BRAVO", 0, 0, 1),
        (130.0, 200.0, 142.0, 260.0, "GAMMA", 1, 0, 0),
        (130.0, 130.0, 142.0, 190.0, "DELTA", 1, 0, 1),
    ]
    assert order_words_reading_flow(vertical_words) == vertical_words


def test_facing_mode_dual_page_cross_spread_column_selection(tmp_path: Path):
    app = QApplication.instance() or QApplication([])
    pdf = tmp_path / "facing_2col.pdf"
    with fitz.open() as doc:
        for pno, tag in ((0, "P1"), (1, "P2")):
            p = doc.new_page(width=595, height=842)
            for i in range(6):
                p.insert_text((60, 100 + i * 18), f"{tag}_LEFT_{i} alpha beta", fontsize=11, fontname="helv")
                p.insert_text((320, 100 + i * 18), f"{tag}_RIGHT_{i} gamma delta", fontsize=11, fontname="helv")
        doc.save(str(pdf))

    tab = DocumentTab(str(pdf), preferences=Preferences(smart_column_selection=True))
    try:
        tab.resize(1300, 900)
        tab.set_facing_mode(True)
        tab.show()
        tab.stack.layout().activate()
        app.processEvents()

        w0 = tab.page_words(0)
        w1 = tab.page_words(1)
        z = tab.zoom

        # 1. Drag inside Page 0 Left column
        p0_l0 = _word_center(_find_word(w0, "P1_LEFT_0"))
        p0_l4 = _word_center(_find_word(w0, "P1_LEFT_4"))
        g_p0_l4 = QPointF(tab.page_labels[0].mapToGlobal(QPoint(int(p0_l4[0] * z), int(p0_l4[1] * z))))
        tab._on_page_drag_started(0, p0_l0[0], p0_l0[1], False)
        tab._on_page_drag_moved(0, g_p0_l4)
        tab._on_page_drag_finished(0, g_p0_l4)

        assert tab.selection is not None
        assert set(tab.selection_pages.keys()) == {0}
        assert "P1_LEFT_0" in tab.selection[1]
        assert "P1_LEFT_4" in tab.selection[1]
        assert "P1_RIGHT_0" not in tab.selection[1]

        # 2. Drag from Page 0 Right column across the spread gap onto Page 1 Left column
        p0_r3 = _word_center(_find_word(w0, "P1_RIGHT_3"))
        p1_l2 = _word_center(_find_word(w1, "P2_LEFT_2"))
        g_p1_l2 = QPointF(tab.page_labels[1].mapToGlobal(QPoint(int(p1_l2[0] * z), int(p1_l2[1] * z))))
        tab._on_page_drag_started(0, p0_r3[0], p0_r3[1], False)
        tab._on_page_drag_moved(0, g_p1_l2)
        tab._on_page_drag_finished(0, g_p1_l2)

        assert tab.selection is not None
        assert set(tab.selection_pages.keys()) == {0, 1}
        spread_text = tab.selection[1]
        assert "P1_RIGHT_3" in spread_text and "P1_RIGHT_5" in spread_text
        assert "P2_LEFT_0" in spread_text and "P2_LEFT_2" in spread_text
        assert "P1_LEFT_3" not in spread_text
        assert "P2_RIGHT_0" not in spread_text

        # 3. Toggle smart_column_selection off & back on clears cache cleanly
        tab.set_smart_column_selection(False)
        assert tab.smart_column_selection is False
        assert tab._words_cache == {}
        assert tab.selection is None
        classic_w0 = tab.page_words(0)
        classic_txt, _, _ = selected_word_range(
            classic_w0,
            _word_center(_find_word(classic_w0, "P1_LEFT_0")),
            _word_center(_find_word(classic_w0, "P1_LEFT_4")),
        )
        assert "P1_RIGHT_0" in classic_txt

        tab.set_smart_column_selection(True)
        assert tab.smart_column_selection is True
        assert tab._words_cache == {}
    finally:
        tab.close()
        tab.deleteLater()
        app.processEvents()
