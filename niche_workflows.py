"""Offline niche studio profiles, 1-click Playbook workflows, and privacy-safe report export."""
from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import tempfile

import fitz


@dataclass(frozen=True)
class NicheProfile:
    key: str
    label: str
    badge: str
    accent: str
    subtitle: str
    playbooks: tuple[str, ...]
    home_tools: tuple[tuple[str, str, str], ...]


@dataclass(frozen=True)
class PlaybookSpec:
    key: str
    title: str
    description: str
    niche: str
    button_label: str


PLAYBOOKS: dict[str, PlaybookSpec] = {
    "contract_audit": PlaybookSpec(
        key="contract_audit",
        title="Sözleşme Risk & Gizlilik Denetimi",
        description="Cezai şart/fesih riskleri, kişisel veri adayları, PAdES imza ve PDF/A uyumluluğunu tek adımda tarar.",
        niche="legal",
        button_label="Sözleşmeyi Denetle",
    ),
    "kvkk_cleanroom": PlaybookSpec(
        key="kvkk_cleanroom",
        title="KVKK Uyumlu Paylaşım Hazırlığı",
        description="TCKN, IBAN, e-posta, gömülü ek, yorum ve üstveri sızıntılarını paylaşım öncesi envanterler.",
        niche="legal",
        button_label="KVKK Taraması Yap",
    ),
    "academic_integrity": PlaybookSpec(
        key="academic_integrity",
        title="Akademik Orijinallik, AI İzi & Kaynak Denetimi",
        description="5 katmanlı yapay zeka izi, DOI kaynak tespiti ve OCR gerektiren taranmış sayfaları inceler.",
        niche="academic",
        button_label="Akademik Denetle",
    ),
    "technical_deliverable": PlaybookSpec(
        key="technical_deliverable",
        title="Teknik Çizim & Teslim Paketi Kontrolü",
        description="Dosya alan dağılımı, algılanabilir form alanları, düşük DPI görseller ve Preflight hatalarını ölçer.",
        niche="technical",
        button_label="Teslimatı Kontrol Et",
    ),
}


