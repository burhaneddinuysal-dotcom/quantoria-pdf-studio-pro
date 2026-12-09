# Gizlilik Politikası Güncelleme ve HTTPS Yayın Rehberi

Microsoft Partner Center, ödeme ekranı veya uygulama gönderimi öncesinde çalışan, herkese açık bir **HTTPS** gizlilik politikası adresi zorunlu tutar. Projedeki hazır iki dilli (EN/TR) statik sayfa: [`store/privacy-policy.html`](privacy-policy.html).

---

## 1. Adım: Destek E-postası (Uygulandı)

[`store/privacy-policy.html`](privacy-policy.html) içindeki destek e-postası **`quantorialabs@gmail.com`** olarak güncellendi ve yayıncı uyarı kutusu kaldırıldı. İleride değiştirmek isterseniz:

```bat
store\UPDATE_RELEASE_EVIDENCE.bat --support-email "quantorialabs@gmail.com"
```

---

## 2. Adım: Ücretsiz / Hızlı HTTPS Yayın Seçenekleri

### Seçenek 1 — Google Sites (Önerilen, Ücretsiz ve Hızlı)
1. Google Sites için hazır metni ve 4 adımlı yayınlama kılavuzunu kullanın: [`store/GIZLILIK_POLITIKASI_GOOGLE_SITES.md`](GIZLILIK_POLITIKASI_GOOGLE_SITES.md).
2. Yayın ayarlarında **"Who can view my site / Sitemi kimler görüntüleyebilir"** seçeneğini mutlaka **Anyone / Herkese açık** yapın (Microsoft Store inceleyicilerinin giriş ekranına takılmaması için gereklidir).
3. Yayın adresi örneği: `https://sites.google.com/view/quantoria-pdf-studio/privacy-policy`

### Seçenek 2 — GitHub Pages (Statik HTML)
1. GitHub'da herkese açık bir depo oluşturun (ör. `quantoria-legal`) ve [`store/privacy-policy.html`](privacy-policy.html) dosyasını kök dizine (veya `docs/` klasörüne) yükleyin.
2. Depo ayarlarından **Settings → Pages → Deploy from a branch** seçin (`main` / `root` veya `/docs`).
3. Yayın adresi: `https://<kullanici>.github.io/<depo>/privacy-policy.html`

### Seçenek 3 — Cloudflare Pages veya Mevcut Web Siteniz
1. Boş bir klasör açıp `store/privacy-policy.html` dosyasını `index.html` adıyla kopyalayıp Cloudflare Pages panelinden **Direct Upload** ile yükleyin (`https://<proje>.pages.dev`), veya kendi alan adınıza yükleyin (`https://alanadiniz.com/quantoria-privacy.html`).

---

## 3. Adım: Yayın Kontrolü ve Kanıt İşleme

Partner Center'a adresi yazmadan önce tarayıcıda açıp aşağıdakileri doğrulayın:
- [ ] Adres `https://` ile başlıyor ve SSL sertifika uyarısı vermiyor (HTTP 200).
- [ ] İngilizce ve Türkçe bölümler Türkçe karakter sorunu olmadan görünüyor.
- [ ] `[REPLACE_WITH_PUBLISHER_SUPPORT_EMAIL]` metni veya sarı uyarı kutusu görünmüyor; gerçek destek e-postası yazıyor.

Doğruladıktan sonra proje kökünde şu komutu çalıştırın:

```bat
store\UPDATE_RELEASE_EVIDENCE.bat --support-email "destek@alanadiniz.com" --privacy-url "https://alanadiniz.com/quantoria-privacy.html"
```

Bu komut HTML dosyasını kontrol eder ve `release_evidence.json` içindeki `privacy_review` maddesini URL ve tarihle `"pass"` yapar.
