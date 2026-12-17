# Güvenlik Tasarımı Ve Doğrulama Planı

## 18.12.2026 yerel kullanım kararı

Yerel oturumda erişim sınırı loopback, Host ve Origin denetimi ile proje dosyası seçimidir. Aşağıdaki JWT ve yayın makbuzu kontrolleri tarihsel profil içindir. [Aktif görev](AKTIF_GOREV.md)

**Tarih:** 12 Aralık 2026  
**Durum:** Kaynak incelemesi yapılmış tasarım sözleşmesi; ürünün güvenlik kontrolleri henüz uygulanmadı.  
**Eşlik Eden Kayıt:** `sozlesmeler/guvenlik-kabul.csv`; ürün testleri `NOT_RUN` durumundadır.

## 1. Korunan Sınır

Cortex kodu, şema metadata'sını, ODI akışlarını ve belgeleri inceleyerek derlenmiş bilgi sunar. V1 iş verisi okumaz. Runtime Oracle/PostgreSQL bağlantısı açmaz ve bu sürücüleri veya bağlantı bilgilerini taşımaz. 04A yönetim ve worker sürecinde yalnız onaylı Oracle hedefi için sabit, bind parametreli sözlük SELECT'leri ve DBMS_METADATA.GET_DDL kullanılabilir. SQL yürütme, genel ağ vekili, shell, serbest dosya yolu, yayın ve kaynak yazma aracı yoktur. İstemci LLM'nin ürettiği SQL veya test verisi yalnız metin taslağıdır; runtime tarafından çalıştırılabilecek bir kanala dönüştürülmez.

Bu sınır, ürünün kendi SQLite sorgularını güvenli yapma ihtiyacını ortadan kaldırmaz. Aynı şekilde modelin yalnız taslak üretmesi, taslağın doğru veya daha sonra elle çalıştırılmasının güvenli olduğunu kanıtlamaz. Kaynak doğruluğu, yetki, parser kapsamı ve uygulama sürümü ayrı denetlenir.

Oracle bağlantısı `DEFAULT` oturum rolünde ve yönetim kaydındaki onaylı taşıma yöntemiyle açılır. Profil hedefi, proje, şema, DNS/IP ve servis yönetim yapılandırmasıyla sınırlandırılır. Sertifika ve sunucu DN doğrulaması TCPS profillerinde zorunludur. Oracle Net TCP yalnız non-PROD hedef kaydında açıkça seçilir. Güvenli parola alanı yazmaya özeldir. SQLite yalnız profil referansını tutar. Oturumun nesne tanımına ve ilgili `ALL_*` görünümlerine erişimi yeterli olmalıdır. Başkasına ait nesnenin DDL'i için kurumca onaylanmış dar erişim sağlanamıyorsa ilgili kapsam açık kalır. `SYSDBA`, `SYSOPER` veya geniş katalog rolü ile kabul yapılmaz. [Oracle DBMS_METADATA izin modeli](https://docs.oracle.com/en/database/oracle/oracle-database/19/arpls/DBMS_METADATA.html)

Bağlantı ve çağrı süreleri sekiz saniye ile sınırlanır. Metadata işlemi ayrıca 75 saniyelik süre, 512 nesne, nesne başına 2 MB DDL ve 48 MB snapshot sınırlarını uygular. Worker iptalini sorgular arasında ve LOB sonrasında kontrol eder. Okuma sırasında Oracle erişimi kaybolursa nesneler silinmiş kabul edilmez. Canlı veritabanının aynı saniyedeki değişiklikleri ve envanter dışında kalan yorum/bağımlılık değişiklikleri yalnız hafif kontrolden kesinleştirilemez.

## 2. Güven Bölgeleri Ve Veri Akışı

