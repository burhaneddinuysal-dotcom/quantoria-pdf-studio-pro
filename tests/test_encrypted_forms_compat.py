"""KOMUT 07 — Encrypted form compatibility across PyMuPDF, PDFium, pypdf, and real Edge."""
from __future__ import annotations

import base64
import json
import os
import re
import shutil
import socket
import struct
import subprocess
import time
import urllib.request
from pathlib import Path

import fitz
import pypdf
import pypdfium2 as pdfium
import pytest
from PIL import Image

from advanced_pdf_tools import create_form_field, fill_form_fields, form_fields
from pdf_core import encrypt as core_encrypt
from pdf_core import pdf_to_images
from security_tools import encrypt_with_permissions, inspect_security

FIELD_RECTS = {
    "ascii_field": (74, 102, 298, 128),
    "tr_field": (74, 152, 298, 178),
    "chk_field": (74, 202, 98, 226),
    "combo_field": (74, 252, 298, 278),
}
EXPECTED_VALUES = {
    "ascii_field": "HELLO WORLD 123",
    "tr_field": "Burhanettin Uysal ŞĞİÖÇ",
    "chk_field": "Yes",
    "combo_field": "Özel Seçenek ŞĞİ",
}
EDGE_CANDIDATES = (
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
)


def _find_edge() -> Path | None:
    return next((p for p in EDGE_CANDIDATES if p.is_file()), None)


def _build_filled_form(work_dir: Path) -> Path:
    base = work_dir / "base.pdf"
    with fitz.open() as doc:
        page = doc.new_page(width=595, height=842)
        page.insert_text((72, 60), "Sifreli Form Testi", fontsize=18, fontname="helv")
        doc.save(str(base))

    f1 = create_form_field(str(base), str(work_dir / "f1.pdf"), 0, (72, 100, 300, 130), "ascii_field", "text")
    f2 = create_form_field(str(f1), str(work_dir / "f2.pdf"), 0, (72, 150, 300, 180), "tr_field", "text")
    f3 = create_form_field(str(f2), str(work_dir / "f3.pdf"), 0, (72, 200, 100, 228), "chk_field", "checkbox")
    f4 = create_form_field(
        str(f3),
        str(work_dir / "f4.pdf"),
        0,
        (72, 250, 300, 280),
        "combo_field",
        "choice",
        choices=["Secenek A", "Özel Seçenek ŞĞİ"],
    )
    fields = form_fields(str(f4))
    updates = []
    for fld in fields:
        if fld["name"] == "ascii_field":
            updates.append({**fld, "value": "HELLO WORLD 123"})
        elif fld["name"] == "tr_field":
            updates.append({**fld, "value": "Burhanettin Uysal ŞĞİÖÇ"})
        elif fld["name"] == "chk_field":
            updates.append({**fld, "value": True})
        elif fld["name"] == "combo_field":
            updates.append({**fld, "value": "Özel Seçenek ŞĞİ"})
    return fill_form_fields(str(f4), str(work_dir / "filled.pdf"), updates)


def _dark_pixels_in_rect(img: Image.Image, rect: tuple[int, int, int, int], scale: float) -> int:
    box = tuple(int(c * scale) for c in rect)
    crop = img.crop(box)
    return sum(1 for r, g, b in crop.get_flattened_data() if r < 180 and g < 180 and b < 180)


def _fitz_dark_counts(pdf_path: Path, password: str | None = None, dpi: int = 150) -> dict[str, int]:
    scale = dpi / 72.0
    with fitz.open(str(pdf_path)) as doc:
        if doc.needs_pass:
            assert doc.authenticate(password or ""), f"PyMuPDF auth failed: {pdf_path.name}"
        pix = doc[0].get_pixmap(dpi=dpi, alpha=False)
        img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    return {name: _dark_pixels_in_rect(img, rect, scale) for name, rect in FIELD_RECTS.items()}


