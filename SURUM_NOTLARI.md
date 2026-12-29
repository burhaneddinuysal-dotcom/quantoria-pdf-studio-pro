# Quantoria PDF Studio Pro — Sürüm Notları

## v1.0.4.0 (2026-12-30)

- **P0 — Metin Ekle Kök Neden Düzeltmesi & Stüdyo (`text_box_dialog.py`, `pdf_core.py`):** Önceki `pypdf` `FreeText` (`AP=null`, `#fff6d7` opak sarı zemin, gömülü Unicode yazı tipi eksikliği) nedeniyle oluşan boş sarı kutu / görünmez yazı hatası giderildi. PyMuPDF tabanlı gömülü `DejaVuSans.ttf`, varsayılan **%100 şeffaf zemin**, `0°/90°/180°/270°` döndürme uyumlu koordinat eşlemesi (`derotation_matrix` + `rotate=rot`), tıklama/sürükleme ile canlı önizleme, ekle/düzenle/taşı/sil CRUD (`/QuantoriaTextBox BDC...EMC`) ve kayıt sonrası **bağımsız PyMuPDF + PDFium çıktı doğrulaması** eklendi.
- **P0 — Güvenli Sayfa Silme Akışı (`main.py`):** Önce sayfa seçimi alınır, ardından kaynak dosya adı/yolu, silinecek sayfa numaraları ve sayfa sayısı etkisi (`3 → 2`) gösterilerek onay istenir; varsayılan olarak **güvenli yeni kopya** oluşturulur (aynı dosyaya yazma açık tercih gerektirir). Oturum içi geri al/yinele korunur; oturum kapandıktan sonra geri dönüş için doğrulanmış yedek önerilir.
- **P0 — Dosya Güvenliği, Kirli Durum & İmzalı PDF Koruması (`ui_document_tab.py`, `certificate_tools.py`, `main.py`):** Sekme başlığında kirli durum göstergesi (`●`), kapatma/çıkışta **Kaydet / Vazgeç / İptal** koruması, dijital imza durum şeridi (sağlam vs değiştirilmiş/geçersiz), imzalı PDF üzerine yazma uyarısı ve `ENOSPC`/izin/kilitli dosya/kesintili kayıt hata enjeksiyonu testleri eklendi. Kapanmış PDFium belgesinde `is_dirty()` kaynaklı teardown çökmesi giderildi.
- **P0 — Tutarlı Diyalog Dili (`ui_languages.py`, `language_catalog_global.py`):** Qt standart diyalog butonları (`&Yes`, `&No`, `OK`, `Cancel`, `Save`, `Discard`, `Close`, `Apply`) Türkçe modda (`Evet`, `Hayır`, `Tamam`, `İptal`, `Kaydet`, `Vazgeç`, `Kapat`, `Uygula`) ve diğer 7 dilde tutarlı yerelleştirildi.
- **P1 — Temel İş Akışları, Şerit Sadeleştirme, Erişilebilirlik & OCR (`page_tools.py`, `main.py`, `ui_theme.py`, `ocr_tools.py`, `ocr_dialog.py`):** Sayfa ekleme/çoğaltma/taşıma/planlama işlemleri PyMuPDF'e taşınarak **yer imleri (TOC eşlemesi), bağlantılar, form alanları ve ekler** korundu (`analyze_page_op_impact` eklendi). Çalışma alanı şeritleri en sık kullanılan `≤ 6` ana buton + **`Diğer`** açılır menüsü ile sadeleştirildi; WCAG AA kontrast (`≥ 4.5:1`), `12px` okunabilir etiketler ve `2px` odak halkaları uygulandı. OCR'a sezgisel **güven göstergesi** ve **elle düzeltme** paneli eklendi.
- **P2 — 10-Kategori Performans ve Regresyon Korpusu (`tests/test_p2_performance_corpus.py`):** Metin, tarama, form, imzalı, AES-256 şifreli, bozuk, 100 sayfalık, dönük ve çoklu fontlu PDF'lerde açma/arama/kaydetme süreleri, bellek (tepe `239.28 MiB`) ve toplu işlem özeti ölçüldü.
- **Doğrulama:** `pytest -q` → **`512 passed, 1 warning (4m 13s)`**. Not: WACK en son `v1.0.3.0` (`2026-12-29`) üzerinde `PASS` almıştır; `v1.0.4.0` MSIX üzerinde yeniden çalıştırılması ve canlı masaüstü kullanıcı testi önerilir.