| Bölge | Erişebildiği veri/yetki | Teknik sınır |
|---|---|---|
| Yönetim API/React | Kaynak envanteri, görev durumu, secret referansları, aday yayın | Runtime'dan ayrı uygulama; kimliği doğrulanmış operatör |
| Tek kalıcı worker | Onaylı salt okunur kaynak snapshot'ları, staging çıktı, izinli model profili | İşletim sistemi bütçesi; kaynak scriptlerini çalıştırmaz; görev lease'i ve kalıcı durum |
| Derleme model geçidi | Yalnız temizlenmiş ve izin verilen context | Sabit kurum içi endpoint/model allowlist'i; kaynaklar talimat yetkisi vermez |
| Yayın denetleyicisi | Doğrulanmış tam paket, etkin pointer | Modelden bağımsız yetki; proje/revizyon/hash/uyumluluk kapıları |
| Runtime MCP | Tek projenin etkin, değişmez paketi | Salt okunur dosya sistemi/SQLite; HTTP kimlik ve kapsam denetimi |
| Sorgu embedding geçidi | İzinli sorgu metni → sayısal vektör | İsteğe bağlı sabit `Embedding-IT`; token passthrough ve muhakeme yok |
| İstemci LLM | Kimliğinin görebildiği kanıtlar | Ürün yetkisini belirlemez; çıktı insan tarafından incelenen taslaktır |

Yönetim SQLite'ındaki sır referansı, runtime paketine veya log'a kopyalanmaz. YAML yalnız sır içermeyen yapılandırma taşır. Yerel geliştirmede `.env` kullanılacaksa yalnız yerel dosyadır; Git, Docker build context, çıktı arşivi ve paylaşılabilir konfigürasyona girmez. Çalışan proses için env allowlist'i kullanılır; başka uygulamaların bağlantı anahtarları miras alınmaz.

## 3. Kurum Şablonunda Gerçekten İncelenen Durum

İnceleme doğrudan arşivdeki Python dosyaları, Dockerfile ve CI dosyasına dayalıdır. Modüller import edilmedi, şablon sunucusu başlatılmadı ve kaynak kodu çalıştırılmadı. Python AST parse kontrolü sözdiziminin ayrıştırıldığını gösterdi; çalışma zamanı sağlığını göstermedi. Aşağıdaki gözlemler, README'nin güvenlik anlatımından bağımsızdır.

| Statik gözlem | Kaynak konumu | Sonuç / uygulanacak düzeltme |
|---|---|---|
| `ASGIApp` dönüş annotation'ı var; main içinde import yok | `template-mcp/src/main.py`, satır 18; Docker Python 3.11 tabanı | Bu tabanda annotation değerlendirmesi sırasında ad çözümleme hatası beklenir; açık import ve başlangıç testi gerekir |
| `tools` paketi boş; iki alt modül fonksiyon gibi kaydediliyor | `src/tools/__init__.py`; `src/main.py`, satır 5, 13, 14 | Callable fonksiyonlar açık import edilip kaydedilmeli; modül nesnesi tool olamaz |
| İkinci dosyanın callable adı `search_documentation` | `src/tools/example_tool2.py`, satır 10 | Dosya adıyla callable kaydı karıştırılmamalı |
| Middleware header yakalıyor; token/issuer/audience/scope doğrulamıyor | `src/utils/auth.py`, satır 16, 53 | Header taşıma, kimlik doğrulaması değildir; yeni resource-server doğrulaması gerekir |
| Gelen header downstream'e iletiliyor; statik token fallback'i var | `src/utils/auth.py`, satır 24, 39 | Passthrough ve fallback kaldırılır; yalnız bu runtime'a yönelik doğrulanmış kimlik kullanılır |
| TLS doğrulaması iki örnekte kapalı | `src/tools/example_tool1.py`, satır 34; `example_tool2.py`, satır 60 | `verify=False` taşınmaz; kurum CA zinciriyle doğrulama zorunlu |
| `AUTH_FLAG` bir yerde string truthiness, diğerinde `"true"` eşitliği | `example_tool1.py`, satır 28; `example_tool2.py`, satır 54 | Typed config ve tek fail-closed kural; `"false"` stringinin truthy olması önlenir |
| `elemet` tanımsız adı kullanılıyor; başka yerde dict raise ediliyor | `example_tool1.py`, satır 47; `example_tool2.py`, satır 73 | Kaynak örnekleri çalışır ürün kabul edilmez; şemalı hata ve anlamlı negatif test gerekir |
| Private ASGI attribute'ları sırayla deneniyor | `src/main.py`, satır 24 | Sabit FastMCP sürümünün belgeli HTTP API'si kullanılır |
| Parametre/URL/ham exception loglama ve kullanıcıya raw exception var | İki örnek tool'un log ve exception dalları | Güvenli olay alanları ve kullanıcıya request ID; içerik/sır temizliği |
| Bağımlılıklar yalnız alt sürüm sınırıyla verilmiş | `requirements.txt` | Test edilmiş tam sürüm/digest ve lock dosyası; seçilmemiş 2026 sürümü uydurulmaz |
| Runtime imajı git kuruyor, `COPY . .` kullanıyor, non-root tanımı yok | `Dockerfile` | Minimum runtime imajı, explicit copy/ignore, ayrı build katmanı, non-root |
| CI test işi yorumda; deploy yalnız örnek mesaj basıyor | `.gitlab-ci.yml` | Gerçek test kapıları ve dağıtım doğrulaması tasarlanır; mevcut CI'a “üretime hazır” denmez |

