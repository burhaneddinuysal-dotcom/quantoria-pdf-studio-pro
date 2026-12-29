"""KOMUT 15 verification: OCR accuracy/position/order and text editing integrity."""
from __future__ import annotations

import io
import math
import os
import random
import re
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import fitz
import pytest
from PIL import Image, ImageEnhance, ImageFilter
from PySide6.QtWidgets import QApplication

from content_editor import list_text_blocks, replace_text_block
from ocr_dialog import OcrDialog
from ocr_tools import OcrResult, installed_languages, ocr_steps
from pdf_core import replace_text_at, search_words
from studio_pro_dialogs import BlockEditorDialog

FONT_PATH = Path(__file__).resolve().parents[1] / "assets" / "DejaVuSans.ttf"


def _app():
    return QApplication.instance() or QApplication([])


def _levenshtein(a, b) -> int:
    if len(a) < len(b):
        a, b = b, a
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        curr = [i]
        for j, cb in enumerate(b, 1):
            curr.append(min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = curr
    return prev[-1]


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def _cer_wer(ref: str, hyp: str) -> tuple[float, float]:
    rn, hn = _norm(ref), _norm(hyp)
    cer = _levenshtein(rn, hn) / max(1, len(rn))
    rw, hw = rn.split(), hn.split()
    wer = _levenshtein(rw, hw) / max(1, len(rw))
    return cer, wer


def _make_scan_pdf(
    out_path: Path,
    lines: list[str],
    *,
    col2_lines: list[str] | None = None,
    angle: float = 0.0,
    low_quality: bool = False,
    w: float = 595.0,
    h: float = 842.0,
) -> dict[str, fitz.Rect]:
    with fitz.open() as vdoc:
        page = vdoc.new_page(width=w, height=h)
        page.insert_font(fontname="DJV", fontfile=str(FONT_PATH))
        y = 70.0
        for line in lines:
            page.insert_text((50.0, y), line, fontname="DJV", fontsize=12)
            y += 20.0
        if col2_lines:
            y2 = 70.0
            for line in col2_lines:
                page.insert_text((320.0, y2), line, fontname="DJV", fontsize=12)
                y2 += 20.0
        gt: dict[str, fitz.Rect] = {}
        for item in page.get_text("words"):
            gt.setdefault(item[4], fitz.Rect(item[:4]))
        pix = page.get_pixmap(dpi=110 if low_quality else 200, alpha=False)
        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)

    if angle != 0.0:
        img = img.rotate(angle, resample=Image.BICUBIC, expand=False, fillcolor=(255, 255, 255))
    if low_quality:
        img = ImageEnhance.Contrast(img).enhance(0.55)
        img = ImageEnhance.Brightness(img).enhance(0.88)
        img = img.filter(ImageFilter.GaussianBlur(radius=0.8))
        rng = random.Random(42)
        px = img.load()
        iw, ih = img.size
        for _ in range(int(iw * ih * 0.015)):
            x, y0 = rng.randrange(iw), rng.randrange(ih)
            val = rng.choice([70, 90, 210])
            px[x, y0] = (val, val, val)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    with fitz.open() as scan:
        sp = scan.new_page(width=w, height=h)
        sp.insert_image(sp.rect, stream=buf.getvalue())
        scan.save(out_path)
    return gt


def _rotated_center(rect: fitz.Rect, angle_deg: float, w: float = 595.0, h: float = 842.0) -> tuple[float, float]:
    cx, cy = w / 2.0, h / 2.0
    px = (rect.x0 + rect.x1) / 2.0 - cx
    py = (rect.y0 + rect.y1) / 2.0 - cy
    rad = math.radians(-angle_deg)
    return (
        cx + px * math.cos(rad) - py * math.sin(rad),
        cy + px * math.sin(rad) + py * math.cos(rad),
    )


