"""Searchable tool center with a local favorites collection."""
from dataclasses import dataclass
import json

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
    QLineEdit, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)
from original_icons import ALIASES as _SECTION_ALIASES, section_icon
from ui_languages import tr
from ui_theme import STYLE, command_icon, dialog_stylesheet


@dataclass(frozen=True)
class Tool:
    key: str
    category: str
    title: str
    description: str
    method: str
    args: tuple = ()


TOOLS = (
    Tool("create","Oluştur ve düzenle","PDF oluştur","Görsellerden PDF oluştur","create_from_images"),
    Tool("create_pdf","Oluştur ve düzenle","Çoklu biçimden PDF oluştur","Markdown, metin, HTML, Word (.docx) veya şablondan PDF üret","create_pdf_dialog"),
    Tool("merge","Oluştur ve düzenle","Dosyaları birleştir","PDF belgelerini tek dosyada birleştir","merge_files"),
    Tool("organize_pages","Oluştur ve düzenle","Görsel sayfa organizatörü","Küçük resimleri sürükleyerek sırala, döndür, çoğalt ve sayfa ekle","organize_pages_dialog"),
    Tool("pages","Oluştur ve düzenle","Sayfaları organize et","Sayfa ekle, taşı, çoğalt, sil ve döndür","_help_workspace",("Sayfalar",)),
    Tool("edit","Oluştur ve düzenle","PDF'yi düzenle","Metin ve açıklama araçlarını aç","_help_workspace",("Düzenle",)),
    Tool("block_edit","Oluştur ve düzenle","Akıllı blok metin düzenleyici","Çok satırlı paragraf/blok metnini font, boyut ve renkle düzenle","edit_text_block"),
    Tool("bookmarks","Oluştur ve düzenle","Yer imleri (İçindekiler)","Yer imlerini düzenle veya başlıklardan otomatik oluştur","edit_bookmarks_dialog"),
    Tool("page_eng","Oluştur ve düzenle","Sayfa mühendisliği","Sayfa kırpma, A4/Letter boyutlandırma, N-Up ve kitapçık düzeni","page_engineering_dialog"),
    Tool("export","Oluştur ve düzenle","PDF'yi dışa aktar","PDF, Word, Excel, PowerPoint, metin ve görseller","save_as"),
    Tool("ocr","Oluştur ve düzenle","Tarama ve OCR","Taranmış sayfalara yerel aranabilir metin ekle","ocr_document"),
    Tool("prepare","Formlar ve imzalar","Form Tasarla","Metin alanı, onay kutusu ve açılır liste ekle","place_pdf_tool",("form",)),
    Tool("auto_form","Formlar ve imzalar","Otomatik form algıla","Çizgi, kutu ve onay işaretlerinden tek tıkla etkileşimli PDF form alanları üret","auto_detect_forms_dialog"),
    Tool("fill","Formlar ve imzalar","Form doldur","Desteklenen PDF form alanlarını doldur","fill_pdf_form"),
    Tool("batch_forms","Formlar ve imzalar","Toplu form ve veri","JSON/CSV form verisi aktarımı, düzleştirme ve toplu PDF üretimi","batch_forms_dialog"),
    Tool("certificates","Formlar ve imzalar","Sertifikalar ve dijital imza","PFX/P12 ile kopya imzala; çevrimdışı bütünlük ve güven denetimi","show_certificates"),
    Tool("sign","Formlar ve imzalar","Görsel imza","PNG/JPEG imzasını sayfaya yerleştir; sertifikalı imza değildir","place_pdf_tool",("signature",)),
    Tool("comment","İncele ve paylaş","Yorum yap","Yapışkan not ekle","insert_note"),
    Tool("vector","İncele ve paylaş","Vektör şekil ve çizim","Dikdörtgen, daire, ok, çizgi ve serbest kalem ekle","add_vector_shape"),
    Tool("stamp","İncele ve paylaş","Damga","Onay, taslak ve gizlilik damgaları ekle","place_pdf_tool",("stamp",)),
    Tool("compare","İncele ve paylaş","Görsel ve metin karşılaştır","İki PDF'yi yan yana, piksel fark haritası ve metin farkıyla karşılaştır","compare_two"),
    Tool("split_view","İncele ve paylaş","Bölünmüş görünüm","Aynı pencerede iki PDF'yi veya sayfayı yan yana görüntüle","toggle_split_view"),
    Tool("measure","İncele ve paylaş","2D ölçüm","İki nokta arasındaki mesafeyi ölçekle ölç","place_pdf_tool",("measure",)),
    Tool("area_measure","İncele ve paylaş","2D alan ve çevre ölçümü","Çokgen alanı (m²/cm²) ve çevresini ölçekle ölç","area_measure_dialog"),
    Tool("audit","Koru ve incele","Belge Otopsisi","Paylaşmadan önce gizlilik ve belge kontrolleri","audit_active"),
    Tool("sanitize_ship","Koru ve incele","Tek tıkla paylaşıma hazırla","PII karartma, üstveri/ek silme, düzleştirme ve sıkıştırmayı tek adımda uygula","sanitize_document_dialog"),
    Tool("ai_assistant","Koru ve incele","AI Belge Asistanı","Çevrimdışı özet, kritik madde çıkarımı ve belgeye soru-cevap","ai_assistant_dialog"),
    Tool("case_room","İncele ve paylaş","Çoklu PDF Vaka Odası","Birden fazla PDF arasında çapraz soru-cevap ve karşılaştırmalı risk analizi","case_room_dialog"),
    Tool("citation","İncele ve paylaş","Kaynakça ve Alıntı (APA 7 / BibTeX / RIS)","Açık makaleden APA 7, BibTeX, RIS künyesi ve sayfa numaralı alıntı kopyala","citation_dialog"),
    Tool("workspaces","Belgeler ve genel","Çalışma Oturumları (Sekme Grupları)","Açık PDF sekmelerini proje veya tez oturumu olarak kaydedip tek tıkla geri açın","workspaces_dialog"),
    Tool("bilingual_pdf","Oluştur ve düzenle","Çift Dilli PDF Çevirisi","Düzeni koruyan yan yana ayna PDF veya çevrilmiş kopya oluştur","bilingual_translate_dialog"),
    Tool("document_translate","Oluştur ve düzenle","Doküman Çevirisi","PDF belgesini 16 dilde taşmasız PDF, Word (.docx), Markdown veya çift dilli çevir","document_translator_dialog"),
    Tool("table_extractor","Oluştur ve düzenle","Akıllı Tablo Çıkarıcı","PDF tablolarını algıla, düzenle ve Excel/CSV/JSON olarak kaydet","table_extractor_dialog"),
    Tool("audio_briefing","Özelleştir ve oku","Sesli Özet Brifing","Uzun belgeden kısa sesli yönetici özeti oluştur, dinle veya MP3/WAV kaydet","audio_briefing_dialog"),
    Tool("watch_folder","Özelleştir ve oku","Otomatik İzleme Klasörü","Klasöre bırakılan PDF'leri otomatik karart, sıkıştır ve arşivle","watch_folder_dialog"),
    Tool("ai_trace","Koru ve incele","Yapay zeka izi kontrolü","Belgede yapay zeka üretim izlerini, stilometrik ritmi ve üstveriyi denetle","ai_trace_dialog"),
    Tool("highlight_ai","Koru ve incele","Yapay zeka izlerini sarıya boya","Belgede yapay zeka izi taşıyan cümle, sohbet ve Markdown kalıntılarını doğrudan sarıya boya","highlight_ai_traces"),
    Tool("security_center","Koru ve incele","Güvenlik ve izin merkezi","Kullanıcı/sahip parolası, yazdırma ve kopyalama izin kısıtlamaları","security_center_dialog"),
    Tool("encrypt","Koru ve incele","Koru","AES-256 ile parola korumalı kopya oluştur","protect"),
    Tool("redact","Koru ve incele","Redaksiyon","Seçili alanın PDF içeriğini kalıcı kaldır","redact_selection"),
    Tool("pii_redact","Koru ve incele","Akıllı PII karartma","TCKN, IBAN, e-posta, telefon ve kartları tek tıkla kalıcı karart","auto_redact_pii_dialog"),
    Tool("preflight","Koru ve incele","Preflight ve PDF/A","Font, DPI, sayfa kutuları denetimi ve PDF/A-2b arşiv çıktısı","preflight_pdfa_dialog"),
    Tool("bates","Koru ve incele","Bates ve Üst/Altbilgi","Çoklu belgede Bates numaralandırma ve dinamik üst/altbilgi","bates_headers_dialog"),
    Tool("compress","Koru ve incele","PDF sıkıştır ve alan denetimi","Görselleri yeniden sıkıştırıp dosya boyutunu küçültün","compress_pdf_dialog"),
    Tool("optimize","Koru ve incele","PDF'yi en iyileştir","Kayıpsız PDF optimizasyonu","optimize_document"),
    Tool("metadata","Koru ve incele","Üstveriyi temizle","Belge bilgi alanlarını ve XMP'yi kaldır","clear_metadata"),
    Tool("batch","Özelleştir ve oku","Toplu İşlem Akışı","Kayıtlı iş akışlarını PDF kopyalarına toplu uygula","show_action_wizard"),
    Tool("catalog","Özelleştir ve oku","Kalıcı PDF dizini","PDF klasörlerini dizine al ve saklanan metinlerde ara","show_catalog"),
    Tool("search","Özelleştir ve oku","Klasörde ara","Bir klasördeki PDF metinlerini ara","batch_search"),
    Tool("speech","Özelleştir ve oku","Yüksek sesle oku","18+ dilde çevrimdışı veya Neural TTS destekli canlı sesli okuma","read_aloud",(True,)),
    Tool("audiobook","Özelleştir ve oku","Sesli Kitap (MP3/WAV)","Belge sayfalarını çok dilli MP3 (Neural) veya çevrimdışı WAV sesli kitaba dönüştür","export_audiobook_dialog"),
    Tool("fullscreen","Özelleştir ve oku","Tam ekran","Belgeyi tam ekranda sun","toggle_fullscreen"),
    Tool("command_palette","Özelleştir ve oku","Komut Paleti (Ctrl+Shift+P)","Tüm araçlara, iş akışlarına ve son belgelere klavyeden anında erişin","show_command_palette"),
    Tool("prompt_cmd","Özelleştir ve oku","Doğal Dil Komut Asistanı (Ctrl+J)","%100 yerel Türkçe/İngilizce doğal dil komutlarıyla PDF işlemlerini başlatın","prompt_command_dialog"),
    Tool("ink_draw","İncele ve paylaş","Serbest çizim kalemi (Ctrl+Shift+D)","Sayfa üzerine doğrudan serbest elle çizim ve imza eskizi ekleyin","toggle_ink_draw_mode"),
    Tool("colorize_pdf","Oluştur ve düzenle","Renk dönüşümü (Gri / Mürekkep Tasarrufu)","Aranabilir metni koruyarak gri tonlama, mürekkep tasarrufu veya sepya PDF üretin","colorize_pdf_dialog"),
    Tool("qr_stamp","Koru ve incele","QR kod / Doğrulama damgası","Vektörel QR kod veya SHA-256 belge bütünlük doğrulama damgası ekleyin","qr_stamp_dialog"),
    Tool("accessibility","Koru ve incele","Erişilebilirlik denetimi (PDF/UA)","ISO 14289-1 denetimi ve tek tıkla güvenli erişilebilirlik iyileştirmesi","accessibility_audit_dialog"),
    Tool("playbook","Özelleştir ve oku","Niş İş Akışları (Playbook)","Sözleşme denetimi, KVKK, akademik AI ve teknik teslimat iş akışlarını çalıştırın","open_playbook_dialog"),
    Tool("license","Özelleştir ve oku","Lisans ve paketler","Free ve Pro Desktop paketleri; yerel lisans etkinleştirme","show_license"),
    Tool("preferences","Özelleştir ve oku","Tercihler","Görünüm, okuma, dil ve belge tercihleri","show_preferences"),
)