NICHE_PROFILES: dict[str, NicheProfile] = {
    "general": NicheProfile(
        key="general",
        label="Genel Stüdyo",
        badge="GENEL STÜDYO",
        accent="#4f46e5",
        subtitle="Belgelerinizi tek çalışma alanında açın, düzenleyin, sıkıştırın, imzalayın ve denetleyin. Tüm işlemler yerel cihazınızda yapılır.",
        playbooks=("contract_audit", "kvkk_cleanroom"),
        home_tools=(
            ("Görsel Sayfa Organizatörü", "Sürükle-bırak sırala • döndür • çoğalt • ekle", "organize_pages_dialog"),
            ("PDF Sıkıştır", "Görselleri optimize edip dosya boyutunu küçült", "compress_pdf_dialog"),
            ("Paylaşıma Hazırla", "Tek tıkla PII karart • üstveri/ek temizle • düzleştir", "sanitize_document_dialog"),
            ("Akıllı Blok Düzenleyici", "Paragrafları otomatik arka plan eşleştirerek düzenle", "edit_text_block"),
            ("AI Belge Asistanı", "Çevrimdışı özet • soru-cevap • sözleşme risk radarı", "ai_assistant_dialog"),
            ("Görsel Karşılaştır", "İki PDF sürümünü piksel fark haritasıyla kıyasla", "compare_two"),
        ),
    ),
    "legal": NicheProfile(
        key="legal",
        label="Hukuk & KVKK",
        badge="HUKUK & KVKK",
        accent="#2563eb",
        subtitle="Sözleşme risk radarı, görsel sürüm farkı, KVKK/PII kalıcı karartma, Bates numaralandırma ve PAdES/LTV imza stüdyosu.",
        playbooks=("contract_audit", "kvkk_cleanroom"),
        home_tools=(
            ("Paylaşıma Hazırla", "KVKK/PII karartma, ek ve üstveri temizliğini tek adımda yap", "sanitize_document_dialog"),
            ("Görsel Karşılaştır", "Sözleşme sürümleri arasındaki her piksel ve satır farkını bul", "compare_two"),
            ("AI Belge Asistanı", "Cezai şart, fesih, vade ve riskli maddeleri anında çıkar", "ai_assistant_dialog"),
            ("Sertifikalar ve İmza", "Görünür PAdES-B/T imza, DocMDP ve çevrimdışı LTV/DSS raporu", "show_certificates"),
            ("Bates ve Üst/Altbilgi", "Dava ve arşiv dosyalarına ardışık Bates numarası bas", "bates_headers_dialog"),
            ("Preflight ve PDF/A", "Resmi kurum arşivleri için font/DPI denetimi ve PDF/A-2b çıktısı", "preflight_pdfa_dialog"),
        ),
    ),
    "academic": NicheProfile(
        key="academic",
        label="Akademik & AI",
        badge="AKADEMİK & AI",
        accent="#7c3aed",
        subtitle="5 katmanlı yapay zeka izi denetçisi, Türkçe/İngilizce OCR, atıf filtreli sesli okuma, DOI kontrolü ve çevrimdışı özet.",
        playbooks=("academic_integrity", "contract_audit"),
        home_tools=(
            ("Yapay Zeka İzi", "5 katmanlı LLM izi, Markdown sızıntısı ve stilometri analizi", "ai_trace_dialog"),
            ("AI Belge Asistanı", "Çevrimdışı özet, anahtar kavramlar ve kaynak-odaklı soru-cevap", "ai_assistant_dialog"),
            ("Tarama ve OCR", "Taranmış makale ve kitaplara yerel Türkçe/İngilizce OCR ekle", "ocr_document"),
            ("Akıllı Blok Düzenleyici", "Paragrafları otomatik arka plan eşleştirerek düzenle", "edit_text_block"),
            ("Kalıcı PDF Dizini", "Akademik arşivinizi yerel SQLite FTS5 ile indeksleyip arayın", "show_catalog"),
            ("Görsel Karşılaştır", "Hakem düzeltmeleri ve taslak sürümlerini yan yana kıyasla", "compare_two"),
        ),
    ),
    "technical": NicheProfile(
        key="technical",
        label="Teknik & Form",
        badge="TEKNİK & FORM",
        accent="#0d9488",
        subtitle="2D alan ve çevre ölçümü, önizlemeli otomatik form algılama, Space Audit görsel sıkıştırma ve sayfa mühendisliği.",
        playbooks=("technical_deliverable", "kvkk_cleanroom"),
        home_tools=(
            ("2D Alan ve Çevre Ölçümü", "Kat planı ve teknik çizimlerde ölçekli çokgen alanı/çevresi ölç", "area_measure_dialog"),
            ("Otomatik Form Algıla", "Düz PDF formlarını önizlemeli etkileşimli PDF form alanlarına çevir", "auto_detect_forms_dialog"),
            ("PDF Sıkıştır", "Space Audit alan denetimi ve DPI tabanlı görsel sıkıştırma", "compress_pdf_dialog"),
            ("Görsel Sayfa Organizatörü", "Pafta ve sayfa sıralamasını sürükle-bırak yönet", "organize_pages_dialog"),
            ("Sayfa Mühendisliği", "Kırpma, A4/Letter boyutlandırma, N-Up ve kitapçık dizilimi", "page_engineering_dialog"),
            ("Vektör Şekil ve Çizim", "Plan ve teknik PDF üzerine dikdörtgen, ok, çizgi ve kalem ekle", "add_vector_shape"),
        ),
    ),
}


def get_niche_profile(key: str | None) -> NicheProfile:
    if key and key in NICHE_PROFILES:
        return NICHE_PROFILES[key]
    return NICHE_PROFILES["general"]


def _fmt_bytes(n: int) -> str:
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024:.1f} KB"
    return f"{n / (1024 * 1024):.2f} MB"


def _pii_breakdown_text(by_category: dict[str, int]) -> str:
    labels = {
        "tckn": "TCKN",
        "iban": "IBAN",
        "email": "E-posta",
        "phone": "Telefon",
        "card": "Kart",
    }
    parts = [f"{labels.get(k, k)}: {v}" for k, v in by_category.items() if v > 0]
    return ", ".join(parts) if parts else "Yok"


