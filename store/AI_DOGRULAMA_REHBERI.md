# Yapay Zeka İz Analizi Doğrulama ve Kapsam Beyanı Rehberi

`release_gate.py`, yayın kapısındaki `ai_validation_or_excluded` maddesi için iki dürüst yoldan birini kabul eder:
- **Yol A:** Gerçek, bağımsız etiketlenmiş belgeler üzerinde `ai_validation.py` çalıştırıp ölçüm sonucunu kaydetmek.
- **Yol B:** v1.0 sürümünde özelliğin yalnızca yerel sezgisel ön inceleme aracı olduğunu (yazarlık kanıtı / bilimsel kalibrasyon iddiası taşımadığını) açık kapsam/sınır beyanıyla belgelemek.

> [!IMPORTANT]
> Kendi kendinize ürettiğiniz yapay veya sentetik metinlerle `ai_validation.py` çalıştırıp doğruluk iddiası yazmayın. Ölçüm yalnızca bağımsız hazırlanmış insan/AI belgeleriyle anlamlıdır.

---

## Yol A — Bağımsız Test Setiyle `ai_validation.py` Koşusu

1. Tarafsız ve birbirinden bağımsız PDF belgeleri toplayın (önerilen: en az 20 `human` + 20 `ai` PDF, hem `tr` hem `en` dillerinde ve farklı `group` yazar/model ailelerinden).
2. [`store/ai_validation_manifest_template.csv`](ai_validation_manifest_template.csv) dosyasını `store/ai_validation_manifest.csv` adıyla kopyalayın ve satırları gerçek PDF yollarınızla doldurun:
   - `path`: manifest CSV dosyasına göre göreli yol (ör. `../ornek_test_seti/insan_tr_01.pdf`)
   - `label`: `human`, `ai` veya `hybrid` (`hybrid`/`unknown` satırları `ai_validation.py` tarafından açıkça hariç tutulur ve raporda `excluded` olarak sayılır)
   - `group`: Yazar, model veya kaynak ailesi kimliği (boş olamaz)
   - `language`: `tr`, `en` vb.
3. Doğrulamayı çalıştırın:
   ```bat
   store\RUN_AI_VALIDATION.bat
   ```
   *(Varsayılan dosya adı dışında bir CSV vermek için: `store\RUN_AI_VALIDATION.bat "C:\yol\manifest.csv"`)*
4. Üretilen `ai_validation_result.json` metriklerini (`sensitivity`, `specificity`, `false_positive_rate`, `errors`) inceleyin; uygunsa kaydedin:
   ```bat
   store\UPDATE_RELEASE_EVIDENCE.bat --ai-validation-result "ai_validation_result.json"
   ```

---

## Yol B — v1.0 Sezgisel Araç Sınır / Kapsam Dışı Beyanı

Eğer v1.0 lansmanından önce bağımsız etiketli belge veri seti oluşturmayacaksanız, AI İz Analizi modülünün yalnızca yerel sezgisel (heuristic) ön inceleme sunduğunu ve bilimsel yazarlık kanıtı/kalibrasyon iddiası taşımadığını resmî kanıt olarak işleyebilirsiniz:

```bat
store\UPDATE_RELEASE_EVIDENCE.bat --ai-excluded-statement "v1.0 surumunde AI iz analizi yalnizca yerel sezgisel on inceleme aracidir; kesin yazarlik tespiti veya bilimsel kalibrasyon iddiasi tasimaz."
```

Her iki yol da `release_evidence.json` içindeki `ai_validation_or_excluded` maddesini `"pass"` olarak işler ve `release_gate_report.json` çıktısını günceller.
