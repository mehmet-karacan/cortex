# Komite Karar Notu

## Önerilen Pilot

GPU ve SKY için ayrı ortamlarda, yalnız güncel dağıtıma ait kaynak metadata'sını sunan Cortex MCP pilotu önerilir. Backend, frontend, DDL/PLSQL ve ODI dışa aktarımı yönetimde derlenir. MCP küçük bir salt okuma katmanı olarak kalır. İlk pilot canlı iş verisine bağlanmaz ve uygulama DB'sinde SQL çalıştırmaz.

Analist bir kolon değişikliğinin statik bağlarını, testçi ilgili regresyon alanlarını, geliştirici kaynak ve metot ilişkilerini, operasyon ekibi ODI akış tasarımını görür. Birim/rol erişimi sunucuda doğrulanır. İstemci model gerekirse kanıta dayalı SQL/INSERT taslağı hazırlayabilir; taslak yürütülmez.

## İş Değeri Ve Başarı Kanıtı

| İddia | Pilotta Nasıl Ölçülür |
|---|---|
| Kaynağı bulma süresini azaltır | Aynı uzman sorusunda mevcut yöntem ve katalogla kaynak bulma süresi |
| Etki analizini destekler | Uzman etiketli bağlarla doğru/eksik/yanlış ilişki karşılaştırması |
| Bağlam ve token tüketimini sınırlar | Aynı iş için tüm kaynak yerine dönen ilgili evidence ve model tokenları |
| Bilgi güncel kalır | Kaldırılmış nesne negatif testi ve release manifest eşliği |
| İşletimi küçük tutar | Ayrı veri servisleri olmadan tek worker + SQLite + runtime kaynak ölçümü |

Bu kazanımlar bu hazırlıkta ölçülmüş kurumsal sonuç değildir. Kaynak yapıları ve yerel teknik değişmezler kontrol edildi. İş verimi ve model kalite sonuçları pilotta ölçülür.

## Güvenlik Sınırı

Paket sır, ham uygulama verisi ve yönetim çağrı geçmişi içermez. Runtime genel SQL, dosya yolu, HTTP URL veya shell aracı sunmaz. SQL taslağı kullanıcı talebiyle oluşturulsa bile yürütme yeteneği yoktur. Kaynak içindeki talimatlar güvenilmeyen veri sayılır; model cevabı şema, kanıt ve kapsam kontrollerinden geçer.

Bu sınırlar SQL execution riskini azaltır; metadata'nın da kurumsal bilgi olduğu gerçeğini ortadan kaldırmaz. Repo/export, auth, izinli ağ hedefleri, paket tedarik zinciri ve istemci modeline giden kanıtların sınıflandırması inceleme konusu olmaya devam eder. Prompt injection için mutlak engelleme garantisi yerine uygulanmış denetimler ve negatif test sonuçları sunulur.

## Kurumdan İstenen Entegrasyon Kararları

| Konu | Önerilen Başlangıç | Onay / Girdi |
|---|---|---|
| Veri kapsamı | Kaynak kod ve temizlenmiş metadata; canlı iş verisi yok | Repo/export sınıflandırması ve izinli kullanıcı grubu |
| Model ağı | Kurum içi LiteLLM; dış sağlayıcı gerekmiyor | Onaylı endpoint/CA, model alias ve veri saklama politikası |
| MCP kimlik | Kurum gateway/IdP ile audience ve scope doğrulama | Issuer/audience, grup→yetki eşlemesi |
| Git | Dar okuma token'ı; kullanıcı/parola alternatifi kurum sürümüne bağlı | Token türü ve izinli repo listesi |
| Yayın | Uygulama sürümüyle eşleşen onaylı paketin kontrollü etkinleştirilmesi | Dağıtım receipt'i ve yetkili yayıncı |
| SQL | Yalnız taslak çıktı | Canlı yürütme için bu pilotta izin istenmez |
| İşletim | Tek host, SQLite yerel disk; ayrı proje runtime'ları | Disk/backup/log retention, erişim ve kaynak sınırı |

Bu liste mevcut hazırlığı tamamlamak için kullanıcıya tekrar karar sorusu değildir. Güvenlik/işletim pilotunun doğru kurum girdileriyle kurulması için toplantı gündemidir.

## Sunulacak Kanıt Paketi

Mimari ve scope kararı; beş MCP aracının input/output sözleşmesi; paket manifesti; kaynak ve doğrulama envanteri; secret/SQL/prompt/ZIP/XML/yetki test matrisi; modeli ve her çağrı denemesini gösteren yönetim taslağı; ölçülen ile NOT_RUN sonuçları birlikte sunulur. Bu hazırlık bir güvenlik taraması onay belgesi veya çalışan PROD demosu olarak tanıtılmaz.