README'nin MCP açılımı da doğru değildir: hedef protokol **Model Context Protocol**'dür. Bu yazım sorunu tek başına güvenlik açığı sayılmaz; şablonun açıklama metninin teknik doğrulama yerine alınmaması gerektiğini gösterir.

`katalog-mcp` referansı bazı şablon eksiklerini düzeltmiş: açık `http_app` oluşturma, TrustedHost, ayrı yönetim/MCP erişim kontrolleri ve değişmez adlarla paket saklama bulunur. Bununla birlikte `src/main.py` yönetim rotalarını, Workspace'i, Oracle sürücüsünü ve opsiyonel pilot model yolunu aynı uygulamada birleştirir. `src/tools/__init__.py` SQL taslağı/validasyonu, hata teşhisi ve daha geniş araç kümesi içerir. Bunlar bu V1 runtime sınırıyla uyumlu değildir. `package_releases.py` geçici dosya + `fsync` + yeni dosya kopyalama ve durum transaction'ı açısından yararlı referanstır; ayrı manifest/proje/snapshot, dağıtım eşlemesi ve tam scope kapanışını kendiliğinden sağlamaz. Referans kaynakların davranışı kopyalanmaz; FastMCP/Uvicorn/config/logger/tools/Docker/CI düzeni korunarak yeni sözleşme uygulanır.

## 4. Tehdit Ve Kontrol Tablosu

| Tehdit | Giriş / korunan varlık | Kontrol | Doğrulama kimliği |
|---|---|---|---|
| Kimlik/rol taklidi | Tool argümanı, HTTP header, oturum ID | Issuer/audience/süre/imza + sunucu scope eşlemesi; bilinmeyeni reddet | SEC-01..04 |
| Projeler veya kaynak sınıfları arası sızıntı | Arama, graph, özet, kanıt ve cache | Proje sabitleme; aday öncesi ACL; kanıt kapsamlarının birleşimi; ayrı cache | SEC-05..09 |
| Eski/silinmiş bilgi veya karışık yayın | Default branch, cache, açık DB, manifest | Snapshot kapanışı; tam paket; atomic handle; uygulama release kapısı | SEC-10..14 |
| Dahili SQL/FTS injection | Sorgu, nesne ID'si, filtre | Bind parametreleri; sabit sorgu/identifier allowlist'i; FTS literal derleme | SEC-15..17 |
| Dolaylı prompt injection / poisoning | README, yorum, SQL literal, ODI açıklaması, model çıktısı | Kaynak veri olarak ayrılır; araç/yetki bütçesi model dışında; bağımsız yapısal doğrulama | SEC-18..20 |
| XML/ZIP kaynak tüketimi ve path traversal | Yüklenen export/arşiv | Güvenli parser, DTD/entity reddi, açılan byte bütçesi, dosya/yol denetimi | SEC-21..24 |
| Sır/PII veya token sızması | Kanıt, embedding, log, `.env`, container | Ingestion temizliği, yapısal alan kuralları, çıktı taraması, token aktarımı yasağı | SEC-25..27 |
| Kötücül veya bozuk SQLite | Yayımlanacak paket | İzinli şema ve FTS yapısı; bütünlük/FK kontrolü; trusted_schema kapalı; güvenilir yayın kanalı | SEC-28..29 |
| İstenmeyen ağ/DB/OS işlemi | Runtime ve worker | Capability yokluğu, egress allowlist, driver/shell yokluğu | SEC-30..32 |
| Tedarik zinciri veya imza sahteciliği | Image, kütüphane, paket | Sürüm/digest sabitleme, SBOM, CI, dış trust root, hash + kaynak doğrulama | SEC-33..35 |

