# Cortex nihai sadeleştirme ve SKY kabulü

**TLCSKY-11585 · 18.12.2026 · AÇIK (hedefli onarım)**

Kullanıcının 18.12.2026 tarihli nihai görevi günlük yerel kullanımı esas alır. Önceki yayın kapıları ve kabul eşiği kararları tarihsel kayıttır. Önceki çalışma `c284df1` revizyonunda korunur.

## Kapsam

- Dört ekranlı yerel yönetim oturumu, tek proje seçici ve JWT gerektirmeyen loopback başlangıcı.
- Tekli, seçili ve tüm kaynak taraması. Keşif, uzman analizi, sentez, bağımsız inceleme ve indeksleme otomatik çalışır.
- Proje başına tek SQLite. Mevcut sağlıklı çıktı, kesinti ve başarısız taramada korunur. Başarılı çıktılar tarama geçmişinden indirilebilir.
- MCP, güncel SQLite dosyasını proje ve bütünlük denetimiyle yeniden yükler. Sorgu sırasında dosya değişirse açılmış sorgu kendi tutarlı kopyasını kullanır.
- SKY için üç yerel Git snapshot'ı ve kullanıcının verdiği 731.371.487 baytlık ODI 11g XML. Bitbucket canlı bağlantısı ancak gerçek kontrol yapılırsa kabul edilir.

## Durum

| Adım | Durum | Kanıt |
| --- | --- | --- |
| Gerçek SKY kaynak edinimi | PASS | Üç izlenen Git snapshot'ı ve gerçek XML yönetim kaynaklarına kaydedildi. XML yüklemesi HTTP 202. |
| Gerçek LiteLLM ile normal SKY taraması | PASS | Dört gerçek kaynakla uzman analizi, sentez, bağımsız inceleme ve embedding tamamlandı. Açık bulgular tarama kaydında korundu. |
| SKY yapısal tanı koşumu | PASS | Dört gerçek kaynak, 148.118 nesne, 289.287 ilişki ve 486.060 kanıt. Yerel SQLite gerçek MCP istemcisinde açıldı. |
| Yerel akış, SQLite ve MCP regresyonu | PASS | Kontrollü günlük tarama, tek dosya indirme ve SQLite değişim testleri. |
| Dört ekranlı yerel yönetim | PASS | Edge standart koşumu, üç hedefli senaryo ve dört gerçek SKY kaynağıyla açık/koyu görünüm. |
| Son gerçek SKY model ve MCP kabulü | PASS | Beş araç ve gerçek Oracle ile ODI hibrit sorguları geçti. MCP dosyayı aynı süreçte yeniledi. |

Güncel SKY SQLite dosyası `local/daily-sky/mcp/sky.sqlite` yolundadır ve Taramalar ekranından indirilebilir. Bitbucket uzak bağlantısı kullanılmadı. SKY Git kaynakları yerel snapshot olarak doğrulandı.

## Hedefli semantik ve çapraz kaynak onarımı

Kullanıcı, tamamlanmış taramadaki 9.225 açık analiz biriminin ve çapraz kaynak bağlantılarının giderilmesini istedi. Sağlıklı SQLite ve 5.689 tamamlanan analiz birimi korunur. Onarım aynı sabit snapshot'ın açık kanıt pencerelerini kullanır, önceki başarılı modeli veya vektörü tekrarlamaz. Kaynağıyla kesinleşen ODI/DDL bağları referans kanıtıyla kaydedilir. Dağıtım öneki veya etkin şema belirsiz HTTP/JPA eşleşmeleri aday olarak gösterilir. Güncel açık birim sayısı MCP kapsamına yansıtılır. Son SQLite ve gerçek MCP çapraz kaynak kontrolleri bekleniyor.

[Uygulama son kararları](02_KARAR_KAYDI.md) · [Doğrulama kanıtları](16_DOGRULAMA_SONUCLARI.md) · [Yerel kurulum](../README.md)
