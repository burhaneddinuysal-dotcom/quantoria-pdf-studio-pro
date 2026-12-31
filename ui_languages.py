"""Offline interface translations. Document text and editable field values are never translated."""
from functools import lru_cache
import re
import os
from pathlib import Path

from PySide6.QtCore import QObject, QEvent, QSettings, QTimer, QSignalBlocker, Signal, Qt, QLocale
from PySide6.QtGui import QAction, QFontDatabase
from PySide6.QtWidgets import (
    QApplication, QWidget, QLabel, QAbstractButton, QLineEdit, QPlainTextEdit, QTextEdit, QComboBox,
    QTabBar, QToolBar, QGroupBox, QStatusBar, QListWidget, QTableWidget, QTreeWidget, QProgressBar,
)
try:
    from shiboken6 import isValid as _qt_is_valid
except ImportError:
    def _qt_is_valid(_obj):
        return True

from language_catalog_global import LANGUAGE_NAMES, CATALOGS, translate_english

LANGUAGES = {"tr": "Türkçe", "en": "English", **LANGUAGE_NAMES}
LANGUAGE_CHOICES = {"system": "Sistem dilini kullan", **LANGUAGES}

def system_language():
    """Match supported UI languages; unsupported Windows languages use English."""
    name = QLocale.system().name().replace("_", "-").lower()
    if name.startswith("zh"):
        return "zh-CN"
    base = name.split("-")[0]
    return base if base in LANGUAGES else "en"

EN = {}
def _catalog(pairs):
    for line in pairs.strip().splitlines():
        source, target = line.split(" | ", 1)
        EN[source] = target

_catalog("""
Dosya | File
Düzenle | Edit
Sayfalar | Pages
İncele | Review
Güvenlik | Security
Yardım | Help
Dil / Language | Language
Başlangıç | Home
PDF aç | Open PDF
PDF Aç | Open PDF
PDF aç… | Open PDF…
PDF gerekli | PDF required
Önce bir PDF açın. | Open a PDF first.
PDF birleştir | Merge PDFs
PDF birleştir… | Merge PDFs…
Görsellerden PDF | Images to PDF
Görsellerden PDF oluştur… | Create PDF from images…
Kaydet (otomatik) | Save (automatic)
Farklı kaydet / Dışa aktar… | Save as / Export…
Dışa aktar | Export
Dışa Aktar | Export
Tüm biçimler… | All formats…
Metin dosyası… | Text file…
PNG görselleri… | PNG images…
Seçili sayfalar… | Selected pages…
Yazdır… | Print…
Yazdır | Print
Etkin sekmeyi kapat | Close current tab
Geri al | Undo
Yeniden yap | Redo
Alternatif yeniden yap | Alternative redo
Kopyala | Copy
Kes | Cut
Yapıştır | Paste
Sayfadaki tüm metni seç | Select all text on page
Seçili metni değiştir… | Replace selected text…
Seçili metni sil | Delete selected text
Kelime düzenleme | Word editing
Kelime değiştir… | Replace word…
Kelime sil… | Delete word…
Boş sayfa ekle… | Insert blank page…
Başka PDF’den ekle… | Insert from another PDF…
Sayfaları çoğalt… | Duplicate pages…
Sayfaları taşı… | Move pages…
Sol paneldeki sırayı uygula | Apply order from left panel
90° sağa döndür | Rotate 90° clockwise
90° sola döndür | Rotate 90° counterclockwise
180° döndür | Rotate 180°
Sayfa numarası ekle… | Add page numbers…
Seçilen sayfaları dışa aktar… | Export selected pages…
PDF böl… | Split PDF…
Sayfaları sil… | Delete pages…
Açıklamalar | Annotations
Yapışkan not ekle… | Add sticky note…
Metin kutusu ekle… | Add text box…
Görsel ekle… | Insert image…
Vurgula | Highlight
Altını çiz | Underline
Altını Çiz | Underline
Üstünü çiz | Strike through
Kalıcı karart… | Permanently redact…
Belge Otopsisi | Document preflight
Belge otopsisi… | Document preflight…
Belge Analizi | Document analysis
Belge analizi | Document analysis
Belgeyi analiz et… | Analyze document…
Klasörde Toplu Ara | Search a folder
Klasörde toplu ara… | Search a folder…
2 PDF Karşılaştır | Compare two PDFs
İki PDF karşılaştır… | Compare two PDFs…
Üstveri | Metadata
Üstveriyi göster | Show metadata
Üstveri temizle… | Remove metadata…
Üstveri Temizle | Remove metadata
Şifrele | Encrypt
Parola koruması… | Password protection…
Kalıcı Karart | Permanently redact
Optimize Et | Optimize
PDF optimize et… | Optimize PDF…
Yardım merkezi | Help center
Klavye kısayolları | Keyboard shortcuts
Sorun giderme | Troubleshooting
Sistem bilgileri | System information
Quantoria hakkında | About Quantoria
Önceki sayfa | Previous page
Sonraki sayfa | Next page
Uzaklaştır | Zoom out
Yakınlaştır | Zoom in
Genişliğe sığdır | Fit width
Sayfa numarası | Page number
Yakınlaştırma yüzdesi | Zoom percentage
Belgede ara…  Ctrl+F | Search document…  Ctrl+F
PDF içinde ara | Search PDF
Bul | Find
Önceki | Previous
Sonraki | Next
Hızlı erişim | Quick access
Çalışma alanları | Workspaces
Çalışma alanı araçları | Workspace tools
Gezinme ve arama | Navigation and search
İhtiyacınız olan araç grubuna geçin | Switch to the tools you need
25–400 arası yüzde yazın ve Enter’a basın. | Enter a percentage from 25 to 400 and press Enter.
Birleştir | Merge
Farklı Kaydet | Save As
Farklı kaydet | Save as
Metin Değiştir | Replace text
Metin Ekle | Add text
Görsel Ekle | Insert image
Boş Sayfa | Blank page
PDF’den Ekle | Insert PDF
Sil | Delete
Çoğalt | Duplicate
Taşı | Move
Sırala | Reorder
Döndür | Rotate
PDF’de Ara | Search PDF
PDF böl | Split PDF
Kelime düzelt | Correct word
Filigran | Watermark
Metni çıkar | Extract text
Aracı aç | Open tool
BELGE ARAÇLARI | DOCUMENT TOOLS
Belgelerinizi tek çalışma alanında açın, düzenleyin ve dönüştürün. İşlemler cihazınızda yapılır. | Open, edit and convert your documents in one workspace. Processing takes place on your device.
Paylaşmadan önce gizlilik ve belge kontrolleri | Privacy and document checks before sharing
Çıkar • sil • sırala • döndür | Extract • delete • reorder • rotate
Belgeyi küçük PDF dosyalarına ayır | Split a document into smaller PDF files
AES-256 ile şifreli PDF oluştur | Create an AES-256 encrypted PDF
PDF metnini bul, düzelt veya sil | Find, correct or delete PDF text
Tüm sayfalara filigran koy | Add a watermark to all pages
PDF • Word • metin • HTML • görseller | PDF • Word • text • HTML • images
Seçilebilir PDF metnini TXT yap | Export selectable PDF text to TXT
Sayfaları otomatik numaralandır | Automatically number pages
İPUCU  PDF dosyasını bu pencereye sürükleyip bırakarak da açabilirsiniz.     Ctrl+O: Aç  •  Ctrl+F: Ara  •  Ctrl+P: Yazdır | TIP  You can also drag a PDF into this window.     Ctrl+O: Open  •  Ctrl+F: Search  •  Ctrl+P: Print
Quantoria PDF Studio — tüm işlemler yerel bilgisayarınızda | Quantoria PDF Studio — all operations run on your computer
DOSYA | FILE
DÜZENLE | EDIT
SAYFALAR | PAGES
İNCELE | REVIEW
GÜVENLİK | SECURITY
Kapat | Close
Vazgeç | Cancel
İptal | Cancel
Tamam | OK
Evet | Yes
Hayır | No
Aç | Open
Kaydet | Save
Açı: | Angle:
Yön ve açı: | Direction and angle:
Quantoria • Farklı kaydet / Dışa aktar | Quantoria • Save as / Export
Belgenizi istediğiniz biçimde kaydedin | Save your document in the format you need
Yeni çıktılar oluşturulur; açık PDF dosyanız korunur. | New output files are created; your open PDF is preserved.
Dosya biçimi | File format
Word aktarımı | Word conversion
Düzen ve tablolar (düzenlenebilir) | Layout and tables (editable)
Görünümü koru (sayfa görüntüsü) | Preserve appearance (page image)
Sade metin (düzenlenebilir) | Plain text (editable)
Tüm sayfalar | All pages
Geçerli sayfa | Current page
Sayfa aralığı | Page range
Aralık | Range
Görsel çözünürlüğü | Image resolution
JPEG / WebP kalitesi | JPEG / WebP quality
Konum seç… | Choose location…
Kayıt konumu | Save location
Biçimi ve kayıt konumunu seçin. | Choose a format and save location.
Kaydedilen dosyalar burada gösterilecek. | Saved files will appear here.
Yeniden dışa aktar | Export again
Çıktı biçimi | Output format
Çıktı konumu | Output location
Dışa aktarılacak sayfalar | Pages to export
Word aktarım biçimi | Word conversion mode
Görseller için hedef klasör seçin | Choose an output folder for images
Yeni dosyanın konumunu seçin | Choose the new file location
Önce Konum seç düğmesiyle bir dosya veya klasör seçin. | Choose a file or folder using Choose location first.
Dışa aktarım hazırlanıyor… | Preparing export…
PDF kopyası | PDF copy
Word belgesi • DOCX | Word document • DOCX
Düz metin • TXT | Plain text • TXT
Web sayfası • HTML | Web page • HTML
PNG görselleri | PNG images
JPEG görselleri | JPEG images
WebP görselleri | WebP images
TIFF görselleri | TIFF images
Yeni bir PDF kopyası oluşturur. Kaynak dosya korunur. | Creates a PDF copy. The source is preserved.
Metin, tablo, görsel ve sayfa düzenini düzenlenebilir Word öğelerine dönüştürür. Karmaşık belgelerde düzen farklılıkları olabilir; OCR yapılmaz. | Converts text, tables, images and layout into editable Word elements. Complex layouts may vary; no OCR is performed.
Sayfaları yüksek çözünürlüklü görüntü olarak Word'e yerleştirir. Görünüm korunur; metin ve tablolar Word içinde doğrudan düzenlenemez. | Inserts pages into Word as high-resolution images. Appearance is preserved; text and tables cannot be edited directly.
Seçilebilir metni düzenlenebilir paragraflara aktarır. Tablo düzeni ve görseller aktarılmaz; OCR yapılmaz. | Exports selectable text as editable paragraphs. Table layout and images are omitted; no OCR is performed.
Seçilebilir metni UTF-8 metin dosyasına aktarır. Görseller aktarılmaz; OCR yapılmaz. | Exports selectable text to a UTF-8 file. Images are omitted; no OCR is performed.
Seçilebilir metni tek bir HTML dosyasına aktarır. Özgün görseller ve sayfa düzeni aktarılmaz. | Exports selectable text to one HTML file. Original images and layout are omitted.
Her seçili sayfayı ayrı, kayıpsız PNG görseli olarak kaydeder. | Saves each selected page as a separate lossless PNG image.
Her seçili sayfayı ayrı JPEG görseli olarak kaydeder. Kalite dosya boyutunu etkiler. | Saves each selected page as a JPEG image. Quality affects file size.
Her seçili sayfayı ayrı WebP görseli olarak kaydeder. | Saves each selected page as a separate WebP image.
Her seçili sayfayı ayrı, kayıpsız sıkıştırılmış TIFF dosyası olarak kaydeder. | Saves each selected page as a separate losslessly compressed TIFF file.
Quantoria • Yardım merkezi | Quantoria • Help center
Size nasıl yardımcı olabiliriz? | How can we help?
Kullanım rehberi, pratik çözümler ve kısayollar • Çevrim dışı erişim | Guides, practical solutions and shortcuts • Offline access
Yardım konularında ara | Search help topics
Bir konu veya sorun arayın… | Search for a topic or problem…
Yardım kategorisi | Help category
Tümü | All
Yardım konuları | Help topics
Konu açıklaması | Topic description
Kullanım rehberi | User guide
İşlem | Action
Kısayol | Shortcut
Bilgileri yenile | Refresh information
Sistem bilgilerini kopyala | Copy system information
Sistem bilgileri panoya kopyalandı. Hiçbir yere gönderilmedi. | System information copied to clipboard. Nothing was sent.
İpucu: Aramada Türkçe harfler yerine düz harfler de kullanabilirsiniz. | Tip: Search also works without Turkish diacritics.
Kurulu değil | Not installed
Argos dil modellerinin durumu bu özette kontrol edilmez. | This summary does not check Argos language models.
Bu özet belge içeriği, dosya yolları veya kullanıcı adı içermez. | This summary contains no document content, file paths or username.
Hiçbir bilgi otomatik olarak gönderilmez. | No information is sent automatically.
""")

