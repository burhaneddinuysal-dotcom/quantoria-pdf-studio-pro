"""Unit and offscreen UI tests for Multi-Niche Studio Profiles, Command Palette, and Playbooks."""
from __future__ import annotations

import json
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import fitz
import numpy as np
from PIL import Image
from io import BytesIO
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from niche_workflows import (
    NICHE_PROFILES,
    PLAYBOOKS,
    export_playbook_report,
    get_niche_profile,
    run_playbook,
)


def _compute_demo_iban(bban: str = "0000100000000000000001") -> str:
    check = 98 - (int(bban + "292700") % 97)
    return f"TR{check:02d}{bban}"


def test_all_four_playbooks_and_safe_report_export(tmp_path: Path):
    # 1. Contract & KVKK PDF (valid synthetic TCKN/IBAN, risk clauses, attachment)
    demo_tckn = "10000000146"
    demo_iban = _compute_demo_iban()
    contract_pdf = tmp_path / "contract.pdf"
    d = fitz.open()
    p = d.new_page(width=595, height=842)
    p.insert_textbox(
        fitz.Rect(45, 60, 545, 760),
        f"Hizmet Sözleşmesi.\nTCKN: {demo_tckn}\nIBAN: {demo_iban}\nE-posta: test@quantoria.example\n"
        "Cezai şart olarak toplam bedelin %20'si uygulanır ve tek taraflı fesih hakkı saklıdır.\n"
        "Ödeme tutarı 50.000,00 TL, son tarih 30.11.2026.",
        fontsize=11,
    )
    annot = p.add_text_annot((500, 100), "Hukuk notu")
    annot.update()
    d.embfile_add("ek_belge.txt", b"Ek icerik", filename="ek_belge.txt")
    d.save(str(contract_pdf))
    d.close()

    res_contract = run_playbook("contract_audit", str(contract_pdf))
    assert res_contract["key"] == "contract_audit"
    assert len(res_contract["kpis"]) == 4
    assert res_contract["metrics"]["risk_score"] > 0
    assert sum(res_contract["metrics"]["pii_counts"].values()) >= 3

    res_kvkk = run_playbook("kvkk_cleanroom", str(contract_pdf))
    assert res_kvkk["metrics"]["attachments_count"] == 1
    assert res_kvkk["metrics"]["annotations_count"] == 1
    assert sum(res_kvkk["metrics"]["pii_counts"].values()) >= 3

    md_out = tmp_path / "kvkk_report.md"
    json_out = tmp_path / "kvkk_report.json"
    export_playbook_report(res_kvkk, str(md_out), fmt="md")
    export_playbook_report(res_kvkk, str(json_out), fmt="json")
    md_body = md_out.read_text(encoding="utf-8")
    json_body = json_out.read_text(encoding="utf-8")
    assert demo_tckn not in md_body and demo_iban not in md_body
    assert demo_tckn not in json_body and demo_iban not in json_body
    assert json.loads(json_body)["key"] == "kvkk_cleanroom"

    # Encrypted contract must not crash signature check in contract_audit
    enc_pdf = tmp_path / "enc.pdf"
    with fitz.open(str(contract_pdf)) as src_doc:
        src_doc.save(str(enc_pdf), encryption=fitz.PDF_ENCRYPT_AES_256, owner_pw="own", user_pw="pw")
    res_enc = run_playbook("contract_audit", str(enc_pdf), password="pw")
    assert any("Parolalı" in f["title"] for f in res_enc["findings"])

    # 2. Academic integrity PDF (AI discourse markers + DOI + image-only page)
    acad_pdf = tmp_path / "academic.pdf"
    d2 = fitz.open()
    ap1 = d2.new_page(width=595, height=842)
    ap1.insert_textbox(
        fitz.Rect(45, 60, 545, 760),
        "Günümüzün hızla değişen dijital çağında bu çalışma kritik bir rol oynamaktadır.\n"
        "Sonuç olarak belirtmek gerekir ki bütüncül bir yaklaşım büyük önem taşımaktadır.\n"
        "Kaynak DOI: 10.1000/quantoria.2026.01",
        fontsize=11,
    )
    ap2 = d2.new_page(width=595, height=842)
    img_buf = BytesIO()
    Image.new("RGB", (200, 200), (240, 240, 240)).save(img_buf, format="PNG")
    ap2.insert_image(fitz.Rect(40, 40, 300, 300), stream=img_buf.getvalue())
    d2.save(str(acad_pdf))
    d2.close()

    res_acad = run_playbook("academic_integrity", str(acad_pdf))
    assert res_acad["metrics"]["ocr_needed_pages"] == 1
    assert "10.1000/quantoria.2026.01" in res_acad["metrics"]["dois"]
    assert res_acad["metrics"]["ai_score"] > 0

    # 3. Technical deliverable PDF (flat form + heavy image)
    tech_pdf = tmp_path / "tech.pdf"
    d3 = fitz.open()
    tp = d3.new_page(width=595, height=842)
    tp.insert_text((50, 80), "Ad Soyad: ______________")
    tp.insert_text((50, 115), "[ ] Onaylandı")
    arr = np.random.default_rng(11).integers(0, 256, (320, 320, 3), dtype=np.uint8)
    tbuf = BytesIO()
    Image.fromarray(arr, mode="RGB").save(tbuf, format="PNG")
    tp.insert_image(fitz.Rect(50, 160, 450, 480), stream=tbuf.getvalue())
    d3.save(str(tech_pdf))
    d3.close()

    res_tech = run_playbook("technical_deliverable", str(tech_pdf))
    assert res_tech["metrics"]["form_candidates"] >= 2
    assert res_tech["metrics"]["images_pct"] > 50.0


def test_command_palette_fuzzy_search_and_niche_switch(tmp_path: Path):
    from main import MainWindow
    from studio_shell_dialogs import CommandPaletteDialog, PlaybookDialog

    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    try:
        palette = CommandPaletteDialog(window, window)
        try:
            assert palette.filter_items("sikistir") >= 1
            assert palette.filter_items("hukuk") >= 1
            for row in range(palette.list_widget.count()):
                txt = palette.list_widget.item(row).text()
                if "[Uzmanlık Modu]" in txt and "Hukuk" in txt:
                    assert palette.trigger_row(row) is True
                    break
            else:
                raise AssertionError("Hukuk uzmanlık modu bulunamadı")
            app.processEvents()
            assert window.niche_profile == "legal"
            assert get_niche_profile("legal").label in window.home.niche_buttons["legal"].text()
        finally:
            palette.close()

        window.set_niche_profile("academic")
        app.processEvents()
        assert window.niche_profile == "academic"
        assert "yapay zeka izi" in window.home.subtitle_lbl.text().casefold()
        assert window.home.niche_buttons["academic"].property("active") == "true"

        sample_pdf = tmp_path / "pb_ui.pdf"
        with fitz.open() as doc:
            doc.new_page().insert_text((50, 80), "Deneme sözleşme fesih ve 12.000,00 TL bedel.")
            doc.save(str(sample_pdf))

        pb_dlg = PlaybookDialog(window, initial_key="contract_audit", source=str(sample_pdf), parent=window)
        try:
            assert pb_dlg.last_result is not None
            assert pb_dlg.findings_list.count() >= 1
            assert pb_dlg.export_btn.isEnabled()
        finally:
            pb_dlg.close()
    finally:
        window.close()
        window.deleteLater()
        app.processEvents()
