# Quantoria PDF Studio Pro — 5 Dakikalık Canlı Sunum Rehberi

> **Önemli Not:** Sunum öncesi açık tüm yerel Pro özelliklerini kilitsiz göstermek için `BASLAT.bat` ile başlatın.
> `dist\QuantoriaPDFStudio\QuantoriaPDFStudio.exe` müşteri dağıtım sürümüdür ve Microsoft Store lisans/deneme kilidiyle açılır.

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
