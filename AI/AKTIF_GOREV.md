# Aktif Görev

## Aşama 02C — Gerçek Model Kalibrasyonu ve Analiz Kalite Kabulü

**TLCSKY-11585 · Açık.** Başlangıç `8179e3a`. Gerçek yerel GPU ve SKY kaynaklarının dondurulmuş 29 vakası normal Cortex yönetim, kuyruk, worker ve katalog akışında doğrulanır. Kullanıcı, yaklaşık 29 bin model isteği öngörülen tam proje koşumunu kapsamdan çıkardı.

13.12.2026 ara kaydı. Beş önceki vaka DeepSeek ile canlı geçti. Cortex ekranından başlatılan v10 ve v11 SKY odak koşumları önceki yedi açık SQL vakasının tamamını doğruladı. v11 SKY taramasında 10/13 olumlu ve 2/2 olumsuz vaka geçti. Cortex ekranındaki üç vakalık v12 SKY taramasında ilk kontrolde iki SQL vakası geçti. Kullanıcı çalışmayı durdurdu. v11 GPU taraması bağımsız doğrulama aşamasında iptal edildi. 29 canlı vakanın tek sürümde kalite kabulü açık. [Canlı koşum kaydı](18_ISLETIM_VE_KABUL.md#aşama-02c-gerçek-model-kalibrasyonu)

| Kapı | Kabul ölçütü |
|---|---|
| K01 | İzinli DeepSeek ve Qwen geçit kalibrasyonu, önceki reasoning kesilmesi tekrarının geçmesi, ölçülmüş rol davranışı ve paralellik. Açık bütçe sınırları, güvenli defter ve ertelenen rollerin aynı işte devamı. |
| K02 | GPU en az 11/12, SKY en az 12/13 olumlu vaka. Önceki beş olumlu vaka ve dört olumsuz vaka geçer. Kritik yanlış iddia, yanlış hedef ve yabancı kanıt sıfır. |
| K03 | `NOT_RUN` · Kullanıcı kararıyla GPU ve mevcut SKY tam canlı koşumu kapsam dışında. Tam yerel yapısal ölçüm ve kanıt kapsamı kaydedildi. |
| K04 | Yönetim, runtime ve Edge regresyonları. Paket izolasyonu, kanıt yetkisi, muhasebe, kesinti ve güvenli devam. |

Gerçek model harcaması operatörün açıkça onayladığı mevcut bütçe içinde kalır. Yerel gerçek kaynaklar, kanıt konumları ve ham model girdisi veya çıktısı Git'e girmez. Doğrulanmış iç adımlar Cortex'in `origin/main` dalına kaydedilir. Dış engelde yalnız ilgili kapı açık kalır. Bu görev kapanmadan başka aşama açılmaz.

Önceki Aşama 02 ve 02B sonuçları [işletim kaydında](18_ISLETIM_VE_KABUL.md) ve `8179e3a` tarihçesinde korunur.