def _kw_max_drift(page: fitz.Page, gt: dict[str, fitz.Rect], keywords: list[str], angle: float) -> tuple[float, float, list[str]]:
    max_dx = 0.0
    max_dy = 0.0
    missed = []
    for kw in keywords:
        hits = page.search_for(kw)
        if not hits or kw not in gt:
            missed.append(kw)
            continue
        rx, ry = _rotated_center(gt[kw], angle)
        hr = hits[0]
        dx = abs(rx - (hr.x0 + hr.x1) / 2.0)
        dy = abs(ry - (hr.y0 + hr.y1) / 2.0)
        max_dx = max(max_dx, dx)
        max_dy = max(max_dy, dy)
    return max_dx, max_dy, missed


def test_ocr_clean_skewed_low_quality_and_two_column_metrics(tmp_path: Path):
    langs = installed_languages()
    assert "tur" in langs and "eng" in langs

    tr_mixed = [
        "Quantoria Sağlık ve Hukuk Çözümleri Raporu 2026",
        "Öğrenci işleri şubesi çağrı merkezi değerlendirmesi yapıldı.",
        "Türkçe karakterler: çğıöşü ÇĞİÖŞÜ İstanbul Ankara İzmir.",
        "This mixed paragraph tests English accuracy alongside Turkish.",
        "Sözleşme numarası 48291-TR olup ödeme tutarı 12.450,75 TL dir.",
    ]
    tr_ref = " ".join(tr_mixed)

    col1 = [
        "SOL_BASLIK Birinci Sütun Metni",
        "Türkçe sol sütun birinci satır açıklaması.",
        "İkinci satır sol tarafta devam etmektedir.",
        "Üçüncü satır ölçüm verisi 101 içerir.",
        "Dördüncü satır sol sütunun sonudur.",
    ]
    col2 = [
        "SAG_BASLIK İkinci Sütun Metni",
        "Sağ sütun birinci satır ayrı konudur.",
        "İkinci satır sağ tarafta yer almaktadır.",
        "Üçüncü satır analiz sonucu 202 içerir.",
        "Dördüncü satır sağ sütunun bitişidir.",
    ]
    col_ref = " ".join(col1 + col2)

    # 1. Clean Turkish + mixed English scan
    clean_in = tmp_path / "clean.pdf"
    clean_gt = _make_scan_pdf(clean_in, tr_mixed)
    with fitz.open(clean_in) as d:
        clean_before = d[0].get_pixmap().samples
    clean_out = tmp_path / "clean_ocr.pdf"
    res = list(ocr_steps(clean_in, clean_out, language="tur+eng", dpi=200, preprocess=True))[-1]
    assert isinstance(res, OcrResult) and res.recognized == 1
    with fitz.open(clean_out) as d:
        cer, wer = _cer_wer(tr_ref, d[0].get_text("text"))
        dx, dy, missed = _kw_max_drift(d[0], clean_gt, ["Öğrenci", "İstanbul", "English", "48291-TR"], 0.0)
        assert d[0].get_pixmap().samples == clean_before
        assert cer < 0.05, f"Clean CER too high: {cer:.4f}"
        assert dx < 3.0 and dy < 3.0 and not missed, f"Clean drift dx={dx:.2f}, dy={dy:.2f}, missed={missed}"

    # 2. Skewed scans (+3.5 and -5.0 degrees): compare raw vs preprocessed
    for tag, ang in [("skew_pos35", 3.5), ("skew_neg50", -5.0)]:
        sk_in = tmp_path / f"{tag}.pdf"
        sk_gt = _make_scan_pdf(sk_in, tr_mixed, angle=ang)
        sk_raw = tmp_path / f"{tag}_raw.pdf"
        sk_pre = tmp_path / f"{tag}_pre.pdf"
        list(ocr_steps(sk_in, sk_raw, language="tur+eng", dpi=200, preprocess=False))
        list(ocr_steps(sk_in, sk_pre, language="tur+eng", dpi=200, preprocess=True))
        with fitz.open(sk_raw) as dr, fitz.open(sk_pre) as dp:
            raw_cer, _ = _cer_wer(tr_ref, dr[0].get_text("text"))
            pre_cer, _ = _cer_wer(tr_ref, dp[0].get_text("text"))
            raw_dx, raw_dy, _ = _kw_max_drift(dr[0], sk_gt, ["Öğrenci", "İstanbul", "English"], ang)
            pre_dx, pre_dy, pre_missed = _kw_max_drift(dp[0], sk_gt, ["Öğrenci", "İstanbul", "English"], ang)
            assert pre_cer <= raw_cer and pre_cer < 0.05, f"{tag} CER raw={raw_cer:.4f} pre={pre_cer:.4f}"
            assert pre_dx < 4.0 and pre_dy < 4.0 and not pre_missed, f"{tag} pre drift dx={pre_dx:.2f} dy={pre_dy:.2f} missed={pre_missed}"
            assert raw_dy > 6.0, f"{tag} expected raw baseline dy >6pt, got {raw_dy:.2f}"

    # 3. Low-quality scan (110 DPI, low contrast, blur, 1.5% speckle noise)
    lq_in = tmp_path / "low_quality.pdf"
    _make_scan_pdf(lq_in, tr_mixed, low_quality=True)
    lq_raw = tmp_path / "low_quality_raw.pdf"
    lq_pre = tmp_path / "low_quality_pre.pdf"
    list(ocr_steps(lq_in, lq_raw, language="tur+eng", dpi=200, preprocess=False))
    list(ocr_steps(lq_in, lq_pre, language="tur+eng", dpi=200, preprocess=True))
    with fitz.open(lq_raw) as dr, fitz.open(lq_pre) as dp:
        raw_cer, _ = _cer_wer(tr_ref, dr[0].get_text("text"))
        pre_cer, _ = _cer_wer(tr_ref, dp[0].get_text("text"))
        assert raw_cer > 0.25, f"Expected noisy raw CER >0.25, got {raw_cer:.4f}"
        assert pre_cer < 0.12, f"Expected enhanced CER <0.12, got {pre_cer:.4f}"

    # 4. Two-column scan: reading order Left -> Right
    col_in = tmp_path / "two_col.pdf"
    _make_scan_pdf(col_in, col1, col2_lines=col2)
    col_raw = tmp_path / "two_col_raw.pdf"
    col_pre = tmp_path / "two_col_pre.pdf"
    list(ocr_steps(col_in, col_raw, language="tur+eng", dpi=200, preprocess=False))
    list(ocr_steps(col_in, col_pre, language="tur+eng", dpi=200, preprocess=True))
    with fitz.open(col_raw) as dr, fitz.open(col_pre) as dp:
        raw_cer, _ = _cer_wer(col_ref, dr[0].get_text("text"))
        pre_txt = dp[0].get_text("text")
        pre_cer, _ = _cer_wer(col_ref, pre_txt)
        i_sol_end = pre_txt.find("101")
        i_sag_start = pre_txt.find("SAG")
        assert 0 <= i_sol_end < i_sag_start, f"Reading order broken: 101@{i_sol_end}, SAG@{i_sag_start}"
        assert raw_cer > 0.30 and pre_cer < 0.05, f"2-col CER raw={raw_cer:.4f} pre={pre_cer:.4f}"


