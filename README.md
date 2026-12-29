<div align="center">

<img src="store/listing/AppIcon_300x300.png" width="96" alt="Quantoria PDF Studio Pro Icon" />

# Quantoria PDF Studio Pro

**Local-first, open-source Windows 10/11 desktop PDF reader, editor, redactor, signer, OCR & Read Aloud studio — with no subscription.**

*Yerel odaklı, açık kaynak (GNU AGPL-3.0-or-later), aboneliksiz Windows 10/11 PDF okuma, düzenleme, kalıcı karartma, dijital imza, OCR ve sesli okuma stüdyosu.*

<p>
  <a href="https://apps.microsoft.com/detail/9P7L3C3Q7T46?cid=github">
    <img src="https://img.shields.io/badge/Microsoft%20Store-Free%20%26%20Open%20Source-0078D4?style=for-the-badge&logo=microsoftstore&logoColor=white" alt="Get it from Microsoft Store — Free & Open Source" />
  </a>
  <a href="LICENSE">
    <img src="https://img.shields.io/badge/License-AGPL--3.0--or--later-2ea043?style=for-the-badge" alt="License: AGPL-3.0-or-later" />
  </a>
  <img src="https://img.shields.io/badge/Platform-Windows%2010%2F11%20x64-0078D6?style=for-the-badge&logo=windows" alt="Windows 10/11 x64" />
  <img src="https://img.shields.io/badge/UI%20Languages-8%20Languages-6f42c1?style=for-the-badge" alt="8 UI Languages" />
  <img src="https://img.shields.io/badge/Tests-512%20passed-16a34a?style=for-the-badge" alt="Tests: 512 passed" />
</p>

<p>
  <a href="#screenshots">Screenshots</a> •
  <a href="#key-features">Key Features</a> •
  <a href="#türkçe-özet">Türkçe Özet</a> •
  <a href="#run-or-build-from-source">Build from Source</a> •
  <a href="https://sites.google.com/view/quantoria-labs/quantoria-pdf-studio-pro">Privacy Policy</a>
</p>

</div>

---

## Screenshots

| Home Dashboard & Quick Playbooks | Multi-Tab Workspace & Studio Panel |
| :---: | :---: |
| <img src="store/listing/screenshots/en/01_home_dashboard.png" alt="Home Dashboard" /> | <img src="store/listing/screenshots/en/02_document_workspace_contract.png" alt="Document Workspace" /> |
| **Offline Read Aloud & Sentence Highlight** | **High-Contrast Dark Reading Theme** |
| <img src="store/listing/screenshots/en/03_read_aloud_speech_bar.png" alt="Read Aloud Speech Bar" /> | <img src="store/listing/screenshots/en/04_dark_theme_visual_catalog.png" alt="Dark Theme" /> |

<p align="center">
  <img src="store/listing/screenshots/en/05_tool_center.png" width="80%" alt="Unified Tool Center with 50+ PDF Tools" />
</p>

---

## Key Features

| Area | Highlights |
| :--- | :--- |
| **Reading & Workspace 2.0** | Multi-tab viewer, continuous / facing / **Split View**, **Light / Dark / Sepia / Night** reading filters, **Command Palette (`Ctrl+K`)**, reading progress & resume, pinned documents, session workspaces, non-blocking toast cards |
| **Pages & Studio Tools** | **Pages sidebar right-click context menu**, `Ctrl`/`Shift` multi-select & smart **Save / Save order** button, **progressive background thumbnails**, **bookmark/link/form-preserving page operations** (PyMuPDF engine), **selection-first safe Delete Pages** with source/page/impact confirmation, drag-and-drop **Grid Page Organizer**, range & bookmark **Merge Studio**, live-preview **Watermark Studio** |
| **Editing, Annotations & Forms** | **Interactive Add Text Studio** (transparent background, embedded Turkish `DejaVuSans` font, live preview, `0°/90°/180°/270°` rotation-aware coordinates, edit/move/delete CRUD & PyMuPDF+PDFium verification), block text editing with font preservation, highlights/underlines/strikeouts/sticky notes, **ISO 32000-1 threaded replies, review statuses, revision history & PDF comment merging**, interactive forms & JSON/CSV mail-merge |
| **Security & Digital Signatures** | **Dirty state tab indicator (`●`) with Save/Discard/Cancel close guard**, **signed-PDF status banner & overwrite warning**, AES-256 password protection, **word-boundary-clamped permanent redaction (Mark / Preview / Apply)**, **Safe Save target confirmation & SHA-256 crash-recovery backups**, fault-tested atomic saves, local **Signature Vault**, PFX/P12 **PAdES-B / PAdES-T** signing (HTTPS RFC 3161 TSA) & offline LTV/CRL inspection |
| **Academic, Export & OCR** | Export to **DOCX**, **XLSX**, **PPTX**, HTML, TXT & PNG/JPEG/WebP/TIFF; **APA 7 table extractor** & **APA 7 / BibTeX / RIS** citations; **adaptive offline TR/EN OCR** (despeckle, auto-deskew, two-column reading order, **confidence indicator & manual correction copy**); **grounded Turkish/English AI citations** with local-vs-cloud transparency; pixel-level **Visual PDF Diff** |
| **8 Languages, Read Aloud & Accessibility** | Full UI in **Türkçe, English, Français, Español, 简体中文, 日本語, Português, العربية** (RTL-aware, **localized Qt dialog buttons**). **Simplified workspace ribbons (`≤ 6` primary buttons + `More` dropdown)**, **WCAG AA contrast (`≥ 4.5:1`)** & keyboard focus rings. Offline Windows Read Aloud with live sentence highlighting; instant **Translation Popover** & reliable Windows printing |