## v1.0.3.0 (2026-12-29)

- **Güvenlik Yaması (`pypdf 7.4.2`):** `pypdf 7.1.1` sürümündeki yüksek öncelikli CMap bellek tüketimi açığı (`GHSA-vxwm-8m4v-3m2w` / `CVE-2026-150312`) giderildi; `requirements.txt` alt sınırı `pypdf[crypto]>=7.2,<8` olarak güncellendi ve OSV bağımlılık taraması yenilendi (`0` yüksek/erişilebilir zafiyet; `Pillow 13.0.0` `ImageMath` bildirimi kod tabanında kullanılmıyor).
- **Redaksiyon Güvenliği (KOMUT 01):** Kelime sınırı hassasiyetiyle komşu satır koruması ve **İşaretle / Önizle / Uygula** adımları ayrıldı; varsayılan olarak yeni kopya oluşturma ve çıktı doğrulama eklendi.
- **Güvenli Kayıt, Geri Alma ve Kurtarma (KOMUT 02–03, 18):** Hedef dosya onayı, SHA-256 yedekleme, çökme sonrası kurtarma kopyası, canlı oturum kontrol noktası ve harici değişiklik/çakışma uyarısı eklendi.
- **Uyumluluk, Formlar ve Güven Denetimi (KOMUT 04, 07–10):** Çok motorlu PDF uyumluluk test kümesi, AES-256 şifreli form uyumluluğu, karmaşık form (XFA/JS) sınır beyanı, çevrimdışı CRL/DSS sertifika güven denetimi ve PDF/UA erişilebilirlik ön denetimi tamamlandı.
- **Notlar, Arama, Seçim ve Performans (KOMUT 05–06, 11–14):** Yapışkan not yönetimi, arka plan işlem ilerlemesi, yüksek kontrastlı metin seçimi, TR/EN dil ve hata mesajı tutarlılığı, OCR önerili arama ve arka planda kademeli küçük resim üretimi eklendi.
- **Gelişmiş OCR ve Metin Düzenleme (KOMUT 15):** Düşük kaliteli tarama temizleme, otomatik eğiklik düzeltme (deskew), iki sütunlu okuma sırası ve metin düzenlemede özgün yazı tipi koruma / taşma denetimi iyileştirildi.
- **İşbirliği ve Akademik / AI Araçları (KOMUT 16–17):** ISO 32000-1 yanıt zincirli yorumlar, inceleme durumu, revizyon geçmişi ve PDF yorum birleştirme; Türkçe/İngilizce alıntı-kaynakça çıkarımı, sayfa atlamalı AI alıntıları ve şeffaf yerel/bulut veri bildirimi eklendi.
- **Doğrulama:** `490 passed` otomatik test, **`v1.0.3.0` MSIX WACK sertifikasyonu (`OVERALL_RESULT=PASS`, `2026-12-29`)** ve paketli EXE manifest/kurtarma/soğuk başlatma duman testi geçti.

## v1.0.2.0 (2026-12-25)

- Windows yazdırma sırasında yaşanan GIL donması ve GDI kırpılma sorunu giderildi.
- Ücretsiz ve açık kaynak (`GNU AGPL-3.0-or-later`, `free_edition=True`) dağıtım modeline geçildi; açılışta görünen Microsoft Store satın alma/deneme penceresi kaldırıldı.

## v1.0.1.0 (2026-12-24)

- Sol **Sayfalar** paneline küçük resim sağ tık bağlam menüsü, `Ctrl`/`Shift` ile çoklu seçim ve sürüklenen yeni sayfa sırasını tek tıkla kaydeden **Kaydet / Sıralamayı kaydet** butonu eklendi.

## v1.0.0.0 (2026-12-16)

- İlk Microsoft Store (`QuantoriaLabs.QuantoriaPDFStudioPro`) sürümü yayınlandı.
- WACK sertifikasyonu (`PASS`), canlı Windows masaüstü UI ve kurtarma doğrulaması (`2026-12-16`) tamamlandı.