def _build_edit_fixture(path: Path) -> Path:
    with fitz.open() as doc:
        page = doc.new_page(width=595, height=842)
        page.insert_font(fontname="DJV", fontfile=str(FONT_PATH))
        page.insert_text((50, 70), "Paragraf 1: Bu birinci paragraftır ve altında başka metin vardır.", fontname="DJV", fontsize=11)
        page.insert_text((50, 86), "Paragraf 1 satır 2: Burada kısa bir açıklama yer alır.", fontname="DJV", fontsize=11)
        page.insert_text((50, 120), "Paragraf 2 KORUNMALI: Bu ikinci paragraf kesinlikle ezilmemelidir.", fontname="DJV", fontsize=11)
        page.insert_text((50, 160), "Kısa kelime sağdaki_komsu_metin burada duruyor.", fontname="DJV", fontsize=11)

        tx, ty = 50, 220
        col_w = [140, 110, 220]
        row_h = 28
        rows_data = [
            ["Ürün Adı", "Fiyat", "Açıklama"],
            ["Çaydanlık", "450 TL", "Paslanmaz çelik gövde"],
            ["Kahve Fincanı", "280 TL", "Porselen takım 6 parça"],
        ]
        for r_i, row in enumerate(rows_data):
            cx = tx
            for c_i, cell in enumerate(row):
                rect = fitz.Rect(cx, ty + r_i * row_h, cx + col_w[c_i], ty + (r_i + 1) * row_h)
                fill = (0.88, 0.91, 0.96) if r_i == 0 else None
                page.draw_rect(rect, color=(0.1, 0.1, 0.1), fill=fill, width=1.0)
                page.insert_text((cx + 6, ty + r_i * row_h + 18), cell, fontname="DJV", fontsize=10)
                cx += col_w[c_i]

        page.insert_text((50, 350), "Standard Times-Roman paragraph for font check.", fontname="tiro", fontsize=12)
        doc.save(path)
    return path


