# Quantoria PDF Studio Pro — v1.0.0 (AGPL-3.0-or-later)

**Durum:** v1.0.0 Microsoft Store MSIX yayın adayı hazır (8/8 yayın kapısı `pass`, GNU AGPL-3.0-or-later açık kaynak lisansı). Yerel masaüstü PDF okuma, düzenleme, kalıcı redaksiyon, dijital imza, OCR ve inceleme özellikleri sunar.

## Kullanım

1. Windows 10/11 üzerinde ZIP içeriğini mevcut proje klasörüne kopyalayın (önce yedek alın).
2. `KUR_WINDOWS.bat` ile bağımlılıkları yükleyin (Python 3.11 / 3.12).
3. `BASLAT.bat` ile programı başlatın.
4. `TEST_ET.bat` ile otomatik çekirdek testlerini çalıştırın.
5. `EXE_OLUSTUR.bat` ile Windows EXE klasörü ve portable ZIP üretin. Bu varsayılan olarak `TEST_ONLY` çıktısıdır; `EXE_OLUSTUR.bat --release` yayın kapısını zorunlu kılar ve `RELEASE_CANDIDATE` üretir. Doğrudan dağıtımdan önce ayrıca Authenticode imzalayıp doğrulayın.
6. Store test paketi için `MSIX_OLUSTUR.bat 1.0.0.0`, yayın paketi için `MSIX_OLUSTUR.bat --release 1.0.0.0` kullanın. Windows SDK ve Partner Center kimlik bilgileri gerekir.

## Windows yayın durumu

EXE ve MSIX aynı `QuantoriaPDFStudio.spec` paketleme tanımını kullanır. Uygulama **GNU AGPL-3.0-or-later** açık kaynak lisansıyla sunulur; yayın paketine tam `LICENSE` ve `THIRD_PARTY_NOTICES.txt` dahil edilir. `EXE_OLUSTUR.bat --release` ve `store\BUILD_MSIX.ps1 -Release` çalıştırmadan önce kamuya açık kaynak deposu (`--agpl-repo-url`), canlı Windows UI/kurtarma testi, Store deneme/satın alma testi ve WACK sonuçlarının `release_evidence.json` içine işlenmiş olması gerekir.

## Çalışan kaynak kod kapsamı

- **Farklı kaydet / Dışa aktar (Ctrl+Shift+S):** PDF kopyası, DOCX (düzen ve tablolar / görünümü koru / sade metin), TXT, HTML, PNG, JPEG, WebP ve sayfa başına TIFF; sayfa aralığı, görsel çözünürlüğü ve kalite seçimi. Word için düzenlenebilir tablo ve görsel aktarımı veya sayfa görüntüsü seçilebilir. Görüntü modunda içerik doğrudan düzenlenemez; HTML sade metindir. OCR yapılmaz.
- **Belge Otopsisi:** paylaşım öncesi yerel inceleme, kişisel veri adayları, üstveri/ek/açıklama envanteri, bekleyen karartmalar, sayfaya gitme ve ham değer içermeyen JSON raporu. [Kullanım ve kapsam](./BELGE_OTOPSISI.md).
- PDF açma, sürekli dikey kaydırma, görünür sayfaları yükleme, sekmeler, sayfa küçük resimleri, yakınlaştırma, arama ve yazdırma
- Fareyle seçili metni Windows panosuna kopyalama, tek satırlık PDF metni değiştirme/silme (yeni dosyada), metin kutusu ve not ekleme
- Gerçek PDF highlight / underline / strikeout / squiggly açıklamaları (seçili alan üzerinde)
- Seçilen bölgeyi gerçek redaksiyonla kaldırma (yeni dosyada), sayfaya resim yerleştirme, üstveriyi temizleme ve kayıpsız yeniden kaydetme
- Birleştirme, bölme, sayfa çıkarma, silme, sıralama, döndürme, numaralandırma, filigran, şifreleme, PDF/PNG/TXT dışa aktarma

## Quantoria Pro Profesyonel Araçları (Workspace 2.0)

