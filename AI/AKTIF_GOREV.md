# Aktif Görev

**T01–T16 yerel kapanış tamamlandı.**

T16 yerel pilotu, izole runtime, yönetim API, Edge, sentetik exact/kanıt ölçümü ve SBOM koşumları doğrulandı. [Görev kanıtları](16_DOGRULAMA_SONUCLARI.md#ürün-geliştirme-koşumları) ve [G01–G13 kabul ve işletim kaydı](18_ISLETIM_VE_KABUL.md) güncel durumu taşır.

## TLCSKY-11585 SKY entegrasyonu

İlk `sky-db` pilotunda Oracle DDL düzeltmesinden sonra 24 exact örneğin tamamı ilk sonuçta doğru kaynağa ve kanıta ulaştı. [İlk SKY koşum kaydı](../dogrulama/urun/sky-pilot.json).

`sky-microservis` ve `sky-spring-ui` yerel `master` checkout'ları eklendi. Güncel `sky-db` revizyonu `origin/master` üzerinden alındı ve mevcut çalışma dosyaları korundu. Üç kaynaktan üretilen SKY adayında 24/24 exact arama ve kaynak kanıtı ile GPU/SKY erişim ayrımı doğrulandı. Parser kapsam açıkları onayı engelliyor. [Güncel SKY `master` koşumu](../dogrulama/urun/sky-master-pilot.json).

## GPU ve SKY yerel pilot karşılaştırması

GPU DDL, GPU ve Partner backend/UI kaynakları ile 12 Aralık 2026 tarihli ODI 11g export'undan ayrı bir GPU aday paketi üretildi. Altı bileşende exact arama ve doğru kaynak kanıtı 24/24 geçti. GPU ve SKY hesapları karşı projenin kaynaklarına erişemedi. Paketler karşı proje profiliyle açılmadı. ODI 12c yüklemesi sürüm kontrolünde reddedildi ve gerçek kaynak kapsam açıkları GPU adayının onayını engelledi. [GPU koşum kaydı](../dogrulama/urun/gpu-pilot.json).

## GPU ODI ve embedding ekran demosu

GPU ODI 11g kabul örneğidir. Yerel ekran demosunda gerçek export varlık, ilişki ve kanıt üretti. Paket embedding'i kapalıydı ve model çağrısı yoktu. Eğitim ekranındaki sentetik örnek, metin araması ile vektör destekli sıralamayı karşılaştırır. [Koşum kanıtı](16_DOGRULAMA_SONUCLARI.md#gpu-odi-ve-embedding-ekran-demosu).

Yönetim ekranında tarama başlatıldığında gerçek worker olayları aynı ekranda görünür. Yönetim kayıtları tablo görünümünde, Model Kullanımı ise seçili işe bağlıdır. Model çağrısı kaydı bulunmayan işte nedeni açıklanır. [Ekran doğrulaması](16_DOGRULAMA_SONUCLARI.md#yönetim-ekranında-tarama-akışı).

Model Kullanımı ekranındaki **Embedding’i Dene** işlemi, mevcut LiteLLM yönetim ve sorgu profilleriyle sabit sentetik ODI kayıtlarını vektörler ve aramayı karşılaştırır. Gerçek kurum gateway'i ile 1.024 boyut, iki çağrının ölçülen kullanımı ve ilk arama sonucu doğrulandı. [Canlı embedding kanıtı](16_DOGRULAMA_SONUCLARI.md#kurum-embedding-modeliyle-ekran-denemesi).

Proje seçimi üst çubukta tek denetim olarak kaldı. Kaynaklar ekranı dosya ya da depo adını gösteriyor. Teknik kimlikler oluşturulurken otomatik belirleniyor. [Ekran kanıtı](16_DOGRULAMA_SONUCLARI.md#tek-proje-seçimi-ve-kaynak-ekleme).

## GPU ODI yapısal kabulü ve kapanış tekrarı

GPU ODI 11g export'undan bağımsız olarak okunan mapping, tablo ve dataset kayıtları katalogla eşleşti. 153 mapping tam adla bulundu. 294 okuma ve 153 yazma ilişkisi 448 XML kanıtıyla doğrulandı. Yetkisiz kanıt isteği reddedildi ve bilinmeyen mapping için sonuç dönmedi. 12c dosyası sürüm kontrolünde reddedildi. Yerel yönetim, runtime ve Edge testleri yeniden geçti. [Koşum kanıtı](16_DOGRULAMA_SONUCLARI.md#gpu-odi-yapısal-kabulü-ve-kapanış-tekrarı).

## Dış koşul bekleyen kontroller

- Windows Git ile SKY Bitbucket `master` dalları sertifika doğrulaması açıkken okundu. Cortex bağlantı kontrolü, izinli origin ve salt okunur kimlik yapılandırması bulunmadığından BLOCKED. Kuruma özel CA dosyası da yapılandırılmamıştı.
- Kurum LiteLLM yönetim ve sorgu profilleri toplam 6/6 PASS. DeepSeek ve Qwen sentetik aday açıklama üretip beklenen kanıt kimliğini döndürdü. Gerçek iş soruları için uzman etiketli arama ve açıklama kabulü ile kalıcı embedding deployment kimliği NOT_RUN.
- Kurum SSO ve imzalı sürüm makbuzu yapılandırması eksik. SKY'ya özel ODI içeriği, kurum güvenlik matrisi, container/CI çalıştırması ve gerçek dağıtım kabulü açık.