def test_text_editing_font_preservation_and_times_roman_fix(tmp_path: Path):
    _app()
    src = _build_edit_fixture(tmp_path / "edit_base.pdf")
    blocks = list_text_blocks(str(src), 0)
    assert all("source_font" in b and "font_name" in b for b in blocks)

    times_block = next(b for b in blocks if "Standard Times-Roman" in b["text"])
    assert "times" in times_block["source_font"].lower()
    assert times_block["font_name"] in ("Times New Roman", "Times-Roman")

    out_times = tmp_path / "edit_times.pdf"
    replace_text_block(
        str(src),
        str(out_times),
        0,
        times_block["bbox"],
        "Updated Times text.",
        font_name="Times-Roman",
        font_size=12.0,
    )
    with fitz.open(out_times) as d:
        txt = d[0].get_text("text")
        assert "Updated Times text." in txt
        assert "Standard Times-Roman" not in txt

    # Turkish glyph check on Unicode replacement
    out_tr = tmp_path / "edit_tr.pdf"
    replace_text_block(
        str(src),
        str(out_tr),
        0,
        times_block["bbox"],
        "ŞĞİÖÇşğıöç Türkçe kontrol",
        font_name="Times-Roman",
        font_size=12.0,
    )
    with fitz.open(out_tr) as d:
        assert "ŞĞİÖÇşğıöç" in d[0].get_text("text")

    dlg = BlockEditorDialog(str(src), 0)
    try:
        idx_times = next(i for i, b in enumerate(dlg.blocks) if "Standard Times-Roman" in b["text"])
        dlg.block_list.setCurrentRow(idx_times)
        assert dlg.font_box.currentText() in ("Times New Roman", "Times-Roman")
    finally:
        dlg.close()
        dlg.deleteLater()


def test_paragraph_overflow_and_word_neighbor_collision_guards(tmp_path: Path):
    src = _build_edit_fixture(tmp_path / "ovf_base.pdf")
    blocks = list_text_blocks(str(src), 0)
    p1 = next(b for b in blocks if b["text"].startswith("Paragraf 1:"))
    p2 = next(b for b in blocks if b["text"].startswith("Paragraf 2 KORUNMALI:"))
    long_text = ("Bu çok daha uzun bir paragraf metnidir ve Türkçe karakterler içerir: ŞĞİÖÇşğıöç. " * 6).strip()

    out_ovf = tmp_path / "edit_overflow.pdf"
    try:
        replace_text_block(str(src), str(out_ovf), 0, p1["bbox"], long_text, font_name="DejaVuSans", font_size=11.0)
    except ValueError as exc:
        assert "çakışmadan" in str(exc) or "sığmadı" in str(exc)
        assert not out_ovf.exists()
    else:
        with fitz.open(out_ovf) as d:
            p2_rect = fitz.Rect(p2["bbox"])
            allowed = set(p2["text"].split())
            colliding = [
                w[4] for w in d[0].get_text("words")
                if fitz.Rect(w[:4]).intersects(p2_rect) and w[4] not in allowed
            ]
            assert not colliding, f"Paragraph overflow collided into Paragraph 2: {colliding}"

    # Word replacement must refuse colliding with right-hand neighbor word
    w_rect = search_words(str(src), 0, "kelime")[0]
    out_bad = tmp_path / "word_bad.pdf"
    with pytest.raises(ValueError, match="çakışmadan"):
        replace_text_at(str(src), 0, w_rect, "COK_UZUN_YENI_KELIME_DENEMESI", str(out_bad), font_path=str(FONT_PATH))
    assert not out_bad.exists()

    # Short replacement succeeds cleanly without overlapping neighbor
    out_ok = tmp_path / "word_ok.pdf"
    replace_text_at(str(src), 0, w_rect, "sözcük", str(out_ok), font_path=str(FONT_PATH))
    with fitz.open(out_ok) as d:
        r_new = d[0].search_for("sözcük")
        r_nbr = d[0].search_for("sağdaki_komsu_metin")
        assert r_new and r_nbr and not r_new[0].intersects(r_nbr[0])