- **Çoklu Uzmanlık Profilleri & Bento Başlangıç Ekranı:** `Genel Stüdyo`, `Hukuk & KVKK`, `Akademik & AI` ve `Teknik & Form` çalışma modları arasında tek tıkla geçiş; etkileşimli sürükle-bırak alanı ve seçili profile göre uyarlanan araç kartları.
- **Komut Paleti (`Ctrl+Shift+P`) & Tek Tıkla Niş İş Akışları (Playbook):** Türkçe karakter-toleranslı hızlı komut/araç/yer imi/son belge arayıcısı ve Sözleşme Risk, KVKK Temizlik, Akademik AI+DOI ve Teknik Teslimat iş akışları (MD/JSON raporlu).
- **Akıllı Blok Metin Düzenleyici ve Vektör Çizim:** PDF üzerinde sağ tık → `Bu bloğu düzenle…` veya önizlemeden blok seçerek çok satırlı paragrafları sistem fontları ve otomatik arka plan rengi eşleştirmesiyle düzenleme; dikdörtgen, daire, ok, çizgi ve serbest kalem çizimleri.
- **Otomatik Form Alanı Algılama ve Toplu Üretim:** Çizgi, kutu ve onay işaretlerinden tek tıkla alan adaylarını tarama; etkileşimli önizleme penceresinden alan adı, etiket ve tür (`Metin`, `Onay Kutusu`, `İmza`) seçip PDF'ye ekleme; JSON/CSV form verisi aktarımı ve toplu mail-merge.
- **4 Sekmeli Yan Panel:** Küçük Resimler, Yer İmleri düzenleme, Yorum düzenleme/Markdown-TXT-CSV dışa aktarma ve Gömülü Ek Yönetimi (`Dosya Ekle` / `Kaydet` / `Sil`).
- **Görsel Sayfa Organizatörü ve PDF Sıkıştırma:** Sürükle-bırak sayfa sıralama, N-Up/kitapçık mühendisliği; Space Audit alan dağılımı ve DPI/JPEG görsel sıkıştırma.
- **PAdES-B / PAdES-T ve Çevrimdışı LTV Denetimi:** Görünür imza damgası, DocMDP sertifikasyon düzeyleri, RFC 3161 TSA desteği, PDF `/DSS` LTV incelemesi ve JSON/TXT imza raporu dışa aktarma.
- **Görsel PDF Diff, 2D Alan/Çevre Ölçümü, Preflight & PDF/A-2b ve Çevrimdışı AI Denetçisi:** Piksel fark haritası, çokgen alan/çevre ölçümü, tek tıkla PII karartma (*Sanitize & Ship*), çevrimdışı özet/Soru-Cevap ve 5 katmanlı Yapay Zeka İzi Denetçisi.
- **İmza Kasası, Gelişmiş Birleştirme/Filigran Stüdyosu ve Oturum Yönetimi:** Kalıcı yerel imza kasası (`SignatureVault`), Türkçe UTF-8 özel vektör damgalar, sayfa aralıklı + yer imli gelişmiş birleştirme (`MergeStudioDialog`), canlı önizlemeli metin/görsel filigran (`WatermarkStudioDialog`), başlangıçta sabitlenen belgeler (`★`) ve isteğe bağlı oturum geri yükleme.

## Açık sınırlamalar

- Word düzeyinde **tüm sayfa paragraf yeniden akıtma** ve XFA/PDF içi JavaScript çalıştırma yoktur; PDF sabit sayfa düzenlidir.
- Türkçe/İngilizce taranmış PDF OCR aracı vardır; fiziksel tarayıcı/TWAIN bağlantısı yoktur.
- Word'e düzenlenebilir dönüşümde karmaşık sayfalarda düzen farklılıkları olabilir. XLSX tablo ve görüntü tabanlı PPTX aktarımı vardır. Yerel PFX/P12 PAdES-B/PAdES-T imzalama ve PDF/A-2b dönüştürme vardır; çevrimiçi OCSP/CRL iptal denetimi, akıllı kart, PDF/UA etiketleme ve bulut e-imza henüz tamamlanmadı.
- Otomatik test paketi, canlı Windows masaüstü UI/kurtarma doğrulaması, WACK sertifikasyon testi (`PASS`), Microsoft Store 15 günlük deneme/satın alma akışı ve OSV bağımlılık CVE güvenlik taraması tamamlanmıştır; bağımsız üçüncü taraf sızma testi yapılmamıştır.
- Karartma işlemlerinden sonra çıktıyı inceleyin. Üstveri temizleme gizlilik garantisi değildir; gömülü dosyalar ayrıca gözden geçirilmelidir.
- Metin düzenlemede satır taşması ve font farklılıkları olabilir; kaynak dosya korunur.

## Teknik yapı

`main.py` PySide6 arayüzü, `pdf_core.py` PDF sayfa ve metin araçları, `pro_tools.py` açıklama/redaksiyon/görsel ve üstveri işlevleri, `tests/` otomatik doğrulama.

## Lisans ve mağaza

Quantoria PDF Studio Pro, **GNU Affero General Public License v3.0 or later (AGPL-3.0-or-later)** kapsamında özgür/açık kaynaklı yazılımdır (`LICENSE`). `PyMuPDF` AGPL-3.0, `PySide6` & `edge-tts` LGPL-3.0 (`--onedir`), gömülü `DejaVuSans` Bitstream Vera ve diğer yardımcı kütüphaneler MIT/BSD/Apache-2.0/MPL-2.0 ile lisanslıdır (`THIRD_PARTY_NOTICES.txt`). Microsoft Store paketi için Partner Center `IdentityName`/`Publisher` kimliği `release_evidence.json` içinde doğrulanmıştır.

## Arayüz dili

