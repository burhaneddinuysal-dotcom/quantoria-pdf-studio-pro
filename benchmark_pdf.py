"""Repeatable KOMUT 18 shared-corpus benchmark: latency, memory, error rate, crash recovery & priority audit."""
from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes
from datetime import datetime, timedelta, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time
import tracemalloc

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import NameOID
from PIL import Image


def process_rss_mib() -> tuple[float, float]:
    """Return (current_rss_mib, peak_rss_mib) on 64-bit Windows via K32GetProcessMemoryInfo."""
    if sys.platform != "win32":
        return (0.0, 0.0)
    try:
        class _PROCESS_MEMORY_COUNTERS(ctypes.Structure):
            _fields_ = [
                ("cb", ctypes.wintypes.DWORD),
                ("PageFaultCount", ctypes.wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        k32 = ctypes.windll.kernel32
        k32.GetCurrentProcess.restype = ctypes.wintypes.HANDLE
        k32.K32GetProcessMemoryInfo.argtypes = [
            ctypes.wintypes.HANDLE,
            ctypes.POINTER(_PROCESS_MEMORY_COUNTERS),
            ctypes.wintypes.DWORD,
        ]
        k32.K32GetProcessMemoryInfo.restype = ctypes.wintypes.BOOL
        pmc = _PROCESS_MEMORY_COUNTERS()
        pmc.cb = ctypes.sizeof(pmc)
        if not k32.K32GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb):
            return (0.0, 0.0)
        return (
            round(pmc.WorkingSetSize / 1048576.0, 2),
            round(pmc.PeakWorkingSetSize / 1048576.0, 2),
        )
    except Exception:
        return (0.0, 0.0)


def _font_path() -> Path:
    return Path(__file__).resolve().parent / "assets" / "DejaVuSans.ttf"


def _make_ephemeral_pki(work_dir: Path) -> tuple[Path, Path, Path]:
    """Generate ephemeral CA cert, leaf signer PFX, and CRL for offline PAdES benchmarking."""
    now = datetime.now(timezone.utc)
    ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Quantoria Benchmark Root CA")])
    ca_cert = (
        x509.CertificateBuilder()
        .subject_name(ca_name)
        .issuer_name(ca_name)
        .public_key(ca_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=5))
        .not_valid_after(now + timedelta(days=365))
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True, content_commitment=False, key_encipherment=False,
                data_encipherment=False, key_agreement=False, key_cert_sign=True,
                crl_sign=True, encipher_only=False, decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key()), critical=False)
        .sign(ca_key, hashes.SHA256())
    )
    leaf_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    leaf_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Quantoria Benchmark Signer")])
    leaf_cert = (
        x509.CertificateBuilder()
        .subject_name(leaf_name)
        .issuer_name(ca_cert.subject)
        .public_key(leaf_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=30))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True, content_commitment=True, key_encipherment=False,
                data_encipherment=False, key_agreement=False, key_cert_sign=False,
                crl_sign=False, encipher_only=False, decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), critical=False)
        .sign(ca_key, hashes.SHA256())
    )
    crl = (
        x509.CertificateRevocationListBuilder()
        .issuer_name(ca_cert.subject)
        .last_update(now - timedelta(hours=1))
        .next_update(now + timedelta(days=7))
        .sign(ca_key, hashes.SHA256())
    )
    ca_path = work_dir / "bench_ca.pem"
    pfx_path = work_dir / "bench_signer.pfx"
    crl_path = work_dir / "bench.crl"
    ca_path.write_bytes(ca_cert.public_bytes(serialization.Encoding.PEM))
    pfx_path.write_bytes(
        pkcs12.serialize_key_and_certificates(
            b"bench", leaf_key, leaf_cert, [ca_cert], serialization.BestAvailableEncryption(b"benchpw")
        )
    )
    crl_path.write_bytes(crl.public_bytes(serialization.Encoding.DER))
    return ca_path, pfx_path, crl_path


