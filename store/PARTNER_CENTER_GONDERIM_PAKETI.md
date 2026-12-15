# Microsoft Partner Center — Submission 1 Doldurma Paketi (`9P7L3C3Q7T46`)

Bu rehber, Partner Center'da **Quantoria PDF Studio Pro** (`9P7L3C3Q7T46`) başvurunuzun **6 sekmesini** sırayla ve karakter limitlerine birebir uygun düz metinlerle doldurmanız için hazırlanmıştır.

> **Önemli Not:** Partner Center'daki kopyala-yapıştır kutuları düz metin bekler (`**` veya backtick işaretleri eklemeyin). Aşağıdaki tüm kod blokları doğrudan kopyalanıp yapıştırılmaya hazırdır.

---

## Doğrulanmış Paket Kimliği (Referans)
- **Store ID:** `9P7L3C3Q7T46`
- **Package/Identity/Name:** `QuantoriaLabs.QuantoriaPDFStudioPro`
- **Package/Identity/Publisher:** `CN=EE9ABCD7-7741-4245-87AB-9DD8EB3F9F70`
- **PublisherDisplayName:** `Quantoria Labs`
- **Package Family Name (PFN):** `QuantoriaLabs.QuantoriaPDFStudioPro_k1gw5b5tdvmry`

---

## Sekme 1 — Pricing and availability (Fiyatlandırma ve Kullanılabilirlik)

1. **Markets (Pazarlar):** Tüm desteklenen ülkeler/bölgeler (veya hedeflemek istediğiniz pazarlar).
2. **Visibility (Görünürlük — ilk Store testi için kritik!):**
   - Gerçek Store kurulumunda 15 günlük deneme ve satın alma testini yapmak için ilk gönderimde:
     **`Make this product available but not discoverable in the Store`** seçin (Direct link / Private audience).
   - Store testi ve kamuya açık AGPLv3 kaynak kod deposu yayını tamamlandıktan sonraki final yayında **`Discoverable (Public)`** seçeneğine geçin.
3. **Price (Fiyat):**
   - Mutlaka **ücretli, tek seferlik satın alma (One-time purchase)** olarak belirleyin (ör. `$19.99` veya `$29.99` USD kademesi).
   - **Ücretsiz (`Free`) veya Abonelik (`Subscription`) seçmeyin** — uygulamadaki `Windows.Services.Store` lisans kapısı ücretli + 15 günlük deneme modeline göre çalışır.
4. **Free trial (Ücretsiz deneme):**
   - **`Time-limited`** → **`15 days`** seçin.

---

## Sekme 2 — Properties (Özellikler)

- **Category (Kategori):** `Productivity` *(İsteğe bağlı alt kategori / ikincil: `Utilities & tools`)*
- **Privacy policy URL:**
  ```text
  https://sites.google.com/view/quantoria-labs/quantoria-pdf-studio-pro
  ```
- **Website:**
  ```text
  https://sites.google.com/view/quantoria-labs/quantoria-pdf-studio-pro
  ```
- **Support contact info / Email:**
  ```text
  quantorialabs@gmail.com
  ```
- **System requirements / Device family:** Windows 10 version 19041.0 or higher (x64) / Windows 11.
- **Hardware / Accessibility:** Özel donanım zorunluluğu yok; klavye kısayolları, yüksek kontrast / koyu tema ve `PerMonitorV2` DPI ölçekleme desteklenir.

---

## Sekme 3 — Age ratings (IARC Yaş Derecelendirmesi)

IARC anketi açıldığında:
- **Kategori:** `Utility, Productivity, Communication, or Other`
- **Şiddet / Korku / Yetişkin İçerik / Kumar / Madde Kullanımı:** `No`
- **Kullanıcılar arası sohbet / paylaşım / canlı konum:** `No`
- **Digital Purchases (Dijital Satın Alma):** `Yes` *(Microsoft Store üzerinden 15 günlük deneme sonrası tek seferlik tam sürüm satın alma)*
- **Beklenen Sonuç:** `Everyone / 3+`

---

## Sekme 4 — Packages (Paketler)

- **İlk gizli Store testi için yüklenecek dosya:**
  `I:\Drive'ım\Quantoria PDF Studio Pro\dist\QuantoriaPDFStudio_1.0.0.0_x64_TEST_ONLY.msix`
  *(Yerel WACK kopyasıyla birebir aynı içerik ve kimlik: `C:\Temp\quantoria_wack\QuantoriaPDFStudio_1.0.0.0_x64_PartnerCenter.msix`)*
