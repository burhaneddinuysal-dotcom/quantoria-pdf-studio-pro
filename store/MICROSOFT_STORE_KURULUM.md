# Microsoft Store ödeme ve lisans kurulumu

## Uygulamadaki akış

Satış kanalı MSIX üzerinden Microsoft Store’dur. Paketlenmiş uygulama Windows.Services.Store API’sini kullanır. Fiyat ve ürün kimliği mevcut uygulamanın Store kaydından alınır; tahmini fiyat veya örnek ürün kimliği müşteriye gösterilmez. Satın alma, uygulamanın Windows pencere tanıtıcısına bağlanmış Microsoft ödeme ekranında yapılır.

- İlk açılışta Store lisansı sorgulanır. Lisans doğrulanana kadar belge işlemleri kilitlidir.
- Aktif deneme lisansı tüm mevcut yerel araçları açar. Bitiş tarihi Microsoft’tan okunur.
- Aktif tam lisans Pro’yu açar. Yerel .qlicense dosyası veya QSettings Pro bayrağı Store paketine hak kazandırmaz.
- Satın alma başarılı veya zaten satın alınmış sonucundan sonra lisans yeniden sorgulanır. Sadece satın alma yanıtı erişim açmaz.
- Satın alma iptali, ağ/sunucu hatası veya doğrulama hatası ücretli erişim sağlamaz.
- Lisans değişimi bildirimi ve periyodik yenileme açık oturumu günceller. Deneme süresi dolunca belge işlemleri kapanır; belgeler silinmez.
- Store API çevrimdışıyken Windows’un önbelleğindeki lisansı döndürebilir. Uygulama ayrı bir yerel hak kaydı üretmez.
- Geliştirme başlatıcısı tüm araçları açık tutar; gerçek ödeme başlatmaz.

## Partner Center’da yapılacaklar

1. Quantoria PDF Studio için Windows MSIX uygulama kaydını oluşturun veya mevcut kaydı kullanın.
2. Ürün kimliği bölümündeki **Package/Identity/Name** ve **Package/Identity/Publisher** değerlerini alın. Bunlar tahmin edilmez.
3. Fiyatlandırmada uygulamayı **ücretli, tek seferlik satın alma** olarak ayarlayın. Ücretsiz ürün veya abonelik oluşturmayın.
4. **Free trial → Time-limited → 15 days** seçin. Deneme süresini Store yönetir; uygulama içinde yeniden 15 günlük sayaç başlatılmaz.
5. Ürünün aynı Store kaydındaki sonraki güncellemelerini alan mevcut müşterileri yeniden ücretlendirme sözü vermeyin. Ayrı bir ücretli ana sürüm planlanırsa bunun ayrı Store ürün stratejisi gerekir.
6. Gerçek destek ve gizlilik politikası adreslerini, ekran görüntülerini, yaş/kategori/bölge ve fiyat tercihlerini tamamlayın. Ayrı ödeme sitesi gerekmez; Store’un istediği kamuya açık politika/destek içeriği ayrıca hazırlanmalıdır.
7. [BUILD_MSIX.ps1](BUILD_MSIX.ps1) ile tam eşleşen kimlikle paketleyin. Bu betik paketi Store gönderimi için imzasız üretir; yayımlama ve sertifikasyon ayrıca yapılır.
8. Gizli/doğrudan bağlantılı test dağıtımını kullanarak Store’dan kurun. Testi kaynak klasöründen veya sıradan EXE’den yapmak, gerçek Store lisans testinin yerine geçmez.

## Paket oluşturma

Proje kökünde:

~~~powershell
.\EXE_OLUSTUR.bat
.\store\BUILD_MSIX.ps1 -IdentityName '<Partner Center Identity Name>' -Publisher '<Partner Center Identity Publisher>' -Version '1.0.0.0'
~~~

Yer tutucular gerçek Partner Center değerleriyle değiştirilmelidir. Ücret, ürün kaydı, kimlik ve hesap bağlantısı bu çalışmada uydurulmamıştır. Kullanıcı kart bilgileri uygulamada tutulmaz.

## Gerçek Store kurulumunda test listesi

- Yeni hesapta 15 günlük deneme ve bitiş tarihinin Store ile aynı olması.
- Tam lisanslı hesapta Pro; uygulamayı yeniden açınca erişimin sürmesi.
- İptal edilen ödeme ve bağlantı hatasında yanlış erişim açılmaması.
- Satın alma sonrası lisansın yeniden okunması; başka cihazdaki satın almanın aynı Store hesabında yenilenmesi.
- Çevrimdışı Windows lisans önbelleği; deneme süresi bitince belge işlemlerinin kilitlenmesi.
- Uygulama açıkken lisans değişimi ve bekleyen ödeme sırasında pencerenin yanıt vermesi.
- Kart/gerçek ücret içeren işlemler ancak hesap sahibi bilinçli olarak onayladığında yapılmalıdır.

## Doğrulama sınırı

Yerel otomatik testlerde Store yanıtları denetlenebilir test sağlayıcısıyla taklit edilir. Gerçek WinRT bağımlılıkları, STA hazırlığı ve HWND bağlantı işlevi kontrol edilmiştir. Gerçek Microsoft ödeme ekranı, hesap tahsilatı ve Store lisansı; Partner Center ile eşleşen Store kurulumu olmadan doğrulanmış sayılmaz.

## Resmî kaynaklar

- [MSIX fiyatlandırma ve 15 günlük deneme](https://learn.microsoft.com/en-us/windows/apps/publish/publish-your-app/price-and-availability?pivots=store-installer-msix)
- [Store satın alma API’si](https://learn.microsoft.com/en-us/windows/uwp/monetize/enable-in-app-purchases-of-apps-and-add-ons)
- [StoreContext ve masaüstü pencere sahipliği](https://learn.microsoft.com/en-us/windows/uwp/monetize/in-app-purchases-and-trials)
- [Store lisansının çevrimdışı önbelleği](https://learn.microsoft.com/en-us/uwp/api/windows.services.store.storecontext.getapplicenseasync)
- [PyWinRT pencere bağlantısı](https://pywinrt.readthedocs.io/en/latest/api/runtime.interop.html)
