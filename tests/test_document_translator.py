"""Tests for full Document Translation Studio (16 languages, auto-detect, reflow PDF, DOCX/MD/TXT, UI)."""
from __future__ import annotations

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path

from docx import Document
import fitz
import pytest
from PySide6.QtWidgets import QApplication

from document_translator import (
    detect_document_language,
    export_translated_document,
    translate_document_pages,
)
from document_translator_ui import DocumentTranslatorDialog
import translation_engine as te


def _make_pdf(path: Path, pages_text: list[str]) -> None:
    with fitz.open() as doc:
        for txt in pages_text:
            page = doc.new_page(width=595, height=842)
            page.insert_textbox(fitz.Rect(54, 64, 540, 760), txt, fontsize=11, fontname="helv")
        doc.save(str(path))


def test_translation_engine_supports_all_program_languages_and_rejects_invalid():
    from speech_languages import SPEECH_LANGUAGE_LABELS, SUPPORTED

    assert len(te.LANGS) == 18
    assert te.LANGS == SUPPORTED
    assert {"el", "hi"}.issubset(te.LANGS)
    assert len(te.LANGUAGE_LABELS) == 18
    assert te.LANGUAGE_LABELS == SPEECH_LANGUAGE_LABELS
    assert te.translate("Merhaba dünya", source="tr", target="tr") == "Merhaba dünya"
    with pytest.raises(te.TranslationError):
        te.translate("Hello", source="en", target="xx")


def test_detect_document_language_and_translate_pages(tmp_path: Path):
    src = tmp_path / "en_doc.pdf"
    _make_pdf(src, [
        "The agreement establishes clear delivery milestones and software quality verification across systems.",
        "Confidentiality obligations remain in effect for five years after termination of the agreement.",
    ])

    detected = detect_document_language(str(src))
    assert detected == "en"

    seen_langs: list[tuple[str, str]] = []

    def fake_tr(text: str, s: str, t: str) -> str:
        seen_langs.append((s, t))
        return f"[TR] {text}"

    res = translate_document_pages(
        str(src),
        source_lang="auto",
        target_lang="tr",
        translator=fake_tr,
    )
    assert res["source_lang"] == "en"
    assert res["target_lang"] == "tr"
    assert res["paragraphs_translated"] >= 2
    assert seen_langs and seen_langs[0] == ("en", "tr")
    assert "[TR]" in res["pages"][0]["translated"]


def test_export_reflow_pdf_handles_very_long_text_without_overflow(tmp_path: Path):
    src = tmp_path / "long_src.pdf"
    _make_pdf(src, ["Short source paragraph on page one for reflow expansion verification."])
    orig_bytes = src.read_bytes()

    long_turkish = (
        "Bu çok uzun Türkçe çeviri paragrafıdır: çğıöşü ÇĞİÖŞÜ karakterleri eksiksiz görünür. "
        * 95
    ).strip()

    out_pdf = tmp_path / "reflow_out.pdf"
    res = export_translated_document(
        str(src),
        out_pdf,
        output_format="reflow_pdf",
        source_lang="en",
        target_lang="tr",
        translator=lambda _txt, _s, _t: long_turkish,
    )
    assert src.read_bytes() == orig_bytes
    assert res["output_format"] == "reflow_pdf"
    assert out_pdf.is_file()
    with fitz.open(out_pdf) as check:
        assert len(check) >= 2
        full = "\n".join(p.get_text("text") for p in check)
        assert "çğıöşü" in full
        assert "Sayfa 1" in full


def test_export_docx_bilingual_docx_md_and_txt(tmp_path: Path):
    src = tmp_path / "multi_fmt.pdf"
    _make_pdf(src, ["Section one specifies acceptance testing and security compliance."])
    fake_tr = lambda txt, _s, _t: f"Türkçe çeviri: {txt}"

    docx_out = tmp_path / "out.docx"
    export_translated_document(str(src), docx_out, output_format="docx", source_lang="en", target_lang="tr", translator=fake_tr)
    doc1 = Document(str(docx_out))
    assert any("Türkçe çeviri:" in p.text for p in doc1.paragraphs)

    bi_docx_out = tmp_path / "out_bi.docx"
    export_translated_document(str(src), bi_docx_out, output_format="bilingual_docx", source_lang="en", target_lang="tr", translator=fake_tr)
    doc2 = Document(str(bi_docx_out))
    assert len(doc2.tables) == 1
    assert "acceptance testing" in doc2.tables[0].rows[1].cells[0].text
    assert "Türkçe çeviri:" in doc2.tables[0].rows[1].cells[1].text

    md_out = tmp_path / "out.md"
    export_translated_document(str(src), md_out, output_format="md", source_lang="en", target_lang="tr", translator=fake_tr)
    assert "## Sayfa 1" in md_out.read_text(encoding="utf-8")

    txt_out = tmp_path / "out.txt"
    export_translated_document(str(src), txt_out, output_format="txt", source_lang="en", target_lang="tr", translator=fake_tr)
    assert "=== Sayfa 1 ===" in txt_out.read_text(encoding="utf-8")


