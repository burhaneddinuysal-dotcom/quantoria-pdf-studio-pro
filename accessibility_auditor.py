"""PDF/UA (ISO 14289-1) accessibility auditor and safe non-destructive remediator."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import fitz

from pro_tools import _document, _write


@dataclass
class AccessibilityCheck:
    key: str
    title: str
    status: str  # "pass" | "warn" | "fail"
    detail: str
    page: int | None = None


@dataclass
class AccessibilityReport:
    path: str
    score: int
    grade: str
    passed: int
    warnings: int
    failed: int
    checks: list[AccessibilityCheck] = field(default_factory=list)
    summary: str = ""
    limitations: str = (
        "Not: Karmaşık çok sütunlu eski PDF'lerin tam yapısal etiket ağacı yeniden inşası "
        "kaynak belge düzenleyicisinden yeniden dışa aktarma gerektirebilir. Güvenli iyileştirme "
        "yalnızca üstveri, dil etiketi, başlık görünümü, yer imleri ve eksik form ipuçlarını günceller."
    )


def _grade_for_score(score: int) -> str:
    if score >= 85:
        return "A"
    if score >= 70:
        return "B"
    if score >= 50:
        return "C"
    return "D"


def audit_pdf_accessibility(source: str, password: str | None = None) -> AccessibilityReport:
    """Audit a PDF against 8 core ISO 14289-1 / WCAG accessibility criteria."""
    doc = _document(source, password)
    try:
        checks: list[AccessibilityCheck] = []
        earned = 0.0
        cat = doc.pdf_catalog()
        meta = doc.metadata or {}
        total_pages = len(doc)

        # 1. Title metadata (15)
        title_val = str(meta.get("title") or "").strip()
        if title_val:
            checks.append(AccessibilityCheck("title", "Belge başlığı (Title)", "pass", f"Tanımlı: {title_val[:60]}"))
            earned += 15
        else:
            checks.append(AccessibilityCheck("title", "Belge başlığı (Title)", "fail", "Belge başlık üstverisi boş."))

        # 2. Catalog /Lang (15)
        lang_type, lang_val = doc.xref_get_key(cat, "Lang")
        clean_lang = str(lang_val or "").strip("() ").strip() if lang_type != "null" else ""
        if clean_lang:
            checks.append(AccessibilityCheck("language", "Belge dili (/Lang)", "pass", f"Dil etiketi: {clean_lang}"))
            earned += 15
        else:
            checks.append(AccessibilityCheck("language", "Belge dili (/Lang)", "fail", "Katalog /Lang dil etiketi eksik."))

        # 3. ViewerPreferences/DisplayDocTitle (10)
        vp_type, vp_val = doc.xref_get_key(cat, "ViewerPreferences/DisplayDocTitle")
        if vp_type == "bool" and str(vp_val).lower() == "true":
            checks.append(AccessibilityCheck("display_doc_title", "Pencere başlığı (DisplayDocTitle)", "pass", "Etkin"))
            earned += 10
        else:
            checks.append(AccessibilityCheck(
                "display_doc_title",
                "Pencere başlığı (DisplayDocTitle)",
                "warn",
                "Okuyucu başlık çubuğunda dosya adı yerine belge başlığı gösterimi kapalı.",
            ))

        # 4. Tagged PDF / StructTreeRoot (20)
        st_type, _ = doc.xref_get_key(cat, "StructTreeRoot")
        mk_type, mk_val = doc.xref_get_key(cat, "MarkInfo/Marked")
        has_struct = st_type != "null"
        is_marked = mk_type == "bool" and str(mk_val).lower() == "true"
        if has_struct and is_marked:
            checks.append(AccessibilityCheck("tagged_pdf", "Etiketli PDF (StructTreeRoot)", "pass", "Etiket ağacı ve Marked bayrağı mevcut."))
            earned += 20
        elif has_struct:
            checks.append(AccessibilityCheck("tagged_pdf", "Etiketli PDF (StructTreeRoot)", "warn", "StructTreeRoot mevcut ancak MarkInfo/Marked etkin değil."))
            earned += 10
        else:
            checks.append(AccessibilityCheck("tagged_pdf", "Etiketli PDF (StructTreeRoot)", "fail", "Belge etiketlenmemiş (ekran okuyucu okuma sırası zayıf)."))

        # 5. Bookmarks / TOC (10)
        toc = doc.get_toc()
        if total_pages <= 1:
            checks.append(AccessibilityCheck("bookmarks", "Yer imleri (Gezinme)", "pass", "Tek sayfalık belgede zorunlu değil."))
            earned += 10
        elif toc:
            checks.append(AccessibilityCheck("bookmarks", "Yer imleri (Gezinme)", "pass", f"{len(toc)} yer imi tanımlı."))
            earned += 10
        else:
            checks.append(AccessibilityCheck("bookmarks", "Yer imleri (Gezinme)", "warn", "Çok sayfalı belgede yer imi/içindekiler bulunamadı."))

        # 6. Extractable text layer (15)
        text_pages = 0
        first_empty: int | None = None
        image_pages = 0
        for i in range(total_pages):
            page = doc[i]
            if (page.get_text("text") or "").strip():
                text_pages += 1
            elif first_empty is None:
                first_empty = i + 1
            if page.get_images(full=False):
                image_pages += 1
        ratio = (text_pages / total_pages) if total_pages else 1.0
        if text_pages == total_pages:
            checks.append(AccessibilityCheck("text_layer", "Aranabilir metin katmanı", "pass", f"{text_pages}/{total_pages} sayfada metin mevcut."))
            earned += 15
        elif text_pages > 0:
            checks.append(AccessibilityCheck(
                "text_layer",
                "Aranabilir metin katmanı",
                "warn",
                f"{total_pages - text_pages} sayfada metin katmanı yok (OCR önerilir).",
                page=first_empty,
            ))
            earned += 15 * ratio
        else:
            checks.append(AccessibilityCheck(
                "text_layer",
                "Aranabilir metin katmanı",
                "fail",
                "Hiçbir sayfada metin katmanı yok; taranmış PDF (OCR gerekli).",
                page=1,
            ))

        # 7. Image Alt text check (10)
        if image_pages == 0:
            checks.append(AccessibilityCheck("image_alt_text", "Görsel alternatif metin (/Alt)", "pass", "Belgede görsel yok."))
            earned += 10
        else:
            has_alt = False
            if has_struct:
                try:
                    for xref in range(1, doc.xref_length()):
                        t_alt, _ = doc.xref_get_key(xref, "Alt")
                        if t_alt != "null":
                            has_alt = True
                            break
                except Exception:
                    pass
            if has_alt:
                checks.append(AccessibilityCheck("image_alt_text", "Görsel alternatif metin (/Alt)", "pass", "Etiket ağacında /Alt açıklaması bulundu."))
                earned += 10
            else:
                checks.append(AccessibilityCheck(
                    "image_alt_text",
                    "Görsel alternatif metin (/Alt)",
                    "warn",
                    f"{image_pages} sayfada görsel var; /Alt açıklaması doğrulanamadı.",
                ))

        # 8. Form widget tooltips /TU (5)
        total_widgets = 0
        missing_tu = 0
        first_tu_page: int | None = None
        for i in range(total_pages):
            for w in (doc[i].widgets() or ()):
                total_widgets += 1
                if not str(getattr(w, "field_label", "") or "").strip():
                    missing_tu += 1
                    if first_tu_page is None:
                        first_tu_page = i + 1
        if total_widgets == 0:
            checks.append(AccessibilityCheck("form_tooltips", "Form alanı ipuçları (/TU)", "pass", "Etkileşimli form alanı yok."))
            earned += 5
        elif missing_tu == 0:
            checks.append(AccessibilityCheck("form_tooltips", "Form alanı ipuçları (/TU)", "pass", f"{total_widgets} form alanının tümünde ipucu mevcut."))
            earned += 5
        else:
            checks.append(AccessibilityCheck(
                "form_tooltips",
                "Form alanı ipuçları (/TU)",
                "warn",
                f"{missing_tu}/{total_widgets} form alanında ekran okuyucu ipucu (/TU) eksik.",
                page=first_tu_page,
            ))

        score = max(0, min(100, int(round(earned))))
        passed = sum(1 for c in checks if c.status == "pass")
        warnings = sum(1 for c in checks if c.status == "warn")
        failed = sum(1 for c in checks if c.status == "fail")
        grade = _grade_for_score(score)
        summary = f"PDF/UA Puanı: {score}/100 ({grade}) • {passed} geçti, {warnings} uyarı, {failed} hata"
        return AccessibilityReport(
            path=str(source),
            score=score,
            grade=grade,
            passed=passed,
            warnings=warnings,
            failed=failed,
            checks=checks,
            summary=summary,
        )
    finally:
        doc.close()


def remediate_pdf_accessibility(
    source: str,
    output: str,
    *,
    title: str | None = None,
    lang: str = "tr-TR",
    display_doc_title: bool = True,
    auto_bookmarks: bool = True,
    fix_form_tooltips: bool = True,
    password: str | None = None,
) -> dict:
    """Apply safe, non-destructive accessibility metadata and navigation fixes to a PDF copy."""
    before = audit_pdf_accessibility(source, password)
    actions: list[str] = []
    out_path = Path(output)

    doc = _document(source, password)
    try:
        cat = doc.pdf_catalog()
        meta = dict(doc.metadata or {})
        clean_title = (title if title is not None else meta.get("title") or "").strip()
        if not clean_title:
            clean_title = Path(source).stem.replace("_", " ").replace("-", " ").strip()
        if clean_title and clean_title != str(meta.get("title") or "").strip():
            meta["title"] = clean_title
            doc.set_metadata(meta)
            actions.append(f"Başlık eklendi: {clean_title}")

        clean_lang = (lang or "tr-TR").strip()
        if clean_lang:
            doc.xref_set_key(cat, "Lang", f"({clean_lang})")
            actions.append(f"Dil etiketi ayarlandı: {clean_lang}")

        if display_doc_title:
            doc.xref_set_key(cat, "ViewerPreferences/DisplayDocTitle", "true")
            actions.append("DisplayDocTitle etkinleştirildi")

        if fix_form_tooltips:
            fixed_tu = 0
            for page in doc:
                for w in (page.widgets() or ()):
                    if not str(getattr(w, "field_label", "") or "").strip():
                        label = str(getattr(w, "field_name", "") or "Alan").replace("_", " ").strip()
                        w.field_label = label
                        w.update()
                        fixed_tu += 1
            if fixed_tu:
                actions.append(f"{fixed_tu} form alanına /TU ipucu eklendi")

        if auto_bookmarks and not doc.get_toc() and len(doc) >= 2:
            try:
                from content_editor import auto_generate_bookmarks
                tmp_bm = out_path.with_name(f".quantoria-acc-bm-{out_path.name}")
                _write(doc, source, str(out_path))
                try:
                    auto_generate_bookmarks(str(out_path), str(tmp_bm), password=password)
                    with fitz.open(str(tmp_bm)) as chk:
                        if chk.get_toc():
                            tmp_bm.replace(out_path)
                            actions.append("Başlıklardan otomatik yer imleri oluşturuldu")
                finally:
                    tmp_bm.unlink(missing_ok=True)
                after = audit_pdf_accessibility(str(out_path), password)
                return {
                    "output": out_path,
                    "before_score": before.score,
                    "after_score": after.score,
                    "actions": actions,
                }
            except Exception:
                pass

        _write(doc, source, str(out_path))
    finally:
        doc.close()

    after = audit_pdf_accessibility(str(out_path), password)
    return {
        "output": out_path,
        "before_score": before.score,
        "after_score": after.score,
        "actions": actions,
    }
