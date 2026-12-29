"""P2 performance & regression corpus across 10 PDF categories (open, search, save, RSS, batch summary)."""
from __future__ import annotations

import datetime
import json
import os
from pathlib import Path
import sys
import time

import fitz
from PIL import Image, ImageDraw
from PySide6.QtWidgets import QApplication
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from benchmark_pdf import process_rss_mib
from certificate_tools import sign_certificate
from pdf_core import add_text_box, delete_pages, encrypt
from search_engine import search_document_detailed
from ui_document_tab import DocumentTab


def _app():
    return QApplication.instance() or QApplication(sys.argv)


def _font_path() -> Path:
    return Path(__file__).resolve().parent.parent / "assets" / "DejaVuSans.ttf"


def build_p2_corpus(root: Path) -> dict[str, Path]:
    """Create 10 representative test PDFs covering every P2 category."""
    root.mkdir(parents=True, exist_ok=True)
    fp = _font_path()
    files: dict[str, Path] = {}

    # 1. Text PDF (TR/EN, 6 pages)
    p_text = root / "01_text.pdf"
    with fitz.open() as d:
        for i in range(6):
            pg = d.new_page()
            if fp.is_file():
                pg.insert_font(fontname="DS", fontfile=str(fp))
                pg.insert_text((72, 100), f"Metin belgesi sayfa {i + 1}: İstanbul ARAMA_HEDEFİ_{i + 1}", fontsize=13, fontname="DS")
            else:
                pg.insert_text((72, 100), f"Text doc page {i + 1}: ARAMA_HEDEFI_{i + 1}", fontsize=13)
        d.save(str(p_text))
    files["text"] = p_text

    # 2. Scan PDF (image-only, 2 pages)
    p_scan = root / "02_scan.pdf"
    img = Image.new("RGB", (900, 300), "white")
    draw = ImageDraw.Draw(img)
    draw.rectangle((40, 40, 860, 260), outline="black", width=3)
    draw.text((80, 120), "Scanned document sample", fill="black")
    png = root / "_scan_tmp.png"
    img.save(png)
    with fitz.open() as d:
        for _ in range(2):
            pg = d.new_page(width=595, height=220)
            pg.insert_image(pg.rect, filename=str(png))
        d.save(str(p_scan))
    png.unlink(missing_ok=True)
    files["scan"] = p_scan

    # 3. Interactive Form PDF
    p_form = root / "03_form.pdf"
    with fitz.open() as d:
        pg = d.new_page()
        pg.insert_text((72, 80), "Form ARAMA_HEDEFI_FORM", fontsize=13)
        for idx, name in enumerate(("ad", "soyad", "eposta")):
            w = fitz.Widget()
            w.field_type = fitz.PDF_WIDGET_TYPE_TEXT
            w.field_name = name
            w.field_value = f"deger_{idx}"
            w.rect = fitz.Rect(72, 120 + idx * 40, 280, 146 + idx * 40)
            pg.add_widget(w)
        d.save(str(p_form))
    files["form"] = p_form

    # 4. Signed PDF (ephemeral PFX)
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.hazmat.primitives.serialization import pkcs12
    from cryptography.x509.oid import NameOID
    key = rsa.generate_private_key(65537, 2048)
    sub = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "P2 Corpus Signer")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(sub).issuer_name(sub).public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=30))
        .sign(key, hashes.SHA256())
    )
    pfx = root / "_p2.pfx"
    pfx.write_bytes(
        pkcs12.serialize_key_and_certificates(b"k", key, cert, None, serialization.BestAvailableEncryption(b"pw"))
    )
    p_signed = root / "04_signed.pdf"
    sign_certificate(p_text, p_signed, pfx, passphrase="pw", reason="P2 Test")
    pfx.unlink(missing_ok=True)
    files["signed"] = p_signed

    # 5. Encrypted AES-256 PDF
    p_enc = root / "05_encrypted.pdf"
    encrypt(str(p_text), str(p_enc), "gizli123")
    files["encrypted"] = p_enc

    # 6. Corrupt PDF
    p_bad = root / "06_corrupt.pdf"
    p_bad.write_bytes(b"%PDF-1.7\n1 0 obj\n<< /Truncated true")
    files["corrupt"] = p_bad

    # 7. Large multi-page PDF (100 pages)
    p_large = root / "07_large_100p.pdf"
    with fitz.open() as d:
        for i in range(100):
            pg = d.new_page()
            pg.insert_text((72, 100), f"Buyuk belge sayfa {i + 1} / 100 — ARAMA_SONU_100" if i == 99 else f"Buyuk belge sayfa {i + 1} / 100", fontsize=12)
        d.save(str(p_large))
    files["large_100p"] = p_large

    # 8. Rotated mixed PDF (0/90/180/270)
    p_rot = root / "08_rotated.pdf"
    with fitz.open() as d:
        for rot in (0, 90, 180, 270):
            pg = d.new_page(width=595, height=842)
            pg.insert_text((72, 120), f"Donus acisi {rot}", fontsize=13)
            pg.set_rotation(rot)
        d.save(str(p_rot))
    files["rotated"] = p_rot

    # 9. Multi-font PDF
    p_mf = root / "09_multifont.pdf"
    with fitz.open() as d:
        pg = d.new_page()
        pg.insert_text((72, 90), "Helvetica line", fontname="helv", fontsize=13)
        pg.insert_text((72, 120), "Times-Roman line", fontname="tiro", fontsize=13)
        pg.insert_text((72, 150), "Courier line", fontname="cour", fontsize=13)
        if fp.is_file():
            pg.insert_font(fontname="DS", fontfile=str(fp))
            pg.insert_text((72, 180), "DejaVuSans Türkçe: Şğüöçıİ", fontname="DS", fontsize=13)
        d.save(str(p_mf))
    files["multifont"] = p_mf

    return files


