# Kaynak Ve Yapılandırma

## 18.12.2026 yerel kullanım kararı

Güncel SKY kapsamı backend, frontend, DDL ve ODI kullanıcı dosyasından oluşur. Yerel Git snapshot'ı bağlantı kurulamadığında geçerli kaynak girdisidir. [Aktif görev](AKTIF_GOREV.md)

## Oracle metadata edinimi

Veritabanı kaynakları canlı Oracle metadata bağlantısı, mevcut DDL Snapshot deposu veya DDL dosyası/arşivi ile edinilir. Canlı kaynak Oracle hedef profili, izinli şemalar, isteğe bağlı nesne türü ve tam nesne adı alır. Bağlantı testi Oracle sürümünü ve sözlük görünürlüğünü döndürür. Menüde yalnız Oracle motoru sunulur. Farklı veri motorları ileride kendi edinim sözleşmesini uygulayabilir. API profili, bağlantı testi ve kaynak işlemleri [yönetim API sözleşmesinde](../sozlesmeler/yonetim-api.openapi.json) tanımlıdır.

| Metadata | Edinim ve kanıt sınırı |
| --- | --- |
| Tablo ve kolon | `ALL_OBJECTS` ve `DBMS_METADATA.GET_DDL` üzerinden yapısal tanım. |
| PK, FK, UNIQUE ve CHECK | DDL ayrıştırıcısı desteklediği bildirimi kaynak satırıyla kaydeder. FK hedefi aynı edinim kapsamında tekil çözüldüğünde ilişki kurulur. Karmaşık kısıt durumları açık kapsam sınırı olarak görünür. |
| İndeks, synonym, view ve sequence | İndeksin tablo hedefi açık DDL'den, synonym'in hedef türü uygun sözlük kanıtından çözülür. View için görünür nesne bağı doğrulanabilir. Tam kolon kökeni ve uzak/public synonym kapsam dışındadır. |
| Paket spec/body, procedure, function ve trigger | Ayrı nesne dosyaları. Ayrıştırılan başlıklar ve çözülen bağlar kanıtlıdır. Wrapped, görünmeyen body ve dinamik SQL kapsamı açık kalır. Invalid nesne kaydı adaydır. |
| Yorum ve bağımlılık | Seçili nesneler için `ALL_TAB_COMMENTS`, `ALL_COL_COMMENTS`, `ALL_DEPENDENCIES`. Kaynak dışı veya uzak hedef doğrulanmış ilişki üretmez. Grant ve kullanıcı/rol envanteri alınmaz. |

Satır konumu normalize edilmiş kaynak metnine aittir. Canlı Oracle tablo DDL’indeki tanınan segment ve fiziksel depolama son ekleri yapısal ayrıştırmada çıkarılır. Tam kaynak DDL ve satır konumu kanıtta korunur. Paket içi DDL örneği 2.000 karakterle sınırlıdır ve yalnız uygun, görünür kanıta eklenir. İş verisi içerebilecek yorum veya string literal bulunan DDL satırları için yapısal ayrıştırıcı kanıtı sunulur. Sözlük bağımlılığı aynı tür ve uçlara sahip ayrıştırıcı ilişkisinin ayrı ikinci kaydını üretmez.

Envanter başta ve sonda karşılaştırılır. Tek SCN tutarlılığı sağlanmaz. Görünen değişiklik alımı başarısız kılar. Eksik DDL veya parser kapsamı kısmi aday üretir ve önceki tam adayın yerini almaz. Bir yoklamada `ALL_OBJECTS` işareti değişmemişse `UNKNOWN`, fark görülmüşse `POSSIBLY_CHANGED` görünür. Kapsam boşsa veya erişim kesildiyse neden gösterilir. Yoklama tam DDL istemez ve model işi açmaz.

### Tam şema edinimi

Oracle kaynak formunda izinli şemaları seçip nesne adını boş bırakan operatör, seçili türlerin tamamını bir yapısal taramada edinir. Sözlük envanteri, şema başına sayfalanır ve nesne kimliğiyle ilerler. Envanter, desteklenmeyen türleri ve dahili nesneleri sayar. Seçilen nesne, edinilen DDL ve ayrıştırılan dosya ayrı ölçülerdir. Yorum ve bağımlılık sonuçları da sınırlı gruplarla okunur.