from language_catalog_extra import EN_EXTRA, TEMPLATES_EXTRA
EN.update(EN_EXTRA)
from studio_language_catalog import EN_STUDIO
EN.update(EN_STUDIO)
EN.update({
    "Geliştirme • Tüm özellikler açık": "Development • All features unlocked",
    "Sütun düzenine göre metin seç": "Smart column text selection",
    "İkili ve çok sütunlu PDF sayfalarında metni sütun okuma sırasına göre seçin": "Follow column reading order when selecting text in two-column or multi-column PDFs",
    "Sütun düzenine göre akıllı metin seçimi etkin": "Smart column text selection enabled",
    "Satır bazlı klasik metin seçimi etkin": "Classic line-by-line text selection enabled",
    "Klasörü aç": "Open folder",
    "Dosya mevcut": "File exists",
    "Yeniden kaydet": "Save again",
    "Gerçek boyut (%100)": "Actual size (100%)",
    "Gelişmiş inceleme araçları": "Advanced review tools",
    "Diğer seçim araçları": "More selection tools",
    "Bu sayfayı 90° sağa döndür": "Rotate this page 90° clockwise",
    "İkili ve çok sütunlu sayfalarda sütun düzenine göre metin seç": "Follow column layout when selecting text on multi-column pages",
    "Aramak için önce bir PDF açın.": "Open a PDF first to search.",
    "Düzenlemeler varsayılan olarak güvenli kopya seçeneğiyle korunur; Ctrl+S ile anında kaydedebilirsiniz. Geri alma geçmişi yalnızca bu oturumda tutulur.": "Edits are protected by the safe copy default; press Ctrl+S to save anytime. Undo history is kept for this session only.",
    "İPUCU  Ctrl+K: Komut Paleti  •  Ctrl+O: Aç  •  Ctrl+F: Ara  •  Ctrl+0: %100  •  Ctrl+,: Tercihler  •  F4: Yan Panel": "TIP  Ctrl+K: Command Palette  •  Ctrl+O: Open  •  Ctrl+F: Search  •  Ctrl+0: 100%  •  Ctrl+,: Preferences  •  F4: Sidebar",
    "Bu çalışma modunda deneme süresi ve lisans kilidi uygulanmaz.": "Trial limits and license locks do not apply in this working mode.",
})
EN.update({
    "Pro denemesi": "Pro trial",
    "gün kaldı": "days remaining",
    "Deneme sona erdi": "Trial expired",
    "Lisans": "License",
    "15 günlük ücretsiz Pro denemesi": "15-day free Pro trial",
    "15 günlük Pro denemesi": "15-day Pro trial",
    "Tüm yerel Pro araçları": "All local Pro tools",
    "15 gün ücretsiz; sonra lisans gerekir": "Free for 15 days; a license is then required",
    "Bitiş tarihi": "Expiry date",
    "15 günlük ücretsiz deneme sona erdi. Devam etmek için Pro lisansı etkinleştirin.": "Your 15-day free trial has expired. Activate a Pro license to continue.",
    "Deneme kaydı doğrulanamadı. Devam etmek için lisans etkinleştirin.": "The trial record could not be verified. Activate a license to continue.",
    "Sistem saati geri alınmış. Devam etmek için lisans etkinleştirin.": "The system clock was moved backwards. Activate a license to continue.",
    "Deneme kaydı kaydedilemedi. Devam etmek için lisans etkinleştirin.": "The trial record could not be saved. Activate a license to continue.",
    "Lisans kaldırılsın mı? Deneme süresi yeniden başlamaz. Süre dolmuşsa uygulama kilitlenir. Belgeleriniz silinmez.": "Remove the license? The trial will not restart. If it has expired, the application will lock. Your documents will not be deleted.",
})

