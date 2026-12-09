"""Generate a reproducible Turkish live-demo PDF scenario pack in demo_paket/."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
import sys
import tempfile

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import NameOID
import fitz
import numpy as np
from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DEMO_DIR = ROOT / "demo_paket"
DEJAVU = ROOT / "assets" / "DejaVuSans.ttf"


def _compute_valid_demo_iban(bban: str = "0000100000000000000001") -> tuple[str, str]:
    """Compute a mathematically valid mod-97 synthetic TR IBAN for demo PII scanning."""
    num = int(bban + "292700")
    check = 98 - (num % 97)
    raw = f"TR{check:02d}{bban}"
    grouped = " ".join([raw[0:4], raw[4:8], raw[8:12], raw[12:16], raw[16:20], raw[20:24], raw[24:26]])
    return raw, grouped


def _register_font(page: fitz.Page) -> str:
    if DEJAVU.is_file():
        page.insert_font(fontname="djv", fontfile=str(DEJAVU))
        return "djv"
    return "helv"


def _draw_header(page: fitz.Page, fname: str, title: str, badge: str, accent=(0.11, 0.25, 0.56)) -> None:
    w = page.rect.width
    page.draw_rect(fitz.Rect(0, 0, w, 72), color=None, fill=accent)
    page.insert_textbox(
        fitz.Rect(42, 16, w - 180, 62),
        title,
        fontsize=15,
        fontname=fname,
        color=(1, 1, 1),
        align=0,
    )
    page.draw_rect(fitz.Rect(w - 170, 22, w - 40, 48), color=(0.75, 0.85, 1.0), fill=(0.18, 0.36, 0.72))
    page.insert_textbox(
        fitz.Rect(w - 166, 26, w - 44, 46),
        badge,
        fontsize=9.5,
        fontname=fname,
        color=(1, 1, 1),
        align=1,
    )


def _draw_footer(page: fitz.Page, fname: str, page_no: int, total_pages: int, doc_label: str) -> None:
    w, h = page.rect.width, page.rect.height
    page.draw_line((42, h - 42), (w - 42, h - 42), color=(0.82, 0.86, 0.92), width=0.8)
    page.insert_textbox(
        fitz.Rect(42, h - 34, w - 140, h - 14),
        doc_label,
        fontsize=8.5,
        fontname=fname,
        color=(0.38, 0.44, 0.54),
        align=0,
    )
    page.insert_textbox(
        fitz.Rect(w - 140, h - 34, w - 42, h - 14),
        f"Sayfa {page_no} / {total_pages}",
        fontsize=8.5,
        fontname=fname,
        color=(0.38, 0.44, 0.54),
        align=2,
    )


def build_contracts(demo_dir: Path) -> tuple[Path, Path]:
    _, iban_grouped = _compute_valid_demo_iban()
    demo_tckn = "10000000146"
    demo_email = "demo.musteri@quantoria.example"
    demo_phone = "+90 555 000 12 34"

    specs = [
        {
            "filename": "01_sozlesme_v1.pdf",
            "badge": "SÜRÜM 1.0 • TASLAK",
            "accent": (0.11, 0.25, 0.56),
            "fee": "48.000,00 TL",
            "pay_days": "30 gün",
            "notice_days": "30 gün",
            "penalty": "%10",
            "extra_clause": "",
            "rev_banner": None,
            "add_note_and_attachment": True,
        },
        {
            "filename": "02_sozlesme_v2.pdf",
            "badge": "SÜRÜM 2.0 • REVİZE",
            "accent": (0.08, 0.36, 0.33),
            "fee": "64.500,00 TL",
            "pay_days": "15 gün",
            "notice_days": "7 gün",
            "penalty": "%20",
            "extra_clause": "Ek Hüküm: Süresinde ödenmeyen faturalara aylık %4 oranında vade farkı uygulanır.",
            "rev_banner": "REVİZYON NOTU: Bedel, vade ve fesih bildirim süreleri Finans Birimi tarafından güncellenmiştir.",
            "add_note_and_attachment": False,
        },
    ]

    outputs: list[Path] = []
    for cfg in specs:
        doc = fitz.open()
        # Page 1
        p1 = doc.new_page(width=595, height=842)
        fn = _register_font(p1)
        _draw_header(
            p1,
            fn,
            "YAZILIM VE DANIŞMANLIK HİZMET SÖZLEŞMESİ",
            cfg["badge"],
            accent=cfg["accent"],
        )
        p1.insert_textbox(
            fitz.Rect(46, 94, 548, 175),
            "1. TARAFLAR VE İLETİŞİM BİLGİLERİ\n"
            "İşbu sözleşme Quantoria Teknoloji Demo A.Ş. (Hizmet Sağlayıcı) ile "
            "Örnek Kurum Ltd. Şti. (Müşteri) arasında yerel yazılım kurulumu ve "
            "danışmanlık hizmetlerinin şartlarını düzenlemek üzere akdedilmiştir.",
            fontsize=11,
            fontname=fn,
            color=(0.09, 0.12, 0.18),
        )
        p1.draw_rect(fitz.Rect(46, 185, 548, 305), color=(0.76, 0.82, 0.90), fill=(0.96, 0.97, 0.99))
        p1.insert_textbox(
            fitz.Rect(58, 196, 536, 298),
            "Yetkili Kişi ve Kurumsal Ödeme Kayıtları (Sentetik Demo Verisi)\n"
            f"Yetkili Ad Soyad: Deniz Örnek   |   T.C. Kimlik No: {demo_tckn}\n"
            f"Kurumsal IBAN: {iban_grouped}\n"
            f"E-posta: {demo_email}   |   Telefon: {demo_phone}",
            fontsize=10.5,
            fontname=fn,
            color=(0.12, 0.16, 0.24),
        )
        p1.insert_textbox(
            fitz.Rect(46, 330, 548, 490),
            "2. HİZMET KAPSAMI VE TESLİMAT\n"
            "Hizmet Sağlayıcı, masaüstü belge işleme yazılımının kurulumunu, kullanıcı eğitimini ve "
            "yerel şablon uyarlamasını 14 iş günü içinde teslim edecektir. Müşteri, kurulum ortamında "
            "gerekli test belgelerini ve yerel erişim izinlerini hazır bulundurmayı kabul eder.\n\n"
            "Not: Sağ tık -> 'Bu bloğu düzenle…' seçeneği ile bu paragrafı doğrudan düzenleyebilirsiniz.",
            fontsize=11,
            fontname=fn,
            color=(0.09, 0.12, 0.18),
        )
        _draw_footer(p1, fn, 1, 3, f"Quantoria Demo Sözleşme • {cfg['badge']}")

        # Page 2
        p2 = doc.new_page(width=595, height=842)
        fn2 = _register_font(p2)
        _draw_header(p2, fn2, "ÜCRET, ÖDEME VE GİZLİLİK HÜKÜMLERİ", cfg["badge"], accent=cfg["accent"])
        y_top = 96
        if cfg["rev_banner"]:
            p2.draw_rect(fitz.Rect(46, 92, 548, 128), color=(0.85, 0.45, 0.08), fill=(1.0, 0.95, 0.86))
            p2.insert_textbox(
                fitz.Rect(56, 100, 538, 124),
                cfg["rev_banner"],
                fontsize=9.5,
                fontname=fn2,
                color=(0.55, 0.24, 0.02),
            )
            y_top = 144

        p2.insert_textbox(
            fitz.Rect(46, y_top, 548, y_top + 140),
            "3. MALİ HÜKÜMLER VE ÖDEME TAKVİMİ\n"
            f"Toplam hizmet bedeli {cfg['fee']} + KDV olarak kararlaştırılmıştır. "
            f"Fatura kesim tarihinden itibaren {cfg['pay_days']} içinde ödeme yapılacaktır. "
            "Sözleşme bitiminden önce yazılı itiraz sunulmadığı takdirde hizmet dönemi otomatik yenilenir.",
            fontsize=11,
            fontname=fn2,
            color=(0.09, 0.12, 0.18),
        )
        p2.insert_textbox(
            fitz.Rect(46, y_top + 150, 548, y_top + 290),
            "4. GİZLİLİK VE VERİ GÜVENLİĞİ\n"
            "Taraflar sözleşme kapsamında edinilen tüm ticari sırları, kaynak belgeleri ve kişisel verileri "
            "üçüncü taraflarla paylaşamaz. Gizlilik yükümlülüğü sözleşmenin feshi halinde de süresiz devam eder.",
            fontsize=11,
            fontname=fn2,
            color=(0.09, 0.12, 0.18),
        )
        _draw_footer(p2, fn2, 2, 3, f"Quantoria Demo Sözleşme • {cfg['badge']}")

        # Page 3
        p3 = doc.new_page(width=595, height=842)
        fn3 = _register_font(p3)
        _draw_header(p3, fn3, "FESİH, CEZAİ ŞART VE İMZA", cfg["badge"], accent=cfg["accent"])
        body_3 = (
            "5. FESİH, CEZAİ ŞART VE MÜCBİR SEBEP\n"
            f"Taraflardan her biri karşı tarafa {cfg['notice_days']} önceden yazılı bildirimde bulunarak "
            "sözleşmeyi feshedebilir. Yükümlülüklere ağır aykırılık durumunda toplam sözleşme bedelinin "
            f"{cfg['penalty']} tutarında cezai şart uygulanır. Mücbir sebep hallerinde tarafların sorumluluğu "
            "engel ortadan kalkana kadar askıya alınır."
        )
        if cfg["extra_clause"]:
            body_3 += f"\n\n{cfg['extra_clause']}"
        p3.insert_textbox(fitz.Rect(46, 98, 548, 300), body_3, fontsize=11, fontname=fn3, color=(0.09, 0.12, 0.18))
        p3.insert_textbox(
            fitz.Rect(46, 360, 270, 440),
            "HİZMET SAĞLAYICI\nQuantoria Teknoloji Demo A.Ş.\nİmza / Kaşe:",
            fontsize=10.5,
            fontname=fn3,
            color=(0.15, 0.2, 0.28),
        )
        p3.insert_textbox(
            fitz.Rect(320, 360, 548, 440),
            "MÜŞTERİ\nÖrnek Kurum Ltd. Şti.\nİmza / Kaşe:",
            fontsize=10.5,
            fontname=fn3,
            color=(0.15, 0.2, 0.28),
        )
        _draw_footer(p3, fn3, 3, 3, f"Quantoria Demo Sözleşme • {cfg['badge']}")

        doc.set_toc([
            [1, "1. Taraflar ve İletişim Bilgileri", 1],
            [1, "2. Hizmet Kapsamı ve Teslimat", 1],
            [1, "3. Mali Hükümler ve Ödeme", 2],
            [1, "4. Gizlilik ve Veri Güvenliği", 2],
            [1, "5. Fesih, Cezai Şart ve İmza", 3],
        ])

        if cfg["add_note_and_attachment"]:
            note_page = doc[1]
            annot = note_page.add_text_annot((515, 110), "Ödeme tutarı ve vade süresi revizyon 2 ile karşılaştırılmalıdır.")
            annot.set_info(title="Hukuk İnceleme", content="Ödeme tutarı ve vade süresi revizyon 2 ile karşılaştırılmalıdır.")
            annot.update()
            att_bytes = (
                "Quantoria Teknik Şartname Eki (Demo)\n"
                "- Çevrimdışı çalışma garantisi\n"
                "- Türkçe/İngilizce OCR desteği\n"
                "- PAdES-B / PAdES-T dijital imza uyumu\n"
            ).encode("utf-8")
            doc.embfile_add(
                "ek_teknik_sartname.txt",
                att_bytes,
                filename="ek_teknik_sartname.txt",
                desc="Örnek sözleşme teknik şartname eki",
            )

        out = demo_dir / cfg["filename"]
        doc.save(str(out))
        doc.close()
        outputs.append(out)

    return outputs[0], outputs[1]


def build_flat_form(demo_dir: Path) -> Path:
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    fn = _register_font(page)
    _draw_header(page, fn, "KURUMSAL BAŞVURU VE ONAY FORMU", "DÜZ PDF FORM", accent=(0.15, 0.30, 0.58))

    page.insert_text((50, 120), "Ad Soyad:  ______________________________", fontsize=12, fontname=fn)
    page.insert_text((50, 170), "Kurum Adı: ______________________________", fontsize=12, fontname=fn)
    page.insert_text((50, 220), "E-posta:   ______________________________", fontsize=12, fontname=fn)

    page.insert_text((50, 272), "Başvuru Tarihi:", fontsize=12, fontname=fn)
    page.draw_rect(fitz.Rect(175, 256, 360, 280), color=(0.25, 0.32, 0.45), width=1.1)

    page.insert_text((50, 330), "[ ] Aydınlatma metnini okudum ve kabul ediyorum.", fontsize=12, fontname=fn)
    page.insert_text((50, 370), "[ ] KVKK kapsamında kurumsal iletişim onayı veriyorum.", fontsize=12, fontname=fn)

    page.insert_text((50, 445), "Yetkili İmza: ______________________________", fontsize=12, fontname=fn)

    _draw_footer(page, fn, 1, 1, "Otomatik Form Algılama Önizleme Testi için Düz PDF")
    out = demo_dir / "03_basvuru_formu_duz.pdf"
    doc.save(str(out))
    doc.close()
    return out


def build_heavy_catalog(demo_dir: Path) -> Path:
    rng = np.random.default_rng(7)
    doc = fitz.open()
    titles = [
        ("QUANTORİA KURUMSAL BELGE ÇÖZÜMLERİ KATALOĞU", "Yüksek Çözünürlüklü Yerel Motor ve Güvenli PDF Arşivleme"),
        ("MODÜLER ANALİZ, OCR VE ARŞİV SİSTEMLERİ", "Tam Çevrimdışı İşleme ve Akıllı Sıkıştırma Mimarisi"),
    ]
    for idx, (head, sub) in enumerate(titles, start=1):
        page = doc.new_page(width=595, height=842)
        fn = _register_font(page)
        _draw_header(page, fn, head, f"KATALOG {idx}/2", accent=(0.10, 0.22, 0.44))
        page.insert_textbox(
            fitz.Rect(46, 92, 548, 145),
            f"{sub}\n"
            "Bu sayfa Space Audit & PDF Sıkıştırma demosu için yüksek boyutlu gömülü raster görsel içerir; "
            "vektör başlıklar sıkıştırma sonrasında dahi keskin kalır.",
            fontsize=10.5,
            fontname=fn,
            color=(0.12, 0.16, 0.24),
        )
        # Create a 900x600 synthetic RGB texture image (~1.6 MB PNG per page -> ~3.2 MB PDF)
        y_grad = np.linspace(20, 220, 900, dtype=np.uint8)[None, :]
        x_grad = np.linspace(30, 210, 600, dtype=np.uint8)[:, None]
        noise = rng.integers(0, 60, (600, 900, 3), dtype=np.uint8)
        arr = np.zeros((600, 900, 3), dtype=np.uint8)
        arr[..., 0] = np.clip(x_grad + noise[..., 0], 0, 255)
        arr[..., 1] = np.clip(y_grad + noise[..., 1], 0, 255)
        arr[..., 2] = np.clip(((x_grad + y_grad) // 2) + noise[..., 2], 0, 255)
        buf = BytesIO()
        Image.fromarray(arr, mode="RGB").save(buf, format="PNG")
        page.insert_image(fitz.Rect(50, 165, 545, 515), stream=buf.getvalue())

        page.insert_textbox(
            fitz.Rect(46, 540, 548, 690),
            "Öne Çıkan Teknik Özellikler:\n"
            "• DPI tabanlı akıllı örnekleme ve JPEG kalite profili (Web / Dengeli / Baskı / Gri Tonlama)\n"
            "• Vektör yazı ve tabloları koruyarak %70+ dosya boyutu azaltımı\n"
            "• Önce/Sonra Space Audit görsel, font ve ek dağılım raporu",
            fontsize=10.5,
            fontname=fn,
            color=(0.15, 0.2, 0.28),
        )
        _draw_footer(page, fn, idx, 2, "Quantoria Sıkıştırma ve Space Audit Demo Kataloğu")

    out = demo_dir / "04_gorsel_katalog_buyuk.pdf"
    doc.save(str(out))
    doc.close()
    return out


def build_floorplan(demo_dir: Path) -> Path:
    doc = fitz.open()
    page = doc.new_page(width=842, height=595)  # Landscape A4
    fn = _register_font(page)
    _draw_header(page, fn, "MİMARİ OFİS KAT PLANI — 2D ÖLÇÜM DEMOSU", "ÖLÇEK 1:100", accent=(0.10, 0.30, 0.48))

    page.insert_textbox(
        fitz.Rect(42, 84, 800, 110),
        "2D Alan ve Çevre Ölçümü için herhangi bir odanın köşelerine sol tıklayarak çokgen çizin (Örnek ölçek: 1 cm = 1 m).",
        fontsize=10,
        fontname=fn,
        color=(0.20, 0.28, 0.38),
    )

    # Outer building perimeter
    outer = fitz.Rect(60, 120, 780, 510)
    page.draw_rect(outer, color=(0.12, 0.20, 0.34), fill=(0.98, 0.99, 1.0), width=2.4)

    rooms = [
        (fitz.Rect(75, 135, 365, 330), (0.89, 0.94, 0.99), "Toplantı Odası\n(Ölçüm Test Bölgesi 1)"),
        (fitz.Rect(380, 135, 765, 330), (0.91, 0.97, 0.92), "Açık Çalışma Alanı\n(Ölçüm Test Bölgesi 2)"),
        (fitz.Rect(75, 345, 300, 495), (0.98, 0.95, 0.89), "Arşiv ve Sunucu Odası"),
        (fitz.Rect(315, 345, 765, 495), (0.95, 0.94, 0.99), "Giriş Holü ve Karşılama"),
    ]
    for rect, fill_c, label in rooms:
        page.draw_rect(rect, color=(0.25, 0.36, 0.52), fill=fill_c, width=1.4)
        page.insert_textbox(
            fitz.Rect(rect.x0 + 12, rect.y0 + rect.height * 0.36, rect.x1 - 12, rect.y1 - 12),
            label,
            fontsize=11,
            fontname=fn,
            color=(0.12, 0.16, 0.24),
            align=1,
        )

    # Scale bar
    page.draw_line((60, 532), (204, 532), color=(0.12, 0.20, 0.34), width=2.0)
    page.insert_text((216, 536), "Referans Çubuğu (144 pt = 2 inç / 5.08 cm)", fontsize=9.5, fontname=fn, color=(0.25, 0.32, 0.42))
    _draw_footer(page, fn, 1, 1, "2D Alan / Çevre / Mesafe Ölçüm Örneği")

    out = demo_dir / "05_mimari_plan_olcum.pdf"
    doc.save(str(out))
    doc.close()
    return out


def build_scanned_ocr(demo_dir: Path) -> Path:
    w, h = 1240, 1754  # A4 ~150 DPI raster scan
    img = Image.new("RGB", (w, h), (252, 251, 247))
    draw = ImageDraw.Draw(img)
    f_title = ImageFont.truetype(str(DEJAVU), 36) if DEJAVU.is_file() else ImageFont.load_default()
    f_sub = ImageFont.truetype(str(DEJAVU), 26) if DEJAVU.is_file() else ImageFont.load_default()
    f_body = ImageFont.truetype(str(DEJAVU), 24) if DEJAVU.is_file() else ImageFont.load_default()

    draw.rectangle([70, 70, w - 70, h - 70], outline=(180, 185, 195), width=2)
    draw.text((110, 130), "ÖRNEK KURUM ARŞİV MÜDÜRLÜĞÜ", fill=(18, 35, 72), font=f_title)
    draw.line([(110, 195), (w - 110, 195)], fill=(40, 80, 160), width=3)
    draw.text((110, 235), "Konu: Taranmış Belgede Türkçe OCR Metin Tanıma Testi", fill=(30, 41, 59), font=f_sub)

    paragraphs = [
        "Sayın Yetkili,",
        "",
        "Bu belge, yalnızca görüntü katmanından oluşan taranmış bir yazıyı",
        "temsil etmektedir. OCR işlemi öncesinde belge içinde seçilebilir veya",
        "aranabilir herhangi bir dijital metin katmanı bulunmamaktadır.",
        "",
        "Quantoria PDF Studio Türkçe OCR motoru çalıştırıldığında ç, ğ, ı, İ,",
        "ö, ş ve ü karakterlerini içeren tüm satırlar aranabilir ve panoya",
        "kopyalanabilir PDF metin katmanına dönüştürülür.",
        "",
        "Tarih: 24 Kasım 2026   •   Belge Kodu: OCR-DEMO-2026",
    ]
    y = 320
    for line in paragraphs:
        draw.text((110, y), line, fill=(20, 24, 32), font=f_body)
        y += 48

    buf = BytesIO()
    img.save(buf, format="PNG")
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.insert_image(fitz.Rect(0, 0, 595, 842), stream=buf.getvalue())
    out = demo_dir / "06_taranmis_belge_ocr.pdf"
    doc.save(str(out))
    doc.close()
    return out


def build_ai_trace_sample(demo_dir: Path) -> Path:
    doc = fitz.open()
    p1 = doc.new_page(width=595, height=842)
    fn = _register_font(p1)
    _draw_header(p1, fn, "DİJİTAL DÖNÜŞÜM DEĞERLENDİRME RAPORU", "AI İZİ DEMOSU", accent=(0.35, 0.16, 0.54))
    text_1 = (
        "## Yönetici Özeti\n\n"
        "Elbette, işte kurumsal dönüşüm sürecine dair hazırlanan kapsamlı değerlendirme metni.\n\n"
        "Günümüzün hızla değişen dijital çağında kurumsal veri yönetimi kritik bir rol oynamaktadır. "
        "Bu bağlamda ele alındığında **bütüncül bir yaklaşım** benimsemek büyük önem taşımaktadır. "
        "Sadece verimliliği artırmakla kalmaz, aynı zamanda uzun vadeli rekabet avantajı da sağlar.\n\n"
        "• Stratejik Uyum: Kurum hedefleri ile teknoloji yatırımlarının eşzamanlı ilerlemesi sağlanır.\n"
        "• Süreç Otomasyonu: Tekrarlayan iş yükleri azaltılarak operasyonel hız yükseltilir.\n"
        "• Veri Bütünlüğü: Doğrulanan kayıtlar karar destek sistemlerine güvenle aktarılır.\n"
        "• Sürdürülebilir Mimari: Ölçeklenebilir altyapılar gelecek nesillere güçlü temel sunar.\n"
    )
    p1.insert_textbox(fitz.Rect(46, 94, 548, 720), text_1, fontsize=11, fontname=fn, color=(0.10, 0.12, 0.18))
    _draw_footer(p1, fn, 1, 2, "Yapay Zeka İzi Denetim Test Belgesi")

    p2 = doc.new_page(width=595, height=842)
    fn2 = _register_font(p2)
    _draw_header(p2, fn2, "SONUÇ VE ULUSLARARASI KARŞILAŞTIRMA", "AI İZİ DEMOSU", accent=(0.35, 0.16, 0.54))
    text_2 = (
        "Sonuç olarak belirtmek gerekir ki — kurumsal süreçlerdeki paradigma değişimi — tüm paydaşlar için "
        "köprü görevi görmektedir. Özetlemek gerekirse bu doğrultuda atılan adımlar yadsınamaz bir gerçektir.\n\n"
        "It is important to note that this holistic approach plays a pivotal role in modern organizations. "
        "Furthermore, this seamless integration underscores the cornerstone of sustainable transformation.\n\n"
        "Umarım bu bilgiler yardımcı olur. Başka bir sorunuz olursa çekinmeden sorabilirsiniz."
    )
    p2.insert_textbox(fitz.Rect(46, 94, 548, 680), text_2, fontsize=11, fontname=fn2, color=(0.10, 0.12, 0.18))
    _draw_footer(p2, fn2, 2, 2, "Yapay Zeka İzi Denetim Test Belgesi")

    doc.set_metadata({
        "title": "Dijital Dönüşüm Değerlendirme Raporu",
        "author": "Demo İçerik",
        "producer": "ReportLab PDF Library (ChatGPT / OpenAI Generated Output)",
        "creator": "Claude / Gamma AI Export",
    })
    out = demo_dir / "07_ai_izi_ornek_rapor.pdf"
    doc.save(str(out))
    doc.close()
    return out


def build_demo_certificate(demo_dir: Path) -> tuple[Path, Path]:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Quantoria Demo İmzacı (Sadece Test)")])
    now = datetime.now(timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=10))
        .not_valid_after(now + timedelta(days=365))
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=True,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=True,
                crl_sign=True,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .sign(key, hashes.SHA256())
    )
    pfx_path = demo_dir / "08_demo_sertifika.pfx"
    pfx_path.write_bytes(
        pkcs12.serialize_key_and_certificates(
            b"quantoria-demo",
            key,
            cert,
            None,
            serialization.BestAvailableEncryption(b"demo1234"),
        )
    )
    root_path = demo_dir / "08_demo_kok_sertifika.pem"
    root_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    return pfx_path, root_path


def write_presentation_guide(demo_dir: Path) -> Path:
    guide = """# Quantoria PDF Studio Pro — 5 Dakikalık Canlı Sunum Rehberi