**Dil / Language** menüsünden **Türkçe** veya **English** seçin. Açık PDF sekmeleri korunarak menüler, araçlar, başlangıç ekranı, dışa aktarma kontrolleri ve yardım dili değişir. Seçim bu Windows kullanıcısı için sonraki açılışlarda hatırlanır. Dil paketleri yereldir; belge metni ve çıktı içeriği otomatik çevrilmez. İşletim sisteminin yerel dosya/yazdırma pencereleri sistem dilini kullanabilir.

## Genişletilmiş yerel araçlar

Araçlar → Tüm araçlar ile araç merkezini; Ctrl+K ile tercihleri açın. Yeni özellikler: Türkçe/İngilizce yerel OCR, form alanı hazırlama/doldurma, görsel imza, PDF damgaları, ölçekli 2D mesafe ölçümü, sesli okuma, tam ekran sunum, son kullanılanlar ve görüntüleme geçmişi, favoriler ve kayıtlı toplu iş akışları. XLSX çıktısı algılanan tablolardan oluşur; PPTX sayfa görüntüleridir. Görsel imza sertifikalı imza değildir.

Desteklenen tüm özelliklerin gerçek kapsamını ve sınırlarını [OZELLIK_KAPSAMI.md](OZELLIK_KAPSAMI.md) açıklar. Kaynak sürüm için BASLAT.bat kullanılır; eski EXE bu değişiklikleri kendiliğinden içermez.

Araçlar menüsünde **Kalıcı PDF dizini** ve **Sertifikalar ve dijital imza** bulunur. Dizin PDF metinlerini yerel SQLite dosyasında saklar; klasörleri değişikliklerden sonra güncelleyin. İmza aracı yeni dosyaya yazar ve mevcut çıktının üzerine yazmaz. PFX/P12 parolası saklanmaz. Doğrulama çevrimdışıdır; OCSP/CRL ve zaman damgası hizmeti içermez.

## Lisans ve paketler

Satış sürümü Microsoft Store içindir: 15 günlük Store denemesi ve ardından tek seferlik satın alma. Ücret ve bitiş tarihi Store’dan alınır; satın alma Microsoft’un ödeme ekranında yapılır. **Yardım → Lisans ve paketler** ekranında satın alma ve lisansı yenileme bulunur. Store paketi yerel lisans dosyası veya yerel deneme sayacından erişim açmaz. Partner Center kimliği, fiyatlandırma ve gerçek Store kurulumu testi yayından önce tamamlanmalıdır. [Microsoft Store kurulumu](store/MICROSOFT_STORE_KURULUM.md).

## Ek arayüz dilleri

Dil menüsünde Türkçe, English, Français, Español, 简体中文 (Basitleştirilmiş Çince), 日本語, Português ve العربية bulunur. Seçim kalıcıdır; açık belge içeriği ve form değerleri çevrilmez. Arapça arayüz sağdan sola yerleşir; PDF sayfaları aynalanmaz. Tüm 5 çalışma alanı şeridi (`Dosya`, `Düzenle`, `Sayfalar`, `İncele`, `Güvenlik`), ana menüler, başlangıç ekranı ve temel iletişim kutuları desteklenen 8 dile çevrilir; henüz çevrilmemiş gelişmiş açıklamalar İngilizceye döner. Çince/Japonca için kurulu Windows CJK fontları tercih edilir.

## Dile uygun sesli okuma

Varsayılan **Yerel (Çevrimdışı)** sesli okuma, metnin dilini sayfa bazında cihazda algılar ve Türkçe, İngilizce, Fransızca, İspanyolca, Çince, Japonca, Portekizce veya Arapça için kurulu Windows sesini (`WinRT` / `SAPI`) seçer; üst/alt sayfa bilgileri ile gezinme şeritlerini otomatik olarak atlar ve okunan cümleyi sayfada vurgular. İlgili ses yoksa okuma durur ve ses paketi yüklenmesi istenir; bu yerel modda metin internete gönderilmez. İsteğe bağlı **Neural Stüdyo (Çevrimiçi)** modu ve MP3/WAV Sesli Kitap dışa aktarma özelliği ise yalnızca kullanıcının açık veri aktarımı onayından sonra Microsoft Neural TTS hizmetini kullanır. Ctrl+K → Sesli okuma bölümünden motor, dil, hız ve atıf filtresi (`Cümle sonundaki kaynak atıflarını okuma`) yönetilebilir.

PDF üzerinde Ctrl basılıyken fare tekerleğini kendinize doğru çevirmek yakınlaştırır, ileri çevirmek uzaklaştırır. Ctrl olmadan normal kaydırma sürer. Yakınlaştırma %25–%400 aralığındadır ve üstteki yüzde alanına yansır.

Geliştirme sırasında BASLAT.bat tüm uygulanmış yerel özellikleri süre ve lisans sınırı olmadan açar. Pencere başlığında geliştirme modu belirtilir. Paketlenmiş müşteri EXE’sinde bu mod kullanılamaz; 15 günlük deneme ve lisans zorunluluğu korunur.
