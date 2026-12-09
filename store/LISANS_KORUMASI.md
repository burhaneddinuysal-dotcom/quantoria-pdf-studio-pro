# Store lisans koruması

## Etkin kontroller

- Store dağıtım kanalı çalışma sırasında normal alan atamasıyla değiştirilemez. Store paketinde geliştirme ortam değişkeni, yerel deneme veya .qlicense dosyası erişim açmaz.
- Store lisansı başlangıçta ve yaklaşık her 60 saniyede API’den okunur. Lisans değişimi bildirimi de yenilemeyi tetikler.
- Bir doğrulama sonucu en fazla 300 saniye boyunca erişim sağlayabilir. Zamanlayıcı çalışmazsa bile korunan işlem girişindeki kontrol eski sonucu reddeder. Başarısız lisans sorgusu erişimi daha erken kapatabilir.
- Denemenin kalan süresi, alınan UTC zamanıyla ve o doğrulamadan beri geçen monoton süreyle hesaplanır. Saat geri alındığında doğrulamalar arasındaki deneme süresi uzatılmaz; 5 dakikayı aşan geri gidiş erişimi kapatır. Windows saati düzeltildikten sonra Store’dan yenileme yapılabilir. Yerel uygulama bu kontrolü Store’un kendi lisans doğrulamasının yerine kullanmaz.
- Eksik veya yanlış türde Store lisans bayrakları erişim kazandırmaz. Ödeme yanıtı erişimi doğrudan açmaz.
- MSIX manifestinde uap10:PackageIntegrity / uap10:Content Enforcement="on" istenir. Windows, desteklenen Store kurulumunda değiştirilmiş/bozuk içerik için kendi bütünlük ve onarım iş akışını uygular.

## Kullanıcıya etkisi

Bu kurallar belgeleri silmez veya şifrelemez; yalnız uygulama erişimini sınırlar. Sürekli internet zorunluluğu ayrıca eklenmemiştir: Store API’si Windows’un çevrimdışı lisans önbelleğini kullanabilir. Bununla birlikte API lisansı doğrulayamazsa bu katı politika erişimi kapatır; kullanıcı lisansı yenilemelidir.

## Sınırlar ve yayın kontrolü

Bu, değiştirilmiş istemci koduna karşı mutlak crack koruması değildir. Yerel Python kodunu veya işletim sistemini kontrol eden saldırgana karşı tek başına kesin güvenlik sınırı oluşturmaz. Sunucu doğrulaması, derlenmiş ayrı lisans bileşeni veya kod karartma bu değişiklikte eklenmemiştir. Başka programları tarayan anti-debug/anti-virüs benzeri davranış kullanılmaz.

Otomatik testler eski lisans, saat geri alma, geçersiz Store bayrakları, kanal değişimi ve manifest XML ayarını kapsar. Windows’un gerçek MSIX bütünlük uygulaması, imzalı Store kurulumu ve gerçek satın alma/lisans testiyle ayrıca doğrulanmalıdır. Mevcut eski EXE bu kaynak değişikliklerini henüz içermez.

Resmî dayanak: [PackageIntegrity](https://learn.microsoft.com/en-us/uwp/schemas/appxpackage/uapmanifestschema/element-uap10-packageintegrity), [Content Enforcement](https://learn.microsoft.com/en-us/uwp/schemas/appxpackage/uapmanifestschema/element-uap10-content).
