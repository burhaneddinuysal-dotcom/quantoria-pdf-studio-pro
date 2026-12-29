"""KOMUT 08 — Complex form support limits (XFA, PDF JavaScript, calculated fields)."""
from __future__ import annotations

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path

import fitz
from PySide6.QtWidgets import QApplication, QLabel

from advanced_pdf_tools import create_form_field, fill_form_fields, form_fields, inspect_form_capabilities
from document_audit import audit_document
from form_dialog import FillFormDialog
from help_content import ARTICLES
from help_english import ARTICLES_EN
from ui_document_tab import DocumentTab


def _app() -> QApplication:
    return QApplication.instance() or QApplication([])


def _cleanup_widget(widget) -> None:
    widget.close()
    widget.deleteLater()
    QApplication.processEvents()


def _make_xfa_only(path: Path) -> Path:
    with fitz.open() as d:
        p = d.new_page(width=595, height=842)
        p.insert_text((72, 100), "Please wait... Dynamic XFA placeholder", fontsize=13)
        xfa_xml = (
            b'<?xml version="1.0" encoding="UTF-8"?>'
            b'<xdp:xdp><template><subform name="form1"><field name="ad"/></subform></template></xdp:xdp>'
        )
        xfa_xref = d.get_new_xref()
        d.update_object(xfa_xref, "<< >>")
        d.update_stream(xfa_xref, xfa_xml)
        af_xref = d.get_new_xref()
        d.update_object(af_xref, f"<< /Fields [] /XFA {xfa_xref} 0 R >>")
        d.xref_set_key(d.pdf_catalog(), "AcroForm", f"{af_xref} 0 R")
        d.save(str(path))
    return path


def _make_xfa_hybrid(path: Path) -> Path:
    with fitz.open() as d:
        p = d.new_page(width=595, height=842)
        w = fitz.Widget()
        w.field_name = "ad_soyad"
        w.field_type = fitz.PDF_WIDGET_TYPE_TEXT
        w.rect = fitz.Rect(72, 100, 260, 128)
        w.field_value = "Eski Ad"
        p.add_widget(w)
        xfa_xref = d.get_new_xref()
        d.update_object(xfa_xref, "<< >>")
        d.update_stream(xfa_xref, b"<xdp:xdp><datasets><data><ad_soyad>Eski Ad</ad_soyad></data></datasets></xdp:xdp>")
        d.xref_set_key(d.pdf_catalog(), "AcroForm/XFA", f"{xfa_xref} 0 R")
        d.save(str(path))
    return path


def _make_calculated_js_pdf(path: Path) -> Path:
    with fitz.open() as d:
        p = d.new_page(width=595, height=842)
        p.insert_text((72, 60), "Hesaplamali Form", fontsize=14)
        for name, y, val in [("fiyat", 100, "50"), ("kdv", 140, "10"), ("toplam", 180, "60")]:
            w = fitz.Widget()
            w.field_name = name
            w.field_type = fitz.PDF_WIDGET_TYPE_TEXT
            w.rect = fitz.Rect(72, y, 220, y + 26)
            w.field_value = val
            if name == "toplam":
                w.script_calc = 'AFSimple_Calculate("SUM", new Array("fiyat", "kdv"));'
            if name == "fiyat":
                w.script_stroke = 'AFNumber_Keystroke(2, 0, 0, 0, "", true);'
            p.add_widget(w)
        oa_xref = d.get_new_xref()
        d.update_object(oa_xref, "<< /S /JavaScript /JS (app.alert('SECRET_JS_TOKEN');) >>")
        d.xref_set_key(d.pdf_catalog(), "OpenAction", f"{oa_xref} 0 R")
        d.save(str(path))
    # Add valid indirect /CO reference after widgets have finalized xrefs
    with fitz.open(str(path)) as d:
        toplam_xref = next(w.xref for w in d[0].widgets() if w.field_name == "toplam")
        d.xref_set_key(d.pdf_catalog(), "AcroForm/CO", f"[{toplam_xref} 0 R]")
        d.save(str(path), incremental=True, encryption=fitz.PDF_ENCRYPT_KEEP)
    return path


def test_dynamic_xfa_only_detected_and_boundary_shown(tmp_path: Path):
    _app()
    pdf = _make_xfa_only(tmp_path / "xfa_only.pdf")
    caps = inspect_form_capabilities(str(pdf))
    assert caps["has_xfa"] is True
    assert caps["xfa_only"] is True
    assert caps["xfa_hybrid"] is False
    assert caps["editable_field_count"] == 0
    assert "xfa_dynamic" in caps["unsupported_features"]

    rep = audit_document(str(pdf))
    assert "xfa_form" in {f.code for f in rep.findings}

    dlg = FillFormDialog(str(pdf))
    try:
        assert not dlg.limit_banner.isHidden()
        assert "XFA" in dlg.limit_banner_label.text()
        assert len(dlg.editors) == 0
        labels = [lbl.text() for lbl in dlg.findChildren(QLabel)]
        assert any("XFA" in txt for txt in labels)
    finally:
        _cleanup_widget(dlg)

    tab = DocumentTab(str(pdf))
    try:
        assert not tab.form_limit_bar.isHidden()
        assert "XFA" in tab.form_limit_bar_label.text()
    finally:
        _cleanup_widget(tab)