> **Önemli Not:** Sunum öncesi açık tüm yerel Pro özelliklerini kilitsiz göstermek için `BASLAT.bat` ile başlatın.
> `dist\\QuantoriaPDFStudio\\QuantoriaPDFStudio.exe` müşteri dağıtım sürümüdür ve Microsoft Store lisans/deneme kilidiyle açılır.

## Hızlı Sunum Akışı

1. **Belge Açma, 4 Sekmeli Yan Panel ve Blok Düzenleme (`01_sozlesme_v1.pdf`)**
   - Dosyayı sürükleyip bırakın; solda **Yer İmleri**, **Yorumlar** ve **Ekler (`ek_teknik_sartname.txt`)** sekmelerini gösterin.
   - Sayfa 1'deki *2. HİZMET KAPSAMI* paragrafına sağ tıklayın → **Bu bloğu düzenle…** → otomatik seçilen bloğu sistem fontu ve arka plan eşleşmesiyle güncelleyin.
   - Araç Merkezi'nden **AI Belge Asistanı**nı açıp tek tıkla özet, sözleşme risk radarı (cezai şart / fesih) ve Türkçe soru-cevap özelliğini gösterin.

2. **Görsel & Metin PDF Karşılaştırma (`01_sozlesme_v1.pdf` ↔ `02_sozlesme_v2.pdf`)**
   - **Görsel ve metin karşılaştır** aracında iki dosyayı seçin.
   - Sayfa 2'deki ücret (`48.000 TL → 64.500 TL`) ve sayfa 3'teki fesih/cezai şart değişikliklerinin piksel fark haritasını gösterin.