EN.update({
    "Sistem dilini kullan": "Use system language",
    "Varsayılan uygulama dili": "Default application language",
    "Seçiminiz hemen uygulanır ve sonraki açılışlarda kullanılır. Sistem dili desteklenmiyorsa İngilizce açılır. PDF metni ve sesli okuma dili değişmez.": "Your choice applies immediately and is used on future launches. Unsupported system languages use English. PDF text and speech language remain unchanged.",
})
EN.update({'Microsoft Store • Pro': 'Microsoft Store • Pro', 'Microsoft Store’dan satın al': 'Buy from Microsoft Store', 'Satın almayı / lisansı yenile': 'Refresh purchase / license', 'Microsoft Store • Tam sürüm etkin': 'Microsoft Store • Full version active', 'Microsoft Store denemesi': 'Microsoft Store trial', 'Lisans gerekli': 'License required', 'Fiyat Microsoft Store’dan alınır.': 'Price is provided by Microsoft Store.', 'Microsoft Store işlemi sürüyor…': 'Microsoft Store operation in progress…', 'Ödeme için Microsoft Store’dan kurulmuş uygulama gerekir. Geliştirme sürümünde gerçek satın alma yapılmaz.': 'Payment requires the app installed from Microsoft Store. Development mode does not make real purchases.', 'Ödeme Microsoft Store’un güvenli ekranında yapılır. Lisans dosyası yüklemeniz gerekmez.': "Payment takes place in Microsoft Store's secure screen. No license file is required.", 'PDF düzenleme, OCR, dönüştürme, formlar ve diğer yerel araçlar. Microsoft Store üzerinden tek seferlik satın alma; abonelik gerekmez.': 'PDF editing, OCR, conversion, forms and other local tools. One-time purchase through Microsoft Store; no subscription.', 'Microsoft Store lisansı henüz doğrulanmadı.': 'Microsoft Store license has not been verified yet.', 'Microsoft Store lisansı etkin değil.': 'Microsoft Store license is not active.', 'Microsoft Store deneme süresi doğrulanamadı.': 'Microsoft Store trial expiration could not be verified.', 'Microsoft Store denemesi sona erdi. Devam etmek için satın alın.': 'Your Microsoft Store trial has expired. Purchase to continue.', 'Microsoft Store lisansı etkin değil. Satın almayı veya hesabınızı kontrol edin.': 'Microsoft Store license is inactive. Check your purchase or account.', 'Satın almak için uygulamanın Microsoft Store sürümünü kurun.': 'Install the Microsoft Store version of the app to purchase.', 'Microsoft Store bağlantısı kurulamadı. Store kurulumunu ve Windows güncellemelerini kontrol edin.': 'Could not connect to Microsoft Store. Check the Store installation and Windows updates.', 'Satın alma henüz hazır değil. Önce Microsoft Store bağlantısını yenileyin.': 'Purchase is not ready yet. Refresh the Microsoft Store connection first.', 'Microsoft Store lisansı okunamadı. İnternet bağlantısını ve Store hesabını kontrol edin.': 'Could not read the Microsoft Store license. Check your connection and Store account.', 'Microsoft Store satın alma penceresi açılamadı.': 'Could not open the Microsoft Store purchase screen.', 'Microsoft Store lisansı doğrulanamadı. Lisansı yenileyin.': 'Could not verify the Microsoft Store license. Refresh the license.', 'Microsoft Store işlemi tamamlanamadı. Tekrar deneyebilirsiniz.': 'Microsoft Store operation could not complete. You can try again.', 'Store ürün bilgisi alınamadı. Lisans durumu korunuyor.': 'Could not retrieve Store product details. License status is preserved.', 'Bu uygulama için Store ürün kaydı bulunamadı. Store kurulumunu kontrol edin.': 'No Store product was found for this app. Check the Store installation.', 'Satın alma sonucu alındı. Microsoft Store lisansı doğrulanıyor.': 'Purchase result received. Verifying the Microsoft Store license.', 'Satın alma tamamlanmadı. Herhangi bir erişim değişikliği yapılmadı.': 'Purchase was not completed. Access has not changed.', 'Satın alma tamamlanamadı. Microsoft Store bağlantısını kontrol edin.': 'Purchase could not complete. Check the Microsoft Store connection.', 'Microsoft Store lisans yanıtı okunamadı. Lisansı yenileyin.': 'Could not read the Microsoft Store license response. Refresh the license.', 'Microsoft Store ürün veya satın alma yanıtı okunamadı.': 'Could not read the Microsoft Store product or purchase response.'})
EN.update({
    "Store lisansı güncel değil. Lisansı yenileyin.": "The Store license verification is out of date. Refresh the license.",
    "Sistem saati değişmiş. Saati düzeltip Store lisansını yenileyin.": "The system clock has changed. Correct it and refresh the Store license.",
})
EN.update({
    "Doğal cümle ve paragraf duraklarını kullan": "Use natural sentence and paragraph pauses",
    "Sayfa üstbilgi, altbilgi ve menülerini okuma": "Skip page headers, footers, and navigation menus",
    "Ses tonu (−50 / +50)": "Voice pitch (−50 / +50)",
    "Güvenlik Durumu: %100 Yerel / Maskeleme Etkin": "Security Posture: 100% Local / Masking Enabled",
    "Kişisel veri (KVKK) adayı:": "Personal data (PII) candidates:",
    "Prompt-injection uyarısı:": "Prompt-injection warning:",
    "Özetle": "Summarize",
    "Kritik riskler": "Critical risks",
    "Ödeme ve tutarlar": "Payments & amounts",
    "Tarih ve süreler": "Dates & deadlines",
    "Fesih şartları": "Termination terms",
    "Kişisel veri / KVKK": "Personal data / Privacy",
    "Sohbeti Temizle": "Clear Chat",
    "Yalnızca yerel sunucuya izin ver (localhost / 127.0.0.1)": "Allow local server only (localhost / 127.0.0.1)",
    "LLM'e göndermeden önce kişisel verileri otomatik maskele (TCKN, IBAN, kart, e-posta, telefon)": "Mask personal data automatically before sending to LLM (National ID, IBAN, card, email, phone)",
    "Belge üzerinde otomatik değişiklik yapılmaz • API anahtarı kaydedilmez": "No automatic changes to PDF • API keys are never saved",
})
EN.update({
    "Çevrimdışı ses dillerini yönet": "Manage offline speech languages",
    "Ses paketleri Windows ayarlarından bir kez indirilir. Kurulduktan sonra çevrimdışı çalışır. Yeni sesler için uygulamayı yeniden açın.": "Download voice packs once from Windows settings. They work offline after installation. Restart the app to use new voices.",
})
EN.update({
    "Çoklu Biçimden PDF": "Create PDF from Multiple Formats",
    "Çoklu biçimden PDF oluştur…": "Create PDF from multiple formats…",
    "Çoklu biçimden PDF oluştur": "Create PDF from multiple formats",
    "Markdown, metin, HTML, Word (.docx) veya şablondan PDF üret": "Generate PDF from Markdown, text, HTML, Word (.docx) or templates",
    "Görsel Sayfa Organizatörü": "Visual Page Organizer",
    "Görsel sayfa organizatörü": "Visual page organizer",
    "Görsel sayfa organizatörü…": "Visual page organizer…",
    "Görsel Organizatör": "Visual Organizer",
    "Küçük resimleri sürükleyerek sırala, döndür, çoğalt ve sayfa ekle": "Drag thumbnails to reorder, rotate, duplicate and insert pages",
    "Sürükle-bırak sırala • döndür • çoğalt • ekle": "Drag-drop reorder • rotate • duplicate • insert",
    "PDF Sıkıştır": "Compress PDF",
    "PDF sıkıştır ve alan denetimi": "Compress PDF and space audit",
    "PDF sıkıştır ve alan denetimi…": "Compress PDF and space audit…",
    "Görselleri optimize edip dosya boyutunu küçült": "Optimize images and reduce file size",
    "Görselleri yeniden sıkıştırıp dosya boyutunu küçültün": "Recompress images and reduce file size",
    "Paylaşıma Hazırla": "Sanitize & Ship",
    "Tek tıkla paylaşıma hazırla": "One-click sanitize & ship",
    "Tek tıkla paylaşıma hazırla…": "One-click sanitize & ship…",
    "Tek tıkla PII karart • üstveri/ek temizle • düzleştir": "One-click PII redaction • strip metadata/attachments • flatten",
    "PII karartma, üstveri/ek silme, düzleştirme ve sıkıştırmayı tek adımda uygula": "Apply PII redaction, metadata/attachment removal, flattening and compression in one step",
    "Tek Tıkla Paylaşıma Hazırla…": "One-Click Sanitize & Ship…",
    "Akıllı Blok Düzenleyici": "Smart Block Editor",
    "Paragrafları otomatik arka plan eşleştirerek düzenle": "Edit paragraphs with automatic background matching",
    "AI Belge Asistanı": "AI Document Assistant",
    "AI Asistan": "AI Assistant",
    "Çevrimdışı özet • soru-cevap • sözleşme risk radarı": "Offline summary • Q&A • contract risk radar",
    "Yapay Zeka İzi": "AI Trace Check",
    "Yapay zeka izi kontrolü": "AI trace detection",
    "Yapay Zeka İzi Kontrolü": "AI Trace Detection",
    "Yapay Zeka İzi Kontrolü…": "AI Trace Detection…",
    "Belgede yapay zeka üretim izlerini, stilometrik ritmi ve üstveriyi denetle": "Inspect document for AI generation traces, stylometric rhythm and metadata",
    "Yapay zeka izlerini PDF üzerinde vurgula": "Highlight AI traces on PDF",
    "Görsel Karşılaştır": "Visual Compare",
    "İki PDF sürümünü piksel fark haritasıyla kıyasla": "Compare two PDF versions with a pixel diff map",
    "Güvenlik ve İmza": "Security & Signatures",
    "AES-256 izin kısıtları ve PAdES dijital imza": "AES-256 permission locks and PAdES digital signatures",
    "Güvenlik ve izin merkezi": "Security and permissions center",
    "Güvenlik ve izin merkezi…": "Security and permissions center…",
    "Güvenlik Merkezi": "Security Center",
    "Kullanıcı/sahip parolası, yazdırma ve kopyalama izin kısıtlamaları": "User/owner passwords, print and copy permission restrictions",
    "El Aracı": "Hand Tool",
    "El Aracı (Kaydırma)": "Hand Tool (Pan)",
    "Çift Sayfa": "Two-Page View",
    "Çift Sayfa / Kitap Görünümü": "Two-Page / Facing View",
    "Yan Panel": "Sidebar",
    "Yan Paneli Göster / Gizle (F4)": "Show / Hide Sidebar (F4)",
    "Karanlık arayüz teması": "Dark interface theme",
    "Yer İmleri": "Bookmarks",
    "Yorumlar": "Comments",
    "Ekler": "Attachments",
    "Düzenle…": "Edit…",
    "Dosya Ekle": "Attach File",
    "SON AÇILAN BELGELER": "RECENT DOCUMENTS",
    "Henüz son açılan belge yok.": "No recent documents yet.",
    "Bu bloğu düzenle…": "Edit this block…",
    "Quantoria • Otomatik Form Alanı Önizleme": "Quantoria • Auto-Detect Form Fields Preview",
    "Otomatik Form Alanı Önizleme": "Auto-Detect Form Fields Preview",
    "Kapsam:": "Scope:",
    "Tüm Sayfalar": "All Pages",
    "Yeniden Tara": "Rescan",
    "Tümünü Seç": "Select All",
    "Hiçbirini Seçme": "Select None",
    "Seç": "Select",
    "Alan Adı": "Field Name",
    "Etiket": "Label",
    "Tür": "Type",
    "Metin": "Text",
    "Onay Kutusu": "Checkbox",
    "İmza": "Signature",
    "Mavi: Metin  •  Yeşil: Onay Kutusu  •  Mor: İmza": "Blue: Text  •  Green: Checkbox  •  Purple: Signature",
    "Seçili Alanları PDF'ye Ekle": "Add Selected Fields to PDF",
    "Otomatik form alanı algıla…": "Auto-detect form fields…",
    "Otomatik form algıla": "Auto-detect forms",
    "2D alan ve çevre ölç…": "Measure 2D area & perimeter…",
    "Raporu Dışa Aktar (JSON/TXT)…": "Export Report (JSON/TXT)…",
    "Genel Stüdyo": "General Studio",
    "Hukuk & KVKK": "Legal & Privacy",
    "Akademik & AI": "Academic & AI",
    "Teknik & Form": "Technical & Forms",
    "Belgelerinizi tek çalışma alanında açın, düzenleyin, sıkıştırın, imzalayın ve denetleyin. Tüm işlemler yerel cihazınızda yapılır.": "Open, edit, compress, sign, and audit documents in one workspace. All processing stays on your device.",
    "Sözleşme risk radarı, görsel sürüm farkı, KVKK/PII kalıcı karartma, Bates numaralandırma ve PAdES/LTV imza stüdyosu.": "Contract risk radar, visual version diff, PII redaction, Bates numbering, and PAdES/LTV signature studio.",
    "5 katmanlı yapay zeka izi denetçisi, Türkçe/İngilizce OCR, atıf filtreli sesli okuma, DOI kontrolü ve çevrimdışı özet.": "5-layer AI trace forensics, local OCR, citation-filtered read aloud, DOI checks, and offline summaries.",
    "2D alan ve çevre ölçümü, önizlemeli otomatik form algılama, Space Audit görsel sıkıştırma ve sayfa mühendisliği.": "2D area & perimeter measurement, interactive auto-form detection, Space Audit compression, and page engineering.",
    "TEK TIKLA NİŞ İŞ AKIŞLARI": "ONE-CLICK NICHE PLAYBOOKS",
    "PDF dosyasını sürükleyip bırakın": "Drag & drop a PDF file",
    "veya dosya seçmek için tıklayın": "or click here to browse",
    "Komut Paleti  Ctrl+Shift+P": "Command Palette  Ctrl+Shift+P",
    "Komut Paleti  Ctrl+K": "Command Palette  Ctrl+K",
    "Komut Paleti (Ctrl+Shift+P)": "Command Palette (Ctrl+Shift+P)",
    "Komut Paleti (Ctrl+K / Ctrl+Shift+P)": "Command Palette (Ctrl+K / Ctrl+Shift+P)",
    "Komut Paleti…": "Command Palette…",
    "Hızlı Eylem": "Quick Action",
    "Klasörde Göster": "Show in Folder",
    "Doküman çevirisi tamamlandı": "Document translation finished",
    "Sesli brifing hazır": "Audio briefing ready",
    "Sesli kitap hazır": "Audiobook ready",
    "Okuma modu (Normal / Sepya / Gece)": "Reading mode (Normal / Sepia / Night)",
    "Normal sayfa": "Normal page",
    "Sepya (sıcak kağıt)": "Sepia (warm paper)",
    "Akıllı gece okuma": "Smart night reading",
    "Gece okuma": "Night reading",
    "Okuma Modu: Normal Sayfa": "Reading Mode: Normal Page",
    "Okuma Modu: Sepya (Sıcak Kağıt)": "Reading Mode: Sepia (Warm Paper)",
    "Okuma Modu: Akıllı Gece Okuma": "Reading Mode: Smart Night Reading",
    "PDF kağıdının kendisini göz yormayan renklere çevir": "Switch the PDF paper itself to eye-friendly colors",
    "Bölünmüş Görünüm: Yan Yana / Alt Alta": "Split View: Side by Side / Stacked",
    "Bölmeleri yatay veya dikey diz": "Arrange panes horizontally or vertically",
    "Bölünmüş Görünüm: Kaydırmayı Eşitle": "Split View: Sync Scrolling",
    "İki bölmeyi birlikte kaydır": "Scroll both panes together",
    "Bölünmüş Görünüm: Başka PDF Aç": "Split View: Open Another PDF",
    "Yan bölmede farklı bir PDF aç": "Open a different PDF in the side pane",
    "Alıntı": "Cite",
    "Alıntı olarak kopyala (APA 7)": "Copy as Citation (APA 7)",
    "Alıntı Olarak Kopyala (APA 7)": "Copy as Citation (APA 7)",
    "Kaynakça ve Alıntı (APA 7 / BibTeX / RIS)…": "Citation & Bibliography (APA 7 / BibTeX / RIS)…",
    "Kaynakça ve Alıntı (APA 7 / BibTeX / RIS)": "Citation & Bibliography (APA 7 / BibTeX / RIS)",
    "Açık makaleden APA 7, BibTeX, RIS künyesi ve sayfa numaralı alıntı kopyala": "Generate APA 7, BibTeX, RIS references and page-cited quotes",
    "Quantoria • Kaynakça ve Alıntı (APA 7 / BibTeX / RIS)": "Quantoria • Citation & Bibliography (APA 7 / BibTeX / RIS)",
    "DOI'den Crossref ile Doldur": "Fill via Crossref DOI",
    "Her satıra bir yazar (Soyad, Ad)": "One author per line (Family, Given)",
    "Yazarlar:": "Authors:",
    "Başlık:": "Title:",
    "Dergi / Kaynak:": "Journal / Source:",
    "Yıl:": "Year:",
    "Cilt:": "Volume:",
    "Sayı:": "Issue:",
    "Sayfalar:": "Pages:",
    "Biçim Dili:": "Style Language:",
    "Yayınevi:": "Publisher:",
    "Alıntı (Metin İçi)": "In-Text Quote",
    "APA 7 Kopyala": "Copy APA 7",
    "BibTeX Kopyala": "Copy BibTeX",
    "RIS Kopyala": "Copy RIS",
    "Alıntıyı Kopyala": "Copy Quote",
    ".bib / .ris Kaydet…": "Save .bib / .ris…",
    "Bilgileri Kaydet": "Save Metadata",
    "PDF üstverisi": "PDF metadata",
    "Eksik alan:": "Missing fields:",
    "Künye hazır": "Citation ready",
    "Önce geçerli bir DOI girin.": "Enter a valid DOI first.",
    "Crossref hatası": "Crossref error",
    "APA 7 kaynakça panoya kopyalandı": "APA 7 reference copied to clipboard",
    "BibTeX kaydı panoya kopyalandı": "BibTeX entry copied to clipboard",
    "RIS kaydı panoya kopyalandı": "RIS entry copied to clipboard",
    "Metin içi alıntı panoya kopyalandı": "In-text quote copied to clipboard",
    "Kaynakça Dosyasını Kaydet": "Save Bibliography File",
    "Dosya oluşturuldu: ": "File created: ",
    "Künye bilgileri bu PDF için kaydedildi": "Citation metadata saved for this PDF",
    "Alıntı panoya kopyalandı": "Citation quote copied to clipboard",
    "Alıntıyı Düzenle": "Edit Citation",
    'Seçili metni "..." (Yazar, Yıl, s. X) biçiminde kopyala': 'Copy selected text as "..." (Author, Year, p. X)',
    "Çalışma Oturumları": "Workspace Sessions",
    "Çalışma Oturumları…": "Workspace Sessions…",
    "Çalışma Oturumları (Sekme Grupları)": "Workspace Sessions (Tab Groups)",
    "Çalışma Oturumları (Sekme Grupları)…": "Workspace Sessions (Tab Groups)…",
    "Quantoria • Çalışma Oturumları (Sekme Grupları)": "Quantoria • Workspace Sessions (Tab Groups)",
    "Açık PDF sekmelerini proje veya tez oturumu olarak kaydedip tek tıkla geri açın": "Save open PDF tabs as a named workspace and reopen them all in one click",
    "Açık Sekmeleri Çalışma Oturumu Olarak Kaydet…": "Save Open Tabs as Workspace…",
    "Açık sekmeleri çalışma oturumu olarak kaydet…": "Save open tabs as workspace…",
    "Çalışma oturumlarını yönet…": "Manage workspace sessions…",
    "Çalışma Oturumlarını Yönet…": "Manage Workspace Sessions…",
    "Çalışma Oturumu Olarak Kaydet": "Save as Workspace Session",
    "Açık Sekmeleri Kaydet": "Save Open Tabs",
    "Çalışma oturumu bulunamadı.": "Workspace session not found.",
    "Açık tüm PDF sekmelerini kaldığı sayfalarla grupla ve kaydet": "Group and save all open PDF tabs with their current pages",
    "Çalışma Oturumu": "Workspace Session",
    "Oturum adı:": "Session name:",
    "Örn. Tez Literatürü, Dava Dosyası, Proje İncelemesi…": "E.g. Thesis Literature, Case File, Project Review…",
    "Kayıtlı Çalışma Oturumları": "Saved Workspace Sessions",
    "Oturumdaki Belgeler ve Kaldığı Sayfalar": "Documents and Saved Pages in Session",
    "Açık diğer PDF sekmelerini kapatıp bu oturumu aç": "Close other open PDF tabs when opening this session",
    "Çalışma Oturumunu Aç": "Open Workspace Session",
    "Güncel Sekmelerle Güncelle": "Update with Open Tabs",
    "Yeniden Adlandır": "Rename",
    "Oturumu Yeniden Adlandır": "Rename Session",
    "Yeni ad:": "New name:",
    "Henüz kayıtlı çalışma oturumu yok.": "No saved workspace sessions yet.",
    "Lütfen çalışma oturumu için bir ad yazın.": "Please enter a name for the workspace session.",
    "Çalışma oturumu kaydedildi": "Workspace session saved",
    "Çalışma oturumu açıldı": "Workspace session opened",
    "Kaydedilecek açık PDF sekmesi yok.": "There are no open PDF tabs to save.",
    "Çalışma oturumundaki dosyalar açılamadı.": "Could not open the files in the workspace session.",
    "Karanlık / Açık Tema": "Dark / Light Theme",
    "Arayüz temasını anında değiştir": "Toggle light/dark theme immediately",
    "Yan Yana (2 Sayfa) Görünüm": "Facing (2-Page) View",
    "Belgeleri çift sayfa kitap görünümünde aç / kapat": "Toggle two-page spread view",
    "Seçili Metni Anında Çevir": "Quick Translate Selection",
    "Seçilen metni hızlı çeviri kartında aç (18 dil)": "Open selected text in instant translation card (18 languages)",
    "Genişliğe Sığdır": "Fit Width",
    "Aktif PDF sayfasını pencere genişliğine sığdır": "Fit active PDF page to window width",
    "Sayfaya Sığdır": "Fit Page",
    "Aktif PDF sayfasının tamamını ekrana sığdır": "Fit entire active PDF page inside view",
    "Komut, araç, iş akışı veya belge ara… (apa, tablo, çevir, uyap, imza) • Esc: Kapat": "Search commands, tools, playbooks, or files… (table, translate, sign) • Esc: Close",
    "Dilleri değiştir": "Swap languages",
    "Çeviri burada görünecek…": "Translation will appear here…",
    "Not Olarak Ekle": "Add as Note",
    "Yenile": "Refresh",
    "Çevriliyor…": "Translating…",
    "Kopyalandı": "Copied",
    "İPUCU  Ctrl+K: Komut Paleti  •  Ctrl+O: Aç  •  Ctrl+F: Ara  •  Ctrl+P: Yazdır  •  F4: Yan Panel": "TIP  Ctrl+K: Command Palette  •  Ctrl+O: Open  •  Ctrl+F: Find  •  Ctrl+P: Print  •  F4: Sidebar",
    "İş Akışları": "Playbooks",
    "Niş İş Akışı": "Niche Playbook",
    "Niş İş Akışları (Playbook)…": "Niche Playbooks…",
    "Quantoria • Komut Paleti": "Quantoria • Command Palette",
    "Quantoria • Tek Tıkla Niş İş Akışları (Playbook)": "Quantoria • One-Click Niche Playbooks",
    "Komut, araç, iş akışı, uzmanlık modu veya son belge ara… (Esc: Kapat)": "Search commands, tools, playbooks, niche modes, or recent files… (Esc: Close)",
    "Sözleşme Risk & Gizlilik Denetimi": "Contract Risk & Privacy Audit",
    "KVKK Uyumlu Paylaşım Hazırlığı": "Privacy Cleanroom & Sharing Readiness",
    "Akademik Orijinallik, AI İzi & Kaynak Denetimi": "Academic Integrity, AI Trace & DOI Audit",
    "Teknik Çizim & Teslim Paketi Kontrolü": "Technical Drawing & Deliverable Check",
    "Sözleşmeyi Denetle": "Audit Contract",
    "KVKK Taraması Yap": "Run Privacy Scan",
    "Akademik Denetle": "Run Academic Check",
    "Teslimatı Kontrol Et": "Check Deliverable",
    "Belge Seç…": "Choose PDF…",
    "Analizi Çalıştır": "Run Analysis",
    "Önerilen Sonraki Adımlar": "Recommended Next Steps",
    "Raporu Kaydet (MD/JSON)…": "Save Report (MD/JSON)…",
    "Sesli Stüdyo": "Speech Studio",
    "Oynat": "Play",
    "Duraklat": "Pause",
    "Sürdür": "Resume",
    "Durdur": "Stop",
    "◀ Önceki": "◀ Prev",
    "Sonraki ▶": "Next ▶",
    "Sesli Kitap…": "Audiobook…",
    "Quantoria • Sesli Kitap Oluştur": "Quantoria • Create Audiobook",
    "Sesli Kitap (MP3/WAV)": "Audiobook (MP3/WAV)",
    "Sesli Kitap Oluştur…": "Create Audiobook…",
    "Sesli Stüdyo çubuğunu göster / gizle": "Show / hide Speech Studio bar",
    "Sesli Kitap oluştur (MP3/WAV)…": "Create Audiobook (MP3/WAV)…",
    "Seslendirme": "Speech",
    "Seslendirme tercihleri…": "Speech preferences…",
    "Önceki cümle": "Previous sentence",
    "Sonraki cümle": "Next sentence",
    "Seslendirme motoru": "Speech engine",
    "Yerel Windows TTS (Çevrimdışı)": "Local Windows TTS (Offline)",
    "Microsoft Neural TTS (Çevrimiçi stüdyo)": "Microsoft Neural TTS (Online studio)",
    "AI İzlerini Sarıya Boya": "Highlight AI Traces Yellow",
    "Yapay Zeka İzlerini Sarıya Boya": "Highlight AI Traces Yellow",
    "Yapay zeka izlerini sarıya boya": "Highlight AI traces yellow",
    "Açık Belgeyi Sarıya Boya": "Highlight Open Document Yellow",
    "Sarı Vurgulu Kopya Kaydet…": "Save Yellow Highlighted Copy…",
    "Yapay Zeka İzleri Sarıya Boyandı": "AI Traces Highlighted Yellow",
    "Komut Paleti": "Command Palette",
    "Tüm araçlar": "All tools",
    "Hedef Boyuta Sığdır (UYAP / E-posta)": "Fit to Target Size (Email / Portal)",
    "Hedef Boyut:": "Target Size:",
    "5 MB (UYAP)": "5 MB (Portal)",
    "Hedef boyuta ulaşıldı": "Target size reached",
    "Hedef boyutun altına inilemedi; en küçük sürüm kaydedildi": "Could not reach target size; smallest version saved",
    "Vurgula": "Highlight",
    "Not": "Note",
    "Çevir": "Translate",
    "Seslendir": "Read",
    "Karart": "Redact",
    "Stüdyo Paneli": "Studio Panel",
    "Stüdyo panelini aç / kapat (Ctrl+Shift+I)": "Toggle Studio Panel (Ctrl+Shift+I)",
    "Açık belge yok": "No open document",
    "Özet & Risk": "Summary & Risk",
    "AI İzi": "AI Trace",
    "Belge": "Document",
    "Özeti ve Riskleri Tara": "Scan Summary & Risks",
    "AI İzini Tara": "Scan AI Traces",
    "Sarıya Boya": "Highlight Yellow",
    "Tam AI Asistanı Aç…": "Open Full AI Assistant…",
    "Detaylı AI Raporu…": "Detailed AI Report…",
    "Hedef Boyuta Sıkıştır…": "Compress to Target Size…",
    "Paylaşıma Hazırla (KVKK)…": "Sanitize & Ship (Privacy)…",
    "Belge Otopsisi": "Document Preflight",
    "sayfa": "pages",
    "Risk bulunamadı.": "No risks found.",
    "Yapay zeka izi bulgusu yok.": "No AI trace findings.",
    "Risk Skoru:": "Risk Score:",
    "Seçilen kalite:": "Selected quality:",
    "Tutar": "Amount",
    "Tarih": "Date",
    "1 MB": "1 MB",
    "2 MB": "2 MB",
    "10 MB": "10 MB",
    "Çoklu PDF Vaka Odası": "Multi-PDF Case Room",
    "Çoklu PDF Vaka Odası…": "Multi-PDF Case Room…",
    "Birden fazla PDF arasında çapraz soru-cevap ve karşılaştırmalı risk analizi": "Cross-document Q&A and comparative risk analysis across multiple PDFs",
    "Çift Dilli PDF Çevirisi": "Bilingual PDF Translation",
    "Çift Dilli PDF Çevirisi…": "Bilingual PDF Translation…",
    "Düzeni koruyan yan yana ayna PDF veya çevrilmiş kopya oluştur": "Create layout-preserving side-by-side mirror PDF or translated copy",
    "Sesli Özet Brifing": "Audio Executive Briefing",
    "Sesli Özet Brifing…": "Audio Executive Briefing…",
    "Uzun belgeden kısa sesli yönetici özeti oluştur, dinle veya MP3/WAV kaydet": "Build a concise spoken briefing from a long document, listen live, or save MP3/WAV",
    "Quantoria • Çoklu PDF Vaka ve Araştırma Odası": "Quantoria • Multi-PDF Case & Research Room",
    "Birden fazla PDF belgesini tek çalışma odasında karşılaştırın ve kanıtlı soru sorun.": "Compare multiple PDF documents in one room and ask cited questions.",
    "PDF Ekle…": "Add PDFs…",
    "Açık Sekmeleri Ekle": "Add Open Tabs",
    "Seçiliyi Kaldır": "Remove Selected",
    "Odayı Analiz Et": "Analyze Room",
    "Markdown Rapor Kaydet…": "Save Markdown Report…",
    "Analiz için en az bir PDF ekleyin ve 'Odayı Analiz Et' düğmesine basın.": "Add at least one PDF and click 'Analyze Room'.",
    "Karşılaştırma & Risk Matrisi": "Comparison & Risk Matrix",
    "Çapraz Belge Soru-Cevap": "Cross-Document Q&A",
    "Tüm belgelerde ara: örn. cezai şart, teslim tarihi, ödeme…": "Ask across all documents: e.g. penalty, termination, payment…",
    "Sor": "Ask",
    "Vaka Odasına PDF Ekle": "Add PDFs to Case Room",
    "Vaka Odası": "Case Room",
    "Analiz edilecek en az bir PDF seçin.": "Select at least one PDF to analyze.",
    "ortak kavram": "shared concepts",
    "Ortak Kavramlar": "Shared Concepts",
    "Ayrışmalar": "Divergences",
    "Bu soruya uyan pasaj bulunamadı.": "No matching passages found.",
    "Vaka Odası Raporunu Kaydet": "Save Case Room Report",
    "Quantoria • Çift Dilli PDF Çevirisi": "Quantoria • Bilingual PDF Translation",
    "Yan Yana Çift Dilli Ayna PDF (Sol: Orijinal / Sağ: Çeviri)": "Side-by-Side Bilingual Mirror PDF (Left: Original / Right: Translation)",
    "Yan Yana Çift Dilli Ayna PDF (.pdf)": "Side-by-Side Bilingual Mirror PDF (.pdf)",
    "Düzeni Koruyan Çevrilmiş PDF (Aynı Sayfa Üzerine)": "Layout-Preserving Translated PDF (Inline Overlay)",
    "Düzen Modu:": "Layout Mode:",
    "Kaynak Dil:": "Source Language:",
    "Hedef Dil:": "Target Language:",
    "Çeviri Sağlayıcısı:": "Translation Provider:",
    "Argos Translate (Çevrimdışı)": "Argos Translate (Offline)",
    "MyMemory (Çevrimiçi)": "MyMemory (Online)",
    "Google Translate (Çevrimiçi)": "Google Translate (Online)",
    "Tamamen çevrimdışı: Belge metni cihaz dışına gönderilmez.": "100% offline: document text never leaves this device.",
    "Çevrimiçi sağlayıcı: Seçilen sayfaların metin blokları çeviri servisine gönderilir.": "Online provider: text blocks of selected pages are sent to the translation service.",
    "Çift Dilli PDF Oluştur…": "Create Bilingual PDF…",
    "Çift Dilli PDF Kaydet": "Save Bilingual PDF",
    "Çift dilli PDF oluşturuldu. Yeni sekmede açılsın mı?": "Bilingual PDF created. Open it in a new tab?",
    "Quantoria • Sesli Özet Brifing": "Quantoria • Audio Executive Briefing",
    "Özet Cümle Sayısı:": "Summary Points:",
    "Risk Bulgularını Dahil Et": "Include Risk Findings",
    "Brifingi Yenile": "Refresh Briefing",
    "Dışa Aktarım Motoru:": "Export Engine:",
    "MP3 — Microsoft Neural TTS (Çevrimiçi stüdyo)": "MP3 — Microsoft Neural TTS (Online studio)",
    "WAV — Yerel Windows TTS (Çevrimdışı)": "WAV — Local Windows TTS (Offline)",
    "Şimdi Dinle": "Listen Now",
    "Ses Dosyası Olarak Kaydet…": "Save as Audio File…",
    "kelime": "words",
    "madde": "points",
    "risk": "risks",
    "Brifing oluşturulamadı": "Could not build briefing",
    "Sesli Brifingi Kaydet": "Save Audio Briefing",
    "Akıllı Tablo Çıkarıcı": "Smart Table Extractor",
    "Akıllı Tablo Çıkarıcı (Excel/CSV/JSON)…": "Smart Table Extractor (Excel/CSV/JSON)…",
    "PDF tablolarını algıla, düzenle ve Excel/CSV/JSON olarak kaydet": "Detect PDF tables, edit cells, and save as Excel/CSV/JSON",
    "Quantoria • Akıllı Tablo Çıkarıcı": "Quantoria • Smart Table Extractor",
    "Tabloları Tara": "Scan Tables",
    "Tablo bulunamadı.": "No tables found.",
    "Dışa aktarılacak tablo bulunamadı.": "No tables found to export.",
    "Excel (.xlsx) Kaydet…": "Save Excel (.xlsx)…",
    "CSV Kaydet…": "Save CSV…",
    "JSON Kaydet…": "Save JSON…",
    "Tabloları Kaydet": "Save Tables",
    "Tablo → Excel/JSON…": "Table → Excel/JSON…",
    "Tablo adı:": "Table title:",
    "Otomatik algılanan tablo adı (isteğe bağlı düzenlenebilir)": "Auto-detected table title (optional, editable)",
    "Dışa aktarmada tablo adını dahil et": "Include table title in export",
    "APA 7 / Çizgili": "APA 7 / Ruled",
    "Izgara": "Grid",
    "Hizalı": "Aligned",
    "Otomatik İzleme Klasörü": "Watch Folder Automation",
    "Otomatik İzleme Klasörü…": "Watch Folder Automation…",
    "Klasöre bırakılan PDF'leri otomatik karart, sıkıştır ve arşivle": "Automatically redact, compress, and archive PDFs dropped into a folder",
    "Quantoria • Otomatik İzleme Klasörü": "Quantoria • Watch Folder Automation",
    "Klasör Eşleştirmesi": "Folder Mapping",
    "Gelen Klasörü:": "Inbox Folder:",
    "Çıktı Klasörü:": "Output Folder:",
    "Gözat…": "Browse…",
    "Otomatik Uygulanacak İşlemler": "Automated Pipeline Actions",
    "Filigran Metni:": "Watermark Text:",
    "İzleme Aralığı:": "Watch Interval:",
    "İzlemeyi Başlat": "Start Watching",
    "İzlemeyi Durdur": "Stop Watching",
    "Şimdi Bir Kez Tara": "Scan Now",
    "Beklemede": "Idle",
    "Klasör Seç": "Choose Folder",
    "İzleme aktif": "Watching active",
    "Tarama tamamlandı": "Scan completed",
    "Durduruldu": "Stopped",
    "İzleme Klasörü…": "Watch Folder…",
    "Akıllı PII karart (doğrulamalı)": "Smart PII Redaction (validated)",
    "PDF sıkıştır (Dengeli)": "Compress PDF (Balanced)",
    "PDF/A-2b arşiv formatına çevir": "Convert to PDF/A-2b archival format",
    "Form alanlarını düzleştir": "Flatten form fields",
    "Yapay zeka izlerini PDF üzerinde vurgula": "Highlight AI traces on PDF",
    "Filigran ekle": "Add watermark",
    "Veri aktarımı": "Data transfer",
    "Okunacak belge metni çevrimiçi Microsoft ses hizmetine gönderilecek. Gizli veri varsa yerel sesi seçin. Onaylıyor musunuz?": "Document text to be read will be sent to the online Microsoft speech service. Choose local voice for confidential data. Do you confirm?",
    "Çevrimiçi seslendirme iptal edildi.": "Online speech cancelled.",
    "Seçilen sayfaların metni çevrimiçi Microsoft ses hizmetine gönderilecek. Onaylıyor musunuz?": "Text of selected pages will be sent to the online Microsoft speech service. Do you confirm?",
    "Seçilen PDF sayfalarının metni dış çeviri hizmetine gönderilecek. Gizli veri varsa devam etmeyin. Onaylıyor musunuz?": "Text of selected PDF pages will be sent to an external translation service. Do not proceed if confidential. Do you confirm?",
    "Özet metni çevrimiçi Microsoft ses hizmetine gönderilecek. Onaylıyor musunuz?": "Summary text will be sent to the online Microsoft speech service. Do you confirm?",
    "Teknik eşleşme bulundu; yazarlık kanıtı değildir": "Technical match found; not proof of authorship",
    "Yüksek sezgisel iz; insan incelemesi gerekli": "High heuristic trace; human review required",
    "Orta sezgisel iz; insan incelemesi gerekli": "Moderate heuristic trace; human review required",
    "Düşük sezgisel iz; insan yazımı kanıtı değildir": "Low heuristic trace; not proof of human authorship",
    "Kalibre edilmemiş; metin örneği geniş": "Uncalibrated; broad text sample",
    "Kalibre edilmemiş; metin örneği sınırlı": "Uncalibrated; limited text sample",
    "Kalibre edilmemiş; kısa metin": "Uncalibrated; short text",
    "Sezgisel iz puanı, AI kullanım olasılığı veya yazarlık kanıtı değildir. Tek başına karar vermek için kullanmayın.": "Heuristic trace score is not AI probability or proof of authorship. Do not use alone for decisions.",
    "Doküman Çevirisi": "Document Translation",
    "Doküman Çevirisi…": "Document Translation…",
    "Quantoria • Doküman Çevirisi": "Quantoria • Document Translation",
    "Otomatik Algıla": "Auto Detect",
    "Dil değiştir": "Swap languages",
    "Çıktı Biçimi:": "Output Format:",
    "Akışkan Çevrilmiş PDF (.pdf) — Taşmasız": "Reflowed Translated PDF (.pdf) — No Overflow",
    "Word Belgesi (.docx)": "Word Document (.docx)",
    "Çift Dilli Word Tablosu (.docx)": "Bilingual Word Table (.docx)",
    "Sayfa Üzeri Çeviri PDF (.pdf)": "Inline Overlay PDF (.pdf)",
    "Markdown (.md)": "Markdown (.md)",
    "Düz Metin (.txt)": "Plain Text (.txt)",
    "Orijinal Metin": "Original Text",
    "Çevrilmiş Metin": "Translated Text",
    "Önizlemeyi Çevir": "Translate Preview",
    "Çeviriyi Kopyala": "Copy Translation",
    "Dokümanı Çevir ve Kaydet…": "Translate & Save Document…",
    "Çevrilen belgeyi kaydet": "Save translated document",
    "Çevrilen PDF oluşturuldu. Yeni sekmede açılsın mı?": "Translated PDF created. Open it in a new tab?",
    "Çeviri panoya kopyalandı.": "Translation copied to clipboard.",
    "PDF belgesini 16 dilde taşmasız PDF, Word (.docx), Markdown veya çift dilli çevir": "Translate PDF documents into 16 languages as reflowed PDF, Word (.docx), Markdown, or bilingual layout",
    "Rapor oluşturuldu:": "Report created:",
    "PDF parolası eksik veya hatalı.": "PDF password missing or incorrect.",
    "Görsel (*.png *.jpg *.jpeg)": "Image (*.png *.jpg *.jpeg)",
    "Analiz edilecek PDF dosyası bulunamadı.": "No PDF file found to analyze.",
    "## Özet Göstergeler (KPI)": "## Summary Metrics (KPI)",
    "Tamamlandı": "Completed",
    "Bulgu sınırına ulaşıldı; rapor eksik.": "Finding limit reached; report incomplete.",
    "Önerilen işlem": "Recommended action",
    "Ham değerler raporda gösterilmez.": "Raw values are not shown in the report.",
    "Bu kontrollerde bulgu yok.": "No findings in these checks.",
})
EN.update({
    "Preflight & PDF/A": "Preflight & PDF/A",
    "Preflight ve PDF/A": "Preflight & PDF/A",
    "Preflight ve PDF/A-2b…": "Preflight & PDF/A-2b…",
    "Toplu Form & Veri": "Batch Forms & Data",
    "Açık sekmeleri ve oturumu yeniden açılışta geri yükle": "Restore open tabs and session on launch",
    "Sabitle / Kaldır": "Pin / Unpin",
    "Özel Damga Ekle…": "Add Custom Stamp…",
    "Özel Damga Ekle": "Add Custom Stamp",
    "Damga metni:": "Stamp text:",
    "Damga": "Stamp",
    "İmza Kasası": "Signature Vault",
    "Kayıtlı imza seçin…": "Choose saved signature…",
    "Kasaya Kaydet": "Save to Vault",
    "İmza adı:": "Signature name:",
    "Quantoria • Gelişmiş PDF Birleştirme": "Quantoria • Advanced PDF Merge",
    "Birleştirilecek PDF dosyalarını sıralayın; isteğe bağlı sayfa aralığı ve yer imi başlığı belirleyin.": "Order PDF files to merge; optionally specify page ranges and bookmark titles.",
    "Kaldır": "Remove",
    "Sayfa Sayısı": "Pages",
    "Sayfa Aralığı (boş = tümü)": "Page Range (blank = all)",
    "Yer İmi Başlığı": "Bookmark Title",
    "Her belge için otomatik yer imi ekle": "Add automatic bookmark per document",
    "Birleştir ve Kaydet…": "Merge & Save…",
    "Birleştirilecek en az bir PDF dosyası seçin.": "Select at least one PDF file to merge.",
    "En az iki PDF seçin veya tek dosya için sayfa aralığı girin.": "Select at least two PDFs or specify a page range for a single file.",
    "Quantoria • Filigran Stüdyosu": "Quantoria • Watermark Studio",
    "Metin Filigranı": "Text Watermark",
    "Görsel Filigran": "Image Watermark",
    "PNG veya JPEG seçin…": "Choose PNG or JPEG…",
    "Görsel:": "Image:",
    "Yazı Boyutu:": "Font Size:",
    "Renk:": "Color:",
    "Konum:": "Position:",
    "Opaklık:": "Opacity:",
    "Sayfa Aralığı:": "Page Range:",
    "Tüm sayfalar (ör. 1,3-5)": "All pages (e.g. 1,3-5)",
    "Önce bir filigran görseli seçin.": "Choose a watermark image first.",
    "Filigran metni girin.": "Enter watermark text.",
    "Uygula": "Apply",
    "Arduvaz Gri": "Slate Gray",
    "Lacivert": "Navy Blue",
    "Kırmızı": "Crimson Red",
    "Koyu Gri": "Dark Gray",
    "Zümrüt": "Emerald",
    "Merkez": "Center",
    "Döşeme (Tekrarlı)": "Tile (Repeated)",
    "Alt Sol": "Bottom Left",
    "Alt Orta": "Bottom Center",
    "Alt Sağ": "Bottom Right",
    "🔒 Şifreli": "🔒 Encrypted",
    "✓ Yerel": "✓ Local",
    "Sözleşme Risk & Gizlilik Denetimi": "Contract Risk & Privacy Audit",
    "Yeni PDF aç…": "Open new PDF…",
    "Dosya yolunu kopyala": "Copy file path",
    "Dosya konumunu aç": "Open file location",
    "Belgeyi sabitle": "Pin document",
    "Sabitlemeyi kaldır": "Unpin document",
    "Bu sekmeyi kapat": "Close this tab",
    "Diğer sekmeleri kapat": "Close other tabs",
    "Tüm PDF sekmelerini kapat": "Close all PDF tabs",
    "Dosya yolu panoya kopyalandı.": "File path copied to clipboard.",
    "(Kayıt yok)": "(No recent files)",
    "Yazdırma Ayarları": "Print Settings",
    "Yazıcı": "Printer",
    "Yazıcı Özellikleri…": "Printer Properties…",
    "Yazıcı Özellikleri": "Printer Properties",
    "Kopya:": "Copies:",
    "Harmanla": "Collate",
    "Yazdırılacak Sayfalar": "Pages to Print",
    "Sayfa silme onayı": "Confirm page deletion",
    "Silinecek sayfalar": "Pages to delete",
    "Etki": "Impact",
    "Kaydedilmemiş değişiklikler": "Unsaved changes",
    "Metin Ekle Stüdyosu": "Add Text Studio",
    "Şeffaf zemin (alttaki içeriği örtmez)": "Transparent background (does not cover content below)",
    "Hafif vurgu zemini": "Light tint background",
    "Mevcut metin kutuları": "Existing text boxes",
    "Yeni Ekle": "Add New",
    "Seçiliyi Güncelle": "Update Selected",
    "Yazı boyutu": "Font size",
    "Metin rengi": "Text color",
    "Konum ve Boyut": "Position and Size",
    "Dijital imza uyarısı": "Digital signature warning",
    "Belge değiştirilirse mevcut dijital imza geçersiz olur": "Modifying this document will invalidate existing digital signatures",
    "İmzalı belge sonradan değiştirilmiş — dijital imza geçersiz!": "Signed document was modified — digital signature is invalid!",
    "Siyah": "Black",
    "Eklenecek metni yazın (Türkçe ve çok satırlı destekli)…": "Enter text to add (supports Turkish and multi-line)…",
    "Sayfaya tıklayarak konum seçin veya sürükleyerek kutu çizin / taşıyın.": "Click on the page to place or drag to draw / move the box.",
    "Önce silinecek metin kutusunu seçin.": "Select a text box to delete first.",
    "Metin boş olamaz.": "Text cannot be empty.",
    "Metin ekleme": "Add text",
    "Metin kutusu düzenleme": "Edit text box",
    "Metin kutusu silme": "Delete text box",
    "Metin kutusu güncellendi": "Text box updated",
    "Kaydedilmemiş değişiklikleriniz var. Çıkmadan önce ne yapmak istersiniz?": "You have unsaved changes. What would you like to do before closing?",
    "Kaynağın yedeğini al veya yeni kopya oluşturmanız önerilir.": "Creating a new copy or taking a backup of the source is recommended.",
    "Sayfa sıralaması kaydedilmedi": "Page order not saved",
    "Bekleyen redaksiyon işaretleri": "Pending redaction marks",
    "Dijital imza mevcut": "Digital signature present",
    "bütünlük sağlam": "integrity intact",
    "imza geçersiz": "signature invalid",
    "Diğer": "More",
    "Diğer araçlar": "More tools",
    "OCR Güven Skoru": "OCR Confidence Score",
    "Elle Düzelt": "Manual Correction",
    "Düzeltmeyi Kaydet…": "Save Correction…",
    "Ortalama OCR güveni": "Average OCR confidence",
    "Düşük güvenli sayfalar": "Low-confidence pages",
    "Özel aralık:": "Custom range:",
    "Örn: 1, 3-5": "e.g. 1, 3-5",
    "Alt küme:": "Subset:",
    "Yalnızca tek sayfalar": "Odd pages only",
    "Yalnızca çift sayfalar": "Even pages only",
    "Ters sırada yazdır": "Print in reverse order",
    "Sayfa Düzeni ve Kalite": "Page Layout and Quality",
    "Ölçekleme:": "Scaling:",
    "Sayfaya sığdır": "Fit to page",
    "Gerçek boyut (%100)": "Actual size (100%)",
    "Büyük sayfaları küçült": "Shrink oversized pages",
    "Yönlendirme:": "Orientation:",
    "Otomatik (Belgeye göre)": "Auto (Match page)",
    "Dikey": "Portrait",
    "Yatay": "Landscape",
    "Renk:": "Color:",
    "Renkli": "Color",
    "Siyah-Beyaz (Gri)": "Black & White (Grayscale)",
    "Gri Tonlama": "Grayscale",
    "Çift yön:": "Two-sided:",
    "Tek yönlü": "One-sided",
    "Çift yönlü (Uzun)": "Two-sided (Long edge)",
    "Çift yönlü (Kısa)": "Two-sided (Short edge)",
    "Kalite:": "Quality:",
    "Yüksek (300 DPI)": "High (300 DPI)",
    "Standart (200 DPI)": "Standard (200 DPI)",
    "Taslak (150 DPI)": "Draft (150 DPI)",
    "‹ Önceki": "‹ Previous",
    "Sonraki ›": "Next ›",
    "Sistemde kullanılabilir yazıcı bulunamadı.": "No available printer found on the system.",
    "Geçerli bir sayfa aralığı girin": "Enter a valid page range",
    "Özel sayfa aralığı girin (örn: 1, 3-5).": "Enter a custom page range (e.g. 1, 3-5).",
    "Seçili ölçütlere uyan sayfa yok.": "No pages match the selected criteria.",
    "Yazdırılacak sayfa bulunamadı.": "No pages found to print.",
    "Yazdırılacak sayfa seçilmedi.": "No pages selected to print.",
    "Lütfen geçerli bir yazıcı seçin.": "Please select a valid printer.",
    "Yazdırılıyor": "Printing",
    "Sayfalar yazıcıya gönderiliyor…": "Sending pages to printer…",
    "Yazdırma işlemi iptal edildi.": "Print job cancelled.",
    "Yazdırma hatası": "Print error",
    # Stage 1–3 UI additions
    "Odak okuma modu": "Focus reading mode",
    "Üst araç çubuklarını gizleyerek yalnızca belgeye odaklanın (Ctrl+Shift+M)": "Hide top toolbars to focus solely on the document (Ctrl+Shift+M)",
    "Odak okuma modu etkin (Ctrl+Shift+M ile çık)": "Focus reading mode enabled (press Ctrl+Shift+M to exit)",
    "Odak okuma modu kapatıldı": "Focus reading mode disabled",
    "Arama sonuçları": "Search results",
    "Ekle": "Insert",
    "Vurgulayıcı modu": "Highlighter mode",
    "Sarı": "Yellow",
    "Yeşil": "Green",
    "Pembe": "Pink",
    "Mavi": "Blue",
    "Vurgulayıcı etkin": "Highlighter active",
    "Bekleyen vurgular": "Pending highlights",
    "Vurgulama kaydetme": "Save highlights",
    "Vurgular kaydedildi": "Highlights saved",
    "Metni sürükleyerek art arda vurgulayın": "Drag over text to highlight continuously",
    "Bu belge taranmış görünüyor (aranabilir metin katmanı yok).": "This document appears to be scanned (no searchable text layer).",
    "OCR Başlat": "Start OCR",
    "Sayfaya tıkla-yaz": "Click-to-type on page",
    "Sayfaya tıklayarak doğrudan metin kutusu ekleyin": "Click on a page to add a text box directly",
    "Buraya doğrudan yaz": "Type directly here",
    "Metninizi yazın…": "Type your text…",
    "Siyah": "Black",
    "Lacivert": "Navy",
    "Kırmızı": "Red",
    "Form düzenlendi": "Form edited",
    "alan": "field(s)",
    "Formu Kaydet": "Save Form",
    "Bekleyen form düzenlemeleri": "Pending form edits",
    "Başka sekmeye kopyala": "Copy to another tab",
    "Başka sekmeye taşı": "Move to another tab",
    "Sayfa kopyalama": "Copy pages",
    "Sayfa taşıma": "Move pages",
    "Sayfalar diğer sekmeye kopyalandı": "Pages copied to target tab",
    "Sayfalar diğer sekmeye taşındı": "Pages moved to target tab",
    "Tüm sayfalar taşınamaz; kaynak PDF’de en az bir sayfa kalmalıdır.": "Cannot move all pages; the source PDF must keep at least one page.",
    # Beyond-the-leader 4-pillar additions
    "Serbest çizim kalemi": "Freehand ink pen",
    "Sayfa üzerinde serbest elle çizim yapın (Ctrl+Shift+D)": "Draw freehand directly on the page (Ctrl+Shift+D)",
    "Sayfa üzerinde sürükleyerek çizin": "Drag across the page to draw",
    "Bekleyen çizimler": "Pending drawings",
    "Çizim kaydetme": "Save drawings",
    "Çizimler kaydedildi": "Drawings saved",
    "Renk dönüşümü (Gri / Mürekkep Tasarrufu)…": "Color conversion (Gray / Ink Saver)…",
    "Renk dönüşümü": "Color conversion",
    "Quantoria • Renk dönüşümü": "Quantoria • Color Conversion",
    "Renkleri baskı veya arşiv için dönüştürür; orijinal dosya korunur.": "Converts colors for printing or archiving; the original file is preserved.",
    "Dönüşüm modu": "Conversion mode",
    "Gri tonlama": "Grayscale",
    "Mürekkep tasarrufu": "Ink saver",
    "Yüksek kontrast Siyah-Beyaz": "High-contrast B&W",
    "Sepya baskı": "Sepia print",
    "Çözünürlük": "Resolution",
    "Aranabilir metin katmanını koru": "Preserve searchable text layer",
    "Kopya Oluştur…": "Create Copy…",
    "QR kod / Doğrulama damgası ekle…": "Add QR code / Verification stamp…",
    "Quantoria • QR kod / Doğrulama damgası": "Quantoria • QR Code / Verification Stamp",
    "QR kod damgası": "QR code stamp",
    "QR içeriği": "QR payload",
    "SHA-256 Doğrulama Kodu Üret": "Generate SHA-256 Verification Code",
    "Konum": "Position",
    "Sağ alt": "Bottom right",
    "Sol alt": "Bottom left",
    "Sağ üst": "Top right",
    "Sol üst": "Top left",
    "Boyut": "Size",
    "İsteğe bağlı alt yazı": "Optional caption",
    "Alt yazı": "Caption",
    "Damgayı Ekle": "Add Stamp",
    "Erişilebilirlik denetimi (PDF/UA)…": "Accessibility check (PDF/UA)…",
    "Quantoria • Erişilebilirlik denetimi (PDF/UA)": "Quantoria • Accessibility Check (PDF/UA)",
    "Erişilebilirlik iyileştirme": "Accessibility remediation",
    "Güvenli Kopyada Otomatik İyileştirme": "Safe Copy Auto-Remediation",
    "Belge başlığı": "Document title",
    "Belge dili (/Lang)": "Document language (/Lang)",
    "DisplayDocTitle özelliğini aç": "Enable DisplayDocTitle",
    "Başlıklardan otomatik yer imi oluştur": "Auto-generate bookmarks from headings",
    "Eksik form alanı ipuçlarını (/TU) doldur": "Fill missing form field tooltips (/TU)",
    "JSON Raporu Kaydet": "Save JSON Report",
    "Güvenli Kopyada İyileştir…": "Remediate to Safe Copy…",
    "Rapor kaydedildi": "Report saved",
    "Doğal Dil Komut Asistanı…": "Natural Language Command Assistant…",
    "Quantoria • Doğal Dil Komut Asistanı": "Quantoria • Natural Language Command Assistant",
    "%100 Yerel • Buluta veri gönderilmez": "100% Local • No data sent to cloud",
    "Ne yapmak istediğinizi yazın… (örn. 2. sayfayı 90 derece sağa döndür)": "Type what you want to do… (e.g. rotate page 2 right 90 degrees)",
    "Örnek komutlar": "Example commands",
    "Çalıştırılacak işlem önizlemesi": "Planned action preview",
    "Komut bekleniyor": "Waiting for command",
    "Örnek bir komut yazın veya aşağıdan bir öneri seçin.": "Type an example command or choose a suggestion below.",
    "Uygula": "Apply",
    "Komut boş": "Empty command",
    "Komut anlaşılamadı": "Command not understood",
    "2. sayfayı 90 derece sağa döndür": "rotate page 2 right 90 degrees",
    "sayfa 2-3 sil": "delete pages 2-3",
    "'GİZLİ' filigran ekle": "add 'CONFIDENTIAL' watermark",
    "tüm sayfaları gri tonlamaya çevir": "convert all pages to grayscale",
    "mürekkep tasarrufu moduna dönüştür": "convert to ink saver mode",
    "doğrulama QR damgası ekle": "add verification QR stamp",
    "erişilebilirlik denetimi yap": "run accessibility check",
    "odak okuma modunu aç": "open focus reading mode",
    "QR kod / Doğrulama damgası": "QR code / Verification stamp",
    "Renk dönüşümü (Gri / Mürekkep Tasarrufu)": "Color conversion (Gray / Ink Saver)",
    "Erişilebilirlik denetimi (PDF/UA)": "Accessibility check (PDF/UA)",
    "Doğal Dil Komut Asistanı (Ctrl+J)": "Natural Language Command Assistant (Ctrl+J)",
    "Serbest çizim kalemi (Ctrl+Shift+D)": "Freehand ink pen (Ctrl+Shift+D)",
    "%100 yerel Türkçe/İngilizce doğal dil komutlarıyla PDF işlemlerini başlatın": "Launch PDF actions with 100% local natural language commands",
    "Sayfa üzerine doğrudan serbest elle çizim ve imza eskizi ekleyin": "Draw freehand ink marks and sketches directly on pages",
    "Aranabilir metni koruyarak gri tonlama, mürekkep tasarrufu veya sepya PDF üretin": "Create grayscale, ink-saver, or sepia PDFs while preserving searchable text",
    "Vektörel QR kod veya SHA-256 belge bütünlük doğrulama damgası ekleyin": "Embed a vector QR code or SHA-256 document integrity verification stamp",
    "ISO 14289-1 denetimi ve tek tıkla güvenli erişilebilirlik iyileştirmesi": "ISO 14289-1 audit and one-click safe accessibility remediation",
})
_EN_REVERSE = {value: key for key, value in EN.items()}
_LOCAL_REVERSE = {}
for _source, _english in EN.items():
    for _code in ("en", *CATALOGS):
        _LOCAL_REVERSE.setdefault(translate_english(_english, _code), _source)