def _pdfium_dark_counts(
    pdf_path: Path, password: str | None = None, *, init_forms: bool = True, dpi: int = 150
) -> dict[str, int]:
    scale = dpi / 72.0
    doc = pdfium.PdfDocument(str(pdf_path), password=password)
    try:
        if init_forms:
            doc.init_forms(config=pdfium.raw.FPDF_FORMFILLINFO(version=2, xfa_disabled=True))
        page = doc[0]
        try:
            bm = page.render(scale=scale, fill_color=(255, 255, 255, 255), may_draw_forms=True)
            img = bm.to_pil().convert("RGB")
        finally:
            page.close()
    finally:
        doc.close()
    return {name: _dark_pixels_in_rect(img, rect, scale) for name, rect in FIELD_RECTS.items()}


def _signed_p_value(pdf_path: Path, password: str | None = None) -> int:
    with fitz.open(str(pdf_path)) as doc:
        enc_ref = doc.xref_get_key(-1, "Encrypt")
        assert enc_ref[0] != "null", f"Missing /Encrypt trailer entry in {pdf_path.name}"
        enc_obj = doc.xref_object(int(enc_ref[1].split()[0])) if enc_ref[0] == "xref" else enc_ref[1]
        match = re.search(r"/P\s+(-?\d+)", enc_obj)
        assert match is not None, f"Missing /P in /Encrypt dict: {enc_obj}"
        return int(match.group(1))


def test_encrypted_and_unencrypted_form_values_and_appearances_across_three_engines(tmp_path: Path):
    filled = _build_filled_form(tmp_path)
    user_pw = "UserPass123!"
    owner_pw = "OwnerPass123!"

    variants = [
        ("unencrypted", filled, None, False, False),
        ("core_encrypt", core_encrypt(str(filled), str(tmp_path / "core_enc.pdf"), user_pw), user_pw, True, True),
        (
            "sec_allow",
            encrypt_with_permissions(
                str(filled),
                str(tmp_path / "sec_allow.pdf"),
                user_password=user_pw,
                owner_password=owner_pw,
                allow_annotate=True,
            ),
            user_pw,
            True,
            True,
        ),
        (
            "sec_deny",
            encrypt_with_permissions(
                str(filled),
                str(tmp_path / "sec_deny.pdf"),
                user_password=user_pw,
                owner_password=owner_pw,
                allow_annotate=False,
                allow_modify=False,
            ),
            user_pw,
            True,
            True,
        ),
        (
            "owner_only_deny",
            encrypt_with_permissions(
                str(filled),
                str(tmp_path / "owner_deny.pdf"),
                user_password="",
                owner_password=owner_pw,
                allow_annotate=False,
                allow_modify=False,
            ),
            None,
            True,
            False,
        ),
    ]

    for label, path, pw, expect_enc, expect_needs_pw in variants:
        with fitz.open(str(path)) as doc:
            was_enc = bool(doc.is_encrypted)
            needs_pw = bool(doc.needs_pass)
            if needs_pw:
                assert doc.authenticate(pw or "")
            assert bool(needs_pw) is expect_needs_pw, label
            if expect_enc and expect_needs_pw:
                assert was_enc is True, label
            cat = doc.pdf_catalog()
            need_app = doc.xref_get_key(cat, "AcroForm/NeedAppearances")
            assert need_app[1] == "false", (label, need_app)
            fitz_vals = {}
            for w in doc[0].widgets() or ():
                fitz_vals[w.field_name] = w.field_value
                assert doc.xref_get_key(w.xref, "AP/N")[0] != "null", (label, w.field_name)
            assert fitz_vals == EXPECTED_VALUES, (label, fitz_vals)

        if expect_enc:
            p_val = _signed_p_value(path, pw)
            assert p_val < 0, f"{label}: /P must be ISO 32000-1 signed 32-bit negative int, got {p_val}"

        reader = pypdf.PdfReader(str(path))
        if reader.is_encrypted:
            assert reader.decrypt(pw or "") != 0, label
        pypdf_vals = {k: str(v.get("/V", "")).lstrip("/") for k, v in (reader.get_fields() or {}).items()}
        assert pypdf_vals == EXPECTED_VALUES, (label, pypdf_vals)

        fitz_px = _fitz_dark_counts(path, pw)
        pdfium_px = _pdfium_dark_counts(path, pw, init_forms=True)
        for field_name in FIELD_RECTS:
            assert fitz_px[field_name] > 150, (label, "fitz", field_name, fitz_px)
            assert pdfium_px[field_name] > 150, (label, "pdfium", field_name, pdfium_px)

    # Flattened + user-password AES-256 variant must render even WITHOUT init_forms()
    flat_enc = encrypt_with_permissions(
        str(filled),
        str(tmp_path / "flat_enc.pdf"),
        user_password=user_pw,
        owner_password=owner_pw,
        flatten_forms=True,
    )
    with fitz.open(str(flat_enc)) as doc:
        assert doc.is_encrypted and doc.needs_pass
        assert not doc.authenticate("wrong-pw")
        assert doc.authenticate(user_pw)
        assert list(doc[0].widgets() or ()) == []
    assert _signed_p_value(flat_enc, user_pw) < 0
    flat_fitz = _fitz_dark_counts(flat_enc, user_pw)
    flat_pdfium_no_init = _pdfium_dark_counts(flat_enc, user_pw, init_forms=False)
    for field_name in FIELD_RECTS:
        assert flat_fitz[field_name] > 150, ("flat_fitz", field_name, flat_fitz)
        assert flat_pdfium_no_init[field_name] > 150, ("flat_pdfium_no_init", field_name, flat_pdfium_no_init)