def test_hybrid_xfa_warns_without_modifying_xfa_stream(tmp_path: Path):
    _app()
    pdf = _make_xfa_hybrid(tmp_path / "xfa_hybrid.pdf")
    out = tmp_path / "xfa_hybrid_filled.pdf"

    caps = inspect_form_capabilities(str(pdf))
    assert caps["has_xfa"] is True
    assert caps["xfa_hybrid"] is True
    assert caps["xfa_only"] is False
    assert "xfa_hybrid" in caps["unsupported_features"]

    dlg = FillFormDialog(str(pdf))
    try:
        assert not dlg.limit_banner.isHidden()
        assert "XFA XML" in dlg.limit_banner_label.text()
        assert len(dlg.editors) == 1
    finally:
        _cleanup_widget(dlg)

    fld = form_fields(str(pdf))[0]
    fill_form_fields(str(pdf), str(out), [{**fld, "value": "Yeni Ad"}])
    with fitz.open(str(out)) as d:
        assert next(w.field_value for w in d[0].widgets()) == "Yeni Ad"
        xfa_kind, xfa_ref = d.xref_get_key(d.pdf_catalog(), "AcroForm/XFA")
        assert xfa_kind == "xref"
        xfa_stream = d.xref_stream(int(xfa_ref.split()[0]))
        assert b"<ad_soyad>Eski Ad</ad_soyad>" in xfa_stream


def test_calculated_and_js_form_detected_not_executed_and_flagged(tmp_path: Path):
    _app()
    pdf = _make_calculated_js_pdf(tmp_path / "calc_js.pdf")
    out = tmp_path / "calc_js_filled.pdf"

    caps = inspect_form_capabilities(str(pdf))
    assert caps["has_doc_js"] is True
    assert caps["has_calc_order"] is True
    assert "toplam" in caps["calculated_fields"]
    assert "fiyat" in caps["scripted_fields"]
    assert {"calculated_fields", "form_javascript", "document_javascript"} <= set(caps["unsupported_features"])
    assert "SECRET_JS_TOKEN" not in str(caps)

    # Filling fiyat and kdv does NOT execute AFSimple_Calculate on toplam
    flds = form_fields(str(pdf))
    updates = [
        {**next(f for f in flds if f["name"] == "fiyat"), "value": "100"},
        {**next(f for f in flds if f["name"] == "kdv"), "value": "20"},
    ]
    fill_form_fields(str(pdf), str(out), updates)
    after = {f["name"]: f["value"] for f in form_fields(str(out))}
    assert after == {"fiyat": "100", "kdv": "20", "toplam": "60"}

    # Audit flags JS/calculations without leaking script source
    rep = audit_document(str(pdf))
    js_finding = next(f for f in rep.findings if f.code == "pdf_javascript")
    assert js_finding.severity == "high"
    assert "SECRET_JS_TOKEN" not in str(rep)
    assert "AFSimple_Calculate" not in str(rep)

    dlg = FillFormDialog(str(pdf))
    try:
        assert not dlg.limit_banner.isHidden()
        assert "toplam" in dlg.limit_banner_label.text()
        assert "JavaScript" in dlg.limit_banner_label.text()
        toplam_ctrl = next(ctrl for fld, ctrl in dlg.editors if fld["name"] == "toplam")
        assert "çalıştırmaz" in toplam_ctrl.toolTip() or "does not execute" in toplam_ctrl.toolTip()
    finally:
        _cleanup_widget(dlg)

    tab = DocumentTab(str(pdf))
    try:
        assert not tab.form_limit_bar.isHidden()
        assert "JavaScript" in tab.form_limit_bar_label.text()
    finally:
        _cleanup_widget(tab)


def test_plain_static_form_has_no_false_positive_warnings(tmp_path: Path):
    _app()
    base = tmp_path / "base.pdf"
    with fitz.open() as d:
        d.new_page(width=595, height=842).insert_text((72, 60), "Basit Form")
        d.save(str(base))
    pdf = create_form_field(str(base), str(tmp_path / "simple.pdf"), 0, (72, 100, 260, 128), "ad", "text")

    caps = inspect_form_capabilities(str(pdf))
    assert caps["unsupported_features"] == []
    assert caps["has_xfa"] is False
    assert caps["has_doc_js"] is False
    assert caps["calculated_fields"] == []

    rep = audit_document(str(pdf))
    codes = {f.code for f in rep.findings}
    assert "xfa_form" not in codes
    assert "pdf_javascript" not in codes

    dlg = FillFormDialog(str(pdf))
    try:
        assert dlg.limit_banner.isHidden()
    finally:
        _cleanup_widget(dlg)

    tab = DocumentTab(str(pdf))
    try:
        assert tab.form_limit_bar.isHidden()
    finally:
        _cleanup_widget(tab)


def test_help_center_documents_xfa_js_and_calculation_limits():
    tr_limits = next(a for a in ARTICLES if a.key == "limits").body
    en_limits = ARTICLES_EN["limits"][1]
    assert "XFA" in tr_limits and "JavaScript" in tr_limits and "hesaplama" in tr_limits
    assert "XFA" in en_limits and "JavaScript" in en_limits and "calculations" in en_limits
