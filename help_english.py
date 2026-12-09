"""Offline English help articles, keyed by stable topic identifiers."""
ARTICLES_EN = {
"start": ("Start with your first PDF", """<p>Choose <b>Open PDF</b> or press <b>Ctrl+O</b>. You can also drag a PDF into the window. Each document opens in a separate tab; <b>Session Restore</b> reopens tabs on launch and you can pin frequent files on Home.</p>
<p>Select File, Edit, Pages, Review or Security at the top. Use the left panel to navigate, Ctrl+F to search, and the live status bar for reading progress and zoom.</p>
<p>Use Tools → All tools for categories and favorites, or <b>Ctrl+Shift+P</b> for Command Palette. Ctrl+K opens preferences; F11 enters full screen. The Speech menu provides local WinRT/OneCore or optional Neural TTS. Forms and signatures supports <b>Form Designer</b>, field filling, auto-detection, and your saved <b>Signature &amp; Stamp Vault</b>; image signatures are not certified digital signatures. Read <a href="help:save">saving and undo</a> before editing. Press F1 to reopen this offline help center.</p>"""),
"save": ("Saving, backups and undo", """<p><b>PDF edits update the same file.</b> Changes are written to a temporary PDF and validated before replacing the open PDF. Ctrl+S explains automatic saving.</p>
<p>New documents and exports use their own output locations. Keep a separate backup before editing important documents.</p>
<p>Ctrl+Z undoes; Ctrl+Y or Ctrl+Shift+Z redoes. Up to 20 PDF operations per file are kept during this session. History is deleted when the application closes and is not a permanent backup.</p>
<p>When a text field has focus, undo applies to that field.</p>"""),
"selection": ("Select, correct and annotate text", """<p>Drag across selectable PDF text, double-click a word, or <b>triple-click to select an entire paragraph</b>. Copy with Ctrl+C or use the context menu / floating bar to edit, block-edit, translate, or read aloud. The Annotations menu includes multi-color highlights, underlines, strike-throughs, vector shapes, notes, and Watermark Studio.</p>
<p>Smart Block Text Editor preserves multi-line paragraphs with automatic background matching; still review the page afterwards.</p>
<p>Text in scanned images cannot be selected directly. See <a href="help:no-text">text selection problems</a>.</p>"""),
"pages": ("Organize pages and merge PDFs", """<p>The Pages menu lets you insert blank pages or pages from another PDF, duplicate, move, rotate and delete pages. Rotation includes 90° clockwise, 90° counterclockwise and 180°.</p>
<p>Drag thumbnails in the left panel, then choose <b>Pages → Apply order from left panel</b>.</p>
<p>Split PDF creates smaller documents. Exporting selected pages creates a separate PDF. Use File → Merge PDFs to combine documents.</p>
<p>Deleting or reordering pages updates the open file. See <a href="help:save">undo and backups</a>.</p>"""),
"export": ("Save as: Word, text and images", """<p>Open <b>File → Save as / Export</b> or press Ctrl+Shift+S. Choose PDF, DOCX, XLSX tables, image-based PPTX, TXT, HTML, PNG, JPEG, WebP or TIFF; select all pages, the current page or a range such as 1,3-5.</p>
<p>Image exports support 72–300 DPI. JPEG/WebP have quality controls. Each page becomes a separate image; existing image files are not overwritten.</p>
<p>Word defaults to <b>Layout and tables</b>, which creates editable text, tables and images. Complex layouts may vary. <b>Preserve appearance</b> inserts page images; text and tables cannot be edited directly. <b>Plain text</b> exports selectable text only.</p>
<p>TXT and HTML omit original images and layout. Use File → Scan and OCR to create a searchable PDF locally; verify recognition results. Entirely textless selections cannot produce plain-text exports; Word appearance mode supports scanned pages.</p>
<p>The source PDF is preserved. A full PDF copy is byte-for-byte identical; check signatures and links in page-subset PDFs. Cancel stops staged work. Saved paths are listed when complete.</p>"""),
"search": ("Search documents and compare PDFs", """<p>Press Ctrl+F, enter text and press Enter. Use F3 for the next match and Shift+F3 for the previous match.</p>
<p>Review → Search a folder searches PDFs in a selected folder and can export CSV results. Unreadable files are reported separately.</p>
<p>Compare two PDFs requires exactly two files. It compares extracted text line by line; it does not compare images, layout or meaning. Displayed differences are limited to the first 250 lines.</p>"""),
"audit": ("Check a document before sharing", """<p>Open Document preflight under Review or Security. Wait for scanning, filter by priority, select a finding and go to its page to verify it. A completed report can be saved as JSON.</p>
<p>Checks include email, checksum-valid Turkish identity and TR IBAN candidates, metadata, attachments, annotations, pending redactions, form fields and links.</p>
<p>The source is preserved. Reports omit raw text and field values but contain the filename and findings. OCR, attachment content and signature validity are not checked. No findings does not guarantee safety.</p>"""),
"redaction": ("Permanent redaction and metadata cleanup", """<p>Select sensitive text, then use the permanent redaction command under Security. It removes PDF content in the selected area rather than drawing a black overlay.</p>
<p>The same file is updated. Check appearance and search results afterwards; nearby images and drawings can be affected.</p>
<p>Remove metadata deletes document information fields and XMP. It does not remove all document text, form values or attachments.</p>
<p>Document preflight finds pending redaction annotations; it cannot automatically detect all text hidden under black shapes.</p>"""),
"translation": ("Translate text and documents in 18 languages", """<p>Select text, right-click and choose <b>Translate selected text</b>, or use <b>Review → Document Translation (Ctrl+Shift+L)</b> and <b>Bilingual PDF Translation</b> for full documents across 18 languages including Auto Detect.</p>
<p>Offline <b>Argos Translate</b> keeps all text on your device, while online providers request confirmation before sending text. Hyphenated line wraps are automatically normalized before translation.</p>
<p>Selected-text translation never alters the source PDF. Use the <b>Language</b> menu to switch the interface across all 8 UI languages without changing document text. See <a href="help:translation-error">translation troubleshooting</a>.</p>"""),
"privacy": ("Which operations use the internet?", """<p>Viewing, editing, searching, exporting and document preflight run locally. Help and system information are also local.</p>
<p>MyMemory and Google translation send selected text to external services. DOI checking sends DOI identifiers to Crossref. These operations request confirmation first.</p>
<p>Argos works offline after model installation; downloading models needs internet. Interface language switching uses local translations and sends no content.</p>
<p>The system summary excludes PDF names, document text, passwords and user folders. Review copied information before sharing.</p>"""),
"no-text": ("Cannot select text or find matches", """<p>Try selecting a word. Scanned pages may have no text layer. Review → Document analysis shows how many pages have no text.</p>
<p>Try a shorter search phrase; line breaks and PDF encoding can affect matching.</p>
<p>Use File → Scan and OCR to create a searchable PDF locally; verify recognition results. Open the new searchable PDF after OCR; existing text pages are skipped. Exporting PNG images does not perform OCR.</p>"""),
"save-error": ("Cannot save or file is read-only", """<p>Check that the PDF and its folder are writable. Close the file in other applications. For cloud or network issues, copy the file to a writable local folder.</p>
<p>Ensure sufficient disk space for temporary PDFs and session history. Read the error and check the file before retrying.</p>
<p>See <a href="help:save">saving and backups</a>.</p>"""),
"translation-error": ("Translation connection or model error", """<p><b>Online:</b> Check internet, VPN and proxy settings. A service limit may have been reached; try less text or another provider.</p>
<p><b>Offline:</b> Install both Argos and the required source/target language model. The source distribution includes CEVRIMDISI_MODEL_KUR.bat. Installing the component alone does not install language models.</p>
<p>For a missing Google client, use AKILLI_ARACLAR_KUR.bat in the source distribution. Translation results do not automatically modify documents.</p>"""),
"password-error": ("Cannot open a password-protected PDF", """<p>Enter the correct document opening password. Check capitalization and keyboard layout.</p>
<p>If the password is unknown, ask the document owner. The application does not crack passwords. If an unencrypted file also fails, try a known-good copy.</p>
<p>Security → PDF password protection creates a separate encrypted output.</p>"""),
"limits": ("Supported features and known limitations", """<p>Quantoria PDF Studio Pro provides PDF viewing, session restore, triple-click paragraph selection, smart block text &amp; vector editing, range-aware Merge Studio, live-preview Watermark Studio, local Signature &amp; Stamp Vault, PAdES-B/T signing, PDF/A-2b export, 18-language translation, hardened AI Document Assistant, and Speech Studio.</p>
<p>Full Word-style whole-page reflow, XFA / PDF JavaScript execution, online OCSP/CRL revocation servers, external trust lists, and PDF/UA tagging are not provided.</p>
<p>Document preflight and 5-layer AI trace findings are decision-support heuristics, not security certificates or authorship proof. Local spelling suggestions are not a complete Turkish morphological spelling checker.</p>"""),
"legal": ("Independence, Standards & Open-Source License (AGPLv3)", """<p><b>Quantoria PDF Studio Pro</b> is an independent, open-source desktop PDF application built on open ISO 32000 PDF and ISO 19005-2 (PDF/A-2b) standards. It is not affiliated with, sponsored by, or endorsed by any third-party PDF software vendor or trademark holder.</p>
<p>Copyright (C) 2026 Quantoria Labs. This program is free software licensed under the <b>GNU Affero General Public License v3.0 or later (AGPL-3.0-or-later)</b>. It is distributed <b>WITHOUT ANY WARRANTY</b>; you may inspect, modify, and redistribute the Corresponding Source under the same license.</p>
<p>The full license text, source code details, and third-party notices are included in <code>LICENSE</code>, <code>THIRD_PARTY_NOTICES.txt</code>, <code>assets/DEJAVU_LICENSE.txt</code>, and <code>ICONS_LICENSE.md</code>.</p>"""),
"about": ("About Quantoria PDF Studio", """<p><b>Quantoria PDF Studio — Workspace 2.0</b></p><p>An independent desktop workspace to open, edit, translate, sign, and inspect PDFs locally.</p>
<p>Workspace 2.0 includes session restore, pinned documents on Home, live reading progress and zoom slider status bar, Signature &amp; Stamp Vault, Merge &amp; Watermark Studios, 18-language translation, header/footer-skipping Speech Studio, and a security-hardened AI Assistant.</p>
<p>Copy an environment summary from System information for support. Nothing is sent automatically.</p>
<p><a href="help:limits">Features and limitations</a> · <a href="help:privacy">Data and internet use</a> · <a href="help:legal">Independence &amp; trademark notice</a></p>"""),
}
