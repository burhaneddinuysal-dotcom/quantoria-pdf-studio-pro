# Quantoria PDF Studio — Akıllı Sağ Tık Araçları 1.3

Bu güncelleme Workspace 1.2 üzerine geliştirilmiştir. Önce proje klasörünü yedekleyin. `main.py` ile `smart_tools.py` birlikte kopyalanmalıdır.

## Gerçek özellikler
- Seçili metin için **yerel, sınırlı Türkçe yazım önerileri**. Tam bir Türkçe sözlük veya morfolojik denetleyici değildir.
- **Akıllı düzeltme**: öneriler kullanıcı tarafından gözden geçirilir. Onay verilirse mevcut PDF metni düzenleme altyapısı kullanılır; uzun paragraf yeniden akışı garanti edilmez.
- **Seçili metnin çevirisi**: tercihe bağlı `AKILLI_ARACLAR_KUR.bat` ile `deep-translator` yüklenir. Her kullanımda açık onay alınır. Metin üçüncü taraf çevrim içi hizmete gönderilir. Sonuç panoya kopyalanabilir, PDF kendiliğinden değişmez.
- **DOI denetimi**: yalnızca seçili metindeki DOI'ler Crossref'e açık onayla sorgulanır. Kaynakça/atıf eşleşmesi, intihal ya da dergi kalitesi denetimi değildir.

## Windows kurulum
1. Mevcut proje klasörünü yedekleyin.
2. Yamadaki `main.py`, `smart_tools.py`, `AKILLI_ARACLAR_KUR.bat` dosyalarını mevcut klasöre kopyalayın.
3. `BASLAT.bat` ile açın. Çeviri kullanmak istiyorsanız ayrıca `AKILLI_ARACLAR_KUR.bat` çalıştırın.
4. PDF'de metin seçin ve sağ tıklayın. Alt kısımdaki yeni komutları deneyin.

**Gizlilik:** Metin düzeltme yerelde yapılır. Çeviri ve DOI sorgusu yalnızca kullanıcının izniyle internet kullanır.
**Uyumluluk:** Windows arayüzü bu Linux geliştirme ortamında uçtan uca test edilmemiştir.
**Güvenlik:** Her metin düzenleme öncesinde önemli PDF dosyalarınızı yedekleyin.
