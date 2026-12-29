"""KOMUT 17 verification: Turkish offline workflows, page+quote AI grounding, local/cloud transparency, pricing & hypotheses."""
from __future__ import annotations

import json
import os
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import fitz
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QWidget

import ai_assistant as ai
from case_room import analyze_case_room, ask_case_room
from citation_dialog import CitationDialog
from citation_tools import extract_reference_metadata, format_apa7, format_quote
from help_content import ARTICLES
from help_english import ARTICLES_EN
from license_dialog import LicenseDialog
from licensing import LicenseStore
from phase3_dialogs import TableExtractorDialog
from store_controller import StoreController
from store_licensing import StoreLicense
from studio_pro_dialogs import AiAssistantDialog
from table_extractor import extract_tables_from_pdf
from ui_document_tab import DocumentTab

FONT_PATH = Path(__file__).resolve().parents[1] / "assets" / "DejaVuSans.ttf"


def _app():
    return QApplication.instance() or QApplication([])


def _make_tr_pdf(path: Path, pages_text: list[str]) -> Path:
    with fitz.open() as doc:
        for txt in pages_text:
            pg = doc.new_page(width=595, height=842)
            pg.insert_font(fontname="DJV", fontfile=str(FONT_PATH))
            pg.insert_textbox(fitz.Rect(50, 60, 545, 760), txt, fontname="DJV", fontsize=11)
        doc.save(path)
    return path


def test_turkish_diacritic_and_morphology_offline_qa_and_case_room(tmp_path: Path):
    assert ai._token_match_weight("sart", "şart") >= 0.9
    assert ai._token_match_weight("yuklenici", "yüklenici") >= 0.9
    assert ai._token_match_weight("odeme", "ödeme") >= 0.9
    assert ai._token_match_weight("borç", "borcu") >= 0.7
    assert ai._token_match_weight("kayıt", "kaydı") >= 0.7
    assert ai._token_match_weight("kitap", "kitabın") >= 0.7
    assert ai._token_match_weight("fesih", "feshine") >= 0.7

    p1 = _make_tr_pdf(
        tmp_path / "sozlesme1.pdf",
        [
            "Madde 4: Yüklenici gecikme halinde 150.000 TL cezai şart ödemekle yükümlüdür. "
            "Sözleşmenin toplam hizmet bedeli 950.000 TL olup ödeme vadesi 30 gündür. "
            "Belge kaydı ve borcu taraflarca onaylanır.",
        ],
    )
    p2 = _make_tr_pdf(
        tmp_path / "sozlesme2.pdf",
        [
            "Madde 7: Taraflar gizlilik kurallarına uyar. Hizmet fiyatı yıllık 1.200.000 TL olarak güncellenmiştir. "
            "Sözleşmenin feshine ilişkin yazılı bildirim 15 gün önceden yapılır.",
        ],
    )

    for q in ("cezai sart yuklenici", "odeme suresi", "sozlesme borc kayit"):
        hits = ai.answer_question_offline(str(p1), q)
        assert hits, f"Expected offline Turkish hit for ASCII/morph query: {q}"
        assert hits[0]["quote"]

    analysis = analyze_case_room([str(p1), str(p2)])
    assert analysis["processing"]["is_local"] is True
    assert analysis["processing"]["sent_to_cloud"] is False

    # Synonym expansion across multi-PDF Case Room: "ücret" matches both "bedeli" (p1) and "fiyatı" (p2)
    room_hits = ask_case_room([str(p1), str(p2)], "toplam ücret nedir")
    hit_files = {h["file"] for h in room_hits}
    assert {"sozlesme1.pdf", "sozlesme2.pdf"}.issubset(hit_files)
    assert all(h["processing_mode"] == "local_offline" and h["quote"] for h in room_hits)