# Templates are restricted to known interface strings; no document text is processed.
TEMPLATES = {
    "Sayfa {n}": "Page {n}",
    "{n} araç": "{n} tools",
    "{n} tablo bulundu": "{n} table(s) found",
    "Sayfa {n} yükleniyor…": "Loading page {n}…",
    "Örnek: 1,3-5 • Toplam {n} sayfa": "Example: 1,3-5 • {n} pages total",
    "Örnek: 1-{n}": "Example: 1-{n}",
    "Sayfa aralığı (1-{n}):": "Page range (1-{n}):",
    "Sayfalar {a} ile {b} arasında olmalıdır.": "Pages must be between {a} and {b}.",
    "{n} başarılı": "{n} succeeded",
    "{n} hatalı": "{n} failed",
    "{n} dosya kaydedildi. Kaynak PDF değiştirilmedi.": "{n} file(s) saved. Source PDF unchanged.",
    "{n} sayfada metin katmanı bulunamadı.": "No text layer found on {n} page(s).",
    "{n} metinli sayfa atlandı.": "{n} page(s) with text skipped.",
    "{n} konu": "{n} topics",
    "{name} araçlarını göster": "Show {name} tools",
    "Sayfa {a}/{b} (%{c})": "Page {a}/{b} ({c}%)",
    "~{n} dk": "~{n} min",
    "Yazdır — {name}": "Print — {name}",
    "Tüm sayfalar ({n})": "All pages ({n})",
    "Geçerli sayfa ({n})": "Current page ({n})",
    "{n} sayfa yazdırılacak.": "{n} page(s) will be printed.",
    "Sayfa {n} ({done} / {total})": "Page {n} ({done} / {total})",
    "Sayfa {done} / {total} yazıcıya gönderiliyor…": "Sending page {done} / {total} to printer…",
}
TEMPLATES.update(TEMPLATES_EXTRA)
_PATTERNS = []
for source, target in sorted(TEMPLATES.items(), key=lambda pair: len(pair[0]), reverse=True):
    names = re.findall(r"{(\w+)}", source)
    pattern = re.escape(source)
    for name in names:
        pattern = pattern.replace(re.escape("{" + name + "}"), "(?P<" + name + ">" + (r"\d+" if name in {"n", "total", "done", "count"} else ".+?") + ")")
    _PATTERNS.append((re.compile("^" + pattern + "$"), target))


