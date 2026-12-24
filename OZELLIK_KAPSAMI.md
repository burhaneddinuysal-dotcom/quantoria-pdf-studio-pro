# Quantoria PDF Studio Pro — Özellik Kapsamı ve Teknik Sınırlar

Bu belge Quantoria PDF Studio Pro masaüstü uygulamasının gerçek yerel yeteneklerini, desteklenen ISO 32000 PDF standartlarını ve açık teknik sınırları belgeler.

## Bağımsız Yazılım ve Standart Uyumluluğu

Quantoria PDF Studio Pro, ISO 32000 PDF standardı ve ISO 19005-2 (PDF/A-2b) arşiv uyumluluğu üzerine kurulu bağımsız bir masaüstü uygulamasıdır; üçüncü taraf PDF markalarıyla hiçbir ticari ya da kurumsal bağlantısı yoktur.

## Çekirdek ve Workspace 2.0 Yetenekleri

- **Oturum Kurtarma ve Ana Ekran Sabitleme:** Açık sekmeleri, aktif sayfa ve yakınlaştırma düzeylerini parolasız güvenli biçimde hatırlar; sık kullanılan belgeleri başlangıç ekranına sabitleme ve canlı durum çubuğu üzerinden okuma ilerlemesi / okuma süresi / yakınlaştırma kaydırıcısı sunar.
- **Görsel Sayfa Organizatörü ve Gelişmiş PDF Birleştirme:** Çoklu seçim, sürükle-bırak yeniden sıralama, sayfa bazlı 90°/180° döndürme, çoğaltma, silme, boş sayfa veya harici PDF ekleme; sayfa aralığı seçmeli ve otomatik yer imli çoklu PDF birleştirme.
- **Filigran Stüdyosu (Canlı Önizlemeli):** Metin (tam Unicode/Türkçe destekli) ve görsel (PNG/JPEG) filigranlar için açı, opaklık, boyut, renk, çoklu konum / döşeme (tile) ve sayfa aralığı desteği.
- **İmza ve Damga Kasası:** Görsel imzaları ve özel metin damgalarını yerel kasada saklama; standart ve özel PDF damgaları ile ölçekli 2D mesafe, alan ve çevre ölçümü.
- **PDF Sıkıştırma ve Alan Denetimi (Space Audit):** Görsel/font/ek/açıklama boyut analizi; Web, Dengeli, Baskı ve Gri Tonlama profilleriyle gerçek görsel örnekleme ve JPEG/PNG sıkıştırma.
- **4 Sekmeli Quantoria Studio Yan Paneli ve Okuma Modları:** Sayfalar, Yer İmleri, Yorumlar (düzenleme, silme, Markdown/TXT/CSV dışa aktarma) ve Gömülü Ekler (ekleme, kaydetme, silme); El Aracı, Çift Sayfa / Kitap görünümü, Sayfaya Sığdır, F4 panel aç/kapa ve Karanlık Arayüz Teması.
- **Güvenlik Merkezi ve Tek Tıkla Paylaşıma Hazırla (*Sanitize & Ship*):** AES-256 kullanıcı/sahip parolası, yazdırma/kopyalama/düzenleme/açıklama izin kısıtlamaları, parola kaldırma; Belge Otopsisi ile bağlantılı tek adımda PII (sağlama doğrulamalı TCKN/IBAN/Luhn kart) kalıcı karartma, üstveri/ek/güvensiz bağlantı temizliği, form düzleştirme ve opsiyonel sıkıştırma.
- **Görünür PAdES-B / PAdES-T Dijital İmza ve Sertifikasyon:** RFC 3161 TSA zaman damgası, DocMDP sertifikasyon düzeyleri (`NO_CHANGES` / `FILL_FORMS`) ve Türkçe UTF-8 destekli görünür imza damga kutusu (opsiyonel imza görselli).
- **Çoklu Biçimden PDF Oluşturucu ve Çeviri Motoru:** Metin/Markdown, yerel HTML, Word (`.docx`) ve şablonlardan PDF üretimi; 18 dilde doküman ve çift dilli ayna PDF çevirisi (Argos Translate çevrimdışı + isteğe bağlı çevrimiçi sağlayıcılar).
- **Akıllı Blok Düzenleyici, Etkileşimli Formlar, Bates ve AI Risk Radarı:** Tıklanabilir sayfa önizlemeli blok metin düzenleme, radyo/tarih/sayı/imza alanları, çoklu dosya ardışık Bates numaralandırma, senkronize Görsel PDF Diff, 5 katmanlı Yapay Zeka İzi Denetçisi ve yerel güvenlik kalkanlı AI Belge Asistanı.
- **Gelişmiş Yerel Sesli Okuma (Speech Studio):** Windows WinRT OneCore çevrimdışı ve Microsoft Neural TTS desteği; atıf, üstbilgi, altbilgi ve sayfa kenarı menü atlama, canlı takip vurgusu ve MP3/WAV sesli kitap üretimi.
- **Canlı Önizlemeli Yazdırma Stüdyosu:** Kağıt boyutu ve yazdırma kenar boşluğu çerçevesiyle canlı sayfa önizlemesi; otomatik dikey/yatay yönlendirme, sayfaya sığdır / gerçek boyut (%100) / büyük sayfaları küçült ölçekleme, özel sayfa aralığı, tek/çift ve ters sıra filtreleri, gri tonlama, 150–300 DPI kalite seçimi ve yerel yazıcı sürücüsü özellikleri entegrasyonu.

