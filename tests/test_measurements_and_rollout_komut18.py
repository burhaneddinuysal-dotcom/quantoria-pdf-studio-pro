"""KOMUT 18 verification: shared-corpus metrics, citation cold-memory fix, and post-crash session/file recovery."""
from __future__ import annotations

import os
from pathlib import Path
import time
import tracemalloc

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import fitz
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QMessageBox

from benchmark_pdf import run_komut18_benchmark
from citation_tools import _detect_citation_lang, extract_reference_metadata
import main as main_mod
from production_recovery import digest, find_recovery_copies, protected_replace
from studio_preferences import PreferenceStore
from ui_document_tab import DocumentTab

FONT_PATH = Path(__file__).resolve().parents[1] / "assets" / "DejaVuSans.ttf"


def _app():
    return QApplication.instance() or QApplication([])


def _make_pdf(path: Path, pages: int, text: str) -> Path:
    with fitz.open() as doc:
        for i in range(pages):
            pg = doc.new_page(width=595, height=842)
            pg.insert_font(fontname="DJV", fontfile=str(FONT_PATH))
            pg.insert_textbox(fitz.Rect(50, 60, 540, 400), f"Sayfa {i + 1}: {text}", fontname="DJV", fontsize=11)
        doc.save(path)
    return path


def test_citation_lang_detection_eliminates_cold_memory_spike(tmp_path: Path):
    assert _detect_citation_lang("Bu çalışma yerel belge işleme sonuçlarını özetlemektedir.") == "tr"
    assert _detect_citation_lang("This study evaluates offline PDF processing accuracy and results.") == "en"

    tr_pdf = _make_pdf(
        tmp_path / "cite_tr.pdf",
        1,
        "Türkçe akademik çalışma bulguları ve değerlendirme sonuçları burada yer almaktadır.",
    )
    en_pdf = _make_pdf(
        tmp_path / "cite_en.pdf",
        1,
        "Abstract: This research study investigates the performance results of desktop tools.",
    )

    tracemalloc.start()
    t0 = time.perf_counter()
    meta_tr = extract_reference_metadata(str(tr_pdf))
    meta_en = extract_reference_metadata(str(en_pdf))
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    assert meta_tr["lang"] == "tr"
    assert meta_en["lang"] == "en"
    assert elapsed_ms < 250.0, f"Citation metadata extraction too slow: {elapsed_ms:.1f} ms"
    assert (peak_bytes / 1048576.0) < 5.0, f"Citation memory spike regression: {peak_bytes / 1048576.0:.2f} MiB"


def test_ungraceful_crash_session_restore_and_corrupt_file_recovery_prompt(tmp_path: Path, monkeypatch):
    app = _app()
    p1 = _make_pdf(tmp_path / "doc_a.pdf", 5, "Birinci belge")
    p2 = _make_pdf(tmp_path / "doc_b.pdf", 8, "İkinci belge")
    iso_ini = tmp_path / "iso_prefs.ini"
    iso_store = PreferenceStore(settings=QSettings(str(iso_ini), QSettings.Format.IniFormat))

    # 1) Live session checkpointing -> ungraceful teardown (no closeEvent) -> restore_last_session()
    win1 = main_mod.MainWindow()
    win1.preference_store = iso_store
    win1.preferences = iso_store.load()
    monkeypatch.setattr(win1, "ensure_pro", lambda: True)
    win1.open_path(str(p1))
    tab2 = win1.open_path(str(p2))
    tab2.goto(4)
    tab2.zoom = 1.35
    win1._checkpoint_open_session()
    win1.access_timer.stop()
    win1._session_checkpoint_timer.stop()
    for idx in range(win1.tabs.count() - 1, 0, -1):
        w = win1.tabs.widget(idx)
        if isinstance(w, DocumentTab):
            w.close()
    win1.deleteLater()
    app.processEvents()

    win2 = main_mod.MainWindow()
    win2.preference_store = iso_store
    win2.preferences = iso_store.load()
    monkeypatch.setattr(win2, "ensure_pro", lambda: True)
    try:
        win2.restore_last_session()
        app.processEvents()
        restored = [
            win2.tabs.widget(i) for i in range(1, win2.tabs.count())
            if isinstance(win2.tabs.widget(i), DocumentTab)
        ]
        assert len(restored) == 2
        assert win2.current() is not None
        assert Path(win2.current().path).resolve() == p2.resolve()
        assert win2.current().index == 4
        assert abs(win2.current().zoom - 1.35) < 0.05

        # 2) Simulated mid-save crash + corrupt source -> open_path offers verified recovery copy without altering source
        target = _make_pdf(tmp_path / "important.pdf", 2, "Kritik icerik")
        orig_digest = digest(target)
        try:
            def _crash():
                target.write_bytes(b"%PDF-1.7\ntruncated-by-crash")
                raise RuntimeError("simulated power loss")
            protected_replace(target, _crash)
        except RuntimeError:
            pass
        damaged_digest = digest(target)
        rec_list = find_recovery_copies(target)
        assert len(rec_list) == 1
        assert digest(rec_list[0]) == orig_digest

        asked = []
        monkeypatch.setattr(
            QMessageBox,
            "question",
            lambda *a, **kw: (asked.append(a[2] if len(a) > 2 else ""), QMessageBox.StandardButton.Yes)[1],
        )
        opened_rec = win2.open_path(str(target))
        assert asked and "kurtarma kopyası" in asked[0].lower()
        assert opened_rec is not None
        assert Path(opened_rec.path).resolve() == rec_list[0].resolve()
        assert digest(target) == damaged_digest
    finally:
        win2.access_timer.stop()
        win2._session_checkpoint_timer.stop()
        for idx in range(win2.tabs.count() - 1, 0, -1):
            w = win2.tabs.widget(idx)
            if isinstance(w, DocumentTab):
                w.close()
        win2.close()
        win2.deleteLater()
        app.processEvents()


def test_komut18_shared_corpus_benchmark_stages_memory_and_priority_roadmap(tmp_path: Path):
    report = run_komut18_benchmark(tmp_path / "bench", trials=2, include_edge=False)
    assert report["crash_recovery_and_fault_injection"]["valid_operations_error_rate"] == 0.0
    assert report["crash_recovery_and_fault_injection"]["fault_corrupt_pdf_preserved"] is True
    assert report["crash_recovery_and_fault_injection"]["fault_mid_save_crash_recovery_ok"] is True
    assert report["crash_recovery_and_fault_injection"]["ungraceful_session_crash_restore_ok"] is True
    assert report["memory_summary"]["peak_rss_mib"] > 0.0
    assert report["stage3_p4_differentiation_hypotheses"]["offline_academic_citation_tr"]["python_peak_mib"] < 5.0
    stages = [item["stage"] for item in report["updated_priorities_and_targets"]]
    assert stages == [1, 2, 3]
    assert report["updated_priorities_and_targets"][2]["status"] == "unverified_field_hypothesis"
    assert all(slo["met"] for slo in report["slo_checks"]), f"Unmet SLOs: {report['slo_checks']}"