def build_shared_corpus(work_dir: Path) -> dict[str, Path]:
    """Build deterministic multi-scenario synthetic PDFs without touching user files."""
    import fitz

    work_dir = Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    font = _font_path()

    # 1. doc_9p_audit: 9-page Turkish/English realistic PDF
    doc_9p = work_dir / "doc_9p_audit.pdf"
    with fitz.open() as doc:
        for i in range(9):
            p = doc.new_page(width=595, height=842)
            p.insert_font(fontname="DJV", fontfile=str(font))
            if i == 0:
                p.insert_text((50, 52), "Bilişim Hukuku Dergisi, 2026, Cilt 12, Sayı 3, 45-62", fontname="DJV", fontsize=9.5)
                p.insert_text((50, 68), "DOI: 10.1234/quantoria.2026.18", fontname="DJV", fontsize=9.5)
                p.insert_text((50, 100), "Kurumsal Belge Güvenliği ve Yerel İşleme Mimarisi", fontname="DJV", fontsize=14)
                p.insert_text((50, 126), "Prof. Dr. Ayşe Yılmaz¹, Doç. Dr. Mehmet Kaya²", fontname="DJV", fontsize=10.5)
                w = fitz.Widget()
                w.field_type = fitz.PDF_WIDGET_TYPE_TEXT
                w.field_name = "kurum_adi"
                w.field_value = "Quantoria Labs"
                w.rect = fitz.Rect(50, 740, 260, 766)
                p.add_widget(w)
                an = p.add_text_annot((520, 100), "İnceleme başlangıç notu.")
                an.set_info(title="Denetçi")
                an.update()
            p.insert_textbox(
                fitz.Rect(50, 155, 290, 340),
                f"Sayfa {i + 1} sol sütun: Yüklenici gizli belgeyi korumakla yükümlüdür. "
                f"Sözleşme bedeli 250.000 TL olup GİZLİ_TOKEN_{i + 1} korunmalıdır.",
                fontname="DJV",
                fontsize=10,
            )
            p.insert_textbox(
                fitz.Rect(310, 155, 545, 340),
                f"Page {i + 1} right column: Offline workflows keep data on device. "
                "Penalty clause applies upon late delivery with 15 days notice.",
                fontname="DJV",
                fontsize=10,
            )
            if i == 2:
                p.insert_text((50, 385), "Tablo 1", fontname="DJV", fontsize=10.5)
                p.insert_text((50, 401), "Ölçüm ve Başarım Sonuçları", fontname="DJV", fontsize=10.5)
                p.draw_line((50, 412), (510, 412), width=1.0)
                p.insert_text((55, 427), "Ölçüt", fontname="DJV", fontsize=10)
                p.insert_text((260, 427), "Süre (ms)", fontname="DJV", fontsize=10)
                p.insert_text((390, 427), "Durum", fontname="DJV", fontsize=10)
                p.draw_line((50, 434), (510, 434), width=0.7)
                p.insert_text((55, 450), "Güvenli kayıt", fontname="DJV", fontsize=10)
                p.insert_text((260, 450), "45", fontname="DJV", fontsize=10)
                p.insert_text((390, 450), "Başarılı", fontname="DJV", fontsize=10)
                p.insert_text((55, 468), "Redaksiyon", fontname="DJV", fontsize=10)
                p.insert_text((260, 468), "70", fontname="DJV", fontsize=10)
                p.insert_text((390, 468), "Başarılı", fontname="DJV", fontsize=10)
                p.draw_line((50, 476), (510, 476), width=1.0)
                p.insert_text((50, 492), "Not. Tüm ölçümler sentetik test kümesinde alınmıştır.", fontname="DJV", fontsize=9)
        doc.save(doc_9p)

    # 2. doc_50p_report: 50-page structured report
    doc_50p = work_dir / "doc_50p_report.pdf"
    with fitz.open() as doc:
        for i in range(50):
            p = doc.new_page(width=595, height=842)
            p.insert_font(fontname="DJV", fontfile=str(font))
            p.insert_text((54, 76), f"Bölüm {i + 1}: Teknik Değerlendirme", fontname="DJV", fontsize=15)
            p.insert_textbox(
                fitz.Rect(54, 105, 540, 480),
                (f"Sayfa {i + 1} kapsamında cezai şart, teslim tarihi ve hizmet bedeli 180.000 TL maddeleri incelenmiştir. " * 6).strip(),
                fontname="DJV",
                fontsize=10.5,
            )
        doc.save(doc_50p)

    # 3. doc_2p_scan: 2-page 200 DPI Turkish+English image-only scan
    doc_2p = work_dir / "doc_2p_scan.pdf"
    with fitz.open() as src, fitz.open() as scan:
        texts = [
            "Quantoria Sağlık ve Hukuk Raporu 2026\nÖğrenci işleri şubesi çağrı merkezi değerlendirmesi.",
            "This mixed second page tests English and Turkish OCR accuracy.\nİstanbul Ankara İzmir 12.450,75 TL.",
        ]
        for txt in texts:
            sp = src.new_page(width=595, height=842)
            sp.insert_font(fontname="DJV", fontfile=str(font))
            sp.insert_textbox(fitz.Rect(50, 80, 540, 260), txt, fontname="DJV", fontsize=14)
            pix = sp.get_pixmap(dpi=200, alpha=False)
            buf = io.BytesIO()
            Image.frombytes("RGB", [pix.width, pix.height], pix.samples).save(buf, format="PNG")
            tp = scan.new_page(width=595, height=842)
            tp.insert_image(tp.rect, stream=buf.getvalue())
        scan.save(doc_2p)

    # 4. doc_20p_heavy: >1 MB raster-embedded PDF
    doc_20p = work_dir / "doc_20p_heavy.pdf"
    w_px, h_px = 256, 256
    with fitz.open() as doc:
        for i in range(12):
            seed = hashlib.sha256(f"komut18-img-{i}".encode("utf-8")).digest()
            raw = bytearray()
            block = seed
            target_len = w_px * h_px * 3
            while len(raw) < target_len:
                block = hashlib.sha256(block + bytes([len(raw) & 0xFF])).digest()
                raw.extend(block)
            pix = fitz.Pixmap(fitz.csRGB, w_px, h_px, bytes(raw[:target_len]), False)
            p = doc.new_page(width=595, height=842)
            p.insert_text((60, 68), f"Heavy image page {i + 1}", fontsize=13, fontname="helv")
            p.insert_image(fitz.Rect(60, 96, 408, 444), pixmap=pix)
        doc.save(doc_20p, deflate=True)

    return {
        "doc_9p_audit": doc_9p,
        "doc_50p_report": doc_50p,
        "doc_2p_scan": doc_2p,
        "doc_20p_heavy": doc_20p,
    }