def test_table_cell_isolation_border_and_shading_integrity(tmp_path: Path):
    src = _build_edit_fixture(tmp_path / "tbl_base.pdf")
    blocks = list_text_blocks(str(src), 0)
    tbl_blocks = [b for b in blocks if b.get("in_table")]
    assert len(tbl_blocks) == 9, f"Expected 9 individual table cell blocks, got {len(tbl_blocks)}"

    # Body cell edit preserves table structure and adjacent cells
    price_rect = search_words(str(src), 0, "450 TL")[0]
    out_body = tmp_path / "tbl_body.pdf"
    replace_text_block(str(src), str(out_body), 0, price_rect, "590 TL", font_name="DejaVuSans", font_size=10.0)
    with fitz.open(out_body) as d:
        tabs = d[0].find_tables().tables
        assert len(tabs) == 1
        rows = tabs[0].extract()
        assert rows[1][1] == "590 TL"
        assert rows[1][0] == "Çaydanlık"
        assert rows[2][1] == "280 TL"

    # Shaded header edit via replace_text_at preserves bluish shading (not white patch)
    hdr_rect = fitz.Rect(search_words(str(src), 0, "Fiyat")[0])
    out_hdr = tmp_path / "tbl_hdr.pdf"
    replace_text_at(str(src), 0, tuple(hdr_rect), "Tutar", str(out_hdr), font_path=str(FONT_PATH))
    with fitz.open(out_hdr) as d:
        pix = d[0].get_pixmap(dpi=72, alpha=False)
        rgb = pix.pixel(int(hdr_rect.x0 + 2), int(hdr_rect.y0 + 2))
        assert rgb[2] > rgb[0], f"Header shading lost (expected bluish), got {rgb}"

    # Overflowing table cell text must NOT spill into row 1 below
    out_hdr_long = tmp_path / "tbl_hdr_long.pdf"
    long_hdr = "Birim Fiyat KDV Dahil Çok Uzun Başlık Metni Ekstra"
    try:
        replace_text_block(str(src), str(out_hdr_long), 0, tuple(hdr_rect), long_hdr, font_name="DejaVuSans", font_size=10.0)
    except ValueError:
        assert not out_hdr_long.exists()
    else:
        with fitz.open(out_hdr_long) as d:
            row1_cell = fitz.Rect(190, 248, 300, 276)
            words_r1 = [w[4] for w in d[0].get_text("words") if fitz.Rect(w[:4]).intersects(row1_cell)]
            assert words_r1 == ["450", "TL"], f"Header overflow spilled into row 1: {words_r1}"


def test_ocr_dialog_exposes_preprocess_checkbox(tmp_path: Path):
    _app()
    src = tmp_path / "dummy.pdf"
    with fitz.open() as d:
        d.new_page()
        d.save(src)
    dlg = OcrDialog(str(src), 1, 0)
    try:
        assert hasattr(dlg, "preprocess")
        assert dlg.preprocess.isChecked() is True
    finally:
        dlg.close()
        dlg.deleteLater()
