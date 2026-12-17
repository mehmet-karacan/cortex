# Cortex Çalışma Kuralları

## Başlangıç

Önce `AI/AKTIF_GOREV.md`, sonra `AI/00_DOSYA_HARITASI.md` okunur. İlgili sözleşmeler ihtiyaç halinde açılır. Kullanıcının en son açık kararı geçerlidir. 18.12.2026 tarihli nihai sadeleştirme görevi, önceki kapıların günlük kullanım için zorunlu tutulması kararının yerine geçmiştir.

Ortak ajan yönergesi `C:/innova/projeler/gpu-ai-skills/docs/COMMON_AGENT_INSTRUCTIONS.md` kaynağından okunur. İnnova web işlerinde `innova-kurumsal-web`, sunum işlerinde `artifact-template-innova-kurumsal-sunum` uygulanır. Git ve belge çalışmaları için ortak deponun Git ve yazım standartları kullanılır. Kaynak konumu belirsizse `enterprise-work-context` ile doğrulanır. Ortak skill kaynakları bu görevde korunur.

## Ürün ve güvenlik

- Cortex yerel yönetim, worker ve ayrı MCP runtime girişlerinden oluşur. Yönetim tarama, model ayarı ve SQLite arşivini sunar. MCP bir projeye ait güncel, doğrulanmış SQLite dosyasına salt okunur erişir.
- Kaynak seçimi kullanıcıya aittir. SKY kabul girdisi üç Git kaynağı ve verilen 11g ODI exportudur. Partner, GPU projesinin bileşenidir. Tarama ve katalog katmanı proje adından bağımsızdır.
- Yerel yönetim ve MCP loopback'te çalışır. Host, Origin, proje ayrımı, arşiv yolları, kayıt bütünlüğü ve güvenilmeyen kaynak denetimleri korunur.
- Runtime uygulama veritabanına bağlanmaz ve kullanıcı SQL'i, DDL, DML veya işletim sistemi komutu çalıştırmaz. Oracle'da yönetim ve worker yalnız onaylı hedefte sabit, kapsamlandırılmış metadata okur. SQL taslağı ve sentetik test verisi çalıştırılmaz.
- Doğrulanmış iddialar kaynak kanıtı ve bağımsız incelemeye dayanır. Belirsiz ilişkiler kanıt derecesiyle gösterilir. Model çıktısı tek başına kaynak olgu sayılmaz.
- Kimlik bilgileri ve bağlantı güveni mevcut yükleyici, TLS ve uygulama sınırlarıyla yönetilir. Ajan gerçek `%LOCALAPPDATA%/cortex/.env` dosyasını açmaz. Ham kaynak, iç ağ değeri, token, model promptu, SQLite veya ham kanıt Git'e eklenmez.
- LiteLLM yönetim profilleri kullanılır ve engellenen modeller kendiliğinden açılmaz. Yönetim ve runtime bağımlılıkları ayrıdır. V1'e PostgreSQL, Redis, Celery veya ayrı arama servisi eklenmez.

## Arayüz ve yazım

Ekran ve belgeler Türkçedir. Standart teknik kimlikler korunur. Arayüz, AKIŞ ortak semantic ikon, metin ve renk eşliğini, AntD DataGrid'i ve dört audit alanını kullanır. Ana ekranlar Genel Bakış, Kaynaklar, Taramalar ve Ayarlar'dır. Ayrıntılar [ekran standardında](AI/11_EKRAN_VE_ORTAK_STANDARTLAR.md) kayıtlıdır.

## Yürütme ve kanıt

Görev durumu, doğrulanan adımlar ve kalan engeller `AI/AKTIF_GOREV.md` içinde izlenir. Gerçek koşum, sentetik regresyon ve tarihsel kanıt ayrı belirtilir. Harici erişim engeli bağımsız yerel çalışmaları durdurmaz. Önceki dağıtım kayıtları tarihsel kanıt olarak korunur.

18.12.2026 görevi için doğrulanan adımlar `TLCSKY-11585` önekli commit ile Cortex `origin/main` hedefine normal push yapılır. Diğer depolar, force push, PROD dağıtımı ve yetki genişletme yetki kapsamında değildir. Mevcut kullanıcı dosyaları korunur.