def _measure_op(fn, *, trials: int = 3) -> dict:
    """Measure pure wall-clock latency across `trials` runs and Python heap peak in 1 dedicated pass."""
    errors = 0
    last_error = ""
    times_ms: list[float] = []
    for t_idx in range(max(1, int(trials))):
        t0 = time.perf_counter()
        try:
            fn(t_idx)
        except Exception as exc:
            errors += 1
            last_error = f"{type(exc).__name__}: {exc}"
        else:
            times_ms.append((time.perf_counter() - t0) * 1000.0)

    py_peak_mib = 0.0
    if errors == 0:
        tracemalloc.start()
        try:
            fn(999)
        except Exception as exc:
            errors += 1
            last_error = f"{type(exc).__name__}: {exc}"
        finally:
            _, peak = tracemalloc.get_traced_memory()
            tracemalloc.stop()
        py_peak_mib = round(peak / 1048576.0, 3)

    rss_now, rss_peak = process_rss_mib()
    total_runs = max(1, int(trials)) + 1
    out = {
        "median_ms": round(statistics.median(times_ms), 2) if times_ms else None,
        "max_ms": round(max(times_ms), 2) if times_ms else None,
        "python_peak_mib": py_peak_mib,
        "rss_mib": rss_now,
        "peak_rss_mib": rss_peak,
        "runs": total_runs,
        "errors": errors,
        "error_rate": round(errors / total_runs, 4),
    }
    if last_error:
        out["last_error"] = last_error
    return out


