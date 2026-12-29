"""Smart PDF Table & Document Data Extractor (grid, APA 7 horizontal-rule, and borderless aligned detection; XLSX/CSV/JSON export)."""
from __future__ import annotations

from collections import Counter
import csv
import json
import os
from pathlib import Path
import re
import tempfile

import fitz

_CAPTION_PREFIX_RE = re.compile(
    r"^\s*(Table|Tablo|Çizelge|Cizelge|Tabelle|Tableau|Tabla|Tabela|Tabella|Таблица|表|표|جدول)"
    r"\s*([A-Za-z]?\d+(?:[.\-]\d+)?[A-Za-z]?|[\u0660-\u0669]+(?:\.[\u0660-\u0669]+)?)"
    r"(?:\s*([:.\-–—]))?"
    r"(?:\s+(.*))?$",
    re.IGNORECASE,
)

_PROSE_REF_START_RE = re.compile(
    r"^(?:shows?|presents?|summarizes?|displays?|lists?|reports?|illustrates?|"
    r"demonstrates?|indicates?|contains?|provides?|compares?|reveals?|depicts?|"
    r"is|was|are|were|can|may|will|above|below|also|then|"
    r"göstermektedir|gösterir|sunmaktadır|sunar|özetlemektedir|verilmiştir|"
    r"incelendiğinde|bakıldığında|yer\s+almaktadır|içermektedir)\b",
    re.IGNORECASE,
)

_FOOTNOTE_START_RE = re.compile(
    r"^\s*(?:(?:Note|Notes|Not|Notlar|Source|Sources|Kaynak|Kaynakça|Açıklama|Açıklamalar)\s*[:.]|"
    r"(?:\*{1,3}\s*p\s*[<=>]|†|‡))",
    re.IGNORECASE,
)

_SENTENCE_END_RE = re.compile(r"[.!?]$")
_SHEET_INVALID_RE = re.compile(r"[\\/?*\[\]:]+")


def _clean_rows(raw_rows: list[list]) -> list[list[str]]:
    cleaned: list[list[str]] = []
    for row in raw_rows or ():
        cells = [" ".join(str(cell or "").split()) for cell in row]
        if any(cells):
            cleaned.append(cells)
    if not cleaned:
        return []
    max_cols = max(len(r) for r in cleaned)
    normalized = [r + [""] * (max_cols - len(r)) for r in cleaned]
    keep_cols = [c for c in range(max_cols) if any(r[c] for r in normalized)]
    if not keep_cols:
        return []
    return [[r[c] for c in keep_cols] for r in normalized]


def _color_is_visible(col, opacity: float | None) -> bool:
    if col is None:
        return False
    if opacity is not None and float(opacity) <= 0.05:
        return False
    if isinstance(col, (int, float)):
        return float(col) < 0.98
    if isinstance(col, (tuple, list)):
        vals = [float(v) for v in col]
        return not (vals and all(v >= 0.98 for v in vals))
    return True


def _drawing_paint_visibility(drawing: dict) -> tuple[bool, bool]:
    stroke_vis = _color_is_visible(drawing.get("color"), drawing.get("stroke_opacity"))
    fill_vis = _color_is_visible(drawing.get("fill"), drawing.get("fill_opacity"))
    return stroke_vis, fill_vis


def _overlap_1d(a0: float, a1: float, b0: float, b1: float) -> float:
    return max(0.0, min(a1, b1) - max(a0, b0))


def _extract_horizontal_rules(
    page: fitz.Page,
    words: list[tuple] | None = None,
) -> list[tuple[float, float, float]]:
    """Extract horizontal table rule segments (x0, x1, y) from vector lines and thin filled rects."""
    min_len = max(35.0, float(page.rect.width) * 0.08)
    raw: list[tuple[float, float, float]] = []
    try:
        drawings = page.get_drawings() or ()
    except Exception:
        drawings = ()

    for d in drawings:
        stroke_vis, fill_vis = _drawing_paint_visibility(d)
        if not (stroke_vis or fill_vis):
            continue
        for item in d.get("items") or ():
            op = item[0]
            if op == "l" and stroke_vis:
                p1, p2 = item[1], item[2]
                y1, y2 = float(p1.y), float(p2.y)
                if abs(y1 - y2) <= 1.5:
                    x0 = min(float(p1.x), float(p2.x))
                    x1 = max(float(p1.x), float(p2.x))
                    if x1 - x0 >= min_len:
                        raw.append((x0, x1, (y1 + y2) / 2.0))
            elif op == "re":
                r = fitz.Rect(item[1])
                rw = float(r.x1) - float(r.x0)
                rh = float(r.y1) - float(r.y0)
                if rw < min_len:
                    continue
                if rh <= 4.0:
                    raw.append((float(r.x0), float(r.x1), (float(r.y0) + float(r.y1)) / 2.0))
                elif stroke_vis and rh > 4.0:
                    raw.append((float(r.x0), float(r.x1), float(r.y0)))
                    raw.append((float(r.x0), float(r.x1), float(r.y1)))
            elif op == "qu":
                q = item[1]
                pts = (q.ul, q.ur, q.ll, q.lr)
                xs = [float(p.x) for p in pts]
                ys = [float(p.y) for p in pts]
                if (max(ys) - min(ys)) <= 4.0 and (max(xs) - min(xs)) >= min_len:
                    raw.append((min(xs), max(xs), (min(ys) + max(ys)) / 2.0))

    if not raw:
        return []

    # Merge collinear horizontal segments at essentially the same y
    raw.sort(key=lambda r: (round(r[2], 1), r[0]))
    merged: list[tuple[float, float, float]] = []
    for x0, x1, y in raw:
        placed = False
        for i in range(len(merged) - 1, -1, -1):
            mx0, mx1, my = merged[i]
            if abs(y - my) <= 1.5 and x0 <= mx1 + 5.0 and x1 >= mx0 - 5.0:
                w_m = max(1.0, mx1 - mx0)
                w_c = max(1.0, x1 - x0)
                new_y = (my * w_m + y * w_c) / (w_m + w_c)
                merged[i] = (min(mx0, x0), max(mx1, x1), new_y)
                placed = True
                break
        if not placed:
            merged.append((x0, x1, y))

    merged.sort(key=lambda r: (r[2], r[0]))
    if words is None:
        words = page.get_text("words", sort=True) or []

    # Collapse double rules (\hline\hline) that have no text between them
    collapsed: list[tuple[float, float, float]] = []
    for x0, x1, y in merged:
        if collapsed:
            px0, px1, py = collapsed[-1]
            min_w = max(1.0, min(px1 - px0, x1 - x0))
            ov = _overlap_1d(px0, px1, x0, x1)
            if abs(y - py) <= 4.0 and (ov / min_w) >= 0.85:
                ux0, ux1 = min(px0, x0), max(px1, x1)
                has_words_between = any(
                    float(w[2]) > ux0 and float(w[0]) < ux1
                    and float(w[3]) > (py + 0.3) and float(w[1]) < (y - 0.3)
                    for w in words
                )
                if not has_words_between:
                    collapsed[-1] = (ux0, ux1, (py + y) / 2.0)
                    continue
        collapsed.append((x0, x1, y))
    return collapsed


