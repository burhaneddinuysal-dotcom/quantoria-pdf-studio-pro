# Sesli okuma ve doğal akış

Okuma şu anda yerel Qt/Windows ses motorunu kullanır; belge metni dışarı gönderilmez. Türkçe, İngilizce, Fransızca, İspanyolca, Çince, Japonca, Portekizce ve Arapça için dil seçimi ve okuma akışı vardır. Seçilen dilin sesi Windows’ta kurulu değilse başka dilde okumak yerine açıklayıcı hata verilir.

## Doğal akış

Tercihler → Sesli okuma → **Doğal cümle ve paragraf duraklarını kullan** varsayılan olarak açıktır.

- Cümle sonunda ek kısa durak, paragraf sonunda daha uzun durak uygulanır.
- Çince/Japonca tam noktası ve Arapça soru işareti tanınır.
- Yaygın dil kısaltmaları, kişi baş harfleri, ondalık sayılar ve bağlantı içindeki noktalar cümle sınırı olarak bölünmez.
- PDF’nin yumuşak tire ve tipografik ligatürleri konuşma metninde temizlenir. Görünür anlamlı tireler, bilimsel sayılar ve formüller değiştirilmez.
- Aynı dilde kullanıcı tarafından seçilen ses önceliklidir. Otomatik seçimde Natural/Neural adıyla sunulan kurulu sesler öne alınır.
- Durak sırasında duraklatma/devam etme ve durdurma çalışır. Durdurulan okuma zamanlayıcıyla yeniden başlamaz.
- Kaynak atıflarını atlama ve işaretlenen yerden okuma korunur. PDF dosyası değiştirilmez.

## Kalite sınırı

Bu düzenleme mevcut sesi insan sesine veya sinirsel sese dönüştürmez. Vurgu, ses rengi, sözcüklerin bağlama göre telaffuzu ve ses üretim kalitesi kurulu ses motorunun yeteneğidir. Her metinde kusursuz diksiyon garantisi verilmez. Özel isimler ve bilimsel ifadeler özellikle dinlenerek kontrol edilmelidir. Otomatik metin düzeltme adına anlam değiştiren telaffuz tahminleri yapılmaz.

Bu geliştirme ortamında Windows motoru WinRT; kurulu konuşma dilleri en_US ve tr_TR, görülen Türkçe ses Microsoft Tolga’dır. Diğer altı dilin gerçek sesli testi uygun ses paketleri olmadan tamamlanmış sayılmaz. Otomatik testler ses çalmaz; metin akışı ve kuyruk davranışını sınar.

Daha doğal çevrimiçi sinirsel ses ayrı bir sağlayıcı, maliyet ve belge metninin dışarı aktarılmasına ilişkin ürün tercihi gerektirir. Bu çalışmada çevrimiçi servis bağlanmamış ve metin gönderilmemiştir.

Motor belgeleri: [Qt TextToSpeech Engines](https://doc.qt.io/qtforpython-6/overviews/qttexttospeech-engines.html).