Worker, 12 nesneye kadar bir oturumda çalışır. Bağlantı açılışı 8 saniye ile sınırlıdır. Metadata çağrısının ilk sınırı 8 saniyedir. Aynı nesnenin geçici hatasında sınır 16 ve 24 saniyeye çıkar. Son zaman aşımında nesne edinilemedi olarak kaydedilir. Sürekli bağlantı hatası işi keser. Standart CLOB okuması parçalıdır. Yapısal DDL için 8 MiB, canlı kaynak içeriği için 192 MiB ve sözlük envanteri için 50.000 nesne güvenli üst sınırı uygulanır. Sınır veya erişim nedeniyle eksik kalan kapsam adayda açık kalır.

Aynı işte devam etmek için mevcut görev kaydındaki envanter sinyali ve hash'ler kullanılır. Worker yalnız doğrulanmış kayıtları yeniden kullanır. Repo dışındaki `oracle-acquisitions` dizini, nesne içeriklerini ve şema/tür edinim muhasebesini tutar. Yeni Oracle snapshot'ı JSONL olarak atomik kaydedilir. Önceki JSON snapshot'ları okunmaya devam eder. Oracle istemcisi yönetim ortamında kalır. [Oracle nesne sözlüğü](https://docs.oracle.com/en/database/oracle/oracle-database/19/refrn/ALL_OBJECTS.html) · [CLOB okuma birimleri](https://python-oracledb.readthedocs.io/en/stable/api_manual/lob.html)

Canlı Oracle DDL'inde uzak başvuru kalıbı normal yorumda bulunursa yorum metni satır ve sütun konumları korunarak maskelenir. Ham sır imzaları ve korunan DDL kuralları önce uygulanır. Literal, optimizer hint ve belirsiz sözcük sınırları koruma filtresine tabidir. Maskelenmiş DDL ikinci güvenlik taramasından geçer. Şema ve tür edinim sayımında yorum maskelemesi ayrı durum olarak kaydedilir. [Oracle PL/SQL sözcük birimleri](https://docs.oracle.com/en/database/oracle/oracle-database/19/lnpls/lexical-units.html)

Açıkça onaylanan bir paket gövdesi dışlaması, korumalı hedef kaydındaki `approved_scope_exclusions` listesine nesnenin sözlük kaydı özeti olarak bağlanır. Eşleşen gövde envanterde `ORACLE_APPROVED_SCOPE_EXCLUSION` olarak sayılır ve DDL isteği açılmaz. Özet sahibi, türü, adı, nesne kimliğini, durumu ve metadata değişiklik işaretini birlikte kapsar. Yeni sürüm eski özetle eşleşmez. Paket kapsam kaydında onaylanan dışlama sayısı ayrı görünür.

## Proje Haritası

Bu harita kullanıcı beyanıyla repo arşivi incelemesini birlikte gösterir. Repo slug'ı uzaktaki URL değildir; gerçek kurum Git sunucusu connection profile'da tanımlanır. Paket içine erişim şifresi, iç DB adresi veya kullanıcıya ait mutlak çalışma dizini yazılmaz.

| Proje | Kaynak Kimliği | Repo / Girdi | Bileşen Ve Kullanım |
|---|---|---|---|
| GPU | gpu-fusion | gpu-fusion | GPU backend/UI ve Partner backend/UI; Partner ayrı proje değildir |
| GPU | gpu-db | gpu-db | Oracle DDL, PL/SQL, mevcut bağımlılık dışa aktarımları |
| GPU | gpu-odi | 11g_SmartExport(1).xml | ODI 11g statik metadata; dosya hash'i ile sabitlenir |
| SKY | sky-backend | sky-microservis | Backend kaynak kodu; derlenmiş Next statikleri dışlanır |
| SKY | sky-frontend | sky-spring-ui | UI kaynak kodu |
| SKY | sky-db | sky-db | Oracle DDL ve PL/SQL metadata |
| SKY | sky-odi | Henüz bu incelemede sağlanmadı | Kullanıcı SKY için de kaynaklar bulunduğunu belirtti; gerçek export varmış gibi indekslenmez |
| Gelecek | dit | sky-data-integrator | DIT uygulaması; bu turda UI ortak standart referansı |