- **Desteklenen cihaz ailesi (Device family):** Yalnızca **`Windows.Desktop` (Windows 10/11 Desktop x64)** işaretli bırakın (Mobile / Xbox / HoloLens işaretlemeyin).
- *(Not: Partner Center yüklediğiniz imzasız MSIX'i kendi Store sertifikasıyla imzalar. Final mağaza yayını öncesinde kamuya açık AGPLv3 kaynak kod deposu adresi (`--agpl-repo-url`) ve canlı kontroller girildikten sonra `--release` MSIX ile son güncelleme yapılır.)*

---

## Sekme 5 — Store listings (`English (en-US)` & `Türkçe (tr-TR)`)

> **Mağaza Görselleri / Logolar (her iki dil için ortak veya eklenebilir):**
> - Uygulama İkonu / Poster: `I:\Drive'ım\Quantoria PDF Studio Pro\store\listing\AppIcon_300x300.png` (`300x300`)
> - Store Karesi: `I:\Drive'ım\Quantoria PDF Studio Pro\store\listing\StoreTile_1080x1080.png` (`1080x1080`)
> - Geniş Logo: `I:\Drive'ım\Quantoria PDF Studio Pro\store\listing\Wide310x150Logo.png` (`310x150`)

### A) `English (en-US)` Listing (Düz Metin — Limitlere Uygun)

**Product name:**
```text
Quantoria PDF Studio Pro
```

**Short description** *(89 / 200 karakter)*:
```text
Read, edit, merge, sign, redact, convert, and listen to PDF documents locally on Windows.
```

**Description** *(düz metin)*:
```text
Quantoria PDF Studio is an independent Windows 10/11 desktop PDF workspace built for fast reading, document editing, privacy sanitization, and cryptographic signing — with local-first execution on your PC.

Key Capabilities:
- Fast Reading & Workspace: Multi-tab continuous or facing-page viewer, 4-tab sidebar (Thumbnails, Bookmarks, Comments, Attachments), pinned documents, session restore, triple-click paragraph selection, and crisp Light & Dark themes.
- Page & Watermark Studios: Drag-and-drop page organization, per-file range and bookmark merging, split, extract, rotate, crop, N-Up, booklet engineering, Bates numbering, and live-preview UTF-8 text or image watermarks.
- Editing, Annotations & Forms: Edit text blocks, add highlights, underlines, strikeouts, sticky notes, vector shapes, automatically detect interactive PDF form fields, fill forms, and import or export form data via JSON/CSV.
- Security, Redaction & PAdES Signatures: AES-256 encryption, permanent redaction, one-click privacy sanitization and PII cleanup, local Signature Vault and custom vector stamps, plus PFX/P12 PAdES-B / PAdES-T digital signatures with offline LTV inspection.
- Export, Local OCR & Visual Compare: Export to DOCX (layout, visual, or text), XLSX, PPTX, TXT, HTML, and PNG/JPEG/WebP/TIFF; offline Turkish/English OCR; pixel-level visual PDF comparison; and 2D area & perimeter measurement.
- 8 Interface Languages & Multilingual Read Aloud: Full UI support in English, Türkçe, Français, Español, 简体中文, 日本語, Português, and العربية. Offline Windows Read Aloud skips headers, footers, and navigation strips while highlighting each sentence; optional Neural TTS and MP3/WAV audiobook export run only after explicit user confirmation.

Trial & Licensing:
Includes a 15-day time-limited free trial followed by a one-time purchase via Microsoft Store (no recurring subscription).

Important Notes:
- Editable DOCX conversion and block text editing results depend on underlying PDF structure; legacy XFA and embedded PDF JavaScript execution are not supported.
- Core PDF processing and offline Windows speech stay on your device; optional online features (Neural TTS, online translation, Crossref DOI lookup, HTTPS RFC 3161 TSA) require explicit user action and consent.
- Independent open-source software compatible with ISO 32000 and ISO 19005-2 (PDF/A-2b) standards, licensed under GNU AGPL-3.0-or-later (source: https://github.com/burhaneddinuysal-dotcom/quantoria-pdf-studio-pro).
```

**Product features** *(Partner Center'daki 8 madde kutusuna tek tek yapıştırın; her biri <= 200 karakter)*:
1. `Local-first PDF viewer with tabs, continuous/facing layouts, search & Dark theme`
2. `Advanced Merge Studio, page organizer, split, rotate, crop, N-Up, Bates & watermarks`
3. `Block text editing, annotations, vector shapes & interactive form fill (JSON/CSV)`
4. `AES-256 encryption, permanent redaction & one-click PII metadata sanitization`
5. `Local Signature Vault & PFX/P12 PAdES-B / PAdES-T digital signing with LTV inspection`
6. `Export to DOCX, XLSX, PPTX, HTML, TXT & images plus local TR/EN OCR and visual diff`
7. `Offline Windows Read Aloud skipping headers/footers with sentence highlighting`
8. `8 interface languages: EN, TR, FR, ES, ZH-CN, JA, PT, AR with 15-day Store trial`

**Search terms** *(7 adet, her biri <= 30 karakter)*:
1. `PDF editor`
2. `PDF reader`
3. `merge PDF`
4. `PDF digital signature`
5. `PDF redaction`
6. `PDF to Word converter`
7. `offline OCR PDF`

**Copyright and trademark info:**
```text
© 2026 Quantoria Labs. Licensed under GNU AGPL-3.0-or-later (open source; full license & notices included).
```

**Desktop Ekran Görüntüleri (`1920x1080` PNG — `store\listing\screenshots\en\`):**
1. `01_home_dashboard.png` — *Caption:* `Local-first Home hub with quick PDF playbooks and tools`
2. `02_document_workspace_contract.png` — *Caption:* `Multi-tab PDF workspace with sidebar navigation and Studio panel`
3. `03_read_aloud_speech_bar.png` — *Caption:* `Offline Windows Read Aloud with live sentence highlighting`
4. `04_dark_theme_visual_catalog.png` — *Caption:* `High-contrast Dark theme for comfortable PDF reading`
5. `05_tool_center.png` — *Caption:* `Unified Tool Center with 50+ PDF editing, security, and export tools`

---

### B) `Türkçe (tr-TR)` Listing (Düz Metin — Limitlere Uygun)

**Product name:**
```text
Quantoria PDF Studio Pro
```

**Short description** *(109 / 200 karakter)*:
```text
PDF belgelerini bilgisayarınızda okuyun, düzenleyin, birleştirin, imzalayın, seslendirin ve güvenle paylaşın.
```

**Description** *(düz metin)*:
```text
Quantoria PDF Studio, Windows 10/11 için tasarlanmış bağımsız bir masaüstü PDF görüntüleme, düzenleme ve belge güvenliği stüdyosudur. Tüm temel belge işlemleri cihazınızda yerel olarak çalışır.

Öne Çıkan Özellikler:
- Okuma, Sekmeler ve Arama: Birden çok PDF'i sekmelerde açın, sürekli veya yan yana sayfa düzeniyle okuyun, yer imi/yorum/ek panellerini yönetin, metin içinde hızla arayın ve Açık/Koyu tema arasında geçiş yapın.
- Sayfa Düzenleme ve Stüdyo Araçları: Sayfaları sürükle-bırak ile yeniden sıralayın, sayfa aralığı ve yer imi koruyan Gelişmiş Birleştirme Stüdyosu ile birleştirin, bölün, döndürün, kırpın, N-Up/kitapçık düzenleyin, sayfa numarası / Bates ekleyin ve canlı önizlemeli UTF-8 metin/görsel filigran uygulayın.
- Metin, Form ve Vektör Düzenleme: Paragrafa üç tıkla seçim, blok metin düzenleme, vurgulama/alt çizgi/yapışkan not ekleme, vektör çizimler ve etkileşimli PDF formlarını otomatik algılayıp doldurma (JSON/CSV içe-dışa aktarım).
- Güvenlik, Kalıcı Redaksiyon ve PAdES İmza: AES-256 parola koruması, kalıcı karartma (redaksiyon), tek tıkla PII temizleme (Sanitize & Ship), yerel İmza Kasası ve özel vektör damgalar, PFX/P12 ile PAdES-B / PAdES-T dijital imzalama ve çevrimdışı LTV doğrulaması.
- Dönüştürme, OCR ve Görsel Karşılaştırma: DOCX (düzen/görünüm/metin), XLSX, PPTX, TXT, HTML, PNG/JPEG/WebP/TIFF dışa aktarma; yerel Türkçe/İngilizce OCR; piksel farkı haritası ve 2B alan/çevre ölçümü.
- 8 Dilde Arayüz ve Çok Dilli Sesli Okuma: Türkçe, English, Français, Español, 简体中文, 日本語, Português ve العربية arayüz desteği; üst/alt bilgi ile menü şeritlerini atlayan çevrimdışı yerel Windows sesli okuma (isteğe bağlı onaylı Neural TTS ve MP3/WAV Sesli Kitap desteğiyle).

Deneme ve Satın Alma:
15 günlük ücretsiz süreli deneme sonrasında Microsoft Store üzerinden tek seferlik satın alma gerekir (abonelik yoktur).

Önemli Notlar ve Şeffaflık:
- Düzenlenebilir DOCX aktarımı ve metin düzenleme sonuçları PDF yapısına göre değişebilir; eski XFA ve PDF içi JavaScript çalıştırılmaz.
- Varsayılan belge işlemleri ve yerel Windows sesli okuma tamamen çevrimdışıdır; Neural TTS, çevrimiçi çeviri, Crossref DOI sorgusu ve HTTPS zaman damgası yalnızca kullanıcının açık işlemi ve onayıyla çalışır.
- ISO 32000 ve ISO 19005-2 (PDF/A-2b) standartlarıyla uyumlu, GNU AGPL-3.0-or-later lisanslı bağımsız açık kaynak yazılımdır (kaynak kodu: https://github.com/burhaneddinuysal-dotcom/quantoria-pdf-studio-pro).
```

**Product features** *(8 madde kutusu, her biri <= 200 karakter)*:
1. `Sekmeli PDF okuyucu, sürekli/çift sayfa düzeni, hızlı arama ve Koyu tema`
2. `Gelişmiş Birleştirme Stüdyosu, sayfa düzenleme, bölme, N-Up, Bates ve filigran`
3. `Blok metin düzenleme, vurgulama, çizim ve otomatik PDF form doldurma`
4. `AES-256 şifreleme, kalıcı karartma (redaksiyon) ve tek tıkla PII temizleme`
5. `Yerel İmza Kasası ve PFX/P12 ile PAdES-B / PAdES-T dijital imzalama`
6. `DOCX, XLSX, PPTX, HTML, görsel dışa aktarma, yerel TR/EN OCR ve görsel kıyaslama`
7. `Üst/alt bilgi atlayan çevrimdışı Windows sesli okuma ve cümle takibi`
8. `8 dilde arayüz (TR, EN, FR, ES, ZH-CN, JA, PT, AR) ve 15 günlük Store denemesi`

**Search terms** *(7 adet, her biri <= 30 karakter)*:
1. `PDF düzenleyici`
2. `PDF okuyucu`
3. `PDF birleştirme`
4. `PDF imzalama`
5. `PDF karartma`
6. `PDF Word çevirme`
7. `çevrimdışı OCR`

**Copyright and trademark info:**
```text
© 2026 Quantoria Labs. GNU AGPL-3.0-or-later altında açık kaynaklıdır (tam lisans metni pakete dahildir).
```

**Masaüstü Ekran Görüntüleri (`1920x1080` PNG — `store\listing\screenshots\tr\`):**
1. `01_home_dashboard.png` — *Açıklama:* `Yerel odaklı Başlangıç merkezi, hızlı iş akışları ve belge araçları`
2. `02_document_workspace_contract.png` — *Açıklama:* `Sekmeli PDF çalışma alanı, kenar çubuğu ve Stüdyo yan paneli`
3. `03_read_aloud_speech_bar.png` — *Açıklama:* `Cümle vurgulu çevrimdışı Windows sesli okuma çubuğu`
4. `04_dark_theme_visual_catalog.png` — *Açıklama:* `Göz yormayan yüksek kontrastlı Koyu Tema okuma modu`
5. `05_tool_center.png` — *Açıklama:* `50+ PDF düzenleme, güvenlik ve dışa aktarma aracını toplayan Araç Merkezi`

---

## Sekme 6 — Submission options & Notes for certification

- **Publish option:** İlk sertifikasyonda **`Hold release` / `Publish product manually after certification`** önerilir.
- **Notes for certification** alanına doğrudan yapıştırın:

```text
Quantoria PDF Studio Pro — Certification & Testing Notes

1. Justification for runFullTrust (Windows.FullTrustApplication):
Quantoria PDF Studio Pro is a native Windows desktop PDF editor, viewer, and digital signing utility packaged via Desktop Bridge (PySide6 / Qt6 + local PDF rendering libraries pypdfium2, PyMuPDF, and pypdf). It requires runFullTrust for the following core user-initiated local workflows:
- Local file system read/write access when the user opens, edits, encrypts (AES-256), permanently redacts, exports, or saves PDF documents via standard Windows file dialogs or the .pdf FileTypeAssociation.
- Atomic crash-recovery backup creation and verified replacement alongside the user-selected PDF file (creating and cleaning up a temporary same-directory recovery copy during saves).
- Local cryptographic operations (PFX/P12 digital signing, local PKCS#12 verification, and optional Windows Speech WinRT / System.Speech offline read-aloud).
- Desktop HWND-bound Store licensing and in-app purchase integration via Windows.Services.Store (StoreContext initialized with the main window handle).

2. Account / Login & Test Instructions:
- No account registration or sign-in is required to test the application.
- Trial and full-license state is managed exclusively by Microsoft Store (Windows.Services.Store — 15-day time-limited trial + one-time purchase).
- All core PDF viewing, editing, page organization, AES-256 encryption, metadata cleanup, permanent redaction, local OCR, and offline Read Aloud work 100% locally offline without contacting any external servers.
- Optional online tools (Microsoft Edge Neural TTS, online text translation, Crossref DOI lookup, custom HTTPS RFC 3161 TSA timestamping, custom external AI endpoint) remain completely idle unless explicitly invoked AND confirmed by the user via in-app consent prompts.
- Privacy Policy URL: https://sites.google.com/view/quantoria-labs/quantoria-pdf-studio-pro
- Support Contact: quantorialabs@gmail.com
```