def test_encryption_permissions_reporting_and_enforcement(tmp_path: Path):
    filled = _build_filled_form(tmp_path)
    user_pw = "UserPass123!"
    owner_pw = "OwnerPass123!"

    core_enc = core_encrypt(str(filled), str(tmp_path / "core_enc.pdf"), user_pw)
    sec_allow = encrypt_with_permissions(
        str(filled), str(tmp_path / "sec_allow.pdf"), user_password=user_pw, owner_password=owner_pw, allow_annotate=True
    )
    sec_deny = encrypt_with_permissions(
        str(filled),
        str(tmp_path / "sec_deny.pdf"),
        user_password=user_pw,
        owner_password=owner_pw,
        allow_annotate=False,
        allow_modify=False,
    )
    owner_deny = encrypt_with_permissions(
        str(filled),
        str(tmp_path / "owner_deny.pdf"),
        user_password="",
        owner_password=owner_pw,
        allow_annotate=False,
        allow_modify=False,
    )

    for path, pw, expect_form, expect_mod, expect_needs_pw in [
        (core_enc, user_pw, True, True, True),
        (sec_allow, user_pw, True, True, True),
        (sec_deny, user_pw, False, False, True),
        (owner_deny, None, False, False, False),
    ]:
        info = inspect_security(str(path), pw)
        assert info["encrypted"] is True
        assert info["needs_password"] is expect_needs_pw
        assert info["permissions"]["form"] is expect_form
        assert info["permissions"]["annotate"] is expect_form
        assert info["permissions"]["modify"] is expect_mod

        with fitz.open(str(path)) as doc:
            if doc.needs_pass:
                assert doc.authenticate(pw or "")
            assert bool(int(doc.permissions) & fitz.PDF_PERM_FORM) is expect_form

        pd = pdfium.PdfDocument(str(path), password=pw)
        try:
            pflags = int(pdfium.raw.FPDF_GetDocPermissions(pd.raw))
            assert bool(pflags & fitz.PDF_PERM_FORM) is expect_form
        finally:
            pd.close()


