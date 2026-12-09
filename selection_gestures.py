"""PDF word/line/paragraph selection. PyMuPDF get_text('words') coordinates, top-left origin."""
from dataclasses import dataclass
import re
from statistics import median

_LIST_ITEM_RE = re.compile(
    r"^(?:[•●◦▪▫–—*-]\s|\d{1,3}[.)]\s|[a-zA-ZçğıöşüÇĞİÖŞÜ][.)]\s)"
)
_ENDINGS = ".!?…:"
_CLOSING = "\"'”’»)]"


@dataclass(frozen=True)
class _Line:
    x0: float
    y0: float
    x1: float
    y1: float
    height: float
    block: int
    line_no: int
    text: str
    words: tuple

def _hit(words, point):
    x,y=point
    for i,w in enumerate(words):
        if w[0] <= x <= w[2] and w[1] <= y <= w[3]:
            return i
    return None

def _pack(words):
    if not words:
        return '', [], None
    text=[]
    previous=None
    for w in words:
        line=(w[5],w[6])
        if previous is not None:
            text.append('\n' if line != previous else ' ')
        text.append(w[4]);previous=line
    rects=[tuple(map(float,w[:4])) for w in words]
    bounds=(min(r[0] for r in rects),min(r[1] for r in rects),max(r[2] for r in rects),max(r[3] for r in rects))
    return ''.join(text),rects,bounds

def select_word_at(words, point):
    idx=_hit(words, point)
    return _pack([words[idx]]) if idx is not None else ('',[],None)

def select_line_at(words, point):
    idx=_hit(words, point)
    if idx is None:
        return '',[],None
    target=(words[idx][5],words[idx][6])
    return _pack([w for w in words if (w[5],w[6]) == target])


def _same_paragraph_pair(
    prev: _Line,
    cur: _Line,
    col_left: float,
    col_right: float,
    typical_gap: float,
    has_gap_baseline: bool,
) -> bool:
    avg_h = (prev.height + cur.height) / 2.0
    if min(prev.height, cur.height) <= 0 or max(prev.height, cur.height) / min(prev.height, cur.height) > 1.32:
        return False
    gap = cur.y0 - prev.y1
    if gap < -avg_h * 0.35:
        return False
    if prev.block == cur.block:
        max_gap = max(typical_gap * 1.65 + 2.5, avg_h * 0.65) if has_gap_baseline else max(avg_h * 1.15, 6.0)
    else:
        max_gap = min(avg_h * 0.95, max(typical_gap * 1.55 + 2.0, avg_h * 0.55))
    if gap > max_gap:
        return False
    if _LIST_ITEM_RE.match(cur.text):
        return False
    if (cur.x0 - col_left) >= max(8.0, avg_h * 0.65) and (prev.x0 - col_left) < max(4.0, avg_h * 0.35):
        return False
    if (col_right - col_left) >= max(100.0, avg_h * 8.0):
        prev_is_short = (col_right - prev.x1) >= max(30.0, avg_h * 2.5)
        prev_ends_sentence = bool(prev.text) and (
            prev.text[-1] in _ENDINGS
            or (len(prev.text) >= 2 and prev.text[-1] in _CLOSING and prev.text[-2] in _ENDINGS)
        )
        if prev_is_short and prev_ends_sentence:
            return False
        if prev.block != cur.block and prev_is_short and cur.text[:1].isupper():
            return False
    return True


def select_paragraph_at(words, point):
    """Select the logical paragraph containing point, respecting columns, indents, and headings."""
    if not words:
        return '', [], None

    buckets: dict[tuple[int, int], list] = {}
    for w in words:
        buckets.setdefault((w[5], w[6]), []).append(w)

    lines_by_key: dict[tuple[int, int], _Line] = {}
    for key, line_words in buckets.items():
        ordered = sorted(line_words, key=lambda w: (w[7] if len(w) > 7 else 0, float(w[0])))
        x0 = min(float(w[0]) for w in ordered)
        y0 = min(float(w[1]) for w in ordered)
        x1 = max(float(w[2]) for w in ordered)
        y1 = max(float(w[3]) for w in ordered)
        lines_by_key[key] = _Line(
            x0=x0,
            y0=y0,
            x1=x1,
            y1=y1,
            height=max(1.0, y1 - y0),
            block=key[0],
            line_no=key[1],
            text=' '.join(str(w[4]) for w in ordered).strip(),
            words=tuple(ordered),
        )
    lines = list(lines_by_key.values())

    idx = _hit(words, point)
    if idx is not None:
        target = lines_by_key[(words[idx][5], words[idx][6])]
    else:
        px, py = point
        candidates = [l for l in lines if l.x0 <= px <= l.x1 and (l.y0 - 2.0) <= py <= (l.y1 + 2.0)]
        if not candidates:
            return '', [], None
        target = min(candidates, key=lambda l: abs(((l.y0 + l.y1) / 2.0) - py))

    block_lines = [l for l in lines if l.block == target.block]
    ref_x0 = min(l.x0 for l in block_lines) if block_lines else target.x0
    ref_x1 = max(l.x1 for l in block_lines) if block_lines else target.x1

    col_lines = [
        l for l in lines
        if l.block == target.block
        or (min(l.x1, ref_x1) > max(l.x0, ref_x0) and abs(l.x0 - ref_x0) <= max(48.0, target.height * 4.0))
    ]
    col_lines.sort(key=lambda l: (l.y0, l.x0))
    pos = col_lines.index(target)

    window = col_lines[max(0, pos - 8):pos + 9]
    local = [l for l in window if 0.75 * target.height <= l.height <= 1.33 * target.height] or [target]
    local_set = {(l.block, l.line_no) for l in local}
    col_left = min(l.x0 for l in local)
    col_right = max(l.x1 for l in local)

    gaps = []
    for a, b in zip(window, window[1:]):
        if (a.block, a.line_no) in local_set and (b.block, b.line_no) in local_set:
            avg_h = (a.height + b.height) / 2.0
            gap = b.y0 - a.y1
            if 0.0 <= gap <= avg_h * 1.1:
                gaps.append(gap)
    typical_gap = median(gaps) if gaps else target.height * 0.28
    has_gap_baseline = len(gaps) >= 2

    top = pos
    while top > 0 and _same_paragraph_pair(
        col_lines[top - 1], col_lines[top], col_left, col_right, typical_gap, has_gap_baseline
    ):
        top -= 1

    bottom = pos
    while bottom + 1 < len(col_lines) and _same_paragraph_pair(
        col_lines[bottom], col_lines[bottom + 1], col_left, col_right, typical_gap, has_gap_baseline
    ):
        bottom += 1

    selected_words = [w for line in col_lines[top:bottom + 1] for w in line.words]
    return _pack(selected_words)
