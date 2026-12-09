# Quantoria lisans modeli — Microsoft Store

Satış kararı: Microsoft Store üzerinden **15 günlük deneme + tek seferlik tam sürüm satın alma**. Ayrı ödeme sitesi veya kullanıcıya gönderilecek lisans dosyası gerekmiyor.

## Müşteri sürümü

MSIX paketinin kimliği Partner Center uygulama kaydıyla birebir eşleşir. Uygulama Microsoft Store’dan aktif deneme veya tam lisans alır. Denemenin başlangıcını ve bitiş tarihini Store belirler. Süre dolunca belge işlemleri kilitlenir; dosyalar silinmez. Kullanıcı uygulamadaki **Microsoft Store’dan satın al** düğmesiyle Microsoft’un ödeme ekranını açar. **Satın almayı / lisansı yenile** aynı Store hesabının lisansını yeniden okur.

Satın alma sonucu tek başına Pro açmaz; Store lisansı tekrar doğrulanır. Paketlenmiş sürümde eski .qlicense kayıtları ve yerel deneme sayacı erişim sağlamaz. Fiyat Store’dan alınır. Tam lisans aynı Store ürünü için geçerlidir; aynı üründeki güncellemelerde yeniden ödeme alınmaz.

## Geliştirme sürümü

[BASLAT.bat](BASLAT.bat), kaynak uygulamayı QUANTORIA_DEVELOPMENT=1 ile başlatır. Mevcut tüm yerel özellikler açıktır; deneme kaydı başlatılmaz veya sıfırlanmaz. Paketlenmiş EXE bu geliştirme değişkenini kabul etmez. Kaynak sürümde kalan eski imzalı lisans/sayaç modülleri geriye dönük testler için tutulmuştur; müşteri Store ekranında dosya etkinleştirme bulunmaz.

## Yayından önce kalan iş

Partner Center hesabındaki uygulama kaydı, gerçek Identity Name/Publisher, ücretli fiyatlandırma, **15 günlük Store denemesi**, destek/gizlilik adresleri ve Store üzerinden gerçek kurulum testi tamamlanmalıdır. Gerçek ödeme veya yayınlama bu kod değişikliğinde yapılmamıştır.

Adımlar, paketleme komutları, test koşulları ve resmî kaynaklar: [Microsoft Store kurulumu](store/MICROSOFT_STORE_KURULUM.md).

Katı Store lisans denetimleri ve sınırları: [Lisans koruması](store/LISANS_KORUMASI.md).