## Özellik Matrisi ve Açık Sınırlar

| Araç / Modül | Quantoria durumu ve sınırı |
|---|---|
| PDF oluşturma & birleştirme | Görsellerden ve çoklu biçimden (Markdown/HTML/DOCX/şablon) PDF üretimi; sayfa aralığı seçmeli ve otomatik yer imli birleştirme. CAD/multimedya dönüşümü yoktur. |
| Sayfaları organize et & mühendislik | Görsel Sayfa Organizatörü + kırpma, A4/Letter boyutlandırma, N-Up ve kitapçık dizilimi. |
| PDF'yi düzenle | Akıllı Blok Metin Düzenleyici (otomatik arka plan eşleştirme, sistem fontları), tek satırlık metin düzenleme, üçlü tıkla paragraf seçimi, görsel ve vektör çizim. Word gibi tüm sayfa akış yeniden dizgisi yoktur. |
| PDF'yi dışa aktar | PDF, DOCX, XLSX (algılanan tablolar), PPTX (sayfa görüntüleri), TXT, HTML, PNG, JPEG, WebP ve TIFF. |
| Tarama ve OCR | Taranmış PDF'lere yerel Türkçe/İngilizce OCR var. Fiziksel tarayıcı/TWAIN bağlantısı yoktur. |
| Bulut e-imza servisleri | Üçüncü taraf bulut e-imza hesapları entegre edilmemiştir; tüm imzalar yerel PFX/P12 ile uygulanır. |
| Form Tasarla & Doldur | Etkileşimli PDF form alanlarını doldurma, düzleştirme, **Form Tasarla** aracıyla manuel alan ekleme ve **Otomatik Form Algılama**; JSON/CSV veri aktarımı ve toplu mail-merge. XFA ve PDF içi JavaScript hesaplamaları çalıştırılmaz. |
| Sertifikalar (PAdES) | PFX/P12 ile görünür/görünmez PAdES-B ve RFC 3161 TSA PAdES-T imzalama, DocMDP, çevrimdışı `/DSS` LTV denetimi ve JSON/TXT rapor. Çevrimiçi OCSP/CRL, harici güven listesi (external trust list) güncellemesi ve akıllı kart donanımı yoktur. |
| PDF standartları (PDF/A) | Yerel **Preflight ve PDF/A-2b** dönüştürme/denetimi ile Belge Otopsisi vardır. Tam PDF/X ve PDF/UA etiket doğrulaması henüz yoktur. |
| Toplu İşlem Akışı | Kayıtlı toplu iş akışları (üstveri temizleme, filigran, numaralandırma, PII karartma, PDF/A-2b, sıkıştırma) ve yerel JSON işlem raporu vardır. |
| Kalıcı PDF dizini | SQLite FTS5 yerel tam metin araması; parolalı dosyalar atlanır. |
| Sesli okuma | Windows WinRT/OneCore çevrimdışı sesler + isteğe bağlı Neural TTS; atıf ve üst/alt menü atlama. |
| Yazdırma ve önizleme | Canlı kağıt önizlemeli yazdırma penceresi, sayfa aralığı/tek-çift/ters sıra, otomatik yönlendirme, gri tonlama ve 150–300 DPI çıktı vardır. Prepress renk ayrımı (CMYK/spot) yoktur. |

## Dijital İmza ve OCR Referansları

- Dijital imza motoru: `pyHanko 0.31` (varsayılan güven kökü listesi boştur; kullanıcı güven kökünü yerel olarak seçer).
- OCR modelleri: `tesseract-ocr/tessdata_fast` 4.1.0 ([assets/tessdata/README.md](assets/tessdata/README.md)).