def run_playbook(playbook_key: str, source: str, password: str | None = None) -> dict:
    """Execute a curated multi-engine offline Playbook on a PDF and return structured KPIs & actions."""
    if playbook_key not in PLAYBOOKS:
        raise ValueError(f"Bilinmeyen iş akışı: {playbook_key}")
    src = Path(source).expanduser().resolve()
    if not src.is_file():
        raise FileNotFoundError("Analiz edilecek PDF dosyası bulunamadı.")

    spec = PLAYBOOKS[playbook_key]

    if playbook_key == "contract_audit":
        from ai_assistant import analyze_contract_risks, summarize_document_offline
        from certificate_tools import verify_signatures
        from enterprise_tools import preview_pii_matches, run_preflight

        risks = analyze_contract_risks(str(src), password=password)
        try:
            summary = summarize_document_offline(str(src), password=password)
        except ValueError:
            summary = {"pages": risks["pages"], "amounts": [], "dates": [], "summary": []}
        pii = preview_pii_matches(str(src), password=password, validate_checksums=True)
        preflight = run_preflight(str(src), password=password)

        sig_count = 0
        sig_note = "İmzasız"
        sig_encrypted = bool(preflight.get("encrypted") or password)
        if sig_encrypted:
            sig_note = "Parolalı (atlandı)"
        else:
            try:
                sigs = verify_signatures(str(src))
                sig_count = len(sigs)
                if sig_count:
                    intact_n = sum(1 for s in sigs if s.intact and s.valid)
                    ltv_n = sum(1 for s in sigs if s.ltv_dss_present)
                    sig_note = f"{intact_n}/{sig_count} bütün (LTV: {ltv_n})"
            except Exception as exc:
                msg = str(exc).casefold()
                if "parola" in msg or "encrypt" in msg:
                    sig_encrypted = True
                    sig_note = "Parolalı (atlandı)"
                else:
                    sig_note = "Denetlenemedi"

        findings: list[dict] = []
        for rf in risks["findings"][:8]:
            findings.append({
                "severity": rf["severity"],
                "title": f"Sayfa {rf['page']} • {rf['category']}",
                "detail": rf["excerpt"],
            })
        if pii["total"] > 0:
            findings.append({
                "severity": "high",
                "title": f"Paylaşım Öncesi {pii['total']} Kişisel Veri Adayı",
                "detail": f"Kategori dağılımı (ham değer gizlendi): {_pii_breakdown_text(pii['by_category'])}.",
            })
        if sig_encrypted:
            findings.append({
                "severity": "info",
                "title": "Parolalı PDF — İmza Denetimi Atlandı",
                "detail": "Kriptografik imza doğrulaması için belgenin parolasız bir kopyası gerekir.",
            })
        elif sig_count == 0:
            findings.append({
                "severity": "medium",
                "title": "Dijital İmza Bulunamadı",
                "detail": "Sözleşme üzerinde PAdES-B/T kriptografik imza yok.",
            })
        if preflight["issues"]:
            findings.append({
                "severity": "low",
                "title": f"Preflight / Arşiv Uyarısı ({len(preflight['issues'])})",
                "detail": " • ".join(preflight["issues"][:3]),
            })
        if summary["amounts"] or summary["dates"]:
            findings.append({
                "severity": "info",
                "title": "Tespit Edilen Finansal Tutar / Tarih",
                "detail": (
                    f"Tutarlar: {', '.join(summary['amounts'][:4]) or 'Yok'}  |  "
                    f"Tarihler: {', '.join(summary['dates'][:4]) or 'Yok'}"
                ),
            })

        total_risk = min(100, int(risks["risk_score"] * 0.7 + min(30, pii["total"] * 6)))
        verdict = (
            "Yüksek Risk — Paylaşım / İmza Öncesi İnceleme Gerekli" if total_risk >= 55
            else ("Orta Risk — Dikkat Edilecek Maddeler Var" if total_risk >= 25
                  else "Düşük Risk — Temiz Sözleşme Profili")
        )
        return {
            "key": playbook_key,
            "title": spec.title,
            "niche": spec.niche,
            "file": src.name,
            "score_label": "Sözleşme Risk Skoru",
            "score_value": f"{total_risk} / 100",
            "verdict": verdict,
            "kpis": [
                {"label": "Risk Maddesi", "value": str(len(risks["findings"]))},
                {"label": "PII Adayı", "value": str(pii["total"])},
                {"label": "Dijital İmza", "value": sig_note},
                {"label": "PDF/A Hazırlığı", "value": "Hazır" if preflight["pdfa_ready"] else "Düzenleme Gerekli"},
            ],
            "findings": findings,
            "recommended_actions": [
                {"label": "Paylaşıma Hazırla (PII Karart)", "method": "sanitize_document_dialog", "args": ()},
                {"label": "Sürüm Karşılaştır (Diff)", "method": "compare_two", "args": ()},
                {"label": "PAdES İmza / LTV", "method": "show_certificates", "args": ()},
                {"label": "AI Asistan (Soru-Cevap)", "method": "ai_assistant_dialog", "args": ()},
            ],
            "metrics": {
                "risk_score": total_risk,
                "risk_counts": risks["counts"],
                "pii_counts": pii["by_category"],
                "signature_count": sig_count,
                "pdfa_ready": preflight["pdfa_ready"],
            },
        }

    if playbook_key == "kvkk_cleanroom":
        from annotation_manager import list_annotations, list_attachments
        from enterprise_tools import preview_pii_matches
        from pro_tools import _document

        pii = preview_pii_matches(str(src), password=password, validate_checksums=True)
        attachments = list_attachments(str(src), password=password)
        annotations = list_annotations(str(src), password=password)
        meta_keys = []
        has_xmp = False
        doc = _document(str(src), password)
        try:
            meta_keys = [k for k, v in (doc.metadata or {}).items() if str(v or "").strip()]
            try:
                has_xmp = bool(doc.get_xml_metadata())
            except Exception:
                has_xmp = False
        finally:
            doc.close()

        exposure = min(
            100,
            pii["total"] * 18 + len(attachments) * 15 + len(annotations) * 6 + len(meta_keys) * 5 + (10 if has_xmp else 0),
        )
        findings = []
        if pii["total"] > 0:
            findings.append({
                "severity": "high",
                "title": f"{pii['total']} Doğrulanmış Kişisel Veri (PII) Tespit Edildi",
                "detail": f"Kategoriler (ham veri saklanmaz): {_pii_breakdown_text(pii['by_category'])}.",
            })
        if attachments:
            findings.append({
                "severity": "medium",
                "title": f"{len(attachments)} Gömülü Ek Dosya",
                "detail": f"Ek adları: {', '.join(a['name'] for a in attachments[:5])}.",
            })
        if annotations:
            findings.append({
                "severity": "medium",
                "title": f"{len(annotations)} Yorum / Açıklama",
                "detail": "İnceleme notları dış paylaşımda kurum içi yorumları sızdırabilir.",
            })
        if meta_keys or has_xmp:
            findings.append({
                "severity": "low",
                "title": f"Üstveri ve XMP Kayıtları ({len(meta_keys)} alan)",
                "detail": f"Alanlar: {', '.join(meta_keys[:6]) or 'XMP paketi'}.",
            })
        if not findings:
            findings.append({
                "severity": "info",
                "title": "Temiz KVKK Profili",
                "detail": "Doğrulanmış PII, gömülü ek veya riskli üstveri kaydı bulunamadı.",
            })

        verdict = (
            "Kritik — Dış Paylaşım Öncesi Temizlik Şart" if exposure >= 55
            else ("Dikkat — Sızıntı Riski Taşıyan Öğeler Var" if exposure >= 20
                  else "Temiz — Paylaşım İçin Uygun Görünüyor")
        )
        return {
            "key": playbook_key,
            "title": spec.title,
            "niche": spec.niche,
            "file": src.name,
            "score_label": "KVKK Maruziyet Skoru",
            "score_value": f"{exposure} / 100",
            "verdict": verdict,
            "kpis": [
                {"label": "Kişisel Veri (PII)", "value": str(pii["total"])},
                {"label": "Gömülü Ek", "value": str(len(attachments))},
                {"label": "Yorum / Not", "value": str(len(annotations))},
                {"label": "Üstveri Alanı", "value": str(len(meta_keys))},
            ],
            "findings": findings,
            "recommended_actions": [
                {"label": "Tek Tıkla Paylaşıma Hazırla", "method": "sanitize_document_dialog", "args": ()},
                {"label": "Akıllı PII Karartma", "method": "auto_redact_pii_dialog", "args": ()},
                {"label": "Belge Otopsisi", "method": "audit_active", "args": ()},
                {"label": "Üstveriyi Temizle", "method": "clear_metadata", "args": ()},
            ],
            "metrics": {
                "exposure_score": exposure,
                "pii_counts": pii["by_category"],
                "attachments_count": len(attachments),
                "annotations_count": len(annotations),
                "metadata_fields": len(meta_keys),
            },
        }

    if playbook_key == "academic_integrity":
        from ai_detector import analyze_ai_traces
        from pro_tools import _document
        from smart_tools import find_dois

        ai_res = analyze_ai_traces(str(src), password=password)
        doc = _document(str(src), password)
        ocr_needed = 0
        all_text_parts: list[str] = []
        total_pages = len(doc)
        try:
            for page in doc:
                txt = page.get_text("text")
                all_text_parts.append(txt)
                if len(txt.strip()) < 15 and len(page.get_images()) > 0:
                    ocr_needed += 1
        finally:
            doc.close()

        dois = find_dois("\n".join(all_text_parts))[:15]
        findings = []
        for sig in ai_res["signals"][:6]:
            findings.append({
                "severity": sig["severity"],
                "title": sig["title"],
                "detail": sig["detail"],
            })
        if ocr_needed > 0:
            findings.append({
                "severity": "medium",
                "title": f"{ocr_needed} Taranmış Sayfada Metin Katmanı Eksik",
                "detail": "Tarama ve OCR çalıştırılmadan arama ve tam AI/atıf analizi eksik kalabilir.",
            })
        if dois:
            findings.append({
                "severity": "info",
                "title": f"{len(dois)} Adet DOI Kaynağı Bulundu",
                "detail": ", ".join(dois[:6]),
            })
        else:
            findings.append({
                "severity": "info",
                "title": "DOI Bağlantısı Bulunamadı",
                "detail": "Belge metninde standart '10.xxxx/...' biçiminde DOI tespit edilmedi.",
            })

        return {
            "key": playbook_key,
            "title": spec.title,
            "niche": spec.niche,
            "file": src.name,
            "score_label": "AI İzi Genel Skoru",
            "score_value": f"{ai_res['overall_score']} / 100",
            "verdict": ai_res["verdict"],
            "kpis": [
                {"label": "AI İz Skoru", "value": f"{ai_res['overall_score']}/100"},
                {"label": "DOI / Kaynak", "value": str(len(dois))},
                {"label": "OCR Gereken Sayfa", "value": str(ocr_needed)},
                {"label": "Toplam Sayfa", "value": str(total_pages)},
            ],
            "findings": findings,
            "recommended_actions": [
                {"label": "Yapay Zeka İzi Denetçisi", "method": "ai_trace_dialog", "args": ()},
                {"label": "Tarama ve OCR", "method": "ocr_document", "args": ()},
                {"label": "AI Belge Özeti", "method": "ai_assistant_dialog", "args": ()},
                {"label": "Yüksek Sesle Oku", "method": "read_aloud", "args": (True,)},
            ],
            "metrics": {
                "ai_score": ai_res["overall_score"],
                "dois": dois,
                "ocr_needed_pages": ocr_needed,
                "pages": total_pages,
            },
        }

    # technical_deliverable
    from enterprise_tools import run_preflight
    from form_engine import detect_form_field_candidates
    from pdf_compressor import analyze_pdf_size

    size_info = analyze_pdf_size(str(src), password=password)
    preflight = run_preflight(str(src), password=password)
    candidates = detect_form_field_candidates(str(src), password=password)
    img_pct = round((size_info["images_bytes"] / max(1, size_info["total_bytes"])) * 100.0, 1)

    readiness = max(
        0,
        100 - len(preflight["issues"]) * 18 - (12 if img_pct > 75.0 else 0) - (8 if len(candidates) > 0 else 0),
    )
    findings = []
    if img_pct > 55.0:
        findings.append({
            "severity": "medium",
            "title": f"Yüksek Görsel Ağırlığı (%{img_pct} · {_fmt_bytes(size_info['images_bytes'])})",
            "detail": f"{size_info['image_count']} görsel toplam dosya boyutunun %{img_pct}'ini oluşturuyor; sıkıştırma önerilir.",
        })
    if candidates:
        findings.append({
            "severity": "info",
            "title": f"{len(candidates)} Adet Algılanabilir Form Alanı Adayı",
            "detail": "Düz çizgi/kutu alanları Otomatik Form Algılama ile etkileşimli PDF formuna dönüştürülebilir.",
        })
    for issue in preflight["issues"]:
        findings.append({
            "severity": "medium",
            "title": "Preflight Teslim Uyarısı",
            "detail": issue,
        })
    if not findings:
        findings.append({
            "severity": "info",
            "title": "Teslimata Hazır Teknik PDF",
            "detail": "Font gömme, sayfa boyutları ve çözünürlük dengeli görünüyor.",
        })

    verdict = (
        "Teslimata Hazır" if readiness >= 80
        else ("İyileştirme Önerilir (Sıkıştırma / Preflight)" if readiness >= 50
              else "Müdahale Gerekli — Çoklu Preflight Uyarısı")
    )
    return {
        "key": playbook_key,
        "title": spec.title,
        "niche": spec.niche,
        "file": src.name,
        "score_label": "Teslimat Hazırlık Skoru",
        "score_value": f"{readiness} / 100",
        "verdict": verdict,
        "kpis": [
            {"label": "Dosya Boyutu", "value": _fmt_bytes(size_info["total_bytes"])},
            {"label": "Görsel Payı", "value": f"%{img_pct}"},
            {"label": "Form Alanı Adayı", "value": str(len(candidates))},
            {"label": "Preflight Uyarıları", "value": str(len(preflight["issues"]))},
        ],
        "findings": findings,
        "recommended_actions": [
            {"label": "PDF Sıkıştır (Space Audit)", "method": "compress_pdf_dialog", "args": ()},
            {"label": "Otomatik Form Algıla", "method": "auto_detect_forms_dialog", "args": ()},
            {"label": "2D Alan / Çevre Ölç", "method": "area_measure_dialog", "args": ()},
            {"label": "Preflight & PDF/A-2b", "method": "preflight_pdfa_dialog", "args": ()},
        ],
        "metrics": {
            "readiness_score": readiness,
            "total_bytes": size_info["total_bytes"],
            "images_pct": img_pct,
            "form_candidates": len(candidates),
            "preflight_issues": len(preflight["issues"]),
        },
    }


