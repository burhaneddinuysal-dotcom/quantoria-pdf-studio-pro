# Belge Otopsisi

Paylaşım öncesinde PDF içindeki gözden kaçabilecek bilgileri yerel olarak incelemek için **İncele → Belge Otopsisi** veya **Güvenlik → Belge Otopsisi** yolunu kullanın. Başlangıç ekranında da araç kartı bulunur.

- E-posta, kontrol toplamı geçerli T.C. kimlik numarası ve Türkiye IBAN adayları.
- Dolu tanımlayıcı üstveri ve XMP varlığı.
- Belge ve sayfa dosya eklerinin envanteri.
- Uygulanmamış karartma açıklamaları.
- Yorumlar, işaretlemeler ve doldurulmuş form alanları.
- İmza alanlarının varlığı.
- Geçersiz sayfa hedefleri, dış bağlantılar ve dosya açan bağlantılar.
- Metin çıkarılamayan, ayrıca incelenmesi gereken sayfalar.

Bulgular **Öncelikli**, **İncelenecek** ve **Bilgi** olarak filtrelenebilir. Bir bulguyu seçip **Bulgunun sayfasına git** ile belge üzerinde inceleyin. Araç orijinal dosyayı değiştirmez ve bağlantı hedeflerine ağ isteği göndermez.

**Raporu kaydet** tamamlanan incelemeyi JSON olarak kaydeder. Rapor dosya adını, sayfa numaralarını, bulgu türlerini, adetleri ve önerileri içerir. Çıkarılan ham metin, kimlik numarası, IBAN, e-posta, form değeri, yorum içeriği, ek adı ve bağlantı URL'si rapora yazılmaz.

Tarama sayfa sayfa ilerler; durdurulabilir ve yeniden başlatılabilir. İptal edilen, hata veren veya tarama sırasında değişen belgeler için tamamlanmış rapor üretilmez. Rapor en fazla 1000 bulgu kaydeder; sınır aşılırsa eksik olduğu açıkça belirtilir.

## Sınırlar

Bu araç güvenlik sertifikası veya mevzuat uygunluk denetimi değildir. Eşleşmeler bağlamı doğrulanacak adaylardır; kişisel veri sınıflandırması eksiksiz değildir. Görsellere OCR, ek içeriklerine tarama, imzalara kriptografik doğrulama yapılmaz. Metni siyah bir şekille örtme gibi sahte karartmalar tespit edilmez. Bağlantıların çevrimiçi çalışırlığı denetlenmez; yalnızca PDF içindeki hedef yapıları incelenir. Bulgu olmaması belgenin güvenli olduğu anlamına gelmez.

## Geliştirme

- [İnceleme motoru](./document_audit.py)
- [İnceleme ekranı](./audit_dialog.py)
- [Çekirdek testleri](./tests/test_document_audit.py)
- [Arayüz testleri](./tests/test_audit_dialog.py)

Doğrulama: `.venv\Scripts\python.exe -m pytest -q`