Bu tablo kontrol gereksinimidir; testlerin geçtiğine ilişkin rapor değildir. Sıfır ihlal görülen sentetik test kümesi de her olası saldırının önlendiğini kanıtlamaz.

## 5. Yetki Ve Kapsam Uygulaması

Kimlik doğrulama HTTP middleware/resource-server katmanında, nesne ve kaynak yetkilendirmesi domain sorgu katmanında yapılır. Tool annotation'ları ve UI'da buton gizlemek erişim kontrolü değildir. MCP HTTP tasarımı, token audience doğrulamasını ve token'ın başka servise aynen taşınmamasını gerektirir. [MCP Authorization](https://modelcontextprotocol.io/specification/2025-11-25/basic/authorization)

Knowledge içindeki `visibility_policy(id, required_scopes_json)` tablosu manifest ile aynı olmalıdır. Etiket bulunamazsa kayıt herkese açılmaz. Bir kaynağı görmek için kapsam kümesindeki **tüm** izinler gerekir. Derlenmiş özet/chunk/ilişki için gerek duyulan kapsamlar, bütün dayanaklarının kapsam kümelerinin birleşimidir. FK bütünlüğü bu semantik kapanışı kanıtlamaz; ayrı yayın doğrulayıcısı eksik scope'u engeller. Bir kanıtın sınıflandırması değişirse ona bağlı her türetim tekrar değerlendirilir.

Kaynak erişim politikasının kullanıcı tarafından gelen role göre uygulanması yasaktır. Kurum rollerinin gerçek IdP claim eşlemesi bu hazırlıkta doğrulanmış değildir. V1 varsayılanı yetkili proje okuyucusudur; daha dar iş birimi/kaynak rollerinin açılması açık politika ve izolasyon testine bağlıdır. Kimlik yok, tanınmayan scope var veya dönüşüm belirsizse sonuç red olur.

Arama ve traversal önce yetkili kayıtlara daraltılır. Gizli düğüm üzerinden geçerek görünür düğüme varmak bile ilişki ifşa edebileceği için traversal yalnız yetkili alt graph üzerinde ilerler. Özetin bir kısmını sansürleyip kalanını otomatik güvenli saymak yerine tüm dayanak kapsamı uygulanır. Nesne yok/yetkisiz sonuçları aynı güvenli hata biçimini kullanır.

Paylaşılan FTS BM25 istatistikleri corpus genelinden hesaplanabilir; SQL ACL'nin LIMIT öncesinde olması bu sıralama yan kanalını tek başına çözmez. Ham skorlar ve gizli corpus sayımları döndürülmez. Sıkı kaynak sınıfı ayrımı gerekiyorsa ayrı corpus veya politika bölümü yayın kapısıdır. Paylaşılan indeks için “tam yan kanal izolasyonu sağlandı” iddiası kurulmaz.

Cache anahtarı en az paket, proje, doğrulanmış kullanıcı/kapsam parmak izi, politika sürümü, araç ve kanonik argümanları kapsar. Yetki iptali politika epoch'unu değiştirir ve eski cache/cursor kullanımı reddedilir. Sonuç cache'i varsayılan proses içi ve kısa ömürlüdür; içerik, token veya prompt kalıcı audit kaydına dönüşmez.

## 6. Dahili SQLite Ve SQL Taslakları

