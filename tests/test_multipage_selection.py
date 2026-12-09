"""Tests for cross-page (multi-page) text selection, Shift+Click extension, and multi-page actions."""
from __future__ import annotations

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path

import fitz
from PySide6.QtCore import QPoint, QPointF
from PySide6.QtWidgets import QApplication

from pdf_core import selected_word_range, selected_word_range_multipage, words_on_page
from pro_tools import annotate_selection_pages, redact_areas
from ui_document_tab import DocumentTab


def _make_multipage_pdf(path: Path, pages_lines: list[list[str]]) -> None:
    with fitz.open() as doc:
        for lines in pages_lines:
            p = doc.new_page(width=595, height=842)
            for idx, txt in enumerate(lines):
                if txt:
                    p.insert_text((72, 100 + idx * 24), txt, fontsize=12, fontname="helv")
        doc.save(str(path))


def test_selected_word_range_multipage_downward_upward_and_empty_mid(tmp_path: Path):
    pdf = tmp_path / "three_pages.pdf"
    _make_multipage_pdf(
        pdf,
        [
            ["Alpha first line", "Bravo tail page one"],
            ["Charlie full page two", "Delta end page two"],
            [],
            ["Echo head page four", "Foxtrot last"],
        ],
    )
    provider = lambda idx: words_on_page(str(pdf), idx)
    w0 = provider(0)
    w3 = provider(3)
    # Word "Bravo" on page 0 -> "Echo" on page 3 (with full page 1 and empty page 2 in between)
    bravo = next(w for w in w0 if w[4] == "Bravo")
    echo = next(w for w in w3 if w[4] == "Echo")
    pt_start = ((bravo[0] + bravo[2]) / 2.0, (bravo[1] + bravo[3]) / 2.0)
    pt_end = ((echo[0] + echo[2]) / 2.0, (echo[1] + echo[3]) / 2.0)

    text_down, map_down = selected_word_range_multipage(provider, 0, pt_start, 3, pt_end)
    assert set(map_down.keys()) == {0, 1, 3}
    assert "Bravo tail page one" in text_down
    assert "Alpha" not in text_down
    assert "Charlie full page two" in text_down
    assert "Delta end page two" in text_down
    assert "Echo" in text_down
    assert "Foxtrot" not in text_down

    # Upward drag (page 3 -> page 0) must yield identical reading-order result
    text_up, map_up = selected_word_range_multipage(provider, 3, pt_end, 0, pt_start)
    assert text_up == text_down
    assert list(map_up.keys()) == [0, 1, 3]

    # Same-page selection matches single-page selected_word_range
    first_w = w0[0]
    last_w = w0[-1]
    t_same, m_same = selected_word_range_multipage(
        provider,
        0,
        ((first_w[0] + first_w[2]) / 2.0, (first_w[1] + first_w[3]) / 2.0),
        0,
        ((last_w[0] + last_w[2]) / 2.0, (last_w[1] + last_w[3]) / 2.0),
    )
    ref_t, ref_r, _ = selected_word_range(
        w0,
        ((first_w[0] + first_w[2]) / 2.0, (first_w[1] + first_w[3]) / 2.0),
        ((last_w[0] + last_w[2]) / 2.0, (last_w[1] + last_w[3]) / 2.0),
    )
    assert t_same == ref_t
    assert list(m_same.keys()) == [0]
    assert len(m_same[0][1]) == len(ref_r)