3. **Tek Tıkla Kişisel Veri (PII) Karartma (*Sanitize & Ship*) (`01_sozlesme_v1.pdf`)**
   - **Belge Otopsisi** veya **Tek tıkla paylaşıma hazırla** aracını çalıştırın.
   - Sentetik TCKN, mod-97 IBAN, e-posta, telefon ve gömülü eki kalıcı olarak temizleyip yeni kopya üretin.

4. **Otomatik Form Algılama ve Önizleme (`03_basvuru_formu_duz.pdf`)**
   - Araç Merkezi / Şerit → **Otomatik form alanı algıla** tıklayın.
   - Önizleme penceresinde `Ad Soyad`, `Kurum`, `Tarih`, checkbox'lar ve `İmza` alanlarının türlerini kontrol edip tek tıkla doldurulabilir etkileşimli PDF formu oluşturun.

5. **PDF Sıkıştırma ve Space Audit (`04_gorsel_katalog_buyuk.pdf`)**
   - **PDF sıkıştır ve alan denetimi** aracında önce alan dağılımını (%90+ görsel) gösterin, ardından `Dengeli` veya `Web` profiliyle sıkıştırıp boyut kazancını izleyin.

6. **2D Alan ve Çevre Ölçümü (`05_mimari_plan_olcum.pdf`)**
   - **2D alan ve çevre ölçümü** aracıyla *Toplantı Odası* köşelerine tıklayıp alan (`m²` / `cm²`) ve çevre ölçümünü PDF'ye çokgen açıklaması olarak işleyin.