def test_export_mirror_overlay_and_image_only_error(tmp_path: Path):
    src = tmp_path / "mirror_src.pdf"
    _make_pdf(src, ["Mirror translation check for layout preservation."])
    out_mirror = tmp_path / "mirror.pdf"
    res = export_translated_document(
        str(src),
        out_mirror,
        output_format="bilingual_mirror",
        source_lang="en",
        target_lang="tr",
        translator=lambda txt, _s, _t: f"[TR] {txt}",
    )
    assert res["output_format"] == "bilingual_mirror"
    with fitz.open(out_mirror) as d:
        assert abs(d[0].rect.width - 595 * 2) < 1.0

    blank_pdf = tmp_path / "scanned_empty.pdf"
    with fitz.open() as d:
        d.new_page()
        d.save(str(blank_pdf))
    with pytest.raises(ValueError, match="OCR"):
        export_translated_document(
            str(blank_pdf),
            tmp_path / "fail.docx",
            output_format="docx",
            source_lang="en",
            target_lang="tr",
            translator=lambda txt, _s, _t: txt,
        )


def test_document_translator_dialog_defaults_preview_and_export(tmp_path: Path):
    app = QApplication.instance() or QApplication([])
    src = tmp_path / "ui_doc.pdf"
    _make_pdf(src, ["English contractual delivery clause on page one."])

    dlg = DocumentTranslatorDialog(
        src,
        1,
        translator=lambda txt, _s, _t: f"[TR] {txt}",
    )
    try:
        # Privacy-first default provider must be offline
        assert dlg.provider_combo.currentData() == "offline"
        assert dlg.source_combo.count() == 19
        assert dlg.target_combo.count() == 18
        assert "contractual delivery" in dlg.orig_preview.toPlainText()

        dlg.start_preview_job([1])
        dlg._worker.wait(10000)
        app.processEvents()
        assert "[TR]" in dlg.trans_preview.toPlainText()

        out_docx = tmp_path / "ui_translated.docx"
        idx_docx = dlg.format_combo.findData("docx")
        dlg.format_combo.setCurrentIndex(idx_docx)
        dlg.start_export_job([1], out_docx)
        dlg._worker.wait(10000)
        app.processEvents()
        assert out_docx.is_file()
        assert dlg.last_output == str(out_docx)
    finally:
        dlg.close()


def test_document_translator_shows_hint_when_offline_pair_missing(tmp_path: Path, monkeypatch):
    import translation_engine

    app = QApplication.instance() or QApplication([])
    src = tmp_path / "ui_doc_hint.pdf"
    _make_pdf(src, ["Sample English legal paragraph."])
    monkeypatch.setattr(translation_engine, "has_offline_model", lambda _s, _t: False)

    dlg = DocumentTranslatorDialog(src, 1)
    try:
        assert dlg.provider_combo.currentData() == "offline"
        idx_it = dlg.target_combo.findData("it")
        dlg.target_combo.setCurrentIndex(idx_it)
        app.processEvents()
        assert "MyMemory" in dlg.privacy_lbl.text() or "Google Translate" in dlg.privacy_lbl.text()
    finally:
        dlg.close()
        dlg.deleteLater()
        app.processEvents()


def test_normalize_text_unwraps_lines_and_joins_hyphens():
    raw = (
        "As in many other areas, AI is increasingly being used in the healthcare sec-\n"
        "tor. The main application categories include AI-\n"
        "driven diagnosis.\n"
        "\n"
        "However,\n"
        "\n"
        "limited research has examined its impact.\n\n"
        "Second paragraph starts here.\n"
        "• First bullet continues\n"
        "onto the next line\n"
        "• Second bullet"
    )
    normalized = te.normalize_text_for_translation(raw)
    assert "sector." in normalized
    assert "sec-\n" not in normalized
    assert "sec- tor" not in normalized
    assert "AI-driven" in normalized
    assert "However, limited research has examined its impact." in normalized
    paras = normalized.split("\n\n")
    assert len(paras) == 3
    assert "\n" not in paras[0]
    assert paras[1] == "However, limited research has examined its impact."
    assert "• First bullet continues onto the next line\n• Second bullet" in paras[2]


def test_translate_passes_normalized_text_to_provider(monkeypatch):
    seen: list[str] = []

    def fake_provider(txt: str, src: str, dst: str) -> str:
        seen.append(txt)
        return "TR:" + txt

    monkeypatch.setattr(te, "_mymemory_translate", fake_provider)
    out = te.translate("Healthcare sec-\ntor needs\nbetter tools.", "en", "tr", "mymemory")
    assert seen == ["Healthcare sector needs better tools."]
    assert out == "TR:Healthcare sector needs better tools."


def test_translate_document_pages_merges_broken_blocks_and_hyphens(tmp_path: Path):
    src = tmp_path / "wrapped_blocks.pdf"
    with fitz.open() as doc:
        page = doc.new_page(width=595, height=842)
        page.insert_text((54, 80), "Artificial intelligence is transforming the healthcare sec-", fontsize=11, fontname="helv")
        page.insert_text((54, 140), "tor across diagnosis and hospital workflows.", fontsize=11, fontname="helv")
        doc.save(str(src))

    seen: list[str] = []

    def fake_tr(text: str, s: str, t: str) -> str:
        seen.append(text)
        return f"[{s}->{t}] {text}"

    res = translate_document_pages(str(src), source_lang="en", target_lang="tr", translator=fake_tr)
    assert res["paragraphs_translated"] == 1
    assert seen == ["Artificial intelligence is transforming the healthcare sector across diagnosis and hospital workflows."]