---

## Install (Microsoft Store — Free & Open Source)

Download the signed, auto-updating Windows 10/11 (x64) MSIX package from the Microsoft Store:

👉 **[Quantoria PDF Studio Pro on Microsoft Store](https://apps.microsoft.com/detail/9P7L3C3Q7T46?cid=github)**

- **Model:** Free & Open Source (**0 TL / no subscription / no license purchase popup**).
- **Source Code:** Complete corresponding source code is published here under **GNU AGPL-3.0-or-later**.

---

## Türkçe Özet

**Quantoria PDF Studio Pro (`v1.0.4`)**, Windows 10/11 için geliştirilmiş yerel odaklı, açık kaynak (**GNU AGPL-3.0-or-later**), tamamen ücretsiz ve aboneliksiz bir masaüstü PDF çalışma alanıdır.

- **Okuma ve Çalışma Alanı:** Sekmeli görüntüleyici, sürekli/çift sayfa ve **Bölünmüş Görünüm (Split View)**, **Sepya / Gece Okuma** kağıt filtreleri, **Komut Paleti (`Ctrl+K`)**, kaldığı sayfadan devam etme, çalışma oturumu kaydetme, Windows yazdırma donma/kırpılma düzeltmesi ve sağ altta kilitlemeyen bildirim kartları.
- **Sayfa Yönetimi:** Sol **Sayfalar** panelinde küçük resim **sağ tık menüsü**, `Ctrl`/`Shift` ile çoklu seçim, akıllı **Kaydet / Sıralamayı kaydet** butonu, arka planda kademeli küçük resim üretimi; ayrıca **Görsel Sayfa Düzenleyici**, **Gelişmiş Birleştirme Stüdyosu** ve canlı önizlemeli **Filigran Stüdyosu**.
- **Düzenleme, İşbirliği ve Akademik Araçlar:** Yazı tipi uyumlu blok metin düzenleme, **ISO 32000-1 yanıt zincirli yorumlar**, inceleme durumları, revizyon geçmişi ve PDF yorum birleştirme, etkileşimli PDF form doldurma, **APA 7 tablo çıkarıcı**, tek tıkla **APA 7 / BibTeX / RIS** alıntı & kaynakça kopyalama, **sayfa atlamalı Türkçe/İngilizce AI alıntıları** (yerel/bulut işlem şeffaflığıyla) ve anlık çeviri kartı (Popover).
- **Güvenlik, Kurtarma ve Dijital İmza:** AES-256 parola koruması, kelime sınırı hassasiyetli **kalıcı karartma (İşaretle / Önizle / Uygula)**, **Güvenli Kayıt** hedef dosya onayı, **SHA-256 yedekleme / çökme sonrası kurtarma** ve harici değişiklik çakışma koruması, tek tıkla **PII / üstveri temizliği** (*Sanitize & Ship*), yerel **İmza/Damga Kasası**, PFX/P12 ile **PAdES-B / PAdES-T** (HTTPS RFC 3161 TSA) imzalama ve çevrimdışı LTV/CRL denetimi.
- **Dışa Aktarma, OCR ve 8 Dilde Sesli Okuma:** DOCX / XLSX / PPTX / TXT / HTML / PNG / JPEG / WebP / TIFF dışa aktarma, **uyarlamalı çevrimdışı TR/EN OCR** (eğiklik düzeltme, düşük kalite temizleme, iki sütunlu okuma sırası), piksel düzeyinde görsel PDF farkı haritası, 2B alan/çevre ölçümü, 8 dilde arayüz ve üst/alt bilgi atlayan çevrimdışı Windows sesli okuma.
- **Gizlilik ve İsteğe Bağlı Çevrimiçi Araçlar:** Tüm temel belge işlemleri ve yerel sesli okuma cihazınızda çalışır. İsteğe bağlı çevrimiçi özellikler (Neural TTS, çevrimiçi çeviri, Crossref DOI sorgusu, HTTPS TSA) yalnızca kullanıcının açık işlemi ve onayıyla çalışır.

Ayrıntılı özellik ve sınır dökümü için: [OZELLIK_KAPSAMI.md](OZELLIK_KAPSAMI.md) • [BELGE_OTOPSISI.md](BELGE_OTOPSISI.md) • [Gizlilik Politikası](https://sites.google.com/view/quantoria-labs/quantoria-pdf-studio-pro)

---

## Known Limitations / Açık Sınırlamalar

- Full Word-style whole-page reflow, legacy XFA forms, and embedded PDF JavaScript execution are not supported.
- Offline PFX/P12 PAdES-B/PAdES-T signing and PDF/A-2b export are supported; online OCSP/CRL revocation checks, smart cards, PDF/UA tagging, and cloud e-signatures are not yet implemented.
- Automated tests (`512 passed`, `2026-12-30`) passed on `pypdf 7.4.2`. WACK certification (`OVERALL_RESULT=PASS`) was completed on `v1.0.3.0` (`2026-12-29`) and should be re-run on `v1.0.4.0` via `store\RUN_WACK_TEST.ps1`. Interactive live Windows desktop UI sign-off was last completed on `v1.0.0.0` (`2026-12-16`) and real-user testing of `v1.0.4.0` is still recommended before calling a build production-final.
- Fresh OSV dependency CVE audit (`2026-12-29`, `85` packaged dependencies — [security_audit_report.json](store/security_audit_report.json)): `0` high or reachable vulnerabilities after upgrading `pypdf` to `7.4.2` (fixing `GHSA-vxwm-8m4v-3m2w` / `CVE-2026-150312`); `1` unpatched moderate upstream advisory remains in `Pillow 13.0.0` (`GHSA-rr9w-vmjp-9cg9` / `CVE-2026-137940`, `PIL.ImageMath`, which is not imported or used in this codebase). No independent third-party penetration test has been conducted.
- Always review redacted output files manually. Metadata sanitization and heuristic AI-trace findings are decision-support aids, not absolute legal or security guarantees.

---

## Run or Build from Source

```bat
:: 1. Install dependencies (Python 3.11 / 3.12 on Windows 10/11)
KUR_WINDOWS.bat

:: 2. Run from source (development mode)
BASLAT.bat

:: 3. Run automated test suite
TEST_ET.bat

:: 4. Build Windows EXE bundle (release gate verified)
EXE_OLUSTUR.bat --release

:: 5. Build Microsoft Store MSIX package (requires Windows SDK)
MSIX_OLUSTUR.bat --release 1.0.4.0
```

### Architecture Overview
- `main.py` — PySide6 desktop shell, workspace ribbons, split view, command palette & dialogs
- `ui_document_tab.py` — Interactive PDF canvas, virtual rendering, 4-tab sidebar (Pages context menu, Bookmarks, Comments, Attachments)
- `pdf_core.py` & `pro_tools.py` — Page engineering, text extraction, annotations, redaction & metadata tools
- `pades_timestamp.py` & `certificate_tools.py` — PFX/P12 PAdES-B/T digital signing (HTTPS RFC 3161 TSA)
- `tests/` — Automated pytest regression, security, IP-compliance & 8-language suite (`512 passed`)

---

## License & Legal Notices

**Quantoria PDF Studio Pro** is free and open-source software licensed under the **[GNU Affero General Public License v3.0 or later (AGPL-3.0-or-later)](LICENSE)**.

- `PyMuPDF` (`fitz`): GNU AGPL-3.0 (compatible with this repository's AGPL-3.0-or-later license)
- `PySide6` / `shiboken6` & `edge-tts`: LGPL-3.0 (dynamically packaged via `--onedir`)
- `pypdf`, `pypdfium2`, `ReportLab`, `pyHanko`, `pdf2docx`, `python-docx`, `python-pptx`, `openpyxl`, `cryptography`, `Pillow`, `NumPy`, `winrt-*`: BSD / Apache-2.0 / MIT / MPL-2.0
- Bundled `DejaVuSans` font: Bitstream Vera / Arev license ([assets/DEJAVU_LICENSE.txt](assets/DEJAVU_LICENSE.txt))
- Bundled OCR models (`eng`, `tur`): Apache-2.0 ([assets/tessdata/LICENSE](assets/tessdata/LICENSE))
- Original vector icons: CC0-1.0 ([ICONS_LICENSE.md](ICONS_LICENSE.md))
- Complete notices: [THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt)

*Quantoria PDF Studio Pro is independent software compatible with ISO 32000 and ISO 19005-2 (PDF/A-2b) standards and is not affiliated with any third-party PDF vendor.*