def _extract_vertical_segments(page: fitz.Page) -> list[tuple[float, float, float]]:
    """Extract vertical lines (x, y0, y1) from vector drawings."""
    segs: list[tuple[float, float, float]] = []
    try:
        drawings = page.get_drawings() or ()
    except Exception:
        drawings = ()

    for d in drawings:
        stroke_vis, fill_vis = _drawing_paint_visibility(d)
        if not (stroke_vis or fill_vis):
            continue
        for item in d.get("items") or ():
            op = item[0]
            if op == "l" and stroke_vis:
                p1, p2 = item[1], item[2]
                x1, x2 = float(p1.x), float(p2.x)
                y0, y1 = min(float(p1.y), float(p2.y)), max(float(p1.y), float(p2.y))
                if abs(x1 - x2) <= 1.5 and (y1 - y0) >= 12.0:
                    segs.append(((x1 + x2) / 2.0, y0, y1))
            elif op == "re":
                r = fitz.Rect(item[1])
                rw = float(r.x1) - float(r.x0)
                rh = float(r.y1) - float(r.y0)
                if rh < 12.0:
                    continue
                if rw <= 3.5:
                    segs.append(((float(r.x0) + float(r.x1)) / 2.0, float(r.y0), float(r.y1)))
                elif stroke_vis and rw > 8.0:
                    segs.append((float(r.x0), float(r.y0), float(r.y1)))
                    segs.append((float(r.x1), float(r.y0), float(r.y1)))
    return segs


def _has_interior_vertical_lines(
    bbox: tuple[float, float, float, float],
    v_segments: list[tuple[float, float, float]],
) -> bool:
    bx0, by0, bx1, by1 = bbox
    min_ov = max(10.0, (by1 - by0) * 0.25)
    for vx, vy0, vy1 in v_segments:
        if (bx0 + 6.0) < vx < (bx1 - 6.0):
            if _overlap_1d(by0, by1, vy0, vy1) >= min_ov:
                return True
    return False