Ortak `gpu-ai-skills`, `gpu-ai-db-change-analyzer`, `gpu-ai-unit-test-engineering`, `gpu-db-ddl-sync` ve `gpu-schema-compare` repo adlarındaki gpu öneki yalnız GPU için kullanılacakları anlamına gelmez. Bu ürünün bilgi kaynağı, standart referansı ve araç entegrasyonu ayrı amaçlardır. Hepsi otomatik olarak uygulama iş bilgisi indeksine eklenmez.

Yerel incelemedeki arşiv adları, hash'leri ve adlarından gelen doğrulanmamış commit ipuçları `dogrulama/girdi-kimlikleri.json` içindedir. Bunlar güncel uzaktaki branch HEAD'i veya gerçekten PROD'a çıkan commit olarak doğrulanmış değildir. `14_KAYNAK_INCELEMESI.md` ve `dogrulama/kaynak_envanteri.json` içindeki toplu içerik hash'leri ise incelenen açılmış kopyayı tanımlar.

Bir repo birden çok component içeriyorsa yönetimde repo+alt dizin başına source_key açılır. Örneğin GPU fusion'ın backend/UI ve Partner backend/UI girdileri aynı commit'e sabitlenebilir. Git checkout cache'i repo+commit ile ortak kullanılır; aynı kaynak dosya iki kez indekslenmez. Bu ayırım Partner'i yeni proje yapmaz. Başlangıç revizyonu [Git kaynak dalı kararına](17_SON_KARARLAR.md#git-kaynak-dalları) göre sabitlenir.

## Repo Konumunu Bulma

1. Aktif çalışma dizininin repo kökünü Git metadata'sıyla bul.
2. Beklenen mantıksal source_key ile izinli remote kimliğini karşılaştır.
3. Aynı çalışma kökü altında gerekli başka repo varsa kayıtlı göreli yolu kullan.
4. Bulunamazsa yönetimde tanımlı izinli repo bağlantısından ayrı çalışma kopyası oluştur.
5. Kimlik uyuşmazsa benzer klasör adına güvenip analiz etme; kaynak hatası üret.

Başkasının bilgisayarındaki kök dizin bilinemeyeceğinden mutlak yol ortak depoya yazılmaz. Kullanıcıya path sormadan önce repo bağlamı ve kayıtlı yerel kaynak dizinleri okunur. Sunucu tarafına gelen serbest bir dosya yolu otomatik açılmaz; yalnız yönetim allowlist kökü altındaki normalleştirilmiş dosyalara izin verilir.

## Git Edinimi

Connection profile sunucuyu, izinli HTTPS origin'i, sertifika CA profilini ve secret referansını taşır. Repo kaydı source_key, relative repo path, varsayılan dal, alt dizin ve dosya filtrelerini taşır. Bu ayrım aynı token'ın her repo kaydına kopyalanmasını önler.

Kullanıcı/parola desteklenir; tercih edilen otomasyon profili kurumun desteklediği en dar okuma yetkili token'dır. Bitbucket Data Center kullanıcı token'ı ile repo/proje token'ının kimlik doğrulama biçimi aynı kabul edilmez. Atlassian'ın dokümanı repo/proje token'ları için Bearer kullanımını belirtir. Kurumdaki sürüm ve token türü T02 entegrasyon testinde doğrulanır. [S1]

Token URL'ye, komut satırı argümanına, Git config'e veya event mesajına yazılmaz. Credential helper/in-memory header gibi kısa ömürlü güvenli yol kullanılır. `shell=True` veya kullanıcı metninden komut zinciri yoktur. Git hooks, submodule ve LFS indirme varsayılan kapalıdır. Gereken LFS/submodule ayrı izinli kaynak olarak tanımlanır. Checkout sırasında build/install scriptleri çalıştırılmaz.

Varsayılan dal değişiklik taramasını besler. Her derleme başında dal adı tam commit'e çözülür; tüm aşamalar aynı snapshot'ı kullanır. Çok repolu release için repo bazında commit listesi gereklidir. Tarama sırasında HEAD değişirse devam eden işin kaynakları değiştirilmez, yeni iş kuyruğa alınır.

## Dosya Filtreleri

İlk varsayılan dışlama grubu `.git`, `node_modules`, build/target/dist, minified bundle, statik derlenmiş `_next`, binary, cache, log, credential dosyası, özel anahtar ve uygulama verisi dump'ıdır. İsim filtresi tek başına yeterli değildir; içerik taraması da uygulanır. DDL içinde iş kuralının parçası olan kontrollü referans sabitleri ayrı politika ile değerlendirilir, veri dump'ı varsayılan indekse girmez.

SKY backend arşivinde UI build çıktılarının bulunması somut bir çift indeksleme riskidir. Aynı UI gerçek kaynak deposundan alınır; derlenmiş JS dosyaları ikinci bir bilgi kaynağı sayılmaz. Dışlanan dosya sayısı ve nedeni yönetim kapsam ekranında görünür.

## Sırların Yeri

| Dosya / Depo | İçerik | Dağıtım |
|---|---|---|
| ayarlar.yaml | Mantıksal repo/model profili, limit, secret_ref | Gizli değer içermez; sürümlenebilir |
| .env | Yerel geliştirme için gerçek sırların ortam girdisi | Git dışı, yalnız yetkili kullanıcı, pakete alınmaz |
| .env.example | Boş örnek anahtarlar | Sürümlenir; gerçek parolayla doldurulmaz |
| OS credential store / mounted secret | Yönetim UI'da girilen sır için seçilen adaptör | Yönetim ortamında; runtime'a Git sırrı aktarılmaz |
| management.sqlite | Profil kimliği ve credential_ref | Secret değeri yok |
| knowledge.sqlite | Temizlenmiş kanıt ve indeks | Secret/config/log geçmişi yok |

`.env` şifreleme sistemi değildir; yerel başlangıç seçeneğidir. Servis kurulumunda ortam/mounted secret kullanılır. UI'dan yeni token girme özelliği açılacaksa OS credential store adaptörü veya kurum secret servisi mevcut olmalıdır. Bu adaptör yoksa ekran yalnız mevcut secret_ref seçtirir; plaintext SQLite'a düşen gizli fallback olmaz.

Model profilerine bu sohbette verilen iç endpointler kopyalanmaz. `LITELLM_BASE_URL` ve `LITELLM_API_KEY` yalnız yönetim ortamından çözülür. Query embedding açılan runtime'a yalnız ilgili dar profil verilir. Kullanıcı model ayarlarında başında/sonunda boşluk bulunan alan adları, bilinmeyen parametreler ve blocked modelleri açıkça hata/uyarıyla görür; sessizce başarı sayılmaz.

## Kaynak

- [S1: Atlassian HTTP Access Tokens](https://confluence.atlassian.com/bitbucketserver/http-access-tokens-939515499.html).
- İç kaynak kimlikleri ve ölçümler: `dogrulama/kaynak_envanteri.json`.

## Yerel Secret Ve Bitbucket Son Standardı

Gerçek dosya `%LOCALAPPDATA%/cortex/.env` (Windows), ortam değişkeni veya kurum secret store (servis). Repo içi gerçek `.env` aranmaz. Secret loader yalnız uygulama prosesinde, izinli dosya ve izinli değişken kümesiyle çalışır. Ajan sır dosyasını açmaz. `BITBUCKET_BASE_URL`, `BITBUCKET_USERNAME`, `BITBUCKET_PASSWORD`, `BITBUCKET_TOKEN` kullanılır; eski `PI_GIT_TOKEN` adı kullanılmaz. Token/parola yönteminden yalnız biri aktif seçilir. Sadece kullanıcı adı varsa bağlantı hazır sayılmaz. Cortex'in kendi remote'unun açılması, GPU/SKY depolarının okuma erişiminden bağımsızdır. Uzak erişim yoksa yerel snapshot, dosya veya ZIP ile devam edilir. `LITELLM_QUERY_API_KEY` yönetim içindeki benchmark/query istemcisine aittir; runtime'a aktarılmaz. HTTPS origin ayarları doğrulanmış gateway ve Bitbucket profilinden tanımlanır; kullanıcı metninden gelen URL otomatik izin listesine alınmaz.