7. **Türkçe Çevrimdışı OCR (`06_taranmis_belge_ocr.pdf`)**
   - Önce metnin seçilemediğini gösterin; ardından **Dosya → Tarama ve OCR** ile Türkçe metin katmanı ekleyip arama yapın.

8. **5 Katmanlı Yapay Zeka İzi Denetçisi (`07_ai_izi_ornek_rapor.pdf`)**
   - **Yapay zeka izi kontrolü**nü açıp üstveri, Markdown sızıntısı, LLM klişeleri ve stilometrik ritim analizini çalıştırın; şüpheli cümleleri PDF üzerinde vurgulayın.

9. **Görünür PAdES Dijital İmza ve LTV/DSS Raporu (`01_sozlesme_v1.pdf` + `08_demo_sertifika.pfx`)**
   - **Sertifikalar ve dijital imza** penceresinden `08_demo_sertifika.pfx` dosyasını seçin (Parola: `demo1234`).
   - *Sayfaya görünür dijital imza kutusu yerleştir* seçeneğini açıp imzalayın; oluşan PDF'yi açıp **Güven kökü seç (`08_demo_kok_sertifika.pem`) → Belgedeki imzaları doğrula → Raporu Dışa Aktar (JSON/TXT)** akışını gösterin.
"""
    out = demo_dir / "SUNUM_REHBERI.md"
    out.write_text(guide, encoding="utf-8")
    return out


def verify_demo_pack(demo_dir: Path) -> None:
    from ai_detector import analyze_ai_traces
    from certificate_tools import verify_signatures
    from enterprise_tools import preview_pii_matches
    from form_engine import detect_form_field_candidates
    from pades_timestamp import sign_pades
    from pdf_compressor import compress_pdf
    from visual_diff import compare_visual

    v1 = demo_dir / "01_sozlesme_v1.pdf"
    v2 = demo_dir / "02_sozlesme_v2.pdf"
    flat_form = demo_dir / "03_basvuru_formu_duz.pdf"
    heavy = demo_dir / "04_gorsel_katalog_buyuk.pdf"
    floorplan = demo_dir / "05_mimari_plan_olcum.pdf"
    scan = demo_dir / "06_taranmis_belge_ocr.pdf"
    ai_doc = demo_dir / "07_ai_izi_ornek_rapor.pdf"
    pfx = demo_dir / "08_demo_sertifika.pfx"
    root_pem = demo_dir / "08_demo_kok_sertifika.pem"

    pii = preview_pii_matches(str(v1), validate_checksums=True)
    assert pii["total"] >= 4, f"Yetersiz PII tespiti: {pii}"

    diff = compare_visual(str(v1), str(v2))
    assert diff["changed_pages"] >= 2, f"Görsel fark bekleniyordu: {diff['changed_pages']}"

    candidates = detect_form_field_candidates(str(flat_form))
    assert len(candidates) >= 5, f"Form adayı yetersiz: {len(candidates)}"

    with fitz.open(str(scan)) as d_scan:
        assert d_scan[0].get_text("text").strip() == "", "Tarama PDF katmanında metin olmamalı!"

    with fitz.open(str(floorplan)) as d_plan:
        assert len(d_plan[0].get_drawings()) >= 5

    ai_res = analyze_ai_traces(str(ai_doc))
    assert ai_res["overall_score"] >= 70, f"AI skoru düşük kaldı: {ai_res['overall_score']}"

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        comp_out = tmp_dir / "comp.pdf"
        comp_res = compress_pdf(str(heavy), str(comp_out), profile="balanced")
        assert comp_res["saved_percent"] > 50.0, f"Sıkıştırma kazancı düşük: {comp_res}"

        signed_out = tmp_dir / "signed.pdf"
        sign_pades(str(v1), str(signed_out), str(pfx), "demo1234", visible=True, certify_level="no_changes")
        reps = verify_signatures(str(signed_out), [str(root_pem)])
        assert len(reps) == 1 and reps[0].intact and reps[0].valid and reps[0].trusted

    print(
        f"DEMO VERIFICATION OK: pii={pii['total']}, diff_pages={diff['changed_pages']}, "
        f"form_candidates={len(candidates)}, compress_saved={comp_res['saved_percent']}%, "
        f"ai_score={ai_res['overall_score']}, pades_trusted=True"
    )


def generate_all() -> None:
    DEMO_DIR.mkdir(parents=True, exist_ok=True)
    build_contracts(DEMO_DIR)
    build_flat_form(DEMO_DIR)
    build_heavy_catalog(DEMO_DIR)
    build_floorplan(DEMO_DIR)
    build_scanned_ocr(DEMO_DIR)
    build_ai_trace_sample(DEMO_DIR)
    build_demo_certificate(DEMO_DIR)
    write_presentation_guide(DEMO_DIR)
    verify_demo_pack(DEMO_DIR)


if __name__ == "__main__":
    generate_all()