def test_ai_responses_link_to_page_and_verbatim_quote_with_local_vs_cloud_disclosure(tmp_path: Path, monkeypatch):
    _app()
    pdf = _make_tr_pdf(
        tmp_path / "grounded_ai.pdf",
        [
            "Genel giriş ve kapsam maddesi bu sayfada açıklanmaktadır.",
            "Teslim süresi 45 gündür. Yüklenici gecikme durumunda 75.000 TL cezai şart ödeyecektir.",
        ],
    )
    res = ai.answer_question_structured_offline(str(pdf), "cezai sart tutari nedir")
    assert res["processing"]["mode"] == "local_offline"
    assert res["processing"]["is_local"] is True
    assert res["processing"]["sent_to_cloud"] is False
    assert res["hypothesis_notice"]
    assert res["citations"]
    with fitz.open(pdf) as doc:
        for cit in res["citations"]:
            pg_txt = " ".join(doc[cit["page"] - 1].get_text("text").split())
            assert cit["quote"] in pg_txt, f"Quote not verbatim on page {cit['page']}: {cit['quote']!r}"

    # Verify grounded LLM helper distinguishes localhost vs external cloud
    class _FakeResp:
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def read(self):
            return json.dumps({"choices": [{"message": {"content": "[Sayfa 2] “75.000 TL cezai şart”"}}]}).encode("utf-8")

    class _FakeOpener:
        def open(self, req, timeout=30):
            return _FakeResp()

    monkeypatch.setattr(ai.urllib.request, "build_opener", lambda *h: _FakeOpener())

    local_llm = ai.ask_llm_grounded(
        "http://localhost:11434/v1", "", "llama3.1", str(pdf), "cezai şart", allow_remote=False
    )
    assert local_llm["processing"]["mode"] == "local_llm"
    assert local_llm["processing"]["is_local"] is True
    assert local_llm["processing"]["sent_to_cloud"] is False
    assert local_llm["citations"] and local_llm["citations"][0]["page"] == 2

    cloud_llm = ai.ask_llm_grounded(
        "https://api.example.com/v1", "sk-test", "model-x", str(pdf), "cezai şart", allow_remote=True, mask_pii=True
    )
    assert cloud_llm["processing"]["mode"] == "cloud_llm"
    assert cloud_llm["processing"]["is_local"] is False
    assert cloud_llm["processing"]["sent_to_cloud"] is True
    assert cloud_llm["processing"]["pii_masked"] is True

    # Dialog banner switching + grounded LLM output + DocumentTab.jump_to_quote highlight
    dlg = AiAssistantDialog(str(pdf))
    tab = DocumentTab(str(pdf))
    try:
        assert "Yerel" in dlg.security_banner.text()
        dlg.local_only_chk.setChecked(False)
        dlg.llm_url.setText("http://localhost:11434/v1")
        assert "localhost" in dlg.security_banner.text()
        assert "Buluta veri gönderilmez" in dlg.security_banner.text()

        dlg.llm_url.setText("https://api.example.com/v1")
        assert "Harici Bulut LLM" in dlg.security_banner.text()
        assert "api.example.com" in dlg.security_banner.text()

        dlg._pending_llm_processing = cloud_llm["processing"]
        dlg._pending_llm_citations = cloud_llm["citations"]
        dlg._on_llm_done(cloud_llm["answer"])
        out_txt = dlg.qa_out.toPlainText()
        assert "Harici Bulut LLM" in out_txt
        assert "Dayanak Sayfa ve Alıntılar:" in out_txt
        assert "[Sayfa 2]" in out_txt

        # Verify jump_to_quote jumps to page 2 (index 1) and sets active_annot_rect
        ok = tab.jump_to_quote(1, cloud_llm["citations"][0]["quote"])
        assert ok is True
        assert tab.index == 1
        assert tab.page_labels[1].active_annot_rect is not None
    finally:
        dlg.close()
        dlg.deleteLater()
        tab.close()
        tab.deleteLater()


def test_turkish_academic_citation_strips_titles_parses_journal_header_and_labels_source(tmp_path: Path):
    _app()
    art = tmp_path / "dergipark_tr.pdf"
    with fitz.open() as doc:
        pg = doc.new_page(width=595, height=842)
        pg.insert_font(fontname="DJV", fontfile=str(FONT_PATH))
        pg.insert_text((50, 55), "Türk Psikoloji Dergisi, 2025, Cilt 40, Sayı 2, 115-132", fontname="DJV", fontsize=9.5)
        pg.insert_text((50, 72), "DOI: 10.31828/tpd.2025.40.2.115", fontname="DJV", fontsize=9.5)
        pg.insert_text((50, 105), "Yapay Zekâ Destekli Belge Analizinde Türkçe Doğruluk Ölçümü", fontname="DJV", fontsize=14)
        pg.insert_text((50, 132), "Prof. Dr. Ayşe Yılmaz¹, Doç. Dr. İsmail Çağlar Öztürk²", fontname="DJV", fontsize=10.5)
        pg.insert_textbox(
            fitz.Rect(50, 165, 545, 360),
            "Öz: Bu çalışmada yerel belge işleme araçlarının Türkçe akademik metinlerdeki başarımı incelenmiştir.",
            fontname="DJV",
            fontsize=10,
        )
        doc.save(art)

    meta = extract_reference_metadata(str(art))
    assert meta["journal"] == "Türk Psikoloji Dergisi"
    assert meta["volume"] == "40"
    assert meta["issue"] == "2"
    assert meta["pages"] == "115-132"
    assert meta["year"] == "2025"
    assert meta["doi"] == "10.31828/tpd.2025.40.2.115"
    assert [a["family"] for a in meta["authors"]] == ["Yılmaz", "Öztürk"]

    apa = format_apa7(meta)
    assert "Yılmaz, A., & Öztürk, İ. Ç. (2025)." in apa
    assert "115–132." in apa
    assert "P. D." not in apa and "D. D." not in apa
    assert "(Yılmaz & Öztürk, 2025, s. 1)" in format_quote("Örnek ifade.", meta, pages=1)

    settings = QSettings(str(tmp_path / "cite17.ini"), QSettings.Format.IniFormat)
    dlg = CitationDialog(art, settings=settings)
    try:
        assert "Yerel PDF" in dlg.status_badge.text()
    finally:
        dlg.close()
        dlg.deleteLater()


