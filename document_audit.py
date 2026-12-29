"""Local, read-only PDF preflight. Findings are candidates, not certification.

No extracted text, field values, attachment names or link URLs enter the report.
The step iterator lets Qt scan one page per event-loop turn without PDF threads.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
import json
import os
import re
import tempfile

import fitz


@dataclass(frozen=True)
class Finding:
    code: str
    severity: str
    title: str
    page: int | None
    detail: str
    action: str


@dataclass(frozen=True)
class AuditReport:
    file: str
    pages: int
    scanned_pages: int
    findings: tuple[Finding, ...]
    truncated: bool
    created_at: str

    @property
    def counts(self):
        return {level: sum(f.severity == level for f in self.findings)
                for level in ("high", "review", "info")}


EMAIL = re.compile(r"(?<![\w.+-])[A-Z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Z0-9](?:[A-Z0-9-]*[A-Z0-9])?(?:\.[A-Z0-9](?:[A-Z0-9-]*[A-Z0-9])?)+", re.I)
TCKN = re.compile(r"(?<!\d)[1-9]\d{10}(?!\d)")
# Turkish IBANs only; other countries are explicitly outside this detector.
IBAN = re.compile(r"(?<![A-Z0-9])TR\s*\d{2}(?:[ \t\r\n]*\d){22}(?![A-Z0-9])", re.I)

LIMITATIONS = (
    "Bu inceleme bir güvenlik veya mevzuat uygunluk belgesi değildir.",
    "Kişisel veri adayları yalnızca çıkarılabilen metindeki e-posta, kontrol toplamı "
    "geçerli T.C. kimlik numarası ve TR IBAN kalıplarıyla aranır; bağlam doğrulanmaz.",
    "Görsellerde OCR yapılmaz. Görünen metnin resimle veya siyah şekille örtülmesi, "
    "ekli dosyaların içeriği ve PDF içindeki tüm etkin içerikler denetlenmez.",
    "İmza alanları yalnızca sayılır; imzanın kriptografik geçerliliği doğrulanmaz.",
    "Bulgular orijinali değiştirmez. Ham belge metni ve alan değerleri rapora eklenmez.",
)


def valid_tckn(value: str) -> bool:
    if not re.fullmatch(r"[1-9]\d{10}", value):
        return False
    d = list(map(int, value))
    return ((sum(d[0:9:2]) * 7 - sum(d[1:8:2])) % 10 == d[9]
            and sum(d[:10]) % 10 == d[10])


def valid_tr_iban(value: str) -> bool:
    value = re.sub(r"\s+", "", value).upper()
    if not re.fullmatch(r"TR\d{24}", value):
        return False
    rearranged = value[4:] + value[:4]
    digits = "".join(str(ord(c) - 55) if c.isalpha() else c for c in rearranged)
    return int(digits) % 97 == 1


def audit_steps(source: str, password: str | None = None, *, max_findings=1000):
    """Yield page progress dicts, then an AuditReport. Closing cancels safely."""
    if max_findings < 1:
        raise ValueError("Bulgu sınırı pozitif olmalıdır.")
    path = Path(source)
    initial = path.stat()
    findings = []
    truncated = False

    def add(code, severity, title, page, detail, action):
        nonlocal truncated
        if len(findings) >= max_findings:
            truncated = True
        else:
            findings.append(Finding(code, severity, title, page, detail, action))

    with fitz.open(str(path)) as doc:
        if not doc.is_pdf:
            raise ValueError("Yalnızca PDF belgeleri incelenebilir.")
        if doc.needs_pass and not doc.authenticate(password or ""):
            raise ValueError("PDF parolası eksik veya yanlış.")
        total = len(doc)
        if not total:
            raise ValueError("Belge boş.")
        yield {"page": 0, "total": total, "findings": 0}
        meta_keys = [key for key in ("author", "title", "subject", "keywords", "creator")
                     if (doc.metadata or {}).get(key)]
        if meta_keys:
            add("metadata", "review", "Belge üstverisi", None,
                f"{len(meta_keys)} tanımlayıcı üstveri alanı dolu.",
                "Paylaşmadan önce Belge üstverisini temizle aracını değerlendirin.")
        if doc.get_xml_metadata():
            add("xmp", "review", "XMP üstverisi", None,
                "Belgede XML üstverisi bulunuyor.",
                "Üstveri temizliği sonrası yeni dosyayı yeniden inceleyin.")
        embedded = doc.embfile_count()
        if embedded:
            add("attachments", "high", "Ekli dosyalar", None,
                f"PDF içinde {embedded} dosya eki bulunuyor; içerikleri taranmadı.",
                "Eklerin paylaşılmasını isteyip istemediğinizi kontrol edin.")
        catalog = doc.pdf_catalog()
        if doc.xref_get_key(catalog, "AcroForm/XFA")[0] != "null":
            add("xfa_form", "review", "XFA dinamik form katmanı", None,
                "Belgede XFA form verisi bulunuyor; dinamik XFA şablonları Quantoria'da çalıştırılmaz.",
                "Formu XFA destekli bir okuyucuda inceleyin veya düzleştirilmiş kopya isteyin.")
        js_count = 0
        if doc.xref_get_key(catalog, "Names/JavaScript")[0] != "null":
            js_count += 1
        for key in ("OpenAction", "AA"):
            k_type, k_val = doc.xref_get_key(catalog, key)
            if k_type == "xref":
                match = re.match(r"\s*(\d+)\s+0\s+R", k_val or "")
                k_val = doc.xref_object(int(match.group(1))) if match else ""
            if k_type != "null" and re.search(r"/(?:JavaScript|JS)\b", k_val or ""):
                js_count += 1
        for index, page in enumerate(doc):
            number = index + 1
            text = page.get_text("text")
            if not text.strip():
                add("no_text", "review", "Metin katmanı bulunamadı", number,
                    "Bu sayfada kişisel veri taraması yapılamadı.",
                    "Sayfayı görsel olarak inceleyin; metin için OCR gerekebilir.")
            for pattern, validator, code, title in (
                (EMAIL, lambda _: True, "email", "E-posta adresi adayı"),
                (TCKN, valid_tckn, "tckn", "T.C. kimlik numarası adayı"),
                (IBAN, valid_tr_iban, "iban", "TR IBAN adayı"),
            ):
                matches = sum(1 for match in pattern.finditer(text) if validator(match.group()))
                if matches:
                    add(code, "high", title, number,
                        f"Bu sayfada {matches} eşleşme bulundu. Değerler rapora alınmadı.",
                        "İlgili sayfayı açıp adayları doğrulayın; gerekiyorsa kalıcı karartın.")
            comments = redactions = file_annots = 0
            for annot in page.annots() or ():
                kind = annot.type[0]
                if kind == fitz.PDF_ANNOT_REDACT:
                    redactions += 1
                elif kind == fitz.PDF_ANNOT_FILE_ATTACHMENT:
                    file_annots += 1
                else:
                    comments += 1
            if redactions:
                add("pending_redaction", "high", "Uygulanmamış karartma", number,
                    f"{redactions} karartma açıklaması var; altında içerik kalmış olabilir.",
                    "Kalıcı karartma uygulayın ve çıktıda hassas metnin kaldırıldığını doğrulayın.")
            if file_annots:
                add("page_attachment", "high", "Sayfaya eklenmiş dosya", number,
                    f"{file_annots} dosya eki açıklaması bulundu; içerikleri taranmadı.",
                    "Ekleri ayrıca gözden geçirin.")
            if comments:
                add("annotations", "review", "Açıklamalar ve işaretlemeler", number,
                    f"{comments} açıklama var; inceleme notları veya kişi bilgileri içerebilir.",
                    "Yorumların ve işaretlemelerin paylaşım için uygunluğunu kontrol edin.")
            signatures = fields = 0
            for widget in page.widgets() or ():
                if widget.field_type == fitz.PDF_WIDGET_TYPE_SIGNATURE:
                    signatures += 1
                elif widget.field_value:
                    fields += 1
                w_aa_kind, w_aa_val = doc.xref_get_key(widget.xref, "AA")
                if w_aa_kind == "xref":
                    match = re.match(r"\s*(\d+)\s+0\s+R", w_aa_val or "")
                    w_aa_val = doc.xref_object(int(match.group(1))) if match else ""
                has_aa_js = w_aa_kind != "null" and bool(re.search(r"/(?:JavaScript|JS|C)\b", w_aa_val or ""))
                if (
                    widget.script_calc
                    or widget.script_stroke
                    or widget.script_format
                    or widget.script_change
                    or widget.script_blur
                    or widget.script_focus
                    or has_aa_js
                ):
                    js_count += 1
            if signatures:
                add("signature", "info", "İmza alanı", number,
                    f"{signatures} imza alanı var; imzalı olup olmadığı ve geçerliliği denetlenmedi.",
                    "İmza doğrulaması yapın; belgeyi değiştirmek imzayı geçersiz kılabilir.")
            if fields:
                add("form_values", "review", "Doldurulmuş form alanları", number,
                    f"{fields} form alanında değer var; değerler rapora alınmadı.",
                    "Form verilerini paylaşmadan önce inceleyin.")
            broken = external = unsafe = 0
            for link in page.get_links():
                kind = link.get("kind")
                if kind == fitz.LINK_GOTO and not 0 <= link.get("page", -1) < total:
                    broken += 1
                elif kind == fitz.LINK_URI:
                    uri = link.get("uri", "").strip().lower()
                    if uri.startswith(("http://", "https://", "mailto:")):
                        external += 1
                    else:
                        unsafe += 1
                elif kind in (fitz.LINK_LAUNCH, fitz.LINK_GOTOR):
                    unsafe += 1
            if broken:
                add("broken_link", "review", "Geçersiz sayfa bağlantısı", number,
                    f"{broken} bağlantı belge içindeki geçerli bir sayfaya yönelmiyor.",
                    "Bağlantıları düzeltin veya kaldırın.")
            if unsafe:
                add("active_link", "high", "Dosya açan veya özel bağlantı", number,
                    f"{unsafe} bağlantı harici dosya veya özel URI şeması kullanıyor.",
                    "Hedefleri doğrulamadan bağlantıları açmayın.")
            if external:
                add("external_link", "info", "Dış bağlantılar", number,
                    f"{external} web veya e-posta bağlantısı var; hedeflere istek gönderilmedi.",
                    "Hedeflerin uygunluğunu elle kontrol edin.")
            yield {"page": number, "total": total, "findings": len(findings)}
        final = path.stat()
        if (initial.st_size, initial.st_mtime_ns) != (final.st_size, final.st_mtime_ns):
            raise ValueError("Belge tarama sırasında değişti. İncelemeyi yeniden başlatın.")
    if js_count > 0:
        add("pdf_javascript", "high", "PDF içi JavaScript / hesaplama betiği", None,
            f"Belgede {js_count} adet PDF içi JavaScript veya otomatik hesaplama betiği bulundu; güvenlik gereği çalıştırılmaz.",
            "Otomatik hesaplanan form alanlarını elle doğrulayın; güvenilmeyen betikli belgeleri paylaşmadan önce inceleyin.")
    findings.sort(key=lambda f: ({"high": 0, "review": 1, "info": 2}[f.severity], f.page or 0))
    yield AuditReport(path.name, total, total, tuple(findings), truncated,
                      datetime.now(timezone.utc).isoformat(timespec="seconds"))


def audit_document(source: str, password: str | None = None, **kwargs) -> AuditReport:
    for result in audit_steps(source, password, **kwargs):
        if isinstance(result, AuditReport):
            return result
    raise ValueError("İnceleme tamamlanamadı.")


def export_audit(report: AuditReport, destination: str, *, source: str):
    """Atomically export masked JSON; never replace the source PDF."""
    target = Path(destination).resolve()
    if target == Path(source).resolve() or target.suffix.lower() != ".json":
        raise ValueError("Rapor için kaynak PDF'den farklı bir .json dosyası seçin.")
    payload = asdict(report)
    payload["counts"] = report.counts
    payload["limitations"] = LIMITATIONS
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=target.parent,
                                         suffix=".tmp", delete=False) as handle:
            tmp = Path(handle.name)
            json.dump(payload, handle, ensure_ascii=False, indent=2)
        os.replace(tmp, target)
    finally:
        if tmp is not None and tmp.exists():
            tmp.unlink()
