"""100% local natural-language PDF command parser (Turkish & English, zero cloud calls)."""
from __future__ import annotations

from dataclasses import dataclass, field
import re


@dataclass
class CommandPlan:
    intent: str
    title: str
    summary: str
    params: dict = field(default_factory=dict)
    mutates_document: bool = False
    requires_document: bool = True
    supported: bool = True


EXAMPLE_COMMANDS: list[str] = [
    "2. sayfayı 90 derece sağa döndür",
    "sayfa 2-3 sil",
    "'GİZLİ' filigran ekle",
    "tüm sayfaları gri tonlamaya çevir",
    "mürekkep tasarrufu moduna dönüştür",
    "doğrulama QR damgası ekle",
    "erişilebilirlik denetimi yap",
    "odak okuma modunu aç",
]

_TR_FOLD = str.maketrans({
    "ç": "c", "ğ": "g", "ı": "i", "i": "i", "ö": "o", "ş": "s", "ü": "u",
    "Ç": "c", "Ğ": "g", "İ": "i", "Ö": "o", "Ş": "s", "Ü": "u",
})


def _fold(text: str) -> str:
    return (text or "").translate(_TR_FOLD).lower()


def _extract_quoted(raw: str) -> str | None:
    m = re.search(r"['\"“”‘’]([^'\"“”‘’]{1,120})['\"“”‘’]", raw or "")
    return m.group(1).strip() if m else None


def _extract_pages(folded: str, page_count: int, current_page: int) -> list[int]:
    total = max(1, int(page_count))
    cur = max(0, min(total - 1, int(current_page)))

    if any(k in folded for k in ("tum sayfalar", "butun sayfalar", "her sayfa", "all pages", "entire document")):
        return list(range(total))
    if any(k in folded for k in ("son sayfa", "last page")):
        return [total - 1]
    if any(k in folded for k in ("ilk sayfa", "first page")):
        return [0]
    if any(k in folded for k in ("bu sayfa", "gecerli sayfa", "mevcut sayfa", "current page", "this page")):
        return [cur]

    pages: set[int] = set()
    # Patterns: "2-4", "sayfa 2", "2. sayfa", "page 3"
    for a_str, b_str in re.findall(r"\b(\d+)\s*[-–]\s*(\d+)\b", folded):
        a, b = int(a_str), int(b_str)
        lo, hi = min(a, b), max(a, b)
        for p in range(lo, hi + 1):
            if 1 <= p <= total:
                pages.add(p - 1)
    if pages:
        return sorted(pages)

    m_ord = re.findall(r"\b(\d+)\s*\.\s*sayfa", folded)
    m_after = re.findall(r"(?:sayfa|sayfalari|page|pages)\s+(\d+(?:\s*,\s*\d+)*)", folded)
    for num in m_ord:
        idx = int(num) - 1
        if 0 <= idx < total:
            pages.add(idx)
    for grp in m_after:
        for tok in grp.split(","):
            tok = tok.strip()
            if tok.isdigit():
                idx = int(tok) - 1
                if 0 <= idx < total:
                    pages.add(idx)
    if pages:
        return sorted(pages)
    return [cur]