def _extract_page_lines(page: fitz.Page, words: list[tuple]) -> list[dict]:
    """Cluster words into visual text lines enriched with span typography metadata."""
    if not words:
        return []

    spans: list[dict] = []
    try:
        pdict = page.get_text("dict", sort=True) or {}
        for blk in pdict.get("blocks") or ():
            if blk.get("type") != 0:
                continue
            for ln in blk.get("lines") or ():
                for sp in ln.get("spans") or ():
                    stxt = sp.get("text", "")
                    if not stxt or not stxt.strip():
                        continue
                    sb = sp.get("bbox") or (0, 0, 0, 0)
                    fname = str(sp.get("font") or "").lower()
                    flags = int(sp.get("flags") or 0)
                    is_bold = bool(flags & 16) or any(
                        tok in fname for tok in ("bold", "black", "heavy", "semibold", "demi", "hebo")
                    )
                    is_italic = bool(flags & 2) or any(
                        tok in fname for tok in ("italic", "oblique", "heit", "slanted")
                    )
                    spans.append({
                        "bbox": (float(sb[0]), float(sb[1]), float(sb[2]), float(sb[3])),
                        "size": float(sp.get("size") or 10.0),
                        "bold": is_bold,
                        "italic": is_italic,
                    })
    except Exception:
        spans = []

    heights = [float(w[3]) - float(w[1]) for w in words if (float(w[3]) - float(w[1])) > 1.0]
    med_h = sorted(heights)[len(heights) // 2] if heights else 10.0
    y_tol = max(3.5, min(6.0, med_h * 0.42))

    sorted_words = sorted(words, key=lambda w: ((float(w[1]) + float(w[3])) / 2.0, float(w[0])))
    word_groups: list[list[tuple]] = []
    group_cys: list[float] = []
    for w in sorted_words:
        cy = (float(w[1]) + float(w[3])) / 2.0
        if word_groups and abs(cy - group_cys[-1]) <= y_tol:
            grp = word_groups[-1]
            grp.append(w)
            group_cys[-1] = sum((float(x[1]) + float(x[3])) / 2.0 for x in grp) / len(grp)
        else:
            word_groups.append([w])
            group_cys.append(cy)

    lines: list[dict] = []
    for grp in word_groups:
        grp.sort(key=lambda w: float(w[0]))
        x0 = min(float(w[0]) for w in grp)
        y0 = min(float(w[1]) for w in grp)
        x1 = max(float(w[2]) for w in grp)
        y1 = max(float(w[3]) for w in grp)
        max_gap = 0.0
        for i in range(1, len(grp)):
            g = float(grp[i][0]) - float(grp[i - 1][2])
            if g > max_gap:
                max_gap = g
        text = " ".join(str(w[4]) for w in grp)
        cy = (y0 + y1) / 2.0

        matching_spans = [
            sp for sp in spans
            if sp["bbox"][1] - 2.0 <= cy <= sp["bbox"][3] + 2.0
            and _overlap_1d(x0 - 2.0, x1 + 2.0, sp["bbox"][0], sp["bbox"][2]) > 0.0
        ]
        is_bold = any(sp["bold"] for sp in matching_spans)
        is_italic = any(sp["italic"] for sp in matching_spans)
        max_size = max((sp["size"] for sp in matching_spans), default=med_h)
        lines.append({
            "words": grp,
            "text": text,
            "bbox": (x0, y0, x1, y1),
            "cy": cy,
            "max_gap": max_gap,
            "has_tabular_gap": max_gap >= 14.0,
            "word_count": len(grp),
            "is_bold": is_bold,
            "is_italic": is_italic,
            "max_size": max_size,
        })

    lines.sort(key=lambda ln: (ln["bbox"][1], ln["bbox"][0]))
    return lines


def _format_caption_label(prefix: str, num: str) -> str:
    if prefix in {"表", "표"} and " " not in prefix:
        return f"{prefix} {num}" if prefix == "표" else f"{prefix}{num}"
    return f"{prefix} {num}"


def _detect_caption_blocks(
    lines: list[dict],
    horiz_rules: list[tuple[float, float, float]],
) -> list[dict]:
    """Detect APA 7 two-line captions (Table 1 + italic subtitle) and single-line/wrapped captions."""
    captions: list[dict] = []
    used_indices: set[int] = set()
    n_lines = len(lines)

    for i, ln in enumerate(lines):
        if i in used_indices:
            continue
        if ln["max_gap"] >= 28.0:
            continue
        m = _CAPTION_PREFIX_RE.match(ln["text"])
        if not m:
            continue
        prefix, num, sep, rest = m.group(1), m.group(2), m.group(3), (m.group(4) or "").strip()

        # Guard against prose mentions such as "Table 1 shows that..."
        if not sep and rest:
            if _PROSE_REF_START_RE.match(rest):
                continue
            if len(rest.split()) >= 10 and _SENTENCE_END_RE.search(rest) and not (ln["is_bold"] or ln["is_italic"]):
                continue
        elif sep == "." and rest and len(rest.split()) >= 18 and _SENTENCE_END_RE.search(rest) and not (ln["is_bold"] or ln["is_italic"]):
            # Very long unstyled sentence starting with "Table 1. ..." is likely prose, not a heading
            if _PROSE_REF_START_RE.match(rest):
                continue

        label = _format_caption_label(prefix, num)
        sub_texts: list[str] = []
        block_indices = [i]
        bx0, by0, bx1, by1 = ln["bbox"]
        prev_ln = ln

        # Standalone label (classic APA 7) or wrapped caption headline can continue across 1-3 lines
        allow_subtitle = (not rest) or (not _SENTENCE_END_RE.search(rest))
        if allow_subtitle:
            max_cont = 3 if not rest else 2
            for j in range(i + 1, min(n_lines, i + 1 + max_cont)):
                nxt = lines[j]
                if j in used_indices:
                    break
                v_gap = nxt["bbox"][1] - prev_ln["bbox"][3]
                if v_gap > 18.0 or v_gap < -2.0:
                    break
                # Stop at any horizontal rule strictly between prev_ln and nxt
                rx0 = min(bx0, nxt["bbox"][0]) - 10.0
                rx1 = max(bx1, nxt["bbox"][2]) + 10.0
                if any(
                    _overlap_1d(rx0, rx1, r[0], r[1]) >= 20.0
                    and (prev_ln["bbox"][3] - 1.5) <= r[2] <= (nxt["bbox"][1] + 1.5)
                    for r in horiz_rules
                ):
                    break
                if _CAPTION_PREFIX_RE.match(nxt["text"]) or _FOOTNOTE_START_RE.match(nxt["text"]):
                    break
                if nxt["has_tabular_gap"] or nxt["word_count"] == 0:
                    break
                # Guard against continuing into non-italic body prose when first line had no rest
                if not rest and len(sub_texts) >= 1 and len(nxt["text"]) > 85 and not nxt["is_italic"]:
                    break
                # For wrapped single-line captions, avoid pulling normal body paragraphs into title
                if rest and abs(nxt["bbox"][1] - prev_ln["bbox"][3]) > 10.0:
                    break
                sub_texts.append(nxt["text"])
                block_indices.append(j)
                bx0 = min(bx0, nxt["bbox"][0])
                by1 = max(by1, nxt["bbox"][3])
                bx1 = max(bx1, nxt["bbox"][2])
                prev_ln = nxt

        if not rest and sub_texts:
            title = f"{label} — {' '.join(sub_texts)}"
        elif sub_texts:
            title = f"{ln['text']} {' '.join(sub_texts)}"
        else:
            title = ln["text"].strip()

        title = " ".join(title.split())
        used_indices.update(block_indices)
        captions.append({
            "label": label,
            "title": title,
            "bbox": (bx0, by0, bx1, by1),
            "line_indices": set(block_indices),
        })

    return captions


def _rule_alignment_groups(
    rules: list[tuple[float, float, float]],
) -> list[list[tuple[float, float, float]]]:
    """Cluster horizontal rules by horizontal span so two-column layouts don't cross-contaminate."""
    groups: list[list[tuple[float, float, float]]] = []
    for x0, x1, y in sorted(rules, key=lambda r: (r[2], r[0])):
        best_idx = -1
        best_score = -1.0
        rw = max(1.0, x1 - x0)
        for idx, grp in enumerate(groups):
            gx0 = min(r[0] for r in grp)
            gx1 = max(r[1] for r in grp)
            gw = max(1.0, gx1 - gx0)
            ov = _overlap_1d(gx0, gx1, x0, x1)
            ratio = ov / min(gw, rw)
            if ratio >= 0.72 and abs(x0 - gx0) <= 32.0 and abs(x1 - gx1) <= 32.0:
                if ratio > best_score:
                    best_score = ratio
                    best_idx = idx
        if best_idx >= 0:
            groups[best_idx].append((x0, x1, y))
        else:
            groups.append([(x0, x1, y)])
    for grp in groups:
        grp.sort(key=lambda r: r[2])
    return groups


def _parse_band_to_rows(
    band_words: list[tuple],
    x0: float,
    x1: float,
    y_top: float,
    y_bot: float,
    internal_rules: list[tuple[float, float, float]],
    spanner_rules: list[tuple[float, float, float]],
) -> list[list[str]]:
    """Convert words inside a horizontal-rule band into aligned tabular rows with header merging."""
    if not band_words:
        return []

    heights = [float(w[3]) - float(w[1]) for w in band_words if (float(w[3]) - float(w[1])) > 1.0]
    med_h = sorted(heights)[len(heights) // 2] if heights else 10.0
    y_tol = max(3.5, min(6.0, med_h * 0.45))

    sorted_words = sorted(band_words, key=lambda w: ((float(w[1]) + float(w[3])) / 2.0, float(w[0])))
    line_groups: list[list[tuple]] = []
    line_cys: list[float] = []
    for w in sorted_words:
        cy = (float(w[1]) + float(w[3])) / 2.0
        if line_groups and abs(cy - line_cys[-1]) <= y_tol:
            grp = line_groups[-1]
            grp.append(w)
            line_cys[-1] = sum((float(x[1]) + float(x[3])) / 2.0 for x in grp) / len(grp)
        else:
            line_groups.append([w])
            line_cys.append(cy)

    if len(line_groups) < 2:
        return []

    rule_w = max(1.0, x1 - x0)
    line_records: list[dict] = []
    intra_word_spaces: list[float] = []
    for grp, cy in zip(line_groups, line_cys):
        grp.sort(key=lambda w: float(w[0]))
        lx0 = float(grp[0][0])
        lx1 = float(grp[-1][2])
        # Track small word spaces vs large column gutters
        gaps = [float(grp[i][0]) - float(grp[i - 1][2]) for i in range(1, len(grp))]
        small_spaces = [g for g in gaps if 0.2 <= g < 8.0]
        intra_word_spaces.extend(small_spaces)
        max_gap = max(gaps, default=0.0)
        line_records.append({
            "words": grp,
            "cy": cy,
            "x0": lx0,
            "x1": lx1,
            "max_gap": max_gap,
        })

    # Compute typical intra-word space width to distinguish normal spaces from column gutters
    med_space = sorted(intra_word_spaces)[len(intra_word_spaces) // 2] if intra_word_spaces else 3.2
    med_space = max(2.0, min(6.0, med_space))

    # Build horizontal word-chunk intervals per line so normal word spaces inside a cell merge cleanly
    def _build_col_bounds(min_gutter: float) -> list[tuple[float, float]]:
        ox0 = int(x0) - 2
        ox1 = int(x1) + 3
        width_pts = max(1, ox1 - ox0)
        occ = [0] * width_pts

        # Skip wide single-chunk spanner lines when estimating vertical gutters if >= 3 lines exist
        for rec in line_records:
            ws = rec["words"]
            is_wide_single_chunk = (
                len(line_records) >= 3
                and (rec["x1"] - rec["x0"]) >= rule_w * 0.65
                and rec["max_gap"] < min_gutter
            )
            if is_wide_single_chunk:
                continue
            # Merge words separated by less than min_gutter * 0.72 into cohesive cell chunks
            chunks: list[tuple[float, float]] = []
            cx0, cx1 = float(ws[0][0]), float(ws[0][2])
            for w in ws[1:]:
                wx0, wx1 = float(w[0]), float(w[2])
                if (wx0 - cx1) < max(3.5, min_gutter * 0.72):
                    cx1 = max(cx1, wx1)
                else:
                    chunks.append((cx0, cx1))
                    cx0, cx1 = wx0, wx1
            chunks.append((cx0, cx1))
            for a, b in chunks:
                ia = max(0, int(a) - ox0)
                ib = min(width_pts, int(b + 0.99) - ox0)
                for p in range(ia, ib):
                    occ[p] += 1

        # Trim leading/trailing empty margins outside leftmost/rightmost content
        active_indices = [i for i, val in enumerate(occ) if val > 0]
        if not active_indices:
            return []
        left_i, right_i = active_indices[0], active_indices[-1]
        gutters: list[float] = []
        run_start: int | None = None
        for idx in range(left_i, right_i + 1):
            if occ[idx] == 0:
                if run_start is None:
                    run_start = idx
            else:
                if run_start is not None:
                    run_len = idx - run_start
                    if run_len >= min_gutter:
                        gutters.append(ox0 + (run_start + idx) / 2.0)
                    run_start = None

        bounds: list[tuple[float, float]] = []
        cur_left = x0 - 5.0
        for g_mid in gutters:
            bounds.append((cur_left, g_mid))
            cur_left = g_mid
        bounds.append((cur_left, x1 + 5.0))
        return bounds

    min_gutter = max(5.5, med_space * 1.6)
    col_bounds = _build_col_bounds(min_gutter)
    if len(col_bounds) < 2:
        col_bounds = _build_col_bounds(4.0)
    if len(col_bounds) < 2:
        return []

    n_cols = len(col_bounds)

    def _assign_line_to_cells(rec: dict) -> list[str]:
        row = [""] * n_cols
        buckets: list[list[str]] = [[] for _ in range(n_cols)]
        for w in rec["words"]:
            wcx = (float(w[0]) + float(w[2])) / 2.0
            col_i = n_cols - 1
            for ci, (c0, c1) in enumerate(col_bounds):
                if wcx <= c1 or ci == n_cols - 1:
                    col_i = ci
                    break
            buckets[col_i].append(str(w[4]))
        for ci, bwords in enumerate(buckets):
            if bwords:
                row[ci] = " ".join(bwords)
        return row

    raw_line_cells = [(_assign_line_to_cells(rec), rec["cy"]) for rec in line_records]

    # Reject accidental prose traps: demand multi-column presence across lines
    multi_cell_rows = sum(1 for r, _ in raw_line_cells if sum(1 for c in r if c) >= 2)
    if multi_cell_rows < 2 or (multi_cell_rows / max(1, len(raw_line_cells))) < 0.45:
        return []

    # Merge multi-line APA 7 headers above the header-bottom rule when appropriate
    header_rule_y: float | None = None
    for _, _, ry in sorted(internal_rules, key=lambda r: r[2]):
        above = sum(1 for _, cy in raw_line_cells if cy < ry)
        below = sum(1 for _, cy in raw_line_cells if cy > ry)
        if 1 <= above <= 4 and below >= 1:
            header_rule_y = ry
            break

    final_rows: list[list[str]] = []
    if header_rule_y is not None:
        header_part = [(r, cy) for r, cy in raw_line_cells if cy < header_rule_y]
        body_part = [r for r, cy in raw_line_cells if cy > header_rule_y]
        inner_spanners = [
            sr for sr in spanner_rules
            if y_top + 2.0 < sr[2] < header_rule_y - 2.0
        ]
        if inner_spanners:
            split_y = max(sr[2] for sr in inner_spanners)
            top_h = [r for r, cy in header_part if cy < split_y]
            bot_h = [r for r, cy in header_part if cy > split_y]
            final_rows.extend(top_h)
            if bot_h:
                merged_bot = [" ".join(r[c] for r in bot_h if r[c]).strip() for c in range(n_cols)]
                final_rows.append(merged_bot)
        elif 2 <= len(header_part) <= 3:
            merged_h = [" ".join(r[c] for r, _ in header_part if r[c]).strip() for c in range(n_cols)]
            final_rows.append(merged_h)
        else:
            final_rows.extend(r for r, _ in header_part)
        final_rows.extend(body_part)
    else:
        final_rows = [r for r, _ in raw_line_cells]

    return _clean_rows(final_rows)


def _extract_rule_bounded_tables(
    page: fitz.Page,
    horiz_rules: list[tuple[float, float, float]],
    v_segments: list[tuple[float, float, float]],
    lines: list[dict],
    captions: list[dict],
    words: list[tuple],
) -> list[dict]:
    """Detect APA 7 / booktabs tables bounded by horizontal rules without vertical borders."""
    if len(horiz_rules) < 2 or not words:
        return []

    main_min_w = max(110.0, float(page.rect.width) * 0.25)
    main_rules = [r for r in horiz_rules if (r[1] - r[0]) >= main_min_w]
    short_rules = [r for r in horiz_rules if (r[1] - r[0]) < main_min_w]
    if len(main_rules) < 2:
        return []

    results: list[dict] = []
    for grp in _rule_alignment_groups(main_rules):
        if len(grp) < 2:
            continue

        # Classify consecutive intervals (grp[i], grp[i+1]) as inside a table or separator/outside
        inside_flags: list[bool] = []
        for i in range(len(grp) - 1):
            r_top = grp[i]
            r_bot = grp[i + 1]
            y0, y1 = r_top[2], r_bot[2]
            gx0 = min(r_top[0], r_bot[0]) - 8.0
            gx1 = max(r_top[1], r_bot[1]) + 8.0
            rw = max(1.0, (r_top[1] - r_top[0] + r_bot[1] - r_bot[0]) / 2.0)

            int_lines = [
                ln for ln in lines
                if (y0 - 1.0) < ln["cy"] < (y1 + 1.0)
                and _overlap_1d(gx0, gx1, ln["bbox"][0], ln["bbox"][2]) > 5.0
            ]
            if not int_lines:
                inside_flags.append(False)
                continue

            # If a numbered caption sits inside this interval, the interval separates tables
            has_caption_inside = False
            for cap in captions:
                cy0, cy1 = cap["bbox"][1], cap["bbox"][3]
                if (y0 + 1.0) <= cy0 and cy1 <= (y1 - 1.0):
                    if _overlap_1d(gx0, gx1, cap["bbox"][0], cap["bbox"][2]) >= 15.0:
                        has_caption_inside = True
                        break
            if has_caption_inside:
                inside_flags.append(False)
                continue

            # If first line below top rule is a table footnote (Note. / Not. / Source:), this is outside
            first_ln = int_lines[0]
            if not first_ln["has_tabular_gap"] and _FOOTNOTE_START_RE.match(first_ln["text"]):
                inside_flags.append(False)
                continue

            # Large blank gaps or multi-line full-width prose paragraphs mark outside intervals
            large_gap = (int_lines[0]["bbox"][1] - y0) > 45.0 or (y1 - int_lines[-1]["bbox"][3]) > 45.0
            if not large_gap:
                for k in range(1, len(int_lines)):
                    if (int_lines[k]["bbox"][1] - int_lines[k - 1]["bbox"][3]) > 50.0:
                        large_gap = True
                        break
            if large_gap:
                inside_flags.append(False)
                continue

            consec_prose = 0
            is_prose_sep = False
            for ln in int_lines:
                lw = ln["bbox"][2] - ln["bbox"][0]
                if not ln["has_tabular_gap"] and lw >= rw * 0.70 and ln["word_count"] >= 8:
                    consec_prose += 1
                    if consec_prose >= 2:
                        is_prose_sep = True
                        break
                else:
                    consec_prose = 0
            if is_prose_sep:
                inside_flags.append(False)
                continue

            inside_flags.append(True)

        # Merge runs of True intervals into table bands
        idx = 0
        while idx < len(inside_flags):
            if not inside_flags[idx]:
                idx += 1
                continue
            start_i = idx
            while idx < len(inside_flags) and inside_flags[idx]:
                idx += 1
            end_i = idx

            band_rules = grp[start_i : end_i + 1]
            bx0 = min(r[0] for r in band_rules)
            bx1 = max(r[1] for r in band_rules)
            by0 = band_rules[0][2]
            by1 = band_rules[-1][2]
            bbox = (bx0, by0, bx1, by1)

            # Skip bordered grids that already have full interior vertical lines
            if _has_interior_vertical_lines(bbox, v_segments):
                continue

            band_words = [
                w for w in words
                if (by0 - 1.5) <= ((float(w[1]) + float(w[3])) / 2.0) <= (by1 + 1.5)
                and (bx0 - 10.0) <= ((float(w[0]) + float(w[2])) / 2.0) <= (bx1 + 10.0)
            ]
            spanner_rules = [
                sr for sr in short_rules
                if (by0 + 2.0) < sr[2] < (by1 - 2.0)
                and sr[0] >= (bx0 - 8.0) and sr[1] <= (bx1 + 8.0)
            ]
            rows = _parse_band_to_rows(
                band_words,
                bx0,
                bx1,
                by0,
                by1,
                band_rules[1:-1],
                spanner_rules,
            )
            if len(rows) >= 2 and len(rows[0]) >= 2:
                results.append({"rows": rows, "bbox": bbox, "method": "apa_rules"})

    return results


def _bbox_overlap_ratio(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    x_ov = _overlap_1d(a[0], a[2], b[0], b[2])
    y_ov = _overlap_1d(a[1], a[3], b[1], b[3])
    if x_ov <= 0.0 or y_ov <= 0.0:
        return 0.0
    inter = x_ov * y_ov
    area_a = max(1.0, (a[2] - a[0]) * (a[3] - a[1]))
    area_b = max(1.0, (b[2] - b[0]) * (b[3] - b[1]))
    return inter / min(area_a, area_b)


def _extract_aligned_tables(
    page: fitz.Page,
    *,
    excluded_bboxes: list[tuple[float, float, float, float]] | None = None,
    caption_bboxes: list[tuple[float, float, float, float]] | None = None,
    words: list[tuple] | None = None,
) -> list[dict]:
    """Fallback borderless table detector grouping words by y-row and x-gaps."""
    if words is None:
        words = page.get_text("words", sort=True)
    if not words:
        return []

    ex_boxes = list(excluded_bboxes or ())
    cap_boxes = list(caption_bboxes or ())

    def _word_in_boxes(w: tuple, boxes: list[tuple[float, float, float, float]]) -> bool:
        if not boxes:
            return False
        cx = (float(w[0]) + float(w[2])) / 2.0
        cy = (float(w[1]) + float(w[3])) / 2.0
        return any((b[0] - 4.0) <= cx <= (b[2] + 4.0) and (b[1] - 3.0) <= cy <= (b[3] + 3.0) for b in boxes)

    filtered_words = [
        w for w in words
        if not _word_in_boxes(w, ex_boxes) and not _word_in_boxes(w, cap_boxes)
    ]
    if not filtered_words:
        return []

    lines: list[list[tuple]] = []
    for w in filtered_words:
        cy = (float(w[1]) + float(w[3])) / 2.0
        if lines and abs(cy - ((float(lines[-1][0][1]) + float(lines[-1][0][3])) / 2.0)) <= 3.5:
            lines[-1].append(w)
        else:
            lines.append([w])

    parsed_rows: list[tuple[list[str], tuple[float, float, float, float], str]] = []
    for ln in lines:
        ln.sort(key=lambda item: float(item[0]))
        cols: list[str] = []
        cur_words = [str(ln[0][4])]
        prev_x1 = float(ln[0][2])
        for w in ln[1:]:
            gap = float(w[0]) - prev_x1
            if gap >= 14.0:
                cols.append(" ".join(cur_words))
                cur_words = [str(w[4])]
            else:
                cur_words.append(str(w[4]))
            prev_x1 = float(w[2])
        cols.append(" ".join(cur_words))
        bbox = (
            min(float(w[0]) for w in ln),
            min(float(w[1]) for w in ln),
            max(float(w[2]) for w in ln),
            max(float(w[3]) for w in ln),
        )
        full_text = " ".join(str(w[4]) for w in ln)
        parsed_rows.append((cols, bbox, full_text))

    tables: list[dict] = []
    run: list[tuple[list[str], tuple[float, float, float, float]]] = []

    def _flush_run():
        if len(run) >= 3:
            rows = _clean_rows([r[0] for r in run])
            if len(rows) >= 2 and len(rows[0]) >= 2:
                tbox = (
                    min(r[1][0] for r in run),
                    min(r[1][1] for r in run),
                    max(r[1][2] for r in run),
                    max(r[1][3] for r in run),
                )
                tables.append({"rows": rows, "bbox": tbox, "method": "aligned"})

    for row_cells, bbox, full_text in parsed_rows:
        if len(row_cells) >= 2 and not _FOOTNOTE_START_RE.match(full_text):
            run.append((row_cells, bbox))
        else:
            _flush_run()
            run = []
    _flush_run()
    return tables


def _attach_caption_to_table(
    bbox: tuple[float, float, float, float],
    lines: list[dict],
    captions: list[dict],
    horiz_rules: list[tuple[float, float, float]],
    prev_bottom: float,
) -> tuple[str, str]:
    """Match a table bbox to its nearest caption block above, or a short styled heading."""
    tx0, ty0, tx1, _ = bbox
    best_cap: dict | None = None
    best_dist = 1e9

    for cap in captions:
        cx0, cy0, cx1, cy1 = cap["bbox"]
        if cy0 < prev_bottom - 2.0 or cy1 > ty0 + 3.0:
            continue
        dist = ty0 - cy1
        if dist < -3.0 or dist > 52.0:
            continue
        if _overlap_1d(tx0 - 28.0, tx1 + 28.0, cx0, cx1) < 15.0:
            continue
        # Ensure no unrelated horizontal rule sits strictly between caption bottom and table top
        has_blocking_rule = any(
            (cy1 + 1.0) <= r[2] <= (ty0 - 2.5)
            and _overlap_1d(tx0 - 10.0, tx1 + 10.0, r[0], r[1]) >= 40.0
            for r in horiz_rules
        )
        if has_blocking_rule:
            continue
        if dist < best_dist:
            best_dist = dist
            best_cap = cap

    if best_cap is not None:
        return best_cap["title"], best_cap["label"]

    # Conservative secondary fallback: single short styled heading right above the table
    for ln in reversed(lines):
        lx0, ly0, lx1, ly1 = ln["bbox"]
        if ly1 > ty0 + 2.0:
            continue
        if ly0 < prev_bottom - 2.0:
            break
        dist = ty0 - ly1
        if dist > 26.0:
            break
        if _overlap_1d(tx0 - 25.0, tx1 + 25.0, lx0, lx1) < 15.0:
            continue
        has_blocking_rule = any(
            (ly1 + 1.0) <= r[2] <= (ty0 - 2.5)
            and _overlap_1d(tx0 - 10.0, tx1 + 10.0, r[0], r[1]) >= 40.0
            for r in horiz_rules
        )
        if has_blocking_rule:
            continue
        txt = ln["text"].strip()
        if (
            not ln["has_tabular_gap"]
            and not _FOOTNOTE_START_RE.match(txt)
            and 2 <= len(txt) <= 85
            and ln["word_count"] <= 10
            and not _SENTENCE_END_RE.search(txt)
            and (ln["is_bold"] or ln["is_italic"])
        ):
            return txt, ""
        break

    return "", ""


def _attach_footnotes_to_table(
    bbox: tuple[float, float, float, float],
    lines: list[dict],
    next_top: float,
) -> str:
    """Capture table footnote/source lines immediately below the table bottom rule without polluting rows."""
    tx0, _ty0, tx1, ty1 = bbox
    collected: list[str] = []
    started = False
    for ln in lines:
        lx0, ly0, lx1, ly1 = ln["bbox"]
        if ly0 < ty1 - 1.5:
            continue
        if ly0 > next_top - 1.0:
            break
        if ly0 - ty1 > (26.0 if not started else 42.0):
            break
        if _overlap_1d(tx0 - 20.0, tx1 + 20.0, lx0, lx1) < 15.0:
            continue
        txt = ln["text"].strip()
        if not started:
            if _FOOTNOTE_START_RE.match(txt):
                collected.append(txt)
                started = True
        else:
            if len(collected) >= 3 or (ly0 - prev_ly1) > 16.0:
                break
            collected.append(txt)
        prev_ly1 = ly1
    return " ".join(collected)


def extract_tables_from_pdf(
    source: str,
    *,
    page_numbers: list[int] | None = None,
    password: str | None = None,
) -> list[dict]:
    """Detect and extract structured tables (grid, APA 7 rule-bounded, aligned borderless) across selected PDF pages."""
    src = Path(source).expanduser().resolve()
    if not src.is_file():
        raise FileNotFoundError("PDF dosyası bulunamadı.")

    with fitz.open(str(src)) as doc:
        if doc.needs_pass and not doc.authenticate(password or ""):
            raise ValueError("PDF parolası eksik veya hatalı.")
        total_pages = len(doc)
        if page_numbers is None:
            selected = list(range(1, total_pages + 1))
        else:
            selected = sorted({int(p) for p in page_numbers})
            if not selected or any(p < 1 or p > total_pages for p in selected):
                raise ValueError(f"Sayfalar 1 ile {total_pages} arasında olmalıdır.")

        extracted: list[dict] = []
        table_idx = 1
        for page_no in selected:
            page = doc[page_no - 1]
            words = page.get_text("words", sort=True) or []
            horiz_rules = _extract_horizontal_rules(page, words=words)
            v_segments = _extract_vertical_segments(page)
            lines = _extract_page_lines(page, words)
            captions = _detect_caption_blocks(lines, horiz_rules)

            grid_hits: list[dict] = []
            try:
                finder = page.find_tables()
                for tbl in getattr(finder, "tables", ()) or ():
                    rows = _clean_rows(tbl.extract())
                    if len(rows) >= 2 and len(rows[0]) >= 2:
                        bbox = tuple(float(v) for v in tbl.bbox)
                        grid_hits.append({"rows": rows, "bbox": bbox, "method": "grid"})
            except Exception:
                pass

            rule_hits = _extract_rule_bounded_tables(
                page, horiz_rules, v_segments, lines, captions, words
            )

            # Fuse grid hits and APA 7 rule-bounded hits without losing either or creating duplicates
            page_hits: list[dict] = []
            used_rule_indices: set[int] = set()
            for g in grid_hits:
                overlapping_rules = [
                    (ri, r)
                    for ri, r in enumerate(rule_hits)
                    if _bbox_overlap_ratio(g["bbox"], r["bbox"]) >= 0.45
                ]
                if overlapping_rules and not _has_interior_vertical_lines(g["bbox"], v_segments):
                    for ri, r in overlapping_rules:
                        if ri not in used_rule_indices:
                            page_hits.append(r)
                            used_rule_indices.add(ri)
                else:
                    page_hits.append(g)
                    for ri, _ in overlapping_rules:
                        used_rule_indices.add(ri)

            for ri, r in enumerate(rule_hits):
                if ri not in used_rule_indices:
                    page_hits.append(r)

            covered_boxes = [h["bbox"] for h in page_hits]
            cap_boxes = [c["bbox"] for c in captions]
            aligned_hits = _extract_aligned_tables(
                page,
                excluded_bboxes=covered_boxes,
                caption_bboxes=cap_boxes,
                words=words,
            )
            page_hits.extend(aligned_hits)
            page_hits.sort(key=lambda h: (h["bbox"][1], h["bbox"][0]))

            prev_bottom = 0.0
            for idx_hit, hit in enumerate(page_hits):
                rows = hit["rows"]
                bbox = hit["bbox"]
                next_top = page_hits[idx_hit + 1]["bbox"][1] if idx_hit + 1 < len(page_hits) else float(page.rect.y1)
                title, label = _attach_caption_to_table(
                    bbox, lines, captions, horiz_rules, prev_bottom
                )
                footnotes = _attach_footnotes_to_table(bbox, lines, next_top)
                extracted.append({
                    "id": table_idx,
                    "page": page_no,
                    "title": title,
                    "label": label,
                    "footnotes": footnotes,
                    "rows": rows,
                    "row_count": len(rows),
                    "col_count": max(len(r) for r in rows),
                    "bbox": bbox,
                    "method": hit["method"],
                })
                prev_bottom = max(prev_bottom, bbox[3])
                table_idx += 1
        return extracted


def _sanitize_sheet_name(raw_name: str) -> str:
    cleaned = _SHEET_INVALID_RE.sub(" ", str(raw_name or "")).strip().strip("'")
    cleaned = " ".join(cleaned.split())
    return cleaned[:31].rstrip()


def _make_unique_sheet_name(table: dict, idx: int, used: set[str]) -> str:
    base = _sanitize_sheet_name(table.get("title") or table.get("label") or "")
    if not base:
        base = f"T{idx}_S{table['page']}"
    base = base[:31]
    candidate = base
    n = 2
    while candidate.lower() in used:
        suffix = f"_{n}"
        candidate = f"{base[: 31 - len(suffix)].rstrip()}{suffix}"
        n += 1
    used.add(candidate.lower())
    return candidate


def export_tables(
    tables: list[dict],
    out_path: str | Path,
    fmt: str = "xlsx",
    *,
    include_titles: bool = True,
) -> str:
    """Atomically export extracted tables to Excel (.xlsx), UTF-8 BOM CSV (.csv), or JSON (.json)."""
    if not tables:
        raise ValueError("Dışa aktarılacak tablo bulunamadı.")
    mode = fmt.lower().strip()
    if mode not in {"xlsx", "csv", "json"}:
        raise ValueError(f"Desteklenmeyen tablo dışa aktarma biçimi: {fmt}")

    dst = Path(out_path).expanduser().resolve()
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            prefix=".quantoria-table-", suffix=f".{mode}", dir=dst.parent, delete=False
        ) as handle:
            tmp = Path(handle.name)

        if mode == "xlsx":
            from openpyxl import Workbook
            from openpyxl.styles import Alignment, Font, PatternFill
            from openpyxl.utils import get_column_letter

            wb = Workbook()
            wb.remove(wb.active)
            title_fill = PatternFill(start_color="F1F5F9", end_color="F1F5F9", fill_type="solid")
            title_font = Font(bold=True, size=11, color="0F172A")
            header_fill = PatternFill(start_color="E8EEFB", end_color="E8EEFB", fill_type="solid")
            header_font = Font(bold=True, color="1E293B")
            used_names: set[str] = set()
            for idx, t in enumerate(tables, 1):
                sheet_name = _make_unique_sheet_name(t, idx, used_names)
                ws = wb.create_sheet(title=sheet_name)
                rows = t.get("rows", [])
                max_cols = max((len(r) for r in rows), default=0)
                title = " ".join(str(t.get("title") or "").split()) if include_titles else ""
                start_row = 1
                if title:
                    ws.cell(row=1, column=1, value=title)
                    if max_cols > 1:
                        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=max_cols)
                    for c_idx in range(1, max(1, max_cols) + 1):
                        tcell = ws.cell(row=1, column=c_idx)
                        tcell.fill = title_fill
                        tcell.font = title_font
                        tcell.alignment = Alignment(vertical="center")
                    start_row = 2

                for r_offset, row in enumerate(rows):
                    cur_row = start_row + r_offset
                    for c_idx, val in enumerate(row, 1):
                        ws.cell(row=cur_row, column=c_idx, value=val)
                    if r_offset == 0:
                        for c_idx in range(1, len(row) + 1):
                            cell = ws.cell(row=cur_row, column=c_idx)
                            cell.fill = header_fill
                            cell.font = header_font
                            cell.alignment = Alignment(vertical="center")
                for c_idx in range(1, max_cols + 1):
                    max_len = max((len(str(r[c_idx - 1])) for r in rows if c_idx - 1 < len(r)), default=8)
                    ws.column_dimensions[get_column_letter(c_idx)].width = min(48, max(10, max_len + 4))
            wb.save(str(tmp))
        elif mode == "csv":
            with tmp.open("w", encoding="utf-8-sig", newline="") as f:
                writer = csv.writer(f)
                for idx, t in enumerate(tables):
                    if idx > 0:
                        writer.writerow([])
                    title = " ".join(str(t.get("title") or "").split()) if include_titles else ""
                    if title:
                        header_note = f"{title} (Sayfa {t['page']})" if len(tables) > 1 else title
                        writer.writerow([header_note])
                    elif idx > 0:
                        writer.writerow([f"--- Sayfa {t['page']} / Tablo {t.get('id', idx + 1)} ---"])
                    for row in t.get("rows", []):
                        writer.writerow(row)
        else:
            payload = []
            for t in tables:
                rows = t.get("rows", [])
                headers = list(rows[0]) if rows else []
                records = []
                if len(rows) > 1 and headers:
                    for r in rows[1:]:
                        records.append({
                            (headers[i] or f"col_{i + 1}"): (r[i] if i < len(r) else "")
                            for i in range(len(headers))
                        })
                payload.append({
                    "id": t.get("id", 1),
                    "page": t["page"],
                    "title": t.get("title", ""),
                    "label": t.get("label", ""),
                    "method": t.get("method", "grid"),
                    "headers": headers,
                    "records": records,
                    "rows": rows,
                })
            tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

        os.replace(tmp, dst)
        return str(dst)
    finally:
        if tmp is not None and tmp.exists():
            tmp.unlink(missing_ok=True)
