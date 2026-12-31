"""PDF Colorizer (with searchable text preservation) and Pure-Python ISO/IEC 18004 Vector QR Stamp."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import io
from pathlib import Path
import re
import sys

import fitz
from PIL import Image

from pro_tools import _document, _write


COLORIZE_MODES: dict[str, str] = {
    "grayscale": "Gri tonlama",
    "ink_saver": "Mürekkep tasarrufu",
    "bw_high_contrast": "Yüksek kontrast Siyah-Beyaz",
    "sepia_print": "Sepya baskı",
}


def _dejavu_font_path() -> str | None:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    cand = base / "assets" / "DejaVuSans.ttf"
    return str(cand) if cand.is_file() else None


def _transform_image(img: Image.Image, mode: str) -> Image.Image:
    gray = img.convert("L")
    if mode == "grayscale":
        return gray
    if mode == "ink_saver":
        # Lighten dark ink to ~#444 and push near-white paper noise to pure white to save toner.
        def _lut(v: int) -> int:
            if v >= 225:
                return 255
            return min(255, int(68 + (v / 225.0) * 187))

        return gray.point(_lut)
    if mode == "bw_high_contrast":
        return gray.point(lambda v: 0 if v < 185 else 255)
    if mode == "sepia_print":
        r = gray.point(lambda v: min(255, int(v * 1.06 + 14)))
        g = gray.point(lambda v: min(255, int(v * 0.96 + 8)))
        b = gray.point(lambda v: min(255, int(v * 0.78)))
        return Image.merge("RGB", (r, g, b))
    raise ValueError("Desteklenmeyen renk dönüşüm modu.")


def colorize_pdf(
    source: str,
    output: str,
    mode: str = "grayscale",
    *,
    pages: list[int] | None = None,
    dpi: int = 180,
    preserve_text: bool = True,
    password: str | None = None,
) -> Path:
    """Convert selected PDF pages to grayscale, ink-saver, B&W, or sepia while keeping text searchable."""
    if mode not in COLORIZE_MODES:
        raise ValueError("Geçersiz renk dönüşüm modu.")
    safe_dpi = max(72, min(360, int(dpi)))
    font_path = _dejavu_font_path()

    src_doc = _document(source, password)
    out_doc = fitz.open()
    try:
        total = len(src_doc)
        if pages is None:
            selected = set(range(total))
        else:
            selected = {int(p) for p in pages if 0 <= int(p) < total}
        if not selected:
            raise ValueError("İşlenecek geçerli sayfa seçilmedi.")

        for i in range(total):
            if i not in selected:
                out_doc.insert_pdf(src_doc, from_page=i, to_page=i)
                continue
            src_page = src_doc[i]
            words = src_page.get_text("words", sort=True) if preserve_text else []
            pix = src_page.get_pixmap(dpi=safe_dpi, alpha=False)
            pil_img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            transformed = _transform_image(pil_img, mode)
            buf = io.BytesIO()
            transformed.save(buf, format="PNG", optimize=True)
            png_bytes = buf.getvalue()

            new_page = out_doc.new_page(width=src_page.rect.width, height=src_page.rect.height)
            new_page.insert_image(new_page.rect, stream=png_bytes)

            if preserve_text and words:
                has_non_ascii = any(not str(w[4]).isascii() for w in words)
                use_fontfile = font_path if (has_non_ascii and font_path) else None
                font_name = "qdjv" if use_fontfile else "helv"
                if use_fontfile:
                    new_page.insert_font(fontname=font_name, fontfile=use_fontfile)
                for w in words:
                    text = str(w[4]).strip()
                    if not text:
                        continue
                    x0, y0, x1, y1 = float(w[0]), float(w[1]), float(w[2]), float(w[3])
                    h = max(4.0, y1 - y0)
                    fs = max(3.5, min(72.0, h * 0.85))
                    baseline_y = y1 - h * 0.16
                    try:
                        new_page.insert_text(
                            fitz.Point(x0, baseline_y),
                            text,
                            fontsize=fs,
                            fontname=font_name,
                            render_mode=3,
                        )
                    except Exception:
                        pass

        meta = src_doc.metadata or {}
        if meta:
            out_doc.set_metadata(meta)
        toc = src_doc.get_toc()
        if toc:
            out_doc.set_toc(toc)
        return _write(out_doc, source, output)
    finally:
        out_doc.close()
        src_doc.close()


# ---- Pure-Python ISO/IEC 18004 QR Code Matrix Encoder (Byte mode, EC Level L, V1-V6) ----

_GF_EXP = [0] * 512
_GF_LOG = [0] * 256
_x = 1
for _i in range(255):
    _GF_EXP[_i] = _x
    _GF_LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _GF_EXP[_i] = _GF_EXP[_i - 255]


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _rs_generator_poly(ec_len: int) -> list[int]:
    poly = [1]
    for i in range(ec_len):
        factor = [1, _GF_EXP[i]]
        nxt = [0] * (len(poly) + 1)
        for j, a in enumerate(poly):
            for k, b in enumerate(factor):
                nxt[j + k] ^= _gf_mul(a, b)
        poly = nxt
    return poly


def _rs_encode(data: list[int], ec_len: int) -> list[int]:
    gen = _rs_generator_poly(ec_len)
    rem = list(data) + [0] * ec_len
    for i in range(len(data)):
        coef = rem[i]
        if coef != 0:
            for j in range(1, len(gen)):
                rem[i + j] ^= _gf_mul(gen[j], coef)
    return rem[len(data):]


# (version, max_byte_len, data_codewords, ec_per_block, blocks, alignment_coords)
_QR_VERSION_SPECS: tuple[tuple[int, int, int, int, int, tuple[int, ...]], ...] = (
    (1, 17, 19, 7, 1, ()),
    (2, 32, 34, 10, 1, (6, 18)),
    (3, 53, 55, 15, 1, (6, 22)),
    (4, 78, 80, 20, 1, (6, 26)),
    (5, 106, 108, 26, 1, (6, 30)),
    (6, 134, 136, 18, 2, (6, 34)),
)


def _format_info_bits(ec_bits: int, mask_id: int) -> int:
    data = (ec_bits << 3) | mask_id
    rem = data << 10
    gen = 0x537
    for i in range(14, 9, -1):
        if rem & (1 << i):
            rem ^= gen << (i - 10)
    return ((data << 10) | rem) ^ 0x5412


def _build_codewords(payload_bytes: bytes, data_cap: int, ec_len: int, blocks: int) -> list[int]:
    bits: list[int] = []

    def _append_bits(val: int, count: int):
        for i in range(count - 1, -1, -1):
            bits.append((val >> i) & 1)

    _append_bits(0b0100, 4)  # Byte mode indicator
    _append_bits(len(payload_bytes), 8)  # Char count (8 bits for V1-V9)
    for b in payload_bytes:
        _append_bits(b, 8)
    max_bits = data_cap * 8
    term = min(4, max_bits - len(bits))
    _append_bits(0, term)
    while len(bits) % 8 != 0:
        bits.append(0)
    data_cw: list[int] = []
    for i in range(0, len(bits), 8):
        v = 0
        for j in range(8):
            v = (v << 1) | bits[i + j]
        data_cw.append(v)
    pad_seq = (0xEC, 0x11)
    p_idx = 0
    while len(data_cw) < data_cap:
        data_cw.append(pad_seq[p_idx % 2])
        p_idx += 1

    if blocks == 1:
        return data_cw + _rs_encode(data_cw, ec_len)

    blk_size = data_cap // blocks
    data_blocks = [data_cw[b * blk_size:(b + 1) * blk_size] for b in range(blocks)]
    ec_blocks = [_rs_encode(blk, ec_len) for blk in data_blocks]
    out: list[int] = []
    for i in range(blk_size):
        for blk in data_blocks:
            out.append(blk[i])
    for i in range(ec_len):
        for blk in ec_blocks:
            out.append(blk[i])
    return out


def _mask_cond(mask_id: int, r: int, c: int) -> bool:
    if mask_id == 0:
        return (r + c) % 2 == 0
    if mask_id == 1:
        return r % 2 == 0
    if mask_id == 2:
        return c % 3 == 0
    if mask_id == 3:
        return (r + c) % 3 == 0
    if mask_id == 4:
        return ((r // 2) + (c // 3)) % 2 == 0
    if mask_id == 5:
        return ((r * c) % 2) + ((r * c) % 3) == 0
    if mask_id == 6:
        return (((r * c) % 2) + ((r * c) % 3)) % 2 == 0
    return (((r + c) % 2) + ((r * c) % 3)) % 2 == 0


def _penalty(mat: list[list[bool]]) -> int:
    size = len(mat)
    score = 0
    # Rule 1: runs of 5+ same color
    for r in range(size):
        run = 1
        for c in range(1, size):
            if mat[r][c] == mat[r][c - 1]:
                run += 1
                if run == 5:
                    score += 3
                elif run > 5:
                    score += 1
            else:
                run = 1
    for c in range(size):
        run = 1
        for r in range(1, size):
            if mat[r][c] == mat[r - 1][c]:
                run += 1
                if run == 5:
                    score += 3
                elif run > 5:
                    score += 1
            else:
                run = 1
    # Rule 2: 2x2 blocks
    for r in range(size - 1):
        for c in range(size - 1):
            v = mat[r][c]
            if mat[r][c + 1] == v and mat[r + 1][c] == v and mat[r + 1][c + 1] == v:
                score += 3
    # Rule 4: dark ratio balance
    dark = sum(1 for r in mat for cell in r if cell)
    pct = (dark * 100) / (size * size)
    score += int(abs(pct - 50) // 5) * 10
    return score


def _write_format_bits(mat: list[list[bool]], fmt: int):
    size = len(mat)
    # Around top-left finder
    coords_a = [
        (8, 0), (8, 1), (8, 2), (8, 3), (8, 4), (8, 5), (8, 7), (8, 8),
        (7, 8), (5, 8), (4, 8), (3, 8), (2, 8), (1, 8), (0, 8),
    ]
    # Split between bottom-left and top-right
    coords_b = [
        (size - 1, 8), (size - 2, 8), (size - 3, 8), (size - 4, 8),
        (size - 5, 8), (size - 6, 8), (size - 7, 8),
        (8, size - 8), (8, size - 7), (8, size - 6), (8, size - 5),
        (8, size - 4), (8, size - 3), (8, size - 2), (8, size - 1),
    ]
    for i in range(15):
        bit = bool((fmt >> (14 - i)) & 1)
        ra, ca = coords_a[i]
        rb, cb = coords_b[i]
        mat[ra][ca] = bit
        mat[rb][cb] = bit


def encode_qr_matrix(payload: str) -> list[list[bool]]:
    """Encode a UTF-8 string (up to 134 bytes) into a standard ISO/IEC 18004 QR boolean matrix."""
    raw = (payload or "").encode("utf-8")
    if not raw:
        raise ValueError("QR kod içeriği boş olamaz.")
    spec = next((s for s in _QR_VERSION_SPECS if len(raw) <= s[1]), None)
    if spec is None:
        raise ValueError("QR kod içeriği çok uzun (en fazla 134 UTF-8 bayt desteklenir).")
    version, _max_len, data_cap, ec_len, blocks, align_coords = spec
    size = 4 * version + 17

    mat: list[list[bool]] = [[False] * size for _ in range(size)]
    reserved: list[list[bool]] = [[False] * size for _ in range(size)]

    def _set_func(r: int, c: int, val: bool):
        if 0 <= r < size and 0 <= c < size:
            mat[r][c] = val
            reserved[r][c] = True

    def _place_finder(r0: int, c0: int):
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                r, c = r0 + dr, c0 + dc
                if not (0 <= r < size and 0 <= c < size):
                    continue
                if dr in (-1, 7) or dc in (-1, 7):
                    _set_func(r, c, False)
                elif dr in (0, 6) or dc in (0, 6) or (2 <= dr <= 4 and 2 <= dc <= 4):
                    _set_func(r, c, True)
                else:
                    _set_func(r, c, False)

    _place_finder(0, 0)
    _place_finder(0, size - 7)
    _place_finder(size - 7, 0)

    # Alignment patterns
    for ar in align_coords:
        for ac in align_coords:
            if (ar < 9 and ac < 9) or (ar < 9 and ac > size - 10) or (ar > size - 10 and ac < 9):
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    dark = max(abs(dr), abs(dc)) != 1
                    _set_func(ar + dr, ac + dc, dark)

    # Timing patterns
    for i in range(8, size - 8):
        _set_func(6, i, i % 2 == 0)
        _set_func(i, 6, i % 2 == 0)

    # Dark module & format reserve
    _set_func(4 * version + 9, 8, True)
    for i in range(9):
        if not reserved[8][i]:
            reserved[8][i] = True
        if not reserved[i][8]:
            reserved[i][8] = True
    for i in range(8):
        reserved[8][size - 1 - i] = True
        reserved[size - 1 - i][8] = True

    codewords = _build_codewords(raw, data_cap, ec_len, blocks)
    all_bits: list[bool] = []
    for cw in codewords:
        for b in range(7, -1, -1):
            all_bits.append(bool((cw >> b) & 1))

    # Zig-zag data placement
    bit_idx = 0
    upward = True
    col = size - 1
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(size - 1, -1, -1) if upward else range(size)
        for r in rows:
            for dc in (0, -1):
                c = col + dc
                if not reserved[r][c]:
                    mat[r][c] = all_bits[bit_idx] if bit_idx < len(all_bits) else False
                    bit_idx += 1
        upward = not upward
        col -= 2

    best_mat = None
    best_score = None
    # EC Level L indicator = 0b01
    for mask_id in range(8):
        cand = [row[:] for row in mat]
        for r in range(size):
            for c in range(size):
                if not reserved[r][c] and _mask_cond(mask_id, r, c):
                    cand[r][c] = not cand[r][c]
        _write_format_bits(cand, _format_info_bits(0b01, mask_id))
        sc = _penalty(cand)
        if best_score is None or sc < best_score:
            best_score = sc
            best_mat = cand
    return best_mat  # type: ignore[return-value]


def build_verification_qr_payload(path: str) -> tuple[str, str]:
    """Compute SHA-256 fingerprint of a PDF and build a compact verification QR payload."""
    p = Path(path)
    h = hashlib.sha256()
    with p.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    digest16 = h.hexdigest()[:16].upper()
    date_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    safe_name = re.sub(r"[^A-Za-z0-9_.-]+", "_", p.name)[:28]
    payload = f"QPDF|SHA256:{digest16}|{date_iso}|{safe_name}"
    return payload[:128], digest16


def add_qr_stamp(
    source: str,
    output: str,
    page_index: int,
    payload: str,
    *,
    corner: str = "bottom_right",
    size_pt: float = 72.0,
    caption: str = "",
    password: str | None = None,
) -> Path:
    """Embed a crisp resolution-independent vector QR code stamp onto a PDF page."""
    matrix = encode_qr_matrix(payload)
    n = len(matrix)
    quiet = 2
    qr_size = max(42.0, min(180.0, float(size_pt)))
    cap_text = (caption or "").strip()
    cap_h = 12.0 if cap_text else 0.0
    margin = 20.0

    doc = _document(source, password)
    try:
        if not 0 <= page_index < len(doc):
            raise ValueError("Sayfa numarası geçersiz.")
        page = doc[page_index]
        pr = page.rect
        if corner == "bottom_left":
            x0, y0 = pr.x0 + margin, pr.y1 - margin - qr_size - cap_h
        elif corner == "top_right":
            x0, y0 = pr.x1 - margin - qr_size, pr.y0 + margin
        elif corner == "top_left":
            x0, y0 = pr.x0 + margin, pr.y0 + margin
        else:
            x0, y0 = pr.x1 - margin - qr_size, pr.y1 - margin - qr_size - cap_h

        bg_rect = fitz.Rect(x0, y0, x0 + qr_size, y0 + qr_size + cap_h)
        page.draw_rect(bg_rect, color=(0.75, 0.80, 0.88), fill=(1.0, 1.0, 1.0), width=0.6)
        cell = qr_size / (n + 2 * quiet)
        shape = page.new_shape()
        for r in range(n):
            for c in range(n):
                if matrix[r][c]:
                    mx = x0 + (c + quiet) * cell
                    my = y0 + (r + quiet) * cell
                    shape.draw_rect(fitz.Rect(mx, my, mx + cell + 0.08, my + cell + 0.08))
        shape.finish(color=None, fill=(0.05, 0.07, 0.12))
        shape.commit()

        if cap_text:
            font_path = _dejavu_font_path()
            font_name = "helv"
            if font_path and not cap_text.isascii():
                page.insert_font(fontname="qdjvqr", fontfile=font_path)
                font_name = "qdjvqr"
            page.insert_text(
                fitz.Point(x0 + 3.0, y0 + qr_size + 8.5),
                cap_text[:28],
                fontsize=6.5,
                fontname=font_name,
                color=(0.18, 0.24, 0.34),
            )
        return _write(doc, source, output)
    finally:
        doc.close()
