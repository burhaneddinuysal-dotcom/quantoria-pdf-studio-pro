# Microsoft Partner Center Sertifikasyon Notları (`runFullTrust` & IARC)

Bu dosya, **Quantoria PDF Studio Pro** uygulamasını Microsoft Partner Center'a gönderirken doldurulması gereken **Notes for certification** alanını ve **IARC / Store Özellikleri** yanıtlarını hazır sunar.

---

## 1. "Notes for certification" Alanına Yapıştırılacak İngilizce Metin

Partner Center'da **Submission → Packages / Submission options → Notes for certification** kutusuna doğrudan aşağıdaki metni yapıştırın:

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

---

## 2. Store Özellikleri ve IARC Yaş Derecelendirmesi Hızlı Rehberi

- **Kategori:** `Productivity` (Üretkenlik) veya `Utilities & tools`
- **Desteklenen 8 Dil (`Package/Resources` ile birebir):** `tr-TR`, `en-US`, `fr-FR`, `es-ES`, `zh-CN`, `ja-JP`, `pt-PT`, `ar-SA`
- **Uygulama İçi Ekran Görüntüleri:**
  - Türkçe masaüstü (`1920x1080`): `store\listing\screenshots\tr\01..05.png`
  - İngilizce masaüstü (`1920x1080`): `store\listing\screenshots\en\01..05.png`
- **IARC Yaş Derecelendirmesi (Tipik Yanıtlar — `Everyone / 3+`):**
  - Şiddet / korku / kumar / yetişkin içerik / kullanıcılar arası sohbet / konum paylaşımı: **Hayır**
  - Uygulama içi dijital ürün satın alma var mı?: **Evet** (Microsoft Store üzerinden tek seferlik tam sürüm kilidi açma; 15 günlük ücretsiz deneme sonrası)
  - Kullanıcı gizlilik ve veri paylaşımı: **Telemetri/reklam SDK'sı yok; belge verisi cihazda işlenir**
- **Sistem Gereksinimleri:** Windows 10 (19041.0+) veya Windows 11, x64 (64-bit)
