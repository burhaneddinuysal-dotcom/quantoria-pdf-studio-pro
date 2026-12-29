"""Searchable, offline help grounded in the desktop application's capabilities."""
from dataclasses import dataclass
from html import unescape
import re
import unicodedata


@dataclass(frozen=True)
class Article:
    key: str
    title: str
    category: str
    body: str
    workspace: str = ""


ARTICLES = (
    Article("start", "İlk PDF’nizle başlayın", "Başlangıç",
        """<p>Dosyanızı <b>PDF aç</b> veya <b>Ctrl+O</b> ile seçin. PDF’yi pencereye sürükleyip bırakabilirsiniz.
        Her belge ayrı bir sekmede açılır; <b>Oturum Kurtarma</b> açık sekmeleri sonraki açılışta geri yükleyebilir ve sık kullandığınız belgeleri ana ekrana sabitleyebilirsiniz.</p>
        <p><b>Dil / Language</b> menüsünden Türkçe, English, Français, Español, 简体中文, 日本語, Português veya العربية seçebilirsiniz. Açık belgeler korunur, seçim sonraki açılışlarda hatırlanır. Arayüz dili belge metnini değiştirmez.</p>
        <ol><li>Üstteki çalışma alanlarından Dosya, Düzenle, Sayfalar, İncele veya Güvenlik’i seçin.</li>
        <li>Sol panelden sayfaya gidin; üstteki arama kutusuyla metin bulun. Alt durum çubuğundan canlı okuma ilerlemesini ve yakınlaştırmayı kontrol edin.</li>
        <li>Düzenleme öncesinde <a href="help:save">kayıt ve geri alma davranışını</a> okuyun.</li></ol>
        <p>Araçlar → Tüm araçlar ile kategorilere ve favorilere erişin; <b>Ctrl+Shift+P</b> ile Komut Paletini açın. Ctrl+K tercihleri, F11 tam ekranı açar. Seslendirme menüsü yerel WinRT/OneCore veya isteğe bağlı Neural TTS ile sesli okuma sunar. Formlar ve imzalar menüsünde <b>Form Tasarla</b>, doldurma, otomatik form algılama ve kayıtlı <b>İmza/Damga Kasası</b> bulunur. Görsel imza sertifikalı dijital imza değildir. Yardımı <b>F1</b> ile yeniden açabilirsiniz.</p>""", "Dosya"),
    Article("save", "Kaydetme, yedekleme ve geri alma", "Düzenleme",
        """<p><b>PDF düzenlemeleri aynı dosyayı günceller.</b> İşlem önce geçici bir PDF’ye yazılır; doğrulanınca
        açık PDF’nin yerini alır. Ctrl+S, otomatik kayıt davranışını açıklayan bildirimi gösterir.</p>
        <p>Birleştirme, görsellerden PDF ve şifreli kopya oluşturma gibi yeni belge işlemleri çıktı adı ister.
        Dışa aktarma kendi hedef dosyasını veya klasörünü kullanır.</p>
        <p>Ctrl+Z geri alır; Ctrl+Y veya Ctrl+Shift+Z yeniden uygular.
        PDF geçmişi dosya başına en fazla 20 işlemi bu uygulama oturumu boyunca saklar.
        Program kapandığında bu geçmiş silinir; kalıcı yedek yerine geçmez.</p>
        <p>Önemli belgeleri düzenlemeden önce dosyanın ayrı bir kopyasını tutun.
        Metin kutusu odaktaysa geri alma o kutudaki metne uygulanır.</p>""", "Düzenle"),
    Article("selection", "Metin seçin, düzeltin ve açıklama ekleyin", "Düzenleme",
        """<ol><li>Seçilebilir PDF metnini fareyle sürükleyin. Tek tıklayıp kelime için <b>çift tıklayın</b>, tüm paragrafı seçmek için <b>üç kez arka arkaya tıklayın</b>.</li>
        <li>Ctrl+C ile kopyalayın veya sağ tık / yüzen seçim çubuğundan metni düzenleyin, blok düzenleyiciyi açın, çevirin ya da seslendirin.</li>
        <li>Açıklamalar menüsünden çoklu renk vurgulama, altını çizme, üstünü çizme, vektör çizim, not ve gelişmiş Filigran Stüdyosu araçlarını kullanın.</li></ol>
        <p>Akıllı Blok Metin Düzenleyici çok satırlı blokları arka plan rengiyle eşleştirerek düzenler; yine de işlem sonrasında sayfa düzenini kontrol edin.</p>
        <p>Resim biçimindeki yazılar doğrudan seçilemez. <a href="help:no-text">Metin seçilemiyor</a> konusuna bakın.</p>""", "Düzenle"),
    Article("pages", "Sayfaları düzenleyin ve PDF’leri birleştirin", "Sayfalar",
        """<p>Sayfalar menüsünden boş sayfa veya başka PDF’den sayfa ekleyebilir;
        taşıma, çoğaltma, döndürme ve silme işlemleri yapabilirsiniz.</p>
        <p>Sol panelde küçük resimleri sürükleyerek sıraladıktan sonra
        <b>Sayfalar → Sol paneldeki sırayı uygula</b> komutunu kullanın.</p>
        <p>PDF böl ile belgeyi parçalara ayırın. Seçilen sayfaları dışa aktarmak yeni bir PDF oluşturur.
        Birden fazla PDF’yi tek belgede toplamak için <b>Dosya → PDF birleştir</b> yolunu kullanın.</p>
        <p>Sayfa silme ve sıralama gibi düzenlemeler açık dosyayı günceller.
        <a href="help:save">Geri alma ve yedekleme</a> bilgilerini inceleyin.</p>""", "Sayfalar"),
    Article("export", "Farklı kaydet: Word, metin ve görseller", "Dosya",
        """<p><b>Dosya → Farklı kaydet / Dışa aktar</b> veya <b>Ctrl+Shift+S</b> ile çıktı ekranını açın.</p>
        <ol><li>PDF kopyası, Word (DOCX), Excel tabloları (XLSX), görüntü tabanlı PowerPoint (PPTX), TXT, HTML, PNG, JPEG, WebP veya TIFF biçimini seçin.</li>
        <li>Tüm sayfalar, geçerli sayfa ya da 1,3-5 gibi bir sayfa aralığı belirleyin.</li>
        <li>Görsellerde 72–300 DPI ve JPEG/WebP için kalite seçin.</li>
        <li>Konum seç ile hedef dosyayı veya görsel klasörünü belirleyin, Dışa aktar’a basın.</li></ol>
        <p>PNG, JPEG, WebP ve TIFF her sayfa için ayrı bir görsel üretir.
        Hedefte aynı adlı görseller varsa farklı bir klasör seçin; mevcut görsellerin üzerine yazılmaz.</p>
        <p>Word aktarımında <b>Düzen ve tablolar</b> varsayılandır: metin, tablolar ve görseller düzenlenebilir öğelere dönüştürülür.
        Karmaşık sayfalarda düzen farklılıkları olabilir. <b>Görünümü koru</b>, sayfaları seçtiğiniz DPI ile görüntü olarak taşır;
        bu modda metin ve tablolar doğrudan düzenlenemez. <b>Sade metin</b>, yalnızca seçilebilir metni aktarır.
        TXT ve HTML de yalnızca seçilebilir metni aktarır; görseller ve özgün düzen aktarılmaz.
        Dosya → Tarama ve OCR ile yerel Türkçe/İngilizce metin katmanı oluşturabilirsiniz. OCR sonucu kontrol edilmelidir. Seçilen sayfaların tamamı metinsizse sade metin çıktıları oluşturulmaz; Word görünüm modu taranmış sayfalarda da kullanılabilir.</p>
        <p>Kaynak PDF değiştirilmez. Tam PDF kopyası özgün dosyanın birebir kopyasıdır;
        sayfa aralığından üretilen PDF’de imzalar ve belge bağlantıları ayrıca incelenmelidir.</p>
        <p>İşlem sırasında Vazgeç ile durdurabilirsiniz. Tamamlanınca dosya konumları ekranda listelenir.</p>""", "Dosya"),
    Article("search", "Belgede arama ve iki PDF’yi karşılaştırma", "İnceleme",
        """<p>Ctrl+F ile arama kutusuna geçin, metni yazıp Enter’a basın.
        Sonraki eşleşme için F3, önceki için Shift+F3 kullanın.</p>
        <p><b>İncele → Klasörde toplu ara</b>, seçtiğiniz klasördeki PDF’lerde metin arar.
        Sonuçları CSV olarak kaydedebilirsiniz. Okunamayan dosyalar ayrıca bildirilir.</p>
        <p><b>İki PDF karşılaştır</b> için tam iki PDF seçin. Bu araç çıkarılabilen metinleri satır düzeyinde karşılaştırır;
        görsel, düzen veya anlam analizi yapmaz. Görüntülenen farklar ilk 250 satırla sınırlıdır.</p>""", "İncele"),
    Article("audit", "Belge Otopsisi ile paylaşım öncesi inceleyin", "Güvenlik",
        """<ol><li>İncele veya Güvenlik alanından <b>Belge Otopsisi</b>ni açın.</li>
        <li>Tarama bitince Öncelikli, İncelenecek ve Bilgi filtrelerini kullanın.</li>
        <li>Bir bulguyu seçip <b>Bulgunun sayfasına git</b> ile belge üzerinde doğrulayın.</li>
        <li>İsterseniz tamamlanan raporu JSON olarak kaydedin.</li></ol>
        <p>Metindeki e-posta, kontrol toplamı geçerli T.C. kimlik numarası ve TR IBAN adayları;
        üstveri, ekler, açıklamalar ve bekleyen karartmalar gibi işaretler incelenir.</p>
        <p>Tarama dosyayı değiştirmez. Rapor ham metin veya alan değerlerini içermez; dosya adını ve bulgu bilgilerini içerir.
        OCR, ek içeriği ve imza geçerliliği kontrol edilmez. Bulgu çıkmaması güvenlik garantisi değildir.</p>""", "Güvenlik"),
    Article("redaction", "Kalıcı karartma ve üstveri temizliği", "Güvenlik",
        """<p>Önce hassas metni seçin, sonra <b>Güvenlik → Seçili alanı kalıcı karart</b> komutunu kullanın.
        Araç seçilen alandaki PDF içeriğini kaldırır; yalnızca üzerine siyah kutu çizmekle yetinmez.</p>
        <p>İşlem aynı dosyayı günceller. Sonrasında sayfanın görünümünü ve arama sonucunu kontrol edin.
        Yakındaki görseller ve çizimler de etkilenebilir.</p>
        <p><b>Belge üstverisini temizle</b>, belge bilgi alanlarını ve XMP’yi kaldırır.
        Belge içindeki metni, form değerlerini ve dosya eklerini tümüyle temizlemez.</p>
        <p>Belge Otopsisi uygulanmamış karartma açıklamalarını bulabilir;
        siyah bir şekille örtülmüş metni otomatik saptamaz.</p>""", "Güvenlik"),
    Article("translation", "Metni ve belgeleri 18 dilde çevirin", "Çeviri",
        """<ol><li>Metni seçip sağ tıklayın → <b>Seçili metni çevir</b> veya tüm belgeyi çevirmek için <b>İncele → Doküman Çevirisi (Ctrl+Shift+L)</b> ya da <b>Çift Dilli PDF Çevirisi</b> araçlarını açın.</li>
        <li>Otomatik Algıla dahil 18 program dilinden kaynak ve hedef dili seçin.</li>
        <li>Çevrim dışı <b>Argos Translate</b> (tamamen yerel) veya onaylı çevrim içi sağlayıcıları kullanın. Satır sonları ve tireli bölünmeler çeviri öncesi otomatik normalize edilir.</li></ol>
        <p>Çevrim içi sağlayıcılar için gönderimden önce açık onay istenir.
        Argos için dil modeli ayrıca kurulmalıdır. Seçili metin çevirisi kaynak PDF’yi değiştirmez.</p>
        <p><a href="help:translation-error">Çeviri sorunlarını giderme</a></p>""", "Düzenle"),
    Article("privacy", "Hangi işlemler internet kullanır?", "Güvenlik",
        """<p><b>%100 Yerel (cihazdan veri çıkmaz):</b> PDF görüntüleme, düzenleme, arama, dışa aktarma, yerel OCR,
        Akıllı Tablo Çıkarıcı, Çoklu PDF Vaka Odası, Belge Otopsisi, AI Asistanı (çevrimdışı BM25/MMR özet ve soru-cevap),
        yerel LLM sunucuları (<code>localhost</code> / <code>127.0.0.1</code>), Argos çevrim dışı çeviri, yerel WinRT sesli okuma, yardım içeriği ve sistem bilgileri.</p>
        <p><b>İsteğe bağlı çevrimiçi / bulut (açık onay gerektirir):</b></p>
        <ul><li>MyMemory ve Google çevirisi seçili metni dış hizmete gönderir.</li>
        <li>Kaynakça ve Alıntı aracında DOI sorgusu yalnızca tıkladığınızda ve onayınızla DOI kimliğini Crossref’e gönderir.</li>
        <li>AI Asistanı’nda uzak HTTPS LLM sunucusu yalnızca yerel kilit kapatıldığında ve onayınızla seçili pasajları gönderir; TCKN, IBAN, kart, e-posta ve telefon numaraları varsayılan olarak gönderimden önce maskelenir.</li>
        <li>Neural seslendirme seçilirse okunacak metin çevrimiçi ses hizmetine gönderilir.</li></ul>
        <p>Argos çevirisi model kurulduktan sonra çevrim dışı kullanılabilir; model indirme ayrıca internet gerektirir.</p>
        <p>Sistem bilgileri ekranı açık PDF adını, belge metnini, parolaları veya kullanıcı klasörünü raporlamaz.
        Kopyaladığınız bilgileri paylaşmadan önce kendiniz de inceleyebilirsiniz.</p>""", "Güvenlik"),
    Article("no-text", "Metin seçilemiyor veya arama sonuç vermiyor", "Sorun giderme",
        """<ol><li>Bir kelimeyi fareyle seçmeyi deneyin. Sayfa yalnızca resimse metin katmanı bulunmayabilir.</li>
        <li>İncele → Belge analizi ile metinsiz sayfa sayısını kontrol edin.</li>
        <li>Arama ifadesini kısaltıp yeniden deneyin; satır sonları ve belge kodlaması eşleşmeyi etkileyebilir.</li></ol>
        <p>Dosya → Tarama ve OCR ile metin katmanlı yeni bir PDF oluşturun; ardından bu çıktıyı açın. Mevcut metinli sayfalar atlanır. OCR hata yapabilir; sonucu kontrol edin. PNG çıktısı almak OCR yapmaz.</p>""", "İncele"),
    Article("save-error", "Dosya kaydedilemiyor veya salt okunur", "Sorun giderme",
        """<ol><li>PDF’nin ve bulunduğu klasörün yazılabilir olduğunu kontrol edin.</li>
        <li>Dosyayı başka bir uygulama kullanıyorsa o uygulamada kapatın.</li>
        <li>Bulut veya ağ klasöründe sorun varsa dosyanın bir kopyasını yerel, yazılabilir bir klasöre alın.</li>
        <li>Diskte boş alan bulunduğundan emin olun; işlem geçici PDF ve oturum geçmişi için alan kullanır.</li></ol>
        <p>Başarısız işlemi tekrar etmeden önce hata mesajını okuyun ve dosyanın mevcut durumunu kontrol edin.
        <a href="help:save">Kayıt ve yedekleme</a> konusuna bakın.</p>""", "Dosya"),
    Article("translation-error", "Çeviri bağlantısı veya model hatası", "Sorun giderme",
        """<p><b>Çevrim içi:</b> İnternet, VPN ve proxy ayarlarınızı kontrol edin.
        Hizmet kullanım sınırına ulaşılmış olabilir. Daha kısa bir metin veya başka bir sağlayıcı deneyin.</p>
        <p><b>Çevrim dışı:</b> Argos bileşeni ile kaynak/hedef dil modelinin kurulmuş olması gerekir.
        Kaynak sürümdeki CEVRIMDISI_MODEL_KUR.bat kurulum aracını kullanabilirsiniz.
        Bileşenin yüklü olması gereken dil modelinin de yüklü olduğunu göstermez.</p>
        <p>Google istemcisi eksikse kaynak sürümde AKILLI_ARACLAR_KUR.bat yardımcı kurulumunu kullanın.
        Çeviri sonucu belgenize otomatik uygulanmaz.</p>""", "Düzenle"),
    Article("password-error", "Parolalı PDF açılamıyor", "Sorun giderme",
        """<p>Dosyayı açarken parola istenirse belgenin doğru açılış parolasını girin.
        Büyük/küçük harfleri ve klavye düzenini kontrol edin.</p>
        <p>Parola bilinmiyorsa belge sahibinden isteyin. Uygulama parola kırma aracı içermez.
        Şifresiz bir dosya da açılmıyorsa dosya bozuk veya eksik olabilir; bilinen sağlam bir kopyayı deneyin.</p>
        <p>Güvenlik → PDF parola koruması ile ayrı bir şifreli çıktı oluşturabilirsiniz.</p>""", "Güvenlik"),
    Article("limits", "Desteklenen özellikler ve bilinen sınırlar", "Uygulama",
        """<p>Quantoria PDF Studio Pro; PDF görüntüleme, oturum kurtarma, üçlü tıkla paragraf seçimi, akıllı blok metin ve vektör düzenleme,
        sayfa aralığı seçmeli birleştirme, canlı önizlemeli Filigran Stüdyosu, yerel İmza/Damga Kasası, PAdES-B/T dijital imza, PDF/A-2b dönüştürme,
        18 dilde doküman çevirisi, yerel AI Belge Asistanı (SSRF/PII/prompt-injection kalkanlı) ve WinRT/Neural Sesli Stüdyo araçlarını içerir.</p>
        <p>Word düzeyinde tüm sayfa paragraf yeniden dizgisi, XFA dinamik formları, PDF içi JavaScript çalıştırma ve otomatik form hesaplamaları, çevrimiçi OCSP/CRL iptal denetimi,
        harici güven listesi sunucuları ve PDF/UA tam otomatik etiketleme henüz sunulmaz. XFA, betikli ve hesaplamalı formlar açılışta ve Belge Otopsisi’nde tespit edilip uyarılır; betikler çalıştırılmaz.
        Preflight ve PDF/A ekranında salt okunur erişilebilirlik ve PDF/UA ön denetimi bulunur; düzenlemelerde mevcut etiket yapısı korunur.</p>
        <p>Belge Otopsisi ve 5 katmanlı AI İzi Denetçisi bulguları karar destek amaçlıdır; tek başına hukuki veya akademik hüküm yerine geçmez.
        Türkçe çevrimdışı AI özet/soru-cevap, otomatik akademik künye çıkarımı, tablo çıkarımı ve çoklu PDF karşılaştırma akışları
        <b>henüz bağımsız kullanıcı araştırmasıyla doğrulanmamış farklılaşma hipotezleridir</b>; doğruluk belge düzeni ve tarama kalitesine göre değişebilir, çıktıları mutlaka alıntılanan kaynak sayfa üzerinde kontrol edin.
        Yerel yazım önerileri tam Türkçe morfolojik yazım denetimi sağlamaz.</p>"""),
    Article("legal", "Bağımsızlık, Standartlar ve Açık Kaynak Lisansı (AGPLv3)", "Uygulama",
        """<p><b>Quantoria PDF Studio Pro</b>, ISO 32000 PDF standardı ve ISO 19005-2 (PDF/A-2b) arşiv uyumluluğu esas alınarak geliştirilmiş
        tamamen bağımsız ve açık kaynaklı bir masaüstü yazılımıdır. Üçüncü taraf PDF yazılım üreticileri veya markalarıyla hiçbir ilişkisi, sponsorluğu ya da ortaklığı yoktur.</p>
        <ul><li><b>Fiyat:</b> Ücretsiz (0 TL) — abonelik, reklam, deneme süresi veya özellik kilidi yoktur.</li>
        <li><b>Lisans:</b> Telif Hakkı © 2026 Quantoria Labs. <b>GNU Affero General Public License v3.0 veya sonrası (AGPL-3.0-or-later)</b> kapsamında özgür yazılımdır.</li>
        <li><b>Özgürlük ve Yükümlülük:</b> Kaynak kodunu inceleyebilir, değiştirebilir ve aynı lisans koşulları altında karşılık gelen kaynak kodunu sunarak yeniden dağıtabilirsiniz. Uygulama <b>hiçbir garanti olmaksızın ("OLDUĞU GİBİ")</b> sunulmaktadır.</li></ul>
        <p>Tam lisans metni ve kaynak kod erişim bilgileri uygulama klasöründeki <code>LICENSE</code>, <code>THIRD_PARTY_NOTICES.txt</code>,
        <code>assets/DEJAVU_LICENSE.txt</code> ve <code>ICONS_LICENSE.md</code> dosyalarında yer alır.</p>"""),
    Article("about", "Quantoria PDF Studio hakkında", "Uygulama",
        """<p><b>Quantoria PDF Studio — Workspace 2.0</b></p>
        <p>PDF’leri yerel cihazınızda güvenle açmak, düzenlemek, çevirmek, imzalamak ve incelemek için geliştirilen bağımsız çalışma alanı.</p>
        <p>Workspace 2.0; oturum kurtarma, başlangıçta belge sabitleme, canlı okuma süresi ve yakınlaştırma kaydırıcılı durum çubuğu,
        İmza/Damga Kasası, Sayfa Aralıklı Birleştirme, Filigran Stüdyosu, 18 dilde çeviri, üst/alt menü atlayan Sesli Stüdyo ve güvenlik kalkanlı AI Asistanı içerir. Yardım merkezi çevrim dışı kullanılabilir.</p>
        <p>Teknik destek için Sistem bilgileri sekmesinden ortam özetini kopyalayabilirsiniz.
        Bu işlem otomatik olarak hiçbir yere gönderim yapmaz.</p>
        <p><a href="help:limits">Desteklenen özellikler ve bilinen sınırlar</a> ·
        <a href="help:privacy">Veri ve internet kullanımı</a> ·
        <a href="help:legal">Bağımsızlık ve marka bildirimi</a></p>"""),
)


def normalize_search(text: str) -> str:
    text = unescape(re.sub(r"<[^>]*>", " ", text))
    text = text.replace("ı", "i").replace("İ", "i").casefold()
    return "".join(c for c in unicodedata.normalize("NFKD", text)
                   if not unicodedata.combining(c))


def get_articles():
    from ui_languages import language
    if language() == "tr":
        return ARTICLES
    from dataclasses import replace
    from help_english import ARTICLES_EN
    return tuple(replace(a, title=ARTICLES_EN[a.key][0], body=ARTICLES_EN[a.key][1]) for a in ARTICLES)


def search_articles(query="", category="Tümü"):
    from ui_languages import source_text
    category = source_text(category)
    terms = normalize_search(query).split()
    tr_by_key = {a.key: a for a in ARTICLES}
    results = []
    for a in get_articles():
        if category != "Tümü" and a.category != category:
            continue
        tr_a = tr_by_key.get(a.key, a)
        haystack = normalize_search(
            f"{a.title} {a.category} {a.body} {tr_a.title} {tr_a.body}"
        )
        if all(term in haystack for term in terms):
            results.append(a)
    return results
