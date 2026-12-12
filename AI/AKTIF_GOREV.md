# Aktif Görev

## Aşama 02C — Gerçek Model Kalibrasyonu ve Analiz Kalite Kabulü

**TLCSKY-11585 · Açık.** Başlangıç `8179e3a`. Gerçek yerel GPU ve SKY kaynaklarının dondurulmuş 29 vakası ve tam seçili proje kapsamı normal Cortex yönetim, kuyruk, worker ve katalog akışında doğrulanır.

13.12.2026 checkpoint'i. Beş önceki vaka DeepSeek ile canlı geçti. Geniş ilk koşum eşikleri karşılamadı. v6 SKY'da 6/13 olumlu ve 2/2 olumsuz sonuç üretti. Java dalı ve SQL ifadeleri için kesin kaynak konumu, toplama dönüşümü odağı ve daha küçük bağımsız doğrulama grubu yerel regresyonları geçti. Tam yapısal planda nesne ve kanıt kapsamı korundu. 29 canlı vaka ve tam anlamsal proje kabulü açık. [Canlı koşum kaydı](18_ISLETIM_VE_KABUL.md#aşama-02c-gerçek-model-kalibrasyonu)

| Kapı | Kabul ölçütü |
|---|---|
| K01 | İzinli DeepSeek ve Qwen geçit kalibrasyonu, önceki reasoning kesilmesi tekrarının geçmesi, ölçülmüş rol davranışı ve paralellik. Açık bütçe sınırları, güvenli defter ve ertelenen rollerin aynı işte devamı. |
| K02 | GPU en az 11/12, SKY en az 12/13 olumlu vaka. Önceki beş olumlu vaka ve dört olumsuz vaka geçer. Kritik yanlış iddia, yanlış hedef ve yabancı kanıt sıfır. |
| K03 | GPU ve mevcut SKY tam canlı koşumu. Uygun birim ve sentez kapsamı izlenir. Önceki %75 uzman paketi azaltma hedefi ve kanıt kapsamı korunur. |
| K04 | Yönetim, runtime ve Edge regresyonları. Paket izolasyonu, kanıt yetkisi, muhasebe, kesinti ve güvenli devam. |

Gerçek model harcaması operatörün açıkça onayladığı mevcut bütçe içinde kalır. Yerel gerçek kaynaklar, kanıt konumları ve ham model girdisi veya çıktısı Git'e girmez. Doğrulanmış iç adımlar Cortex'in `origin/main` dalına kaydedilir. Dış engelde yalnız ilgili kapı açık kalır. Bu görev kapanmadan başka aşama açılmaz.

Önceki Aşama 02 ve 02B sonuçları [işletim kaydında](18_ISLETIM_VE_KABUL.md) ve `8179e3a` tarihçesinde korunur.