def parse_natural_command(prompt: str, *, page_count: int = 1, current_page: int = 0) -> CommandPlan:
    """Parse a Turkish or English natural-language instruction into an explicit local CommandPlan."""
    raw = (prompt or "").strip()
    if not raw:
        return CommandPlan(
            intent="unknown",
            title="Komut boş",
            summary="Örnek bir komut yazın veya aşağıdan bir öneri seçin.",
            requires_document=False,
            supported=False,
        )

    f = _fold(raw)
    quoted = _extract_quoted(raw)
    pages = _extract_pages(f, page_count, current_page)
    pages_human = ", ".join(str(p + 1) for p in pages)

    # 1. Focus reading mode
    if any(k in f for k in ("odak okuma", "odak modu", "focus mode", "zen mod")):
        return CommandPlan(
            intent="focus_mode",
            title="Odak okuma modu",
            summary="Üst araç çubuklarını gizleyerek okuma alanını büyütür.",
            requires_document=False,
        )

    # 2. Dark / light theme
    if any(k in f for k in ("karanlik tema", "koyu tema", "acik tema", "dark mode", "dark theme", "light mode")):
        enable = not any(k in f for k in ("acik tema", "light mode", "kapat"))
        return CommandPlan(
            intent="dark_theme",
            title="Tema değiştir",
            summary="Karanlık tema açılır." if enable else "Açık tema açılır.",
            params={"enabled": enable},
            requires_document=False,
        )

    # 3. Rotate pages
    if any(k in f for k in ("dondur", "cevir", "rotate")) and any(
        k in f for k in ("derece", "90", "180", "270", "saga", "sola", "right", "left", "dondur", "rotate")
    ) and not any(k in f for k in ("gri", "gray", "siyah", "sepya", "sepia", "murekkep", "ink")):
        if "180" in f:
            angle = 180
        elif any(k in f for k in ("sola", "left", "270", "saat yonunun tersi")):
            angle = 270
        else:
            angle = 90
        return CommandPlan(
            intent="rotate",
            title="Sayfaları döndür",
            summary=f"Sayfa {pages_human} → {angle}° döndürülür (güvenli kopya / yedekli kayıt).",
            params={"pages": pages, "angle": angle},
            mutates_document=True,
        )

    # 4. Delete pages
    if any(k in f for k in ("sil", "kaldir", "delete", "remove")) and any(
        k in f for k in ("sayfa", "page")
    ):
        return CommandPlan(
            intent="delete_pages",
            title="Sayfa sil",
            summary=f"Sayfa {pages_human} güvenli onay akışıyla silinmek üzere açılır.",
            params={"pages": pages},
            mutates_document=True,
        )

    # 5. Extract pages
    if any(k in f for k in ("ayir", "cikar", "extract", "bol")) and any(
        k in f for k in ("sayfa", "page", "pdf")
    ):
        return CommandPlan(
            intent="extract_pages",
            title="Sayfa ayır / dışa aktar",
            summary=f"Sayfa {pages_human} ayrı bir PDF dosyası olarak kaydedilir.",
            params={"pages": pages},
            mutates_document=False,
        )

    # 6. Colorize (grayscale / ink saver / B&W / sepia)
    if any(k in f for k in ("gri", "grayscale", "greyscale", "murekkep", "ink saver", "toner", "siyah beyaz", "siyah-beyaz", "sepya", "sepia")):
        if any(k in f for k in ("murekkep", "ink saver", "toner")):
            mode = "ink_saver"
        elif any(k in f for k in ("siyah beyaz", "siyah-beyaz", "yuksek kontrast")):
            mode = "bw_high_contrast"
        elif any(k in f for k in ("sepya", "sepia")):
            mode = "sepia_print"
        else:
            mode = "grayscale"
        all_pages = any(k in f for k in ("tum", "butun", "all")) or ("sayfa" not in f and "page" not in f)
        return CommandPlan(
            intent="colorize",
            title="Renk dönüşümü",
            summary=f"Mod: {mode} • {'Tüm sayfalar' if all_pages else f'Sayfa {pages_human}'} (aranabilir metin korunur).",
            params={"mode": mode, "pages": None if all_pages else pages},
            mutates_document=True,
        )

    # 7. QR code / SHA-256 verification stamp
    if any(k in f for k in ("qr", "karekod", "dogrulama damga")):
        verify_mode = any(k in f for k in ("sha", "dogrulama", "verify", "imza")) or not quoted
        return CommandPlan(
            intent="qr_stamp",
            title="QR kod / Doğrulama damgası",
            summary=(
                "SHA-256 bütünlük doğrulama QR damgası ekleme penceresini açar."
                if verify_mode
                else f"QR damgası: {quoted}"
            ),
            params={"page": pages[0], "payload": "" if verify_mode else quoted, "verify_mode": verify_mode},
            mutates_document=True,
        )

    # 8. Watermark
    if any(k in f for k in ("filigran", "watermark")):
        text = quoted
        if not text:
            m_up = re.search(r"([A-ZÇĞİÖŞÜ0-9_-]{3,24})\s+(?:filigran|watermark)", raw)
            text = m_up.group(1) if m_up else "GİZLİ"
        return CommandPlan(
            intent="watermark",
            title="Filigran ekle",
            summary=f"Tüm sayfalara “{text}” filigranı eklenir (güvenli kopya).",
            params={"text": text},
            mutates_document=True,
        )

    # 9. Page numbers
    if any(k in f for k in ("sayfa numara", "numaralandir", "page number")):
        return CommandPlan(
            intent="page_numbers",
            title="Sayfa numarası ekle",
            summary="Sayfa numaralandırma aracını açar.",
            mutates_document=True,
        )

    # 10. Accessibility audit
    if any(k in f for k in ("erisilebilirlik", "pdf/ua", "pdfua", "accessibility", "ekran okuyucu")):
        return CommandPlan(
            intent="accessibility_audit",
            title="Erişilebilirlik denetimi (PDF/UA)",
            summary="8 kriterli erişilebilirlik denetim ve güvenli iyileştirme penceresini açar.",
            mutates_document=False,
        )

    # 11. Auto bookmarks
    if any(k in f for k in ("yer imi", "icindekiler", "bookmark", "toc")):
        return CommandPlan(
            intent="auto_bookmarks",
            title="Otomatik yer imi / içindekiler",
            summary="Başlıklardan yer imleri oluşturur veya düzenleyiciyi açar.",
            mutates_document=True,
        )

    # 12. Compress
    if any(k in f for k in ("sikistir", "kucult", "compress", "boyut")):
        return CommandPlan(
            intent="compress",
            title="PDF sıkıştır",
            summary="Görselleri optimize ederek dosya boyutunu küçültür.",
            mutates_document=True,
        )

    # 13. PII Auto-Redaction
    if any(k in f for k in ("pii", "kisisel veri", "tckn", "iban", "karart", "redact", "kvkk")):
        return CommandPlan(
            intent="pii_redact",
            title="Akıllı PII karartma",
            summary="TCKN, IBAN, e-posta ve telefon tarama/kalıcı karartma penceresini açar.",
            mutates_document=True,
        )

    # 14. OCR
    if any(k in f for k in ("ocr", "tara", "aranabilir", "searchable")):
        return CommandPlan(
            intent="ocr",
            title="Tarama ve OCR",
            summary="Yerel Türkçe/İngilizce OCR penceresini açar.",
            mutates_document=True,
        )

    # 15. Local AI summary
    if any(k in f for k in ("ozet", "ozetle", "summary", "summarize", "soru")):
        return CommandPlan(
            intent="ai_summary",
            title="AI belge özeti",
            summary="Çevrimdışı özet ve risk analizi için AI Belge Asistanı'nı açar.",
            mutates_document=False,
        )

    return CommandPlan(
        intent="unknown",
        title="Komut anlaşılamadı",
        summary=(
            "Güvenliğiniz için belirsiz komutlar otomatik çalıştırılmaz. "
            "Örnek: '2. sayfayı 90 derece sağa döndür' veya 'gri tonlamaya çevir'."
        ),
        requires_document=False,
        supported=False,
    )