class ToolCenter(QDialog):
    def __init__(self, owner, settings):
        super().__init__(owner)
        self.owner, self.settings = owner, settings
        self.setWindowTitle("Quantoria • Araçlar merkezi")
        self.setStyleSheet(dialog_stylesheet(
            owner,
            extra_light="QDialog { background:#f3f5fa; }",
            extra_dark="QDialog { background:#0f172a; }",
        ))
        self.resize(1080, 740)
        try:
            saved = json.loads(settings.value("tools/favorites", "[]"))
            self.favorites = {key for key in saved if key in {tool.key for tool in TOOLS}}
        except (TypeError, ValueError):
            self.favorites = set()
        layout = QVBoxLayout(self)
        title = QLabel("Tüm PDF araçlarınız tek yerde")
        title.setObjectName("section")
        layout.addWidget(title)
        row = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Araç ara…")
        row.addWidget(self.search, 1)
        self.category = QComboBox()
        self.category.addItem("Tümü", "")
        for name in dict.fromkeys(tool.category for tool in TOOLS):
            self.category.addItem(section_icon(name), name, name)
        row.addWidget(self.category)
        self.favorites_only = QCheckBox("Yalnızca favoriler")
        row.addWidget(self.favorites_only)
        layout.addLayout(row)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self.content = QWidget()
        self.grid = QGridLayout(self.content)
        self.grid.setSpacing(14)
        scroll.setWidget(self.content)
        layout.addWidget(scroll, 1)
        self.status = QLabel()
        layout.addWidget(self.status)
        self.search.textChanged.connect(self.populate)
        self.category.currentIndexChanged.connect(self.populate)
        self.favorites_only.toggled.connect(self.populate)
        self.populate()

    def favorite(self, key, checked):
        self.favorites.add(key) if checked else self.favorites.discard(key)
        self.settings.setValue("tools/favorites", json.dumps(sorted(self.favorites)))
        self.settings.sync()

    def populate(self, *_):
        while self.grid.count():
            item = self.grid.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        term = self.search.text().casefold().strip()
        tools = [tool for tool in TOOLS if
                 (not self.category.currentData() or tool.category == self.category.currentData()) and
                 (not self.favorites_only.isChecked() or tool.key in self.favorites) and
                 (not term or term in (tr(tool.title)+" "+tr(tool.description)+" "+tr(tool.category)).casefold())]
        for index, tool in enumerate(tools):
            card = QFrame()
            card.setObjectName("tile")
            column = QVBoxLayout(card)
            heading = QHBoxLayout()
            heading.setSpacing(10)
            badge = QLabel()
            badge.setFixedSize(34, 34)
            badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            icon_key = tool.method if tool.method in _SECTION_ALIASES else tool.category
            badge.setPixmap(section_icon(icon_key).pixmap(32, 32))
            heading.addWidget(badge)
            free = tool.key in {"comment", "speech", "fullscreen", "preferences", "license", "audit"}
            title = QLabel(tr(tool.title) + ("" if free else " • Pro"))
            title.setObjectName("section")
            title.setWordWrap(True)
            heading.addWidget(title, 1)
            favorite = QCheckBox("★")
            favorite.setAccessibleName(tr("Favori araç"))
            favorite.setChecked(tool.key in self.favorites)
            favorite.toggled.connect(lambda checked, key=tool.key: self.favorite(key, checked))
            heading.addWidget(favorite)
            column.addLayout(heading)
            description = QLabel(tool.description)
            description.setWordWrap(True)
            description.setMinimumHeight(42)
            column.addWidget(description)
            button = QPushButton("Aracı aç")
            button.setIcon(command_icon(tool.method, color="#ffffff"))
            button.clicked.connect(lambda checked=False, item=tool: self.launch(item))
            column.addWidget(button)
            self.grid.addWidget(card, index//3, index%3)
        self.status.setText(f"{len(tools)} araç")
        self.grid.setRowStretch((len(tools)+2)//3, 1)

    def launch(self, tool):
        self.accept()
        QTimer.singleShot(0, lambda: getattr(self.owner, tool.method)(*tool.args))