def language():
    app = QApplication.instance()
    service = getattr(app, "_ui_languages", None)
    return service.code if service else "tr"


_PREFIX_TRANSLATIONS = {
    "Dışa aktarım tamamlanamadı: ": "Export failed: ",
    "Seçim dışa aktarıldı: ": "Selection exported: ",
    "PDF klasörüne yazılamıyor: ": "Cannot write to PDF folder: ",
    "Hata: ": "Error: ",
    "Tamamlandı: ": "Complete: ",
    "OCR tamamlandı: ": "OCR complete: ",
    "İptal ediliyor…": "Cancelling…",
    "Uzmanlık profili değiştirildi: ": "Niche profile switched: ",
    "Dosya: ": "File: ",
    "Klasör: ": "Folder: ",
    "Aralık: ": "Range: ",
    "Başlık: ": "Title: ",
    "Yıl: ": "Year: ",
    "Önce: ": "Before: ",
    "Kazanç: ": "Saved: ",
    "Şifreleme: ": "Encryption: ",
    "Mevcut Parola: ": "Current Password: ",
    "Güven Düzeyi: ": "Confidence Level: ",
    "Değerlendirme: ": "Assessment: ",
    "- **Değerlendirme:** ": "- **Assessment:** ",
    "Kanıt: ": "Evidence: ",
    "Açıklama:\n": "Description:\n",
    "Tespit Edilen Kanıt / Örnek:\n": "Detected Evidence / Sample:\n",
    "Güven: ": "Confidence: ",
    "Hedef PDF: ": "Target PDF: ",
    "Hedef PDF seçilmedi   —   ": "No target PDF selected   —   ",
    "İşletim sistemi: ": "Operating system: ",
    "Değişen sayfa: ": "Changed pages: ",
    "Ek adları: ": "Attachment names: ",
    "Toplam Sayfa: ": "Total Pages: ",
    "Toplam sayfa: ": "Total pages: ",
    "Toplam Dosya Boyutu: ": "Total File Size: ",
    "Açıklama sayısı: ": "Annotations count: ",
    "Form alanı sayısı: ": "Form fields count: ",
    "Karışık sayfa boyutları: ": "Mixed page sizes: ",
    "Gömülü olmayan yazı tipleri: ": "Unembedded fonts: ",
    "150 DPI altı görseller: ": "Images under 150 DPI: ",
    "Şifreli: ": "Encrypted: ",
    "Bilinmeyen iş akışı: ": "Unknown playbook: ",
    "Çıktı mevcut veya kaynakla aynı: ": "Output exists or matches source: ",
    "Önizleme hatası: ": "Preview error: ",
    "Özet oluşturulamadı: ": "Could not generate summary: ",
    "Risk analizi yapılamadı: ": "Risk analysis failed: ",
    "Yapay zeka izi analizi yapılamadı: ": "AI trace analysis failed: ",
    "Analiz tamamlanamadı: ": "Analysis failed: ",
    "LLM bağlantı hatası: ": "LLM connection error: ",
    "Boyut analizi okunamadı: ": "Could not read size analysis: ",
    "Güvenlik durumu okunamadı: ": "Could not read security status: ",
    "İmzalı kopya oluşturuldu: ": "Signed copy created: ",
    "Yapay zeka izi raporu oluşturuldu:\n": "AI trace report created:\n",
    "PDF raporu oluşturuldu:\n": "PDF report created:\n",
    "HTML raporu oluşturuldu:\n": "HTML report created:\n",
    "Rapor oluşturuldu:\n": "Report created:\n",
    "Dosya oluşturuldu:\n": "File created:\n",
    "Dosya dışa aktarıldı:\n": "File exported:\n",
    "Güvenli kopya oluşturuldu:\n": "Protected copy created:\n",
    "Form alanları kalıcı olarak düzleştirildi:\n": "Form fields permanently flattened:\n",
    "Rapor dışa aktarıldı: ": "Report exported: ",
    "Belge bütünlüğü: ": "Document integrity: ",
    "Kriptografik imza: ": "Cryptographic signature: ",
    "Seçilen köklere güven: ": "Trust against selected roots: ",
    "Zaman Damgası (RFC 3161): ": "Timestamp (RFC 3161): ",
    "Değişiklik: ": "Modification: ",
    "Ön Tarama — Doğrulanmış PII Adayı: ": "Prescan — Verified PII Candidates: ",
    "Kategori dağılımı (ham değer gizlendi): ": "Category breakdown (raw values hidden): ",
    "# Quantoria AI Belge Analiz Raporu — ": "# Quantoria AI Document Analysis Report — ",
    "Yapay Zeka İzi Olasılığı: %": "AI Trace Probability: %",
    "Sözleşme Risk Skoru: ": "Contract Risk Score: ",
    "Cümle ": "Sentence ",
    "Yazdırma kuyruğuna gönderildi: ": "Sent to print queue: ",
}


