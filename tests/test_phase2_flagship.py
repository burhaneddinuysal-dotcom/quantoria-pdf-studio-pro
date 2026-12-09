"""Tests for Phase 2 Flagship Features: Multi-PDF Case Room, Bilingual Mirror PDF, Audio Executive Briefing."""
from __future__ import annotations

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from dataclasses import replace
from pathlib import Path

import fitz
from PySide6.QtWidgets import QApplication

from audio_briefing import build_audio_briefing, export_audio_briefing
from bilingual_pdf import create_bilingual_pdf
from case_room import analyze_case_room, ask_case_room, export_case_room_markdown
from phase2_dialogs import AudioBriefingDialog, BilingualTranslateDialog, CaseRoomDialog
from reading_tools import SpeechReader
from studio_preferences import Preferences
from tests.test_reading_tools import FakeEngine


def _make_pdf(path: Path, pages_text: list[str]) -> None:
    with fitz.open() as doc:
        for txt in pages_text:
            page = doc.new_page(width=595, height=842)
            page.insert_textbox(fitz.Rect(54, 64, 540, 760), txt, fontsize=11, fontname="helv")
        doc.save(str(path))


def test_case_room_multi_pdf_analysis_qa_and_export(tmp_path: Path):
    c1 = tmp_path / "contract_alpha.pdf"
    c2 = tmp_path / "contract_beta.pdf"
    _make_pdf(c1, [
        "Yazilim gelistirme sozlesmesi kapsaminda toplam bedel 120.000 TL olarak belirlenmistir.",
        "Madde 9: Yuklenici gecikme durumunda yuzde 5 cezai sart odemeyi taahhut eder.",
    ])
    _make_pdf(c2, [
        "Danismanlik sozlesmesi kapsaminda toplam ucret 250.000 TL olarak anlasilmistir.",
        "Madde 12: Isveren herhangi bir gerekce gostermeksizin tek tarafli fesih hakkina sahiptir.",
    ])

    analysis = analyze_case_room([str(c1), str(c2), str(c1)])
    assert analysis["document_count"] == 2
    assert analysis["total_pages"] == 4
    assert len(analysis["shared_keywords"]) >= 1
    assert "Cezai Şart / Tazminat" in analysis["risk_matrix"]
    assert "Tek Taraflı / Haklı Fesih" in analysis["risk_matrix"]
    assert len(analysis["divergences"]) >= 1

    hits = ask_case_room([str(c1), str(c2)], "cezai sart yuklenici")
    assert len(hits) >= 1
    assert hits[0]["file"] == "contract_alpha.pdf"
    assert hits[0]["page"] == 2

    md_path = export_case_room_markdown(analysis, str(tmp_path / "case_report.md"))
    md_text = Path(md_path).read_text(encoding="utf-8")
    assert "contract_alpha.pdf" in md_text and "contract_beta.pdf" in md_text
    assert "## Risk Matrisi" in md_text


def test_bilingual_pdf_mirror_and_overlay_preserve_layout(tmp_path: Path):
    src = tmp_path / "english_paper.pdf"
    _make_pdf(src, [
        "This document describes automated quality verification for modern desktop publishing systems.",
        "Second page confirms offline security compliance and archival fidelity across platforms.",
    ])
    orig_bytes = src.read_bytes()

    def fake_tr(text: str, s: str, t: str) -> str:
        return f"[TR] Türkçe çeviri: {text}"

    mirror_out = tmp_path / "mirror.pdf"
    res_mirror = create_bilingual_pdf(
        str(src),
        str(mirror_out),
        source_lang="en",
        target_lang="tr",
        mode="mirror",
        translator=fake_tr,
    )
    assert res_mirror["pages_translated"] == 2
    assert res_mirror["blocks_translated"] >= 2
    assert src.read_bytes() == orig_bytes
    with fitz.open(mirror_out) as mdoc:
        assert len(mdoc) == 2
        assert abs(mdoc[0].rect.width - 595 * 2) < 1.0
        txt = mdoc[0].get_text("text")
        assert "quality verification" in txt
        assert "[TR] Türkçe çeviri" in txt

    overlay_out = tmp_path / "overlay.pdf"
    res_overlay = create_bilingual_pdf(
        str(src),
        str(overlay_out),
        source_lang="en",
        target_lang="tr",
        mode="overlay",
        page_numbers=[1],
        translator=fake_tr,
    )
    assert res_overlay["pages_translated"] == 1
    with fitz.open(overlay_out) as odoc:
        assert len(odoc) == 1
        assert abs(odoc[0].rect.width - 595) < 1.0
        txt = odoc[0].get_text("text")
        assert "[TR] Türkçe çeviri" in txt