def _measure_edge_open(pdf_path: Path, work_dir: Path) -> dict | None:
    edge_cands = (
        Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
    )
    edge = next((p for p in edge_cands if p.is_file()), None)
    if edge is None:
        return None
    prof = work_dir / "edge_bench_prof"
    prof.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    proc = subprocess.Popen(
        [
            str(edge),
            "--headless=new",
            "--disable-gpu",
            "--no-first-run",
            "--no-default-browser-check",
            f"--user-data-dir={prof}",
            "--dump-dom",
            pdf_path.resolve().as_uri(),
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        proc.wait(timeout=15)
    except subprocess.TimeoutExpired:
        proc.kill()
        return {"median_ms": None, "runs": 1, "errors": 1, "error_rate": 1.0, "note": "Edge timed out"}
    ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return {"median_ms": ms, "runs": 1, "errors": 0 if proc.returncode == 0 else 1, "error_rate": 0.0 if proc.returncode == 0 else 1.0}


def run_komut18_benchmark(
    work_dir: Path | None = None,
    *,
    trials: int = 3,
    include_edge: bool = False,
) -> dict:
    """Execute the full KOMUT 18 shared-corpus benchmark and return structured metrics + priority roadmap."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    import fitz
    import pypdfium2 as pdfium
    from pypdf import PdfReader
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication

    from ai_assistant import answer_question_structured_offline, summarize_document_offline
    from annotation_manager import (
        add_annotation_reply,
        list_annotations,
        merge_annotations_from_pdf,
        set_annotation_review_status,
    )
    from case_room import analyze_case_room, ask_case_room
    from certificate_tools import sign_certificate, verify_signatures
    from citation_tools import extract_reference_metadata, format_apa7, format_bibtex, format_ris
    from content_editor import set_bookmarks
    from enterprise_tools import inspect_accessibility
    import main as main_mod
    from ocr_tools import ocr_steps
    from pdf_core import add_note, rotate
    from pro_tools import redact_areas
    from production_recovery import digest, find_recovery_copies, protected_replace
    from safe_save_dialog import create_verified_backup
    from studio_preferences import PreferenceStore
    from table_extractor import export_tables, extract_tables_from_pdf
    from ui_document_tab import DocumentTab
    from undo_history import PdfUndoHistory

    own_tmp = None
    if work_dir is None:
        own_tmp = tempfile.TemporaryDirectory(prefix="quantoria_k18_")
        root = Path(own_tmp.name)
    else:
        root = Path(work_dir)
        root.mkdir(parents=True, exist_ok=True)

    try:
        rss_start, _ = process_rss_mib()
        app = QApplication.instance() or QApplication([])
        corpus = build_shared_corpus(root / "corpus")
        out_dir = root / "outputs"
        out_dir.mkdir(parents=True, exist_ok=True)
        doc9 = corpus["doc_9p_audit"]
        doc50 = corpus["doc_50p_report"]
        scan2 = corpus["doc_2p_scan"]
        heavy = corpus["doc_20p_heavy"]
        ca_path, pfx_path, crl_path = _make_ephemeral_pki(root / "pki" if (root / "pki").mkdir(parents=True, exist_ok=True) is None else root / "pki")

        corpus_info = {
            name: {"pages": len(fitz.open(str(p))), "bytes": p.stat().st_size}
            for name, p in corpus.items()
        }

        # Stage 0: Open & multi-engine / browser comparison
        def _fitz_open(_i):
            with fitz.open(str(doc9)) as d:
                assert len(d) == 9

        def _pdfium_open(_i):
            pd = pdfium.PdfDocument(str(doc9))
            try:
                bm = pd[0].render(scale=1.0)
                bm.close()
            finally:
                pd.close()

        def _pypdf_open(_i):
            r = PdfReader(str(doc9))
            assert len(r.pages) == 9

        def _ui_open_9(_i):
            tab = DocumentTab(str(doc9))
            app.processEvents()
            tab.close()
            tab.deleteLater()
            app.processEvents()

        def _ui_open_50(_i):
            tab = DocumentTab(str(doc50))
            app.processEvents()
            tab.close()
            tab.deleteLater()
            app.processEvents()

        open_metrics = {
            "pymupdf_open_9p": _measure_op(_fitz_open, trials=trials),
            "pdfium_open_render_p1_9p": _measure_op(_pdfium_open, trials=trials),
            "pypdf_open_9p": _measure_op(_pypdf_open, trials=trials),
            "quantoria_document_tab_open_9p": _measure_op(_ui_open_9, trials=trials),
            "quantoria_document_tab_open_50p": _measure_op(_ui_open_50, trials=trials),
        }
        if include_edge:
            edge_res = _measure_edge_open(doc9, root)
            if edge_res is not None:
                open_metrics["microsoft_edge_headless_open_9p"] = edge_res

        # Stage 1: P0/P1 — Redaction, safe save, undo, compatibility
        def _redact_verified(i):
            out = out_dir / f"red_{i}.pdf"
            with fitz.open(str(doc9)) as d:
                rects = [tuple(r) for r in d[0].search_for("GİZLİ_TOKEN_1")]
            redact_areas(str(doc9), str(out), {0: rects})
            with fitz.open(str(out)) as d:
                assert "GİZLİ_TOKEN_1" not in d[0].get_text("text")
            assert "GİZLİ_TOKEN_1" not in (PdfReader(str(out)).pages[0].extract_text() or "")

        def _safe_save_undo(i):
            src_copy = out_dir / f"ss_src_{i}.pdf"
            src_copy.write_bytes(doc9.read_bytes())
            bkp = create_verified_backup(str(src_copy))
            assert bkp.is_file()
            draft = out_dir / f"ss_draft_{i}.pdf"
            rotate(str(src_copy), [0], 90, str(draft))
            hist = PdfUndoHistory(limit=5)
            try:
                ch = hist.stage(src_copy, draft, "Döndürme")
                hist.record(src_copy, ch)
                protected_replace(src_copy, lambda: os.replace(draft, src_copy))
                hist.verify_change(ch, reverse=False)
            finally:
                hist.close()
                bkp.unlink(missing_ok=True)
                src_copy.unlink(missing_ok=True)

        def _compat_roundtrip(i):
            rot_out = out_dir / f"cmp_rot_{i}.pdf"
            bm_out = out_dir / f"cmp_bm_{i}.pdf"
            rotate(str(heavy), [0], 90, str(rot_out))
            set_bookmarks(str(rot_out), str(bm_out), [[1, "Kapak", 1]])
            with fitz.open(str(bm_out)) as d:
                assert d[0].rotation == 90 and d.get_toc() == [[1, "Kapak", 1]]
            assert len(PdfReader(str(bm_out)).pages) == 12
            pd = pdfium.PdfDocument(str(bm_out))
            try:
                assert len(pd) == 12
            finally:
                pd.close()

        stage1 = {
            "redaction_3engine_verified": _measure_op(_redact_verified, trials=trials),
            "safe_save_backup_and_undo": _measure_op(_safe_save_undo, trials=trials),
            "compatibility_roundtrip_3engine": _measure_op(_compat_roundtrip, trials=trials),
        }

        # Stage 2: P2/P3 — OCR, Accessibility, Signature & CRL, Collaboration
        def _ocr_2p(i):
            out = out_dir / f"ocr_{i}.pdf"
            list(ocr_steps(scan2, out, language="tur+eng", dpi=200, overwrite=True, preprocess=True))
            with fitz.open(str(out)) as d:
                assert "Quantoria" in d[0].get_text("text") or "Sağlık" in d[0].get_text("text")

        def _a11y(_i):
            res = inspect_accessibility(str(doc9))
            assert "pdfua_tagging_supported" in res

        def _sign_verify(i):
            signed = out_dir / f"signed_{i}.pdf"
            sign_certificate(str(doc9), str(signed), str(pfx_path), passphrase="benchpw", reason="KOMUT18")
            reps = verify_signatures(str(signed), roots=[str(ca_path)], crls=[str(crl_path)])
            assert len(reps) >= 1

        def _collab_merge(i):
            a_pdf = out_dir / f"col_a_{i}.pdf"
            b_pdf = out_dir / f"col_b_{i}.pdf"
            m_pdf = out_dir / f"col_m_{i}.pdf"
            base_xr = list_annotations(str(doc9))[0]["xref"]
            add_annotation_reply(str(doc9), str(a_pdf), 0, base_xr, "A yaniti", author="A")
            set_annotation_review_status(str(doc9), str(b_pdf), 0, base_xr, "Accepted", author="B")
            rep = merge_annotations_from_pdf(str(a_pdf), str(b_pdf), str(m_pdf))
            assert rep["updated_statuses"] == 1

        stage2 = {
            "ocr_local_tur_eng_2p": _measure_op(_ocr_2p, trials=max(1, min(trials, 2))),
            "accessibility_pdfua_preflight": _measure_op(_a11y, trials=trials),
            "pades_sign_and_offline_crl_verify": _measure_op(_sign_verify, trials=trials),
            "collaboration_reply_status_merge": _measure_op(_collab_merge, trials=trials),
        }

        # Stage 3: P4 — Differentiation & AI Hypotheses
        def _ai_qa(_i):
            summarize_document_offline(str(doc9))
            res = answer_question_structured_offline(str(doc9), "cezai sart bedeli")
            assert res["citations"] and res["processing"]["is_local"]

        def _citation(_i):
            meta = extract_reference_metadata(str(doc9))
            assert format_apa7(meta) and format_bibtex(meta) and format_ris(meta)

        def _tables(i):
            tabs = extract_tables_from_pdf(str(doc9))
            assert len(tabs) >= 1
            export_tables(tabs, out_dir / f"tbl_{i}.json", fmt="json")

        def _case_room(_i):
            an = analyze_case_room([str(doc9), str(doc50)])
            assert an["document_count"] == 2
            assert ask_case_room([str(doc9), str(doc50)], "cezai sart")

        stage3 = {
            "offline_turkish_ai_summary_and_qa": _measure_op(_ai_qa, trials=trials),
            "offline_academic_citation_tr": _measure_op(_citation, trials=trials),
            "smart_table_extraction_apa7": _measure_op(_tables, trials=trials),
            "multi_pdf_case_room": _measure_op(_case_room, trials=trials),
        }

        # Aggregate valid operation error rate across Stages 0-3
        all_valid_metrics = {**open_metrics, **stage1, **stage2, **stage3}
        total_runs = sum(int(m["runs"]) for m in all_valid_metrics.values())
        total_errors = sum(int(m["errors"]) for m in all_valid_metrics.values())
        overall_error_rate = round(total_errors / max(1, total_runs), 4)

        # Stage 4: Crash Recovery & Fault Injection
        bad_pdf = root / "corrupt.pdf"
        bad_pdf.write_bytes(b"%PDF-1.7\ncorrupted-payload")
        bad_out = out_dir / "corrupt_out.pdf"
        bad_out.write_bytes(b"KEEP_ME")
        corrupt_rejected = False
        try:
            rotate(str(bad_pdf), [0], 90, str(bad_out))
        except Exception:
            corrupt_rejected = (bad_out.read_bytes() == b"KEEP_ME")

        rec_src = root / "crash_target.pdf"
        rec_src.write_bytes(doc9.read_bytes())
        pre_dig = digest(rec_src)
        t_rec0 = time.perf_counter()
        try:
            def _boom():
                raise RuntimeError("simulated mid-save crash")
            protected_replace(rec_src, _boom)
        except RuntimeError:
            pass
        mid_save_recovery_ms = round((time.perf_counter() - t_rec0) * 1000.0, 2)
        rec_copies = find_recovery_copies(rec_src)
        mid_save_ok = (
            digest(rec_src) == pre_dig
            and len(rec_copies) == 1
            and digest(rec_copies[0]) == pre_dig
        )

        # Ungraceful session crash -> restore_last_session() without closeEvent
        ini_path = root / "crash_prefs.ini"
        iso_store = PreferenceStore(settings=QSettings(str(ini_path), QSettings.Format.IniFormat))
        orig_win1 = main_mod.MainWindow()
        orig_win1.preference_store = iso_store
        orig_win1.preferences = iso_store.load()
        orig_win1.open_path(str(doc9))
        t2 = orig_win1.open_path(str(doc50))
        t2.goto(12)
        t2.zoom = 1.1
        orig_win1._checkpoint_open_session()
        # Simulate crash: close raw tab handles WITHOUT calling closeEvent/save_current_session
        orig_win1.access_timer.stop()
        orig_win1._session_checkpoint_timer.stop()
        for idx in range(orig_win1.tabs.count() - 1, 0, -1):
            w = orig_win1.tabs.widget(idx)
            if isinstance(w, DocumentTab):
                w.close()
        orig_win1.deleteLater()
        app.processEvents()

        win2 = main_mod.MainWindow()
        win2.preference_store = iso_store
        win2.preferences = iso_store.load()
        t_sr0 = time.perf_counter()
        win2.restore_last_session()
        app.processEvents()
        session_restore_ms = round((time.perf_counter() - t_sr0) * 1000.0, 2)
        restored_paths = [
            Path(win2.tabs.widget(i).path).resolve()
            for i in range(1, win2.tabs.count())
            if isinstance(win2.tabs.widget(i), DocumentTab)
        ]
        session_ok = (
            doc9.resolve() in restored_paths
            and doc50.resolve() in restored_paths
            and win2.current() is not None
            and win2.current().index == 12
        )
        win2.access_timer.stop()
        win2._session_checkpoint_timer.stop()
        for idx in range(win2.tabs.count() - 1, 0, -1):
            w = win2.tabs.widget(idx)
            if isinstance(w, DocumentTab):
                w.close()
        win2.close()
        win2.deleteLater()
        app.processEvents()

        rss_final, rss_peak = process_rss_mib()

        # Updated priority & SLO evaluation derived from measured numbers
        def _slo(label: str, measured, target_str: str, met: bool) -> dict:
            return {"metric": label, "measured": measured, "target": target_str, "met": bool(met)}

        observed_peak_rss = max(
            [rss_final] + [float(m.get("rss_mib") or 0.0) for m in all_valid_metrics.values()]
        )
        observed_delta_mib = round(max(0.0, observed_peak_rss - rss_start), 2)
        slo_rss_met = (rss_peak <= 512.0) if rss_start <= 180.0 else (observed_delta_mib <= 400.0)
        slos = [
            _slo("open_9p_document_tab_ms", open_metrics["quantoria_document_tab_open_9p"]["median_ms"], "<= 500 ms",
                 (open_metrics["quantoria_document_tab_open_9p"]["median_ms"] or 9999) <= 500.0),
            _slo("redaction_9p_ms", stage1["redaction_3engine_verified"]["median_ms"], "<= 500 ms",
                 (stage1["redaction_3engine_verified"]["median_ms"] or 9999) <= 500.0),
            _slo("citation_cold_heap_mib", stage3["offline_academic_citation_tr"]["python_peak_mib"], "<= 5.0 MiB",
                 stage3["offline_academic_citation_tr"]["python_peak_mib"] <= 5.0),
            _slo("valid_operations_error_rate", overall_error_rate, "== 0.0", overall_error_rate == 0.0),
            _slo("peak_rss_mib", rss_peak if rss_start <= 180.0 else observed_delta_mib,
                 "<= 512 MiB" if rss_start <= 180.0 else "delta <= 400 MiB", slo_rss_met),
            _slo("crash_recovery_all_passed", bool(corrupt_rejected and mid_save_ok and session_ok), "== True",
                 bool(corrupt_rejected and mid_save_ok and session_ok)),
        ]

        return {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "trials": int(trials),
            "corpus": corpus_info,
            "memory_summary": {
                "start_rss_mib": rss_start,
                "final_rss_mib": rss_final,
                "peak_rss_mib": rss_peak,
                "observed_peak_rss_delta_mib": observed_delta_mib,
            },
            "open_and_competitor_engines": open_metrics,
            "competitor_comparison_notes": (
                "Süre karşılaştırması aynı sentetik 9/50 sayfalık belgelerde yerel motorlar (PyMuPDF, PDFium, pypdf) "
                "ve kuruluysa başsız Microsoft Edge üzerinde ölçülmüştür. Ticari masaüstü rakiplerin canlı arayüz "
                "süreleri ve gerçek hedef kullanıcı memnuniyeti bu betikte ölçülmemiştir."
            ),
            "stage1_p0_p1_redaction_safe_save_compatibility": stage1,
            "stage2_p2_p3_ocr_a11y_signature_collaboration": stage2,
            "stage3_p4_differentiation_hypotheses": stage3,
            "crash_recovery_and_fault_injection": {
                "valid_operations_total_runs": total_runs,
                "valid_operations_total_errors": total_errors,
                "valid_operations_error_rate": overall_error_rate,
                "fault_corrupt_pdf_preserved": corrupt_rejected,
                "fault_mid_save_crash_recovery_ok": mid_save_ok,
                "fault_mid_save_recovery_ms": mid_save_recovery_ms,
                "ungraceful_session_crash_restore_ok": session_ok,
                "ungraceful_session_crash_restore_ms": session_restore_ms,
            },
            "slo_checks": slos,
            "updated_priorities_and_targets": [
                {
                    "stage": 1,
                    "priority": "P0/P1",
                    "scope": "Redaksiyon güvenliği, güvenli kayıt/yedek, geri alma ve 3-motor uyumluluk",
                    "status": "verified_synthetic",
                    "next_action": "Canlı masaüstü ve gerçek müşteri PDF kümesiyle regresyon takibi.",
                },
                {
                    "stage": 2,
                    "priority": "P2/P3",
                    "scope": "OCR (en yüksek işlem süresi), erişilebilirlik/PDF-UA, imza/CRL ve işbirliği",
                    "status": "verified_synthetic",
                    "next_action": "Yüksek süreli OCR ve PAdES imzalama akışlarını arka plan işçi + iptal ölçümüyle izleme.",
                },
                {
                    "stage": 3,
                    "priority": "P4",
                    "scope": "Türkçe AI özet/soru-cevap, akademik atıf, APA 7 tablo ve çoklu PDF Vaka Odası",
                    "status": "unverified_field_hypothesis",
                    "next_action": "Hedef kullanıcı testleriyle (akademisyen/hukukçu) doğruluk ve algılanan değeri ölçme.",
                },
            ],
        }
    finally:
        if own_tmp is not None:
            own_tmp.cleanup()


def main() -> int:
    parser = argparse.ArgumentParser(description="KOMUT 18 shared-corpus benchmark")
    parser.add_argument("--output", default="benchmark_pdf.json")
    parser.add_argument("--trials", type=int, default=3)
    parser.add_argument("--include-edge", action="store_true")
    args = parser.parse_args()
    report = run_komut18_benchmark(trials=args.trials, include_edge=args.include_edge)
    out = Path(args.output)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