_SHORTCUT_RE = re.compile(r"(.+?)(\s{2,}\([^)]+\))")
_RATIO_BULLET_RE = re.compile(r"(\d+/\d+) • (.*)")
_TEMPLATE_NAME_RE = re.compile(r"{(\w+)}")
_REVERSE_TEMPLATE_CACHE: dict[str, list[tuple[re.Pattern, str]]] = {}


def _reverse_template_patterns(lang: str) -> list[tuple[re.Pattern, str]]:
    cached = _REVERSE_TEMPLATE_CACHE.get(lang)
    if cached is not None:
        return cached
    patterns: list[tuple[re.Pattern, str]] = []
    for source, target in TEMPLATES.items():
        localized = translate_english(target, lang)
        names = _TEMPLATE_NAME_RE.findall(localized)
        pattern = re.escape(localized)
        for name in names:
            pattern = pattern.replace(
                re.escape("{" + name + "}"),
                "(?P<" + name + ">" + (r"\d+" if name in {"n", "total", "done", "count"} else ".+?") + ")",
            )
        patterns.append((re.compile("^" + pattern + "$"), source))
    _REVERSE_TEMPLATE_CACHE[lang] = patterns
    return patterns


_QT_STD_TR = {
    "Yes": "Evet",
    "No": "Hayır",
    "OK": "Tamam",
    "Cancel": "İptal",
    "Save": "Kaydet",
    "Discard": "Vazgeç",
    "Close": "Kapat",
    "Apply": "Uygula",
    "Reset": "Sıfırla",
    "Open": "Aç",
    "Help": "Yardım",
    "Retry": "Yeniden dene",
    "Ignore": "Yoksay",
    "Abort": "Durdur",
    "No to All": "Tümüne Hayır",
    "Yes to All": "Tümüne Evet",
    "Save All": "Tümünü Kaydet",
}