def test_audio_briefing_script_live_read_and_export(tmp_path: Path):
    _ = QApplication.instance() or QApplication([])
    pdf = tmp_path / "long_contract.pdf"
    _make_pdf(pdf, [
        "Bu sözleşme 15.05.2026 tarihinde taraflar arasında 450.000 TL bedelle imzalanmıştır.\n"
        "Taraflar yazılım teslimatı, kalite güvencesi ve bakım şartlarında tam mutabakata varmıştır.",
        "Madde 8: Teslim gecikmesi halinde günlük binde iki cezai şart uygulanacaktır.\n"
        "Madde 14: Yetkili mahkeme Ankara mahkemeleri olarak kararlaştırılmıştır.",
    ])

    briefing = build_audio_briefing(str(pdf), max_points=6, include_risks=True, language="tr")
    assert briefing["pages"] == 2
    assert briefing["estimated_seconds"] >= 10
    assert briefing["risk_count"] >= 1
    assert "**" not in briefing["script"] and "##" not in briefing["script"]

    def fake_synth(text, voice, rate="+0%", volume="+0%", out_path=""):
        p = Path(out_path)
        p.write_bytes(b"ID3" + text[:24].encode("utf-8"))
        return p

    mp3_out = tmp_path / "briefing.mp3"
    exp = export_audio_briefing(str(pdf), mp3_out, mode="neural_mp3", synthesizer=fake_synth)
    assert Path(exp["output"]).is_file()
    assert Path(exp["output"]).read_bytes().startswith(b"ID3")

    engine = FakeEngine()
    reader = SpeechReader(engine=engine)
    reader.configure(replace(Preferences(), speech_language="tr"))
    reader.read_text(briefing["script"], language="tr")
    assert reader.active is True
    assert len(engine.spoken) >= 1
    reader.stop()


def test_phase2_dialogs_and_main_window_wiring(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("QUANTORIA_DEVELOPMENT", "1")
    from main import MainWindow

    app = QApplication.instance() or QApplication([])
    p1 = tmp_path / "doc1.pdf"
    p2 = tmp_path / "doc2.pdf"
    _make_pdf(p1, ["First page overview.", "Penalty clause: liquidated damages apply upon delay."])
    _make_pdf(p2, ["Second agreement scope and confidential delivery obligations."])

    win = MainWindow()
    try:
        win.open_path(str(p1))
        app.processEvents()

        # 1. CaseRoomDialog opens, runs analysis & Q&A, and jumps to cited page
        case_dlg = CaseRoomDialog(win, initial_paths=[str(p1), str(p2)], parent=win)
        try:
            res = case_dlg.run_analysis()
            assert res is not None and res["document_count"] == 2
            hits = case_dlg.run_question("liquidated damages")
            assert len(hits) >= 1
            item = case_dlg.qa_list.item(0)
            case_dlg.qa_list.itemClicked.emit(item)
            app.processEvents()
            assert win.current().index == 1
        finally:
            case_dlg.close()

        # 2. BilingualTranslateDialog job runs cleanly
        bi_dlg = BilingualTranslateDialog(
            p1,
            2,
            parent=win,
            translator=lambda text, s, t: f"[TR] {text}",
        )
        try:
            assert bi_dlg.source_combo.count() == 18
            assert bi_dlg.target_combo.count() == 18
            out_bi = tmp_path / "bi_ui.pdf"
            bi_dlg.start_job([1], out_bi)
            bi_dlg._worker.wait(10000)
            app.processEvents()
            assert out_bi.is_file()
        finally:
            bi_dlg.close()

        # 3. AudioBriefingDialog previews & speaks via MainWindow
        ab_dlg = AudioBriefingDialog(win, p1, Preferences(), ["Voice A"], parent=win)
        try:
            assert len(ab_dlg.script_edit.toPlainText().strip()) > 0
            assert "Voice" or ab_dlg.duration_badge.text()
        finally:
            ab_dlg.close()
    finally:
        win.close()
        win.deleteLater()
        app.processEvents()
