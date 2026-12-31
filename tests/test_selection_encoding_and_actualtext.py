"""Tests for tagged image-word /ActualText recovery, row-chaining guard, tight gutters, and legacy Turkish encoding."""
from __future__ import annotations

from pathlib import Path

import fitz
import pytest
from PIL import Image

from pdf_core import (
    _COLUMN_REGION_STRIDE,
    nearest_word_index,
    normalize_extracted_words,
    order_words_reading_flow,
    selected_word_range,
    words_on_page,
)
from search_engine import search_document_detailed

_HALO_PDF = Path(
    r"C:\Users\Burhanettin Uysal\Downloads\The Importance of Halotherapy in the Treatment of COVID-19 Related Diseases_not_ocr.pdf"
)
_SOSYAL_PDF = Path(
    r"J:\Drive'ım\BİLİMSEL ÇALIŞMALAR\SOSYAL BİLİMLERDE ARAŞTIRMA YÖNTEMLERİ.pdf"
)


def _make_tagged_image_word_pdf(path: Path) -> None:
    """Create a synthetic 2-column PDF where body words are /Image Do + /MCID + /ActualText."""
    img_path = path.with_suffix(".png")
    Image.new("RGB", (40, 12), (255, 255, 255)).save(img_path)
    img_bytes = img_path.read_bytes()
    img_path.unlink(missing_ok=True)

    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    # Put one tiny real text header so PyMuPDF has a text block
    page.insert_text((200, 50), "Header Title", fontsize=10, fontname="helv")

    # Insert one shared image XObject to get a valid image name in page resources
    im_xref = page.insert_image(fitz.Rect(0, 0, 1, 1), stream=img_bytes)
    im_name = next(im[7] for im in page.get_images(full=True) if im[0] == im_xref)

    # 2 columns with a tight 9.8pt gutter (left: x=50..295, right: x=304.8..545)
    left_rows = [
        ["they", "contribute", "to", "the", "clearing", "of", "airways"],
        ["in", "addition", "to", "drug", "free", "lung", "care"],
        ["Medical", "care", "and", "treatment", "in", "outbreaks"],
        ["requiring", "intensive", "care", "around", "the", "world"],
        ["patients", "showed", "steady", "relief", "over", "time"],
        ["clinical", "findings", "support", "safe", "salt", "therapy"],
    ]
    right_rows = [
        ["Right", "column", "row", "one", "starts", "here"],
        ["Right", "column", "row", "two", "continues", "on"],
        ["Right", "column", "row", "three", "never", "bleeds"],
        ["Right", "column", "row", "four", "stays", "clean"],
        ["Right", "column", "row", "five", "reads", "down"],
        ["Right", "column", "row", "six", "ends", "column"],
    ]

    mcid = 0
    stream_parts = []
    elem_xrefs = []
    ph = float(page.rect.height)

    def _emit_col(rows, col_x0):
        nonlocal mcid
        for r_idx, words in enumerate(rows):
            y_top = 80.0 + r_idx * 14.0
            y_pdf = ph - (y_top + 12.0)
            cx = col_x0
            for w_idx, tok in enumerate(words):
                w = max(20.0, (238.0 / len(words)) - 2.0)
                if w_idx == len(words) - 1:
                    w = (col_x0 + 245.0) - cx
                stream_parts.append(
                    f"/P <</MCID {mcid}>> BDC q {w:.2f} 0 0 12.0 {cx:.2f} {y_pdf:.2f} cm /{im_name} Do Q EMC"
                )
                ex = doc.get_new_xref()
                safe_tok = tok.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
                doc.update_object(
                    ex,
                    f"<</Type/StructElem/S/Span/ActualText({safe_tok})/K[{mcid}]/Pg {page.xref} 0 R>>",
                )
                elem_xrefs.append(ex)
                cx += w + 2.0
                mcid += 1

    _emit_col(left_rows, 50.0)
    _emit_col(right_rows, 304.8)

    # Append tagged image word commands onto existing page content stream
    existing = page.read_contents()
    c_xref = doc.get_new_xref()
    doc.update_object(c_xref, "<<>>")
    doc.update_stream(c_xref, existing + b"\n" + "\n".join(stream_parts).encode("latin1"))
    page.set_contents(c_xref)

    # Add simple StructTreeRoot referencing elems
    st_xref = doc.get_new_xref()
    kids = " ".join(f"{x} 0 R" for x in elem_xrefs)
    doc.update_object(st_xref, f"<</Type/StructTreeRoot/K[{kids}]>>")
    doc.xref_set_key(doc.pdf_catalog(), "StructTreeRoot", f"{st_xref} 0 R")
    doc.save(str(path))
    doc.close()