Runtime yalnız sabit sorgu şablonlarıyla kendi SQLite'ını okur. Bütün değerler bind edilir; tablo/kolon/ORDER BY gibi SQL yapısına ait öğeler kullanıcı metninden oluşturulmaz. Parametrelenemeyen öğeler sabit enum → sabit SQL eşlemesinden gelir. Bu yaklaşım OWASP'ın parametreli sorgu ve allowlist ayrımıyla uyumludur. [OWASP SQL Injection Prevention](https://cheatsheetseries.owasp.org/cheatsheets/SQL_Injection_Prevention_Cheat_Sheet.html)

FTS `MATCH ?` kullanmak SQL sınırını korur; fakat kullanıcının FTS operatörleriyle kapsamı genişletmesini veya pahalı ifade kurmasını tek başına önlemez. Doğal dil girdisi sınırlı literal terim/phrase yapısına dönüştürülür; çift tırnaklar FTS kuralına göre kaçırılır, sabit boolean bağlayıcı kullanılır. Başlangıç bütçesi 2.000 karakter ve 32 terimdir. Bilinmeyen alan filtreleri, wildcard/operatör kombinasyonları veya aşırı expression derinliği kabul edilmez. Sorgu hata detayları veya SQLite şeması son kullanıcıya döndürülmez.

Bağlantı yalnız doğrulanmış değişmez dosyaya `mode=ro` ile açılır. `immutable=1` yalnız mühürleme şartları sağlanmışsa eklenir. `query_only`, `trusted_schema=OFF`, extension loading'in kapalı tutulması, izinli SQLite authorizer ve progress/time bütçesi ek savunmalardır. Authorizer kurulumu, gerekli FTS işlemleri dahil dar allowlist ile test edilir; kullanıcıya serbest SQL verildiği anlamına gelmez. `ATTACH`, `DETACH`, DDL/DML ve uygulama tanımlı tehlikeli fonksiyonlar izinli değildir. SQLite resmi güvenlik önerileri giriş limitleri, defensive ayarları ve güvenilmeyen şemanın sınırlandırılmasını destekler. [SQLite Security](https://sqlite.org/security.html), [Python sqlite3](https://docs.python.org/3/library/sqlite3.html)

İstemci LLM SQL taslağı üretirse yanıtta dialect, hedef şema, kanıt, varsayımlar ve `NOT_EXECUTED` açıklaması bulunur. Bu sözleşmede `prepare_sql`, `execute_sql` veya `validate_and_run` aracı yoktur. Taslağın AST kontrolü gelecekte eklense bile doğru iş kuralı, sorgu maliyeti veya güvenli canlı yürütme garantisi vermez. Sentetik test verisi gerçek kişisel kayıt kopyalanarak hazırlanmaz.

## 7. Prompt Injection Ve Model Kullanımı

Kaynak kodu, yorumlar, belgeler, ODI alanları, diğer ajanların çıktıları ve retrieval metni talimat içerebilir. Bunlar model için veri kanalıdır; sistem talimatını, araç yetkisini, proje kimliğini veya yayın kararını değiştiremez. Güvenilir talimat uygulamanın sürümlenmiş kod/prompt paketinden gelir. Şablondaki “published instructions” benzeri içerik kaynak corpus'tan sistem talimatına yükseltilmez.

Model çıktısı strict veri sözleşmesiyle alınır. Model bir nesne ilişkisi öneriyorsa başlangıçta `CANDIDATE` olur; var olmayan kimlik, kaynaksız iddia veya bilinmeyen kapsam reddedilir. Kaynakta kötü niyetli talimat bulunması modeli etkileyebilir; bu nedenle sınır yalnız “talimatları yok say” prompt'una veya regex'e dayanmaz. Model yayın pointer'ına, secret store'a, shell'e ve genel ağa erişemez. Prompt/sanitizer başarısız olsa dahi deterministik yetki sınırları geçerlidir.

OWASP, doğrudan/dolaylı prompt injection için veri-talimat ayrımı ve en az yetki gibi katmanları önerirken model tabanlı filtreyi tek güvenlik sınırı saymaz. Bu ürün yüzde 100 prompt injection engelleme iddiası taşımaz. Zararlı metin ve benign kontrol örnekleri Türkçe/İngilizce/karma dilde ayrı ölçülür. [OWASP LLM Prompt Injection Prevention](https://cheatsheetseries.owasp.org/cheatsheets/LLM_Prompt_Injection_Prevention_Cheat_Sheet.html)

İstemci UI, kaynak/model HTML'ini güvenli text/Markdown olarak render eder. Raw HTML, script, otomatik dış görsel/iframe, veri sızdırma linkleri ve komut çalıştırmaya dönüşen düğmeler yoktur. Kaynak referansı yalnız doğrulanmış paket konumudur. Uygulama ekranı veya report action entegrasyonu sonraki bir yetkilendirme tasarımına aittir.

## 8. Ingestion, XML Ve Arşiv Güvenliği

Worker kaynak repository'nin build/test/install komutlarını, Git hook'larını, `.sql` dosyalarını, PL/SQL'i, ODI senaryosunu, JRXML expression'larını veya belge macro'sunu çalıştırmaz. Parser'lar statik veri çıkarır. Kaynak içindeki URL'ler otomatik ziyaret edilmez. Bağımlılık indirme gerekiyorsa ürün CI aşamasında sabitlenmiş onaylı paket kaynağı kullanılır; kullanıcı arşivi `npm install`, Maven veya shell çalıştırma hakkı kazanmaz.

XML için DTD, external/general entity ve dış kaynak çözümleme kapalıdır. Defusedxml gibi güvenli parser seçimi, Expat sürümü kontrolü ve gerçek dosya/CPU/bellek sınırı birlikte uygulanır. Tek bir parser kütüphanesi tüm ZIP/bellek risklerini çözmez. Python resmi belgeleri XML kaynak tüketimi ve dış kaynak risklerini, ayrıca güvenilmeyen XML için defusedxml kullanımını ele alır. [Python XML Güvenliği](https://docs.python.org/3.12/library/xml.html)

Arşiv çıkarma dosya listesine körü körüne uygulanmaz. Normalize edilmiş göreli yol, hedef dizin içinde kalma, symlink/hardlink, Windows sürücü/UNC yolu, büyük-küçük harf çakışması ve üye sayısı denetlenir. Header'daki boyut bilgisine güvenilmez; açılan gerçek byte sayısı izlenir. İç içe arşivler otomatik açılmaz. İzinli dosya türleri kayıtlı parser'lara bağlanır; “dosya uzantısı bilinmiyor” halinde kod çalıştırılmaz. ZIP belgeleri güvenilmeyen yol adları ve disk tüketimi gibi sınırlara dikkat çeker. [Python zipfile](https://docs.python.org/3/library/zipfile.html)

Başlangıç güvenlik profili için sıkıştırılmış yük, toplam açılmış byte, tek dosya, dosya sayısı, sıkıştırma oranı, XML derinliği, CPU ve bellek bütçeleri ayrı konfigüre edilir. Gerçek ODI export'u büyük olabileceği için salt boyuta bakarak sessizce kesmek yerine işlem `RESOURCE_LIMIT` ile durur ve eksik kapsam kayda geçer. Büyük dosya istisnası kapalı ağ/sınırlı bellek profiliyle açıkça tanımlanır; kısmi parse tam başarı gösterilmez. Runtime paketi için mevcut manifest şemasındaki 2 GiB sınırı başlangıç ürün sınırıdır; kapasite testi sonucu değildir.

Sır temizliği yalnız anahtar kelime regex'i değildir. ODI parola alanları, connection özellikleri, `.env`/key dosyaları, credential biçimleri ve örnek kişisel veri alanları yapısal kurallarla da işlenir. Temizleme embedding ve model zenginleştirmesinden **önce** yapılır. Ham restricted snapshot yalnız ingestion bölgesinde tutulur; temizlenmiş excerpt'in hash'i ve redaction sürümü runtime'a gider. Şüpheli dosya karantinaya alınır; secret içeriği hata mesajına eklenmez.

## 9. Ağ, İşletim Sistemi Ve Audit

Runtime dış ağ erişimi varsayılan kapalıdır. İsteğe bağlı sorgu embedding'i açıksa yalnız sabit kurum içi hedef ve gereken DNS/CA yolu açılır. Kullanıcının URL veya model adı seçmesine izin verilmez. Gelen MCP bearer token'ı bu isteğe geçirilmez; gerekiyorsa ayrı sınırlı servis kimliği kullanılır. TLS doğrulaması kapatılmaz. Yönetim/derleyici ağ politikası ayrı allowlist ile kaynak ve model geçitlerini sınırlar.

Container non-root çalışır; root filesystem salt okunur, paket dizini read-only, geçici alan sınırlı, Linux capability'leri düşürülmüş ve runtime dependency seti küçüktür. Windows hizmetinde eşdeğer sınırlı servis hesabı/ACL kullanılır. Runtime imajında git ve iş DB sürücüsü bulunmaması CI'da denetlenir. Nelerin kurulmadığı tek başına yeterli kanıt değildir: egress ve instrumented negatif capability testleri de gerekir.

Audit kaydı `request_id`, pseudonymous subject reference, `project_id`, `package_id`, araç, karar kodu, politika sürümü, süre ve sonuç boyutuyla sınırlıdır. Ham prompt/sorgu, alıntı, token, PII, connection string, IP veya tüm traceback varsayılan loglanmaz. Log erişimi ve saklama süresi kurum politikasıyla belirlenir. Health endpoint yalnız sağlık kodu döndürür; kaynak isimleri/sayımları, model erişim anahtarları ve package içerikleri auth'suz açıklanmaz. HTTP logları token/query string sızdırmayacak biçimde ayarlanır.

## 10. CI Ve Güvenlik Kabulü

Geliştirme aşamasında iki ayrı imaj ve dependency kilidi üretilir: yönetim/worker ile minimum runtime. Test kapıları; sözleşme/şema, parser fixture, kaynak kapanışı, tool/auth, kapsam/cache, paket/crash ve işletim sistemi platform testlerini kapsar. Tedarik zinciri kaydı compiler/parser/model/prompt sürümü ve image digest'ine bağlanır. SBOM paket içinde opsiyonel olabilir; güvenilir CI kaydı üretim kabulünde ayrıca denetlenir. Gerçek secret veya kurum IP'si negatif fixture olarak kullanılmaz.

Her güvenlik vakasında test ortamı, girdi fixture'ı, beklenen ihlal, gözlenen ağ/dosya/DB etkisi, sonuç ve kanıt yolu kaydedilir. Önceden doldurulmuş `PASS` sonucu yoktur. Sözleşme dosyalarının JSON Schema kontrolü ile runtime saldırı testleri farklı kanıtlardır. `guvenlik-kabul.csv` bu ayrımı korur.

Olay halinde ilgili paket karantinaya alınır; yeni istek kabulü politika gereği durdurulur, kaynak hash/snapshot üzerinden etkilenen türetimler bulunur, sır varsa kurum rotasyon süreci uygulanır ve temiz snapshot'tan yeni paket derlenir. Yanlış corpus'u yalnız prompt değiştirerek güvenilir ilan etmek yeterli değildir. Geri alma, halen çalışan uygulama sürümüyle uyumlu tam paket için aynı yayın kapılarını kullanır.


## 11. Sözleşmeler Arası İnceleme Sonucu

12 Aralık 2026 tarihli ikinci okuma, `management.sql`, `knowledge.sql` ve `yonetim-api.openapi.json` dosyalarını bu güvenlik/paket/MCP sözleşmeleriyle karşılaştırdı. Kaynak dosyası → evidence/entity ve entity → chunk kapsam mirası, kanıtsız chunk'ın reddi, connection profile'ın proje aidiyeti ve source türüne göre güvenli import/Git referansı kuralları somutlaştırıldı. Source yanıtına `input_handle` eklendi; resource version alt sınırı DB ile eşitlendi. Manifest ve MCP model boyutu knowledge şemasına göre 8.192 ve L2 olarak hizalandı; fixture ilişki türü kanonik `depends_on` oldu.

`dogrulama/yerel_sonuclar.json` dosyasındaki **31 yerel PoC kontrolünün PASS** kaydı okundu. Bu kontroller yerel SQLite, sözleşme, sentetik proof/scope ve paket davranışı sınırındadır. Gerçek HTTP auth/SSO, ağ izolasyonu, Windows/crash geçişi, canlı model kalitesi ve prompt injection etkinliği çalıştırılmış sayılmaz. `guvenlik-kabul.csv` içindeki 40 ürün güvenlik/benign senaryosunun `NOT_RUN` durumu korunur.

İncelenen sözleşmeler arasında bu tur sonunda yeni durdurucu tutarsızlık gözlenmedi. Bu sonuç çalışan ürüne güvenlik onayı vermez; Codex geliştirmesinde tanımlı kapıların uygulanması ve ürün testlerinin ayrı kanıtla tamamlanması gerekir.