def _qt_std_key(text: str) -> str | None:
    stripped = text.replace("&", "").strip()
    return _QT_STD_TR.get(stripped)


@lru_cache(maxsize=4096)
def _source_text_cached(text: str, lang: str) -> str:
    """Recover stable Turkish UI source strings with O(1) lookup and precompiled patterns."""
    std = _qt_std_key(text)
    if std is not None and text.replace("&", "").strip() != std:
        return std
    if text in EN:
        return text
    if text in _LOCAL_REVERSE:
        return _LOCAL_REVERSE[text]
    if text in _EN_REVERSE:
        return _EN_REVERSE[text]
    shortcut_match = _SHORTCUT_RE.fullmatch(text)
    if shortcut_match:
        base, sc = shortcut_match.groups()
        orig_base = _source_text_cached(base, lang)
        if orig_base != base:
            return orig_base + sc
    for sep in ("  •  ", " • "):
        if sep in text:
            return sep.join(_source_text_cached(part, lang) for part in text.split(sep))
    for pattern, source in _reverse_template_patterns(lang):
        match = pattern.fullmatch(text)
        if match:
            return source.format(**{key: _source_text_cached(val, lang) for key, val in match.groupdict().items()})
    return text


def source_text(text):
    """Recover stable UI identifiers from translated labels."""
    if not isinstance(text, str) or not text:
        return text
    return _source_text_cached(text, language())