def test_synthetic_tagged_image_words_and_tight_gutter(tmp_path: Path):
    pdf = tmp_path / "tagged_img_2col.pdf"
    _make_tagged_image_word_pdf(pdf)

    words = words_on_page(str(pdf), 0, smart_columns=True)
    # 2 header words + (7+7+6+6+6+6 = 38 left) + 36 right = 76 words
    assert len(words) == 76

    # Must detect Header band + 2 distinct body columns despite tight 9.8pt gutter
    body_words = [w for w in words if w[1] >= 75.0]
    assert len({int(w[5]) // _COLUMN_REGION_STRIDE for w in body_words}) == 2

    # Dragging across left line 1 captures exact words without bleeding into row 2 or right column
    w_they = next(w for w in words if w[4] == "they")
    w_air = next(w for w in words if w[4] == "airways")
    txt, rects, _ = selected_word_range(
        words,
        ((w_they[0] + w_they[2]) * 0.5, (w_they[1] + w_they[3]) * 0.5),
        ((w_air[0] + w_air[2]) * 0.5, (w_air[1] + w_air[3]) * 0.5),
    )
    assert txt == "they contribute to the clearing of airways"
    assert all(79.0 <= r[1] and r[3] <= 93.0 for r in rects)
    assert all(r[2] <= 296.0 for r in rects)

    # Search recovers exact multi-word phrase with positive width
    res = search_document_detailed(str(pdf), "contribute to the clearing")
    assert len(res["matches"]) >= 1
    _pno, (x0, y0, x1, y1) = res["matches"][0]
    assert x1 - x0 > 50.0


def test_row_chaining_and_giant_box_hit_test_guards():
    # Two normal lines plus one oversized 2-line synthetic outlier box
    words = [
        (50.0, 76.0, 70.0, 89.0, "they", 0, 0, 0),
        (72.0, 76.0, 114.0, 89.0, "contribute", 0, 0, 1),
        (116.0, 76.0, 132.0, 89.0, "to", 0, 0, 2),
        # Oversized 2-line enclosing box that previously chained rows 0 and 1 together
        (49.0, 75.0, 256.0, 105.0, "GIANT_OUTLIER", 0, 1, 0),
        (50.0, 90.0, 75.0, 103.0, "next", 0, 2, 0),
        (78.0, 90.0, 115.0, 103.0, "line", 0, 2, 1),
    ]
    # Exact hit on "contribute" must return "contribute", NOT "GIANT_OUTLIER"
    idx = nearest_word_index(words, (90.0, 82.0))
    assert words[idx][4] == "contribute"

    # Row grouping must keep "they contribute to" and "next line" on SEPARATE rows
    ordered = order_words_reading_flow(words)
    w_they = next(w for w in ordered if w[4] == "they")
    w_next = next(w for w in ordered if w[4] == "next")
    assert w_they[6] != w_next[6]


def test_normalize_legacy_macturkish_and_nfc_with_negative_guards():
    legacy = [
        (0, 0, 10, 10, "SOSYAL", 0, 0, 0),
        (12, 0, 30, 10, "B\u2039L\u2039MLERDE", 0, 0, 1),
        (32, 0, 50, 10, "ARA\ufb01TIRMA", 0, 0, 2),
        (52, 0, 70, 10, "Y\u00d6NTEMLER\u2039", 0, 0, 3),
        (72, 0, 90, 10, "A\u00c7IK\u00d6\u2044RET\u2039M", 0, 0, 4),
        (92, 0, 110, 10, "\u00e7al\u203a\ufb02m\u203a\ufb02lard\u203ar", 0, 0, 5),
        (112, 0, 130, 10, "De\u00a4erler", 0, 0, 6),
        (132, 0, 145, 10, "1\u20442", 0, 0, 7),
    ]
    fixed = [w[4] for w in normalize_extracted_words(legacy)]
    assert fixed == [
        "SOSYAL",
        "BİLİMLERDE",
        "ARAŞTIRMA",
        "YÖNTEMLERİ",
        "AÇIKÖĞRETİM",
        "çalışmışlardır",
        "Değerler",
        "1⁄2",  # Fraction slash between digits preserved!
    ]

    # Negative guard: standard English ligatures & math fraction stay untouched
    english = [
        (0, 0, 20, 10, "Please", 0, 0, 0),
        (22, 0, 40, 10, "\ufb01nd", 0, 0, 1),
        (42, 0, 60, 10, "\ufb02ow", 0, 0, 2),
        (62, 0, 80, 10, "1\u20442", 0, 0, 3),
    ]
    assert [w[4] for w in normalize_extracted_words(english)] == ["Please", "\ufb01nd", "\ufb02ow", "1\u20442"]

    # NFC normalization for decomposed Turkish characters
    decomposed = [(0, 0, 20, 10, "I\u0307s\u0327g\u0306", 0, 0, 0)]
    assert normalize_extracted_words(decomposed)[0][4] == "İşğ"


@pytest.mark.skipif(not _HALO_PDF.is_file(), reason="Local Halotherapy test PDF not present")
def test_real_halotherapy_pdf_page2_selection_and_search():
    words = words_on_page(str(_HALO_PDF), 1, smart_columns=True)
    # All 909 inline image words + header/footer recovered cleanly
    assert len(words) >= 900

    # Left and right body columns must be separated (9.8pt gutter)
    w_they = next(w for w in words if w[4] == "they" and 75.0 <= w[1] <= 80.0)
    w_add = next(w for w in words if w[4] == "addition" and 75.0 <= w[1] <= 80.0)
    line1_txt, line1_rects, _ = selected_word_range(
        words,
        ((w_they[0] + w_they[2]) * 0.5, (w_they[1] + w_they[3]) * 0.5),
        ((w_add[0] + w_add[2]) * 0.5, (w_add[1] + w_add[3]) * 0.5),
    )
    assert line1_txt == "they contribute to the clearing of the airways [2]. In addition"
    assert all(75.0 <= r[1] and r[3] <= 92.0 for r in line1_rects)

    w_med = next(w for w in words if w[4] == "Medical" and 140.0 <= w[1] <= 150.0)
    w_out = next(w for w in words if w[4] == "outbreaks" and 140.0 <= w[1] <= 150.0)
    med_txt, med_rects, _ = selected_word_range(
        words,
        ((w_med[0] + w_med[2]) * 0.5, (w_med[1] + w_med[3]) * 0.5),
        ((w_out[0] + w_out[2]) * 0.5, (w_out[1] + w_out[3]) * 0.5),
    )
    assert med_txt == "Medical care and treatment in COVID - 19 outbreaks"
    assert "world" not in med_txt
    assert all(141.0 <= r[1] and r[3] <= 158.0 for r in med_rects)

    # Search for "contribute to the clearing" now finds Page 2 with non-zero rect
    res = search_document_detailed(str(_HALO_PDF), "contribute to the clearing")
    p2_hits = [r for pno, r in res["matches"] if pno == 1]
    assert p2_hits
    assert all((r[2] - r[0]) > 50.0 for r in p2_hits)


@pytest.mark.skipif(not _SOSYAL_PDF.is_file(), reason="Local Sosyal Bilimler test PDF not present")
def test_real_sosyal_bilimler_pdf_turkish_copy_and_search():
    words = words_on_page(str(_SOSYAL_PDF), 0, smart_columns=True)
    joined = " ".join(w[4] for w in words)
    assert "SOSYAL BİLİMLERDE ARAŞTIRMA" in joined
    assert "YÖNTEMLERİ" in joined
    assert "AÇIKÖĞRETİM FAKÜLTESİ" in joined
    assert "ÜNİVERSİTESİ" in joined
    for bad in ("\u2039", "\u203a", "\u2044", "\u00a4", "\ufb01", "\ufb02"):
        assert bad not in joined

    # Body page 11 also decodes lowercase Turkish cleanly
    body_words = words_on_page(str(_SOSYAL_PDF), 10, smart_columns=True)
    body_joined = " ".join(w[4] for w in body_words)
    assert "çalışmışlardır" in body_joined
    assert "değişmiştir" in body_joined