def export_playbook_report(result: dict, output_path: str, fmt: str = "md") -> Path:
    """Atomically export a privacy-safe Playbook report to Markdown (.md) or JSON (.json)."""
    fmt = fmt.lower().strip()
    if fmt not in {"md", "json"}:
        raise ValueError("Rapor biçimi 'md' veya 'json' olmalıdır.")
    target = Path(output_path).expanduser().resolve()
    if not target.parent.is_dir():
        raise FileNotFoundError("Hedef klasör bulunamadı.")

    if fmt == "json":
        content = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    else:
        lines = [
            f"# {result.get('title', 'Playbook Raporu')} — {result.get('file', '')}",
            "",
            f"- **{result.get('score_label', 'Skor')}:** {result.get('score_value', '-')}",
            f"- **Değerlendirme:** {result.get('verdict', '')}",
            "",
            "## Özet Göstergeler (KPI)",
        ]
        for kpi in result.get("kpis", []):
            lines.append(f"- **{kpi['label']}:** {kpi['value']}")
        lines.extend(["", "## Bulgular"])
        for item in result.get("findings", []):
            sev = str(item.get("severity", "info")).upper()
            lines.append(f"- **[{sev}] {item.get('title', '')}:** {item.get('detail', '')}")
        content = "\n".join(lines) + "\n"

    tmp: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            prefix=".quantoria-playbook-",
            dir=target.parent,
            delete=False,
        ) as handle:
            tmp = Path(handle.name)
            handle.write(content)
        os.replace(tmp, target)
        return target
    finally:
        if tmp is not None and tmp.exists():
            tmp.unlink(missing_ok=True)