def test_pdf_to_images_renders_filled_forms_unencrypted_and_encrypted(tmp_path: Path):
    filled = _build_filled_form(tmp_path)
    user_pw = "UserPass123!"
    enc = core_encrypt(str(filled), str(tmp_path / "enc.pdf"), user_pw)

    for label, path, pw in [("unencrypted", filled, None), ("encrypted", enc, user_pw)]:
        out_dir = tmp_path / f"imgs_{label}"
        out_dir.mkdir()
        files = pdf_to_images(str(path), str(out_dir), scale=2.0, password=pw)
        assert len(files) == 1
        img = Image.open(files[0]).convert("RGB")
        scale = img.width / 595.0
        for field_name, rect in FIELD_RECTS.items():
            px = _dark_pixels_in_rect(img, rect, scale)
            assert px > 150, (label, field_name, px)


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _ws_connect(url: str) -> socket.socket:
    host_port, path = url[5:].split("/", 1)
    host, port = host_port.split(":")
    s = socket.create_connection((host, int(port)), timeout=10)
    key = base64.b64encode(os.urandom(16)).decode()
    req = (
        f"GET /{path} HTTP/1.1\r\n"
        f"Host: {host_port}\r\n"
        "Upgrade: websocket\r\n"
        "Connection: Upgrade\r\n"
        f"Sec-WebSocket-Key: {key}\r\n"
        "Sec-WebSocket-Version: 13\r\n\r\n"
    )
    s.sendall(req.encode())
    resp = b""
    while b"\r\n\r\n" not in resp:
        resp += s.recv(4096)
    return s


def _ws_send(s: socket.socket, obj: dict) -> None:
    payload = json.dumps(obj).encode()
    mask = os.urandom(4)
    header = bytearray([0x81])
    n = len(payload)
    if n < 126:
        header.append(0x80 | n)
    elif n < 65536:
        header.extend([0x80 | 126, (n >> 8) & 255, n & 255])
    else:
        header.extend([0x80 | 127] + list(struct.pack(">Q", n)))
    header.extend(mask)
    s.sendall(bytes(header) + bytes(b ^ mask[i % 4] for i, b in enumerate(payload)))


def _ws_recv_id(s: socket.socket, target_id: int) -> dict:
    buf = bytearray()

    def _read_exact(n: int) -> bytes:
        while len(buf) < n:
            chunk = s.recv(65536)
            if not chunk:
                raise EOFError("WebSocket closed")
            buf.extend(chunk)
        out = bytes(buf[:n])
        del buf[:n]
        return out

    while True:
        b1, b2 = _read_exact(2)
        ln = b2 & 0x7F
        if ln == 126:
            ln = struct.unpack(">H", _read_exact(2))[0]
        elif ln == 127:
            ln = struct.unpack(">Q", _read_exact(8))[0]
        data = _read_exact(ln)
        if (b1 & 0x0F) == 1:
            msg = json.loads(data.decode())
            if msg.get("id") == target_id:
                return msg