def _tr_english(text):
    if not isinstance(text, str) or not text or language() == "tr":
        return text
    if text in EN:
        return EN[text]
    shortcut_match = _SHORTCUT_RE.fullmatch(text)
    if shortcut_match:
        base, sc = shortcut_match.groups()
        tr_base = _tr_english(base)
        if tr_base != base:
            return tr_base + sc
    for pattern, target in _PATTERNS:
        match = pattern.fullmatch(text)
        if match:
            return target.format(**{key: _tr_english(value) if value in EN or value else value for key, value in match.groupdict().items()})
    if ";;" in text:
        parts = [_tr_english(part) for part in text.split(";;")]
        if any(a != b for a, b in zip(parts, text.split(";;"))):
            return ";;".join(parts)
    if "\n" in text:
        return "\n".join(_tr_english(line) for line in text.split("\n"))
    for sep in ("  •  ", " • ", "  |  ", "  —  ", "   —   ", " — "):
        if sep in text:
            parts = text.split(sep)
            translated_parts = [_tr_english(part) for part in parts]
            if any(a != b for a, b in zip(translated_parts, parts)):
                return sep.join(translated_parts)
    for prefix, translated in _PREFIX_TRANSLATIONS.items():
        if text.startswith(prefix):
            rest = text[len(prefix):]
            return translated + (_tr_english(rest) if rest else "")
    match = _RATIO_BULLET_RE.fullmatch(text)
    if match:
        return match[1] + " • " + _tr_english(match[2])
    return text


@lru_cache(maxsize=4096)
def _tr_cached(text: str, lang: str) -> str:
    return translate_english(_tr_english(text), lang)


def tr(text):
    if not isinstance(text, str) or not text:
        return text
    lang = language()
    if lang == "tr":
        std = _qt_std_key(text)
        return std if std is not None else text
    return _tr_cached(text, lang)


class InterfaceLanguages(QObject):
    changed = Signal(str)

    def __init__(self, app, settings=None):
        super().__init__(app)
        self.app = app
        self.settings = settings or QSettings(QSettings.defaultFormat(), QSettings.Scope.UserScope, "Quantoria", "PDF Studio")
        saved = self.settings.value("interface/language", "system")
        self.preference = saved if saved in LANGUAGE_CHOICES else "system"
        self.code = system_language() if self.preference == "system" else self.preference
        self.pending = False
        self._dirty_pending = False
        self._dirty_widgets = set()
        self._last_applied_code = self.code
        self._font_families = None
        self.loaded_font_codes = set()
        self.applying = False
        app.installEventFilter(self)

    def set_language(self, code):
        if code not in LANGUAGE_CHOICES:
            raise ValueError("Unsupported interface language")
        self.preference = code
        self.code = system_language() if code == "system" else code
        self.settings.setValue("interface/language", code)
        self.settings.sync()
        self.apply()
        self.changed.emit(self.code)

    def eventFilter(self, obj, event):
        if self.applying:
            return False
        etype = event.type()
        if etype in (QEvent.Type.Show, QEvent.Type.ChildPolished, QEvent.Type.ActionAdded):
            if self.code != "tr" or self._last_applied_code != "tr":
                self._dirty_widgets.add(obj)
                self._schedule_dirty()
            elif etype == QEvent.Type.Show and isinstance(obj, QWidget) and (
                obj.inherits("QDialog") or obj.inherits("QMessageBox") or obj.inherits("QInputDialog")
            ):
                self._dirty_widgets.add(obj)
                self._schedule_dirty()
        elif etype == QEvent.Type.LayoutRequest:
            if (
                self.code != "tr"
                and isinstance(obj, QWidget)
                and obj.__class__.__name__ != "ClickablePage"
            ):
                self._dirty_widgets.add(obj)
                self._schedule_dirty()
        return False

    def schedule(self):
        if not self.pending and not self.applying:
            self.pending = True
            QTimer.singleShot(0, self.apply)

    def _schedule_dirty(self):
        if self.pending or self._dirty_pending or self.applying:
            return
        self._dirty_pending = True
        QTimer.singleShot(0, self._apply_dirty)

    def _field(self, obj, key, getter, setter):
        current = getter()
        fields = getattr(obj, "_interface_sources", None)
        if fields is None:
            fields = {}
            obj._interface_sources = fields
        if not current and key not in fields:
            fields[key] = ("", "")
            return
        if key in fields:
            original, rendered = fields[key]
            if current == rendered and self.code == self._last_applied_code:
                return
            if current != rendered:
                original = source_text(current)
        else:
            original, rendered = source_text(current), current
        translated = tr(original)
        fields[key] = (original, translated)
        if translated != current:
            setter(translated)

    def _sync_direction_and_fonts(self):
        target_dir = Qt.RightToLeft if self.code == "ar" else Qt.LeftToRight
        if self.app.layoutDirection() != target_dir:
            self.app.setLayoutDirection(target_dir)
        preferred = {"zh-CN": ("Microsoft YaHei UI", "Microsoft YaHei", "Noto Sans CJK SC"),
                     "ja": ("Yu Gothic UI", "Yu Gothic", "Meiryo", "Noto Sans CJK JP"),
                     "ar": ("Segoe UI", "Tahoma")}
        if self.code in {"zh-CN", "ja"} and self.code not in self.loaded_font_codes:
            self.loaded_font_codes.add(self.code)
            font_names = {"zh-CN": ("msyh.ttc", "simsun.ttc"),
                          "ja": ("YuGothR.ttc", "meiryo.ttc")}
            folder = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
            for name in font_names[self.code]:
                candidate_file = folder / name
                if candidate_file.is_file():
                    QFontDatabase.addApplicationFont(str(candidate_file))
            self._font_families = None
        if self.code in preferred:
            if self._font_families is None:
                self._font_families = set(QFontDatabase.families())
            families = self._font_families
            candidate = next((f for f in preferred.get(self.code, ()) if f in families), None)
        else:
            candidate = None
        for window in self.app.topLevelWidgets():
            font = window.font()
            if not hasattr(window, "_interface_font_families"):
                window._interface_font_families = font.families()
            wanted = ([candidate] if candidate else []) + window._interface_font_families
            if font.families() != wanted:
                font.setFamilies(wanted)
                window.setFont(font)

    def _translate_action(self, action):
        for name in ("text", "toolTip", "statusTip"):
            self._field(action, name, getattr(action, name),
                        getattr(action, "set" + name[0].upper() + name[1:]))

    def _translate_subtree(self, obj, seen_widgets, seen_actions):
        if obj is None or not _qt_is_valid(obj):
            return
        try:
            if isinstance(obj, QAction):
                if obj not in seen_actions:
                    seen_actions.add(obj)
                    self._translate_action(obj)
                return
            if not isinstance(obj, QWidget):
                return
            nodes = [obj, *obj.findChildren(QWidget)]
            for w in nodes:
                if w not in seen_widgets and _qt_is_valid(w):
                    seen_widgets.add(w)
                    self._widget(w)
                    for action in w.actions():
                        if action not in seen_actions and _qt_is_valid(action):
                            seen_actions.add(action)
                            self._translate_action(action)
            for action in obj.findChildren(QAction):
                if action not in seen_actions and _qt_is_valid(action):
                    seen_actions.add(action)
                    self._translate_action(action)
        except RuntimeError:
            pass

    def _apply_dirty(self):
        self._dirty_pending = False
        if self.pending or self.applying:
            return
        if self.code != self._last_applied_code:
            self._dirty_widgets.clear()
            self.apply()
            return
        if not self._dirty_widgets:
            return
        dirty = list(self._dirty_widgets)
        self._dirty_widgets.clear()
        self.applying = True
        try:
            if self.code == "ar" or self.app.layoutDirection() != Qt.LeftToRight:
                target_dir = Qt.RightToLeft if self.code == "ar" else Qt.LeftToRight
                if self.app.layoutDirection() != target_dir:
                    self.app.setLayoutDirection(target_dir)
            seen_widgets = set()
            seen_actions = set()
            for obj in dirty:
                self._translate_subtree(obj, seen_widgets, seen_actions)
        finally:
            self.applying = False

    def apply(self):
        self.pending = False
        self._dirty_pending = False
        self._dirty_widgets.clear()
        self.applying = True
        try:
            self._sync_direction_and_fonts()
            seen = set()
            for widget in self.app.allWidgets():
                self._widget(widget)
                for action in widget.actions():
                    if action not in seen:
                        seen.add(action)
                        self._translate_action(action)
            for action in self.app.findChildren(QAction):
                if action not in seen:
                    self._field(action, "text", action.text, action.setText)
            self._last_applied_code = self.code
        finally:
            self.applying = False

    def _widget(self, widget):
        for name in ("windowTitle", "toolTip", "statusTip", "accessibleName"):
            self._field(widget, name, getattr(widget, name),
                        getattr(widget, "set" + name[0].upper() + name[1:]))
        if isinstance(widget, (QLabel, QAbstractButton)):
            self._field(widget, "text", widget.text, widget.setText)
        if isinstance(widget, QProgressBar):
            self._field(widget, "format", widget.format, widget.setFormat)
        if isinstance(widget, QGroupBox):
            self._field(widget, "title", widget.title, widget.setTitle)
        if isinstance(widget, (QLineEdit, QPlainTextEdit, QTextEdit)):
            self._field(widget, "placeholder", widget.placeholderText, widget.setPlaceholderText)
        if isinstance(widget, QListWidget) and not widget.property("interfaceUserItems"):
            for index in range(widget.count()):
                item = widget.item(index)
                self._field(widget, ("list_item", index), item.text, item.setText)
        if isinstance(widget, QTableWidget):
            for index in range(widget.columnCount()):
                item = widget.horizontalHeaderItem(index)
                if item:
                    self._field(widget, ("table_header", index), item.text, item.setText)
        if isinstance(widget, QTreeWidget):
            item = widget.headerItem()
            for index in range(widget.columnCount()):
                self._field(widget, ("tree_header", index), lambda i=index, it=item: it.text(i),
                            lambda text, i=index, it=item: it.setText(i, text))
        if isinstance(widget, QComboBox) and not widget.isEditable() and not widget.property("interfaceUserItems"):
            blocker = QSignalBlocker(widget)
            for index in range(widget.count()):
                self._field(widget, ("item", index), lambda i=index: widget.itemText(i),
                            lambda text, i=index: widget.setItemText(i, text))
            del blocker
        if isinstance(widget, QTabBar):
            blocker = QSignalBlocker(widget)
            for index in range(widget.count()):
                self._field(widget, ("tab", index), lambda i=index: widget.tabText(i),
                            lambda text, i=index: widget.setTabText(i, text))
            del blocker
        if isinstance(widget, QStatusBar):
            self._field(widget, "message", widget.currentMessage, widget.showMessage)


def install_languages(settings=None):
    app = QApplication.instance()
    if not hasattr(app, "_ui_languages"):
        app._ui_languages = InterfaceLanguages(app, settings)
    return app._ui_languages