def test_document_tab_cross_page_drag_shift_click_and_clear(tmp_path: Path):
    app = QApplication.instance() or QApplication([])
    pdf = tmp_path / "tab_multipage.pdf"
    _make_multipage_pdf(
        pdf,
        [
            ["First page intro", "Ending sentence one"],
            ["Second page middle", "Second tail words"],
            ["Third page target", "Final trailing word"],
        ],
    )
    tab = DocumentTab(str(pdf))
    try:
        tab.resize(820, 900)
        tab.show()
        tab.stack.layout().activate()
        app.processEvents()

        w0 = tab.page_words(0)
        w1 = tab.page_words(1)
        w2 = tab.page_words(2)
        p0_start = next(w for w in w0 if w[4] == "Ending")
        p1_end = next(w for w in w1 if w[4] == "middle")
        p2_end = next(w for w in w2 if w[4] == "target")

        z = tab.zoom
        g_p1 = QPointF(
            tab.page_labels[1].mapToGlobal(
                QPoint(int(((p1_end[0] + p1_end[2]) / 2.0) * z), int(((p1_end[1] + p1_end[3]) / 2.0) * z))
            )
        )
        # Drag from page 0 across the inter-page gap onto page 1
        sx = (p0_start[0] + p0_start[2]) / 2.0
        sy = (p0_start[1] + p0_start[3]) / 2.0
        tab._on_page_drag_started(0, sx, sy, False)

        # Hover in the inter-page gap below page 0 first
        g_gap = QPointF(tab.page_labels[0].mapToGlobal(QPoint(int(sx * z), tab.page_labels[0].height() + 8)))
        tab._on_page_drag_moved(0, g_gap)
        tab._on_page_drag_moved(0, g_p1)
        tab._on_page_drag_finished(0, g_p1)

        assert tab.selection is not None
        assert set(tab.selection_pages.keys()) == {0, 1}
        assert "Ending sentence one" in tab.selection[1]
        assert "Second page middle" in tab.selection[1]
        assert len(tab.page_labels[0]._external_rects) > 0
        assert len(tab.page_labels[1]._external_rects) > 0
        assert len(tab.page_labels[2]._external_rects) == 0

        # Shift+Click on page 2 extends selection across pages 0, 1, 2
        tx2 = (p2_end[0] + p2_end[2]) / 2.0
        ty2 = (p2_end[1] + p2_end[3]) / 2.0
        g_p2 = QPointF(tab.page_labels[2].mapToGlobal(QPoint(int(tx2 * z), int(ty2 * z))))
        tab._on_page_drag_started(2, tx2, ty2, True)
        tab._on_page_drag_finished(2, g_p2)

        assert set(tab.selection_pages.keys()) == {0, 1, 2}
        assert "Third page target" in tab.selection[1]
        assert len(tab.page_labels[2]._external_rects) > 0

        # Plain click without dragging clears multi-page selection everywhere
        g_p0 = QPointF(tab.page_labels[0].mapToGlobal(QPoint(int(sx * z), int(sy * z))))
        tab._on_page_drag_started(0, sx, sy, False)
        tab._on_page_drag_finished(0, g_p0)
        assert tab.selection is None
        assert tab.selection_pages == {}
        assert all(not lbl._external_rects for lbl in tab.page_labels)

        # Double-click on page 1 sets single-page selection cleanly without external rects
        tab.page_labels[1]._fixed_select(
            "word", ((p1_end[0] + p1_end[2]) / 2.0, (p1_end[1] + p1_end[3]) / 2.0)
        )
        assert tab.selection is not None
        assert set(tab.selection_pages.keys()) == {1}
        assert all(not lbl._external_rects for lbl in tab.page_labels)
    finally:
        tab.close()


def test_multipage_annotate_and_redact_helpers(tmp_path: Path):
    src = tmp_path / "src_ops.pdf"
    _make_multipage_pdf(
        src,
        [
            ["Keep top line", "Secret alpha line"],
            ["Secret beta line", "Keep bottom line"],
        ],
    )
    provider = lambda idx: words_on_page(str(src), idx)
    w0 = provider(0)
    w1 = provider(1)
    start_w = next(w for w in w0 if w[4] == "Secret")
    end_w = next(w for w in w1 if w[4] == "beta")
    _, per_page = selected_word_range_multipage(
        provider,
        0,
        ((start_w[0] + start_w[2]) / 2.0, (start_w[1] + start_w[3]) / 2.0),
        1,
        ((end_w[0] + end_w[2]) / 2.0, (end_w[1] + end_w[3]) / 2.0),
    )
    page_rects = {p: pr[1] for p, pr in per_page.items()}
    assert set(page_rects.keys()) == {0, 1}

    hl_out = tmp_path / "highlighted.pdf"
    annotate_selection_pages(str(src), str(hl_out), page_rects, "highlight")
    with fitz.open(hl_out) as doc:
        assert len(list(doc[0].annots())) >= 1
        assert len(list(doc[1].annots())) >= 1

    red_out = tmp_path / "redacted.pdf"
    redact_areas(str(src), str(red_out), page_rects)
    with fitz.open(red_out) as doc:
        p0_txt = doc[0].get_text("text")
        p1_txt = doc[1].get_text("text")
        assert "Keep top line" in p0_txt
        assert "alpha" not in p0_txt
        assert "beta" not in p1_txt
        assert "Keep bottom line" in p1_txt