def _capture_edge_pdf(edge: Path, pdf_path: Path, work_dir: Path, password: str | None = None) -> Image.Image:
    port = _free_port()
    prof = work_dir / f"edge_prof_{port}"
    prof.mkdir(parents=True, exist_ok=True)
    proc = subprocess.Popen(
        [
            str(edge),
            "--headless=new",
            "--disable-gpu",
            "--no-first-run",
            "--no-default-browser-check",
            f"--remote-debugging-port={port}",
            f"--user-data-dir={prof}",
            "--window-size=900,1100",
            pdf_path.resolve().as_uri(),
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        page_tab = None
        for _ in range(30):
            try:
                tabs = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/json", timeout=1).read())
                page_tab = next((t for t in tabs if t.get("type") == "page"), None)
                if page_tab:
                    break
            except Exception:
                time.sleep(0.2)
        assert page_tab is not None, "Could not connect to Edge CDP endpoint"
        ws = _ws_connect(page_tab["webSocketDebuggerUrl"])
        try:
            mid = 1
            time.sleep(2.5)
            if password:
                for etype in ("mousePressed", "mouseReleased"):
                    _ws_send(
                        ws,
                        {
                            "id": mid,
                            "method": "Input.dispatchMouseEvent",
                            "params": {"type": etype, "x": 450, "y": 526, "button": "left", "clickCount": 1},
                        },
                    )
                    _ws_recv_id(ws, mid)
                    mid += 1
                _ws_send(ws, {"id": mid, "method": "Input.insertText", "params": {"text": password}})
                _ws_recv_id(ws, mid)
                mid += 1
                for etype in ("mousePressed", "mouseReleased"):
                    _ws_send(
                        ws,
                        {
                            "id": mid,
                            "method": "Input.dispatchMouseEvent",
                            "params": {"type": etype, "x": 396, "y": 580, "button": "left", "clickCount": 1},
                        },
                    )
                    _ws_recv_id(ws, mid)
                    mid += 1
                time.sleep(3.0)
            _ws_send(ws, {"id": mid, "method": "Page.captureScreenshot", "params": {"format": "png"}})
            res = _ws_recv_id(ws, mid)
            png = work_dir / f"{pdf_path.stem}.png"
            png.write_bytes(base64.b64decode(res["result"]["data"]))
            return Image.open(png).convert("RGB")
        finally:
            ws.close()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()
        shutil.rmtree(prof, ignore_errors=True)


def test_edge_renders_owner_encrypted_and_flattened_user_encrypted_forms(tmp_path: Path):
    edge = _find_edge()
    if edge is None:
        pytest.skip("Microsoft Edge is not installed on this host")

    filled = _build_filled_form(tmp_path)
    owner_deny = encrypt_with_permissions(
        str(filled),
        str(tmp_path / "owner_deny.pdf"),
        user_password="",
        owner_password="OwnerPass123!",
        allow_annotate=False,
        allow_modify=False,
    )
    flat_user_enc = encrypt_with_permissions(
        str(filled),
        str(tmp_path / "flat_user_enc.pdf"),
        user_password="UserPass123!",
        owner_password="OwnerPass123!",
        flatten_forms=True,
    )

    def _edge_counts(im: Image.Image) -> dict[str, int]:
        def _dk(box):
            return sum(1 for r, g, b in im.crop(box).get_flattened_data() if r < 120 and g < 120 and b < 120)

        # Anchor relative to the rendered header text so Edge's optional restricted-permissions
        # banner (which shifts the page down ~38px) does not offset field crop coordinates.
        hdr_y = next(
            (y for y in range(85, 220) if any(sum(im.getpixel((x, y))) < 240 for x in range(120, 420))),
            115,
        )
        return {
            "hdr": _dk((100, max(0, hdr_y - 10), 600, hdr_y + 45)),
            "ascii": _dk((125, hdr_y + 70, 450, hdr_y + 135)),
            "tr": _dk((125, hdr_y + 145, 450, hdr_y + 210)),
            "combo": _dk((125, hdr_y + 285, 450, hdr_y + 365)),
        }

    for label, path in [("filled", filled), ("owner_deny", owner_deny)]:
        counts = _edge_counts(_capture_edge_pdf(edge, path, tmp_path))
        assert counts["hdr"] > 150, (label, counts)
        assert counts["ascii"] > 150, (label, counts)
        assert counts["tr"] > 150, (label, counts)
        assert counts["combo"] > 150, (label, counts)

    flat_counts = _edge_counts(_capture_edge_pdf(edge, flat_user_enc, tmp_path, password="UserPass123!"))
    assert flat_counts["hdr"] > 150, ("flat_user_enc", flat_counts)
    assert flat_counts["ascii"] > 150, ("flat_user_enc", flat_counts)
    assert flat_counts["tr"] > 150, ("flat_user_enc", flat_counts)
    assert flat_counts["combo"] > 150, ("flat_user_enc", flat_counts)