def test_table_extractor_footnotes_tsv_copy_and_local_badge(tmp_path: Path):
    _app()
    pdf = tmp_path / "apa_tr_table.pdf"
    with fitz.open() as doc:
        pg = doc.new_page(width=595, height=842)
        pg.insert_font(fontname="DJV", fontfile=str(FONT_PATH))
        pg.insert_text((50, 100), "Tablo 1", fontname="DJV", fontsize=10.5)
        pg.insert_text((50, 116), "Gruplara Göre Doğruluk ve Süre Ortalamaları", fontname="DJV", fontsize=10.5)
        pg.draw_line((50, 126), (520, 126), width=1.0)
        pg.insert_text((55, 140), "Grup", fontname="DJV", fontsize=10)
        pg.insert_text((210, 140), "n", fontname="DJV", fontsize=10)
        pg.insert_text((290, 140), "Ort. ± SS", fontname="DJV", fontsize=10)
        pg.insert_text((430, 140), "p", fontname="DJV", fontsize=10)
        pg.draw_line((50, 146), (520, 146), width=0.7)
        pg.insert_text((55, 162), "Çevrimdışı OCR", fontname="DJV", fontsize=10)
        pg.insert_text((210, 162), "48", fontname="DJV", fontsize=10)
        pg.insert_text((290, 162), "96,42 ± 1,85", fontname="DJV", fontsize=10)
        pg.insert_text((430, 162), "< ,001", fontname="DJV", fontsize=10)
        pg.insert_text((55, 180), "Temel Akış", fontname="DJV", fontsize=10)
        pg.insert_text((210, 180), "48", fontname="DJV", fontsize=10)
        pg.insert_text((290, 180), "88,10 ± 3,40", fontname="DJV", fontsize=10)
        pg.insert_text((430, 180), ",014", fontname="DJV", fontsize=10)
        pg.draw_line((50, 188), (520, 188), width=1.0)
        pg.insert_text((50, 204), "Not. Tüm ölçümler yerel ortamda gerçekleştirilmiştir.", fontname="DJV", fontsize=9)
        doc.save(pdf)

    tables = extract_tables_from_pdf(str(pdf))
    assert len(tables) == 1
    assert "Tüm ölçümler yerel ortamda gerçekleştirilmiştir." in tables[0]["footnotes"]
    assert all("Not." not in " ".join(r) for r in tables[0]["rows"])

    dlg = TableExtractorDialog(pdf, 1)
    try:
        assert "%100 Yerel / Çevrimdışı" in dlg.status_lbl.text()
        assert "Not." in dlg.footnote_lbl.text()
        tsv = dlg.copy_current_tsv()
        assert "Grup\tn\tOrt. ± SS\tp" in tsv
        assert QApplication.clipboard().text() == tsv
    finally:
        dlg.close()
        dlg.deleteLater()


def test_license_pricing_clarity_and_help_privacy_hypothesis_disclosures(tmp_path: Path):
    _app()
    settings = QSettings(str(tmp_path / "lic17.ini"), QSettings.Format.IniFormat)
    free_store = LicenseStore(settings, free_edition=True)
    dlg = LicenseDialog(free_store)
    try:
        assert "AGPL-3.0-or-later" in dlg.status.text()
        assert not dlg.terms_label.isHidden()
        assert "0 TL" in dlg.terms_label.text()
        assert "AGPL-3.0-or-later" in dlg.terms_label.text()
        assert "%100 yerel" in dlg.terms_label.text()
        assert dlg.buy.isHidden() is True
    finally:
        dlg.close()
        dlg.deleteLater()

    # Unlocked Store mode should not show contradictory purchase prompt
    store_settings = QSettings(str(tmp_path / "lic17_store.ini"), QSettings.Format.IniFormat)
    s_store = LicenseStore(store_settings, store_enabled=True)
    s_store.store_license = StoreLicense(active=True, trial=False)
    owner = QWidget()
    owner.dark_mode = False
    ctrl = StoreController(s_store, owner, backend=None)
    owner.store_controller = ctrl
    dlg2 = LicenseDialog(s_store, owner)
    try:
        assert "ek ödeme veya abonelik gerekmez" in dlg2.sale.text()
    finally:
        dlg2.close()
        dlg2.deleteLater()
        owner.close()
        owner.deleteLater()

    tr_map = {a.key: a.body for a in ARTICLES}
    assert "localhost" in tr_map["privacy"] and "Crossref" in tr_map["privacy"] and "maskelenir" in tr_map["privacy"]
    assert "0 TL" in tr_map["legal"] and "AGPL-3.0-or-later" in tr_map["legal"]
    assert "hipotezleridir" in tr_map["limits"]

    assert "localhost" in ARTICLES_EN["privacy"][1] and "Crossref" in ARTICLES_EN["privacy"][1]
    assert "0 TL" in ARTICLES_EN["legal"][1] and "AGPL-3.0-or-later" in ARTICLES_EN["legal"][1]
    assert "differentiation hypotheses" in ARTICLES_EN["limits"][1]