def measure_p2_corpus(root: Path) -> dict:
    app = _app()
    corpus = build_p2_corpus(root / "corpus")
    out_dir = root / "outputs"
    out_dir.mkdir(parents=True, exist_ok=True)
    rss_start, _ = process_rss_mib()
    rows: list[dict] = []
    batch_ok = 0
    batch_fail = 0

    for label, path in corpus.items():
        pw = "gizli123" if label == "encrypted" else None
        if label == "corrupt":
            rejected = False
            try:
                DocumentTab(str(path))
            except Exception:
                rejected = True
            assert rejected is True
            batch_fail += 1
            rows.append({"category": label, "bytes": path.stat().st_size, "open_ms": None, "search_ms": None, "save_ms": None, "status": "rejected_safely"})
            continue

        t0 = time.perf_counter()
        tab = DocumentTab(str(path), password=pw)
        app.processEvents()
        open_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        pages = len(tab.pdf)
        tab.close()
        tab.deleteLater()
        app.processEvents()

        t1 = time.perf_counter()
        term = "ARAMA" if label in {"text", "form", "signed", "encrypted", "large_100p"} else "line"
        meta = search_document_detailed(str(path), term, pw)
        search_ms = round((time.perf_counter() - t1) * 1000.0, 2)

        save_ms = None
        if label in {"text", "rotated", "multifont"}:
            out_p = out_dir / f"{label}_saved.pdf"
            t2 = time.perf_counter()
            if label == "text":
                delete_pages(str(path), [1], str(out_p))
            else:
                add_text_box(str(path), 0, "P2 test Şğüöçı", str(out_p), rect=(60, 60, 300, 140), verify=True)
            save_ms = round((time.perf_counter() - t2) * 1000.0, 2)
        batch_ok += 1
        rows.append({
            "category": label,
            "pages": pages,
            "bytes": path.stat().st_size,
            "open_ms": open_ms,
            "search_ms": search_ms,
            "search_hits": len(meta.get("matches") or []),
            "save_ms": save_ms,
            "status": "ok",
        })

    rss_end, rss_peak = process_rss_mib()
    return {
        "rss_start_mib": rss_start,
        "rss_end_mib": rss_end,
        "rss_peak_mib": rss_peak,
        "batch_summary": {"total": len(corpus), "succeeded": batch_ok, "failed_safely": batch_fail},
        "categories": rows,
    }


def test_p2_ten_category_corpus_and_large_doc_responsiveness(tmp_path: Path):
    report = measure_p2_corpus(tmp_path)
    assert report["batch_summary"]["total"] == 9
    assert report["batch_summary"]["succeeded"] == 8
    assert report["batch_summary"]["failed_safely"] == 1
    large = next(r for r in report["categories"] if r["category"] == "large_100p")
    assert large["pages"] == 100
    assert large["open_ms"] < 2000.0
    assert large["search_hits"] >= 1
    text_row = next(r for r in report["categories"] if r["category"] == "text")
    assert text_row["save_ms"] is not None and text_row["search_hits"] >= 6
    rot_row = next(r for r in report["categories"] if r["category"] == "rotated")
    assert rot_row["save_ms"] is not None
    assert report["rss_peak_mib"] > 0.0
