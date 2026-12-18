# Karar Kaydı

## 18.12.2026 nihai yerel akış

Yönetim doğrudan loopback oturumuyla açılır. Tarama seçimi kaynak düzeyindedir. Başarılı tarama sonucu, kaynak ve paket üst verisini içeren tek SQLite dosyasıdır. Kullanıcı dosyayı indirip ilgili MCP çalışma dizinine yerleştirir. MCP sağlıklı dosyayı kendi salt okunur kopyasından kullanır ve atomik değiştirmeyi algılar.

Dört SKY kaynağı kabul için yeterlidir. Kullanıcının doğrudan verdiği `SmartExport_SKY_for_11g.xml`, görev belgesindeki arşiv üyesinin yerine gerçek ODI girdisi olarak kullanılır. Üç depo için takip edilen Git snapshot'ları kullanılır. Geçmiş imzalı yayın, rol ve aday paket kararları aşağıda tarihsel olarak korunur.

## Aşama 08 · Nihai MCP ve yerel işletim kabulü

13.12.2026 tarihli TLCSKY-11585 talimatı 08'i açtı. Doğrulanan Cortex değişiklikleri yalnız mevcut `origin/main` ucuna normal push ile gönderilir. Kullanıcının çalışma ağacı ayrı tutulur. 07 yol haritası dışında, 02C `PAUSED_BY_USER` durumundadır. ODI girişi Smart Export XML ile sınırlıdır. Kurumsal güvenlik ve dağıtım kararları kendi kurum kanıtlarını gerektirir.

17.12.2026 kullanıcı kararıyla SKY ODI ilk teslimde `OUT_OF_SCOPE` durumundadır. Cortex ODI kapsamı yalnız 11g. GPU için ODI 11g zorunlu. ODI 12c kapsam dışı. Sabit F01–F05 kriterleri ve dondurulmuş vaka setleri korunur. 02C açık uçlu kalibrasyon `PAUSED_BY_USER` durumundadır. Nihai kabulü etkileyen dondurulmuş vakalar Aşama 08 içinde hedefli incelenir.

Git DDL ve DEV karma paketleri ayrı kanıt kapsamlarıyla değerlendirilir. Dondurulmuş 05 Oracle DEV vakaları yalnız DEV metadata ortamı, kaynak hash'i ve kanıt konumu eşleşen karma adayla ölçülür. Karantina ve zorunlu kaynak kapsamı normal yayın kapısında korunur. Runtime embedding isteği e-posta, telefon ve uzun kişisel tanımlayıcı biçimleri saptandığında yerelde kalır. [Nihai teknik kabul](16_DOGRULAMA_SONUCLARI.md#aşama-08--nihai-teknik-kabul)

Oracle için kaynak, Oracle profil sürümü, proje, izinli ortam ve içerik özeti aynı olan önceki snapshot açıkça seçilebilir. Geçersiz snapshot işi durdurur. Oracle DEV ve Git DDL kapsamı kesiştiğinde yönetim ayrı kaynak kanıtlarını gösterir ve paket yayın ile model işlemleri engellenir.

Artımlı analiz tüm güncel birimleri ve sentez kapsamını muhasebeleştirir. Model isteği, kanıt kimlikleri, kapsam, derleyici, model ve talimat eşleştiğinde daha önce doğrulanmış görev çıktısı güncel snapshot kimlikleriyle tekrar bağlanır. Önceki doğrulama bulunmadığında yeni sonuç normal doğrulama kapılarından geçer. Küçük artımlı işler için mevcut sınır korunur ve kapsanmayan birimler açık kalır.

Yeni uzman işlerinde kesik SQL yanıtı, mevcut yapısal okuma, yazma veya çağırma kanıtına bağlanabilen en fazla iki dar ifadeyle yeniden ele alınır. Dar isteğin yeni çıktısı kaynak ve kapsam denetiminden geçer ve bir iddiaya dönüşürse bağımsız incelemeye girer. Oracle v16, satır sayımı ve satır numarası için fiziksel kolon çözümlemesi çalıştırmaz.

Kullanıcı, Embedding-IT modeli değiştiğinde LiteLLM dağıtım kimliğinin yenilendiğini 13.12.2026 tarihinde teyit etti. Yönetim ve sorgu profillerinde katalog kimliği ile gerçek embedding yanıt kimliği eşleşti. Bu dağıtımın SHA-256 özeti vektör uzayının kimliği olarak kullanılır. Yönetim ve runtime her embedding yanıtında eşleşmeyi denetler. Yeni kimlik için ilgili vektörler yeniden üretilir. [08 kanıtları](16_DOGRULAMA_SONUCLARI.md#aşama-08--model-revizyonu-ve-124-devam-kontrolü)

Spring eşlemesi sınıf ve yöntemin sabit yollarından ve tek tanımlı HTTP yönteminden çıkarılır. Başında `/` bulunmayan sabit Spring yolu çerçevenin aynı normalizasyonuna tabi tutulur. Web ayrıştırıcısı aynı kaynak snapshot'ında tek bir göreli modülden gelen `export const` yol önekini çağrı konumuyla birlikte kanıtlar. Backend bağı proje içinde tek, aynı yöntem ve yol bulunduğunda `CANDIDATE` olarak kaydedilir. Dağıtım veya proxy eşlemesi gerektiren yollar ve boş ODI hedefleri açık kalır. Kapsam ve yayın kuralları korunur. [Spring yol normalizasyonu](https://docs.spring.io/spring-framework/docs/4.3.30.RELEASE/javadoc-api/org/springframework/web/servlet/mvc/condition/PatternsRequestCondition.html)

## Aşama 06 · Artımlı güncelleme ve yürütme sınırı

Manuel Artımlı Güncelle, istek anında sabitlenen önceki tam paket ve yeni kaynak snapshot'ı üzerinden yürür. Aynı girdi ve politika yeni paket veya model isteği üretmez. Tam değişmez aday, değişen kaynakların ayrıştırması ve doğrulanmış önceki çıktıların yeniden kullanımıyla oluşturulur. Model ve talimat değişikliği, erişim kaybı veya geniş etki kapsamı yapısal güvenli durumu ve inceleme ihtiyacını açık tutar. Aktif runtime paketinin değiştirilmesi mevcut operatör yayın kapısına bağlıdır. [06 kabulü](16_DOGRULAMA_SONUCLARI.md#aşama-06--artımlı-güncelleme-kabulü)

04A.1, 04B, 05 ve 06 tamamlandı. ODI için Smart Export XML ve güvenli ZIP geçerlidir. 07 yol haritası dışında, 02C PAUSED_BY_USER. 08 nihai MCP ve kurumsal yayın kabulü açık.

## Aşama 04A.1 · Oracle tam şema edinimi

TLCSKY-11585 kapsamındaki Oracle taraması, onaylı hedefin seçili uygulama şemalarıyla sınırlıdır. Sabit metadata sorguları, kararlı nesne sayfalaması, sınırlı oturumlar ve aynı işe bağlı hash doğrulamalı edinim kaydı kullanılır. Yönetim görev kaydı lease ile korunur. Kaynak kapsamı veya envanter sinyali değişirse önceki edinim sonucu o işaretle yeniden kullanılmaz. İçerik eşliği yalnız kaynak içeriği hash'iyle doğrulanır. [Kaynak ve yapılandırma](04_KAYNAK_VE_YAPILANDIRMA.md#tam-şema-edinimi)

S03 incelemesinde yalnız normal Oracle yorumlarındaki uzak başvuru kalıbının, yorum içeriği tamamen maskelendikten ve çıktı yeniden tarandıktan sonra yapısal edinime engel olmaması kararlaştırıldı. Ham sır imzaları ve korunan DDL kuralları önce uygulanır. SQL içeren literal ve optimizer hint mevcut korumaya tabidir. Belirsiz fiziksel depolama ve ek DDL kapsamı parser sonucunda açıkça işaretlenir. [S03 hedefli kanıtı](16_DOGRULAMA_SONUCLARI.md#s03-hedefli-inceleme-ve-yerel-yeniden-derleme)

Kullanıcı, altı uzak Oracle nesne başvurusu içeren tek paket gövdesini S03 kabul kapsamı dışında bıraktı. Birincil metadata hedef kaydı istisnayı, gözlenen gövdenin tür ve nesne sürümüyle bağlı sözcük özetine bağlar. Gövde tanımı edinilmez ve pakete alınmaz. Aynı adlı paket bildirimi kapsamda kalır. Nesne sürümü değişirse eski kapsam kararı yeni kayda uygulanmaz. Ham DDL ve bağlantı değerleri koruma filtresine tabidir. Onay ve neden kaydı repo dışı s03-kapsam-karari.json dosyasındadır.

Aşama sırası 04A.1, 04B, 05 ve 06 olarak sabitlendi. 07 çıkarıldı. ODI kapsamı Smart Export XML ve mevcut güvenli ZIP taşımasıyla sınırlı. 02C tarihsel PAUSED_BY_USER durumunda. Aşama 08 için ayrı kullanıcı talimatı gerekir. [Aktif görev](AKTIF_GOREV.md)

## Aşama 04A · Oracle metadata edinim kararı

Salt okunur kurumsal referans `SKYRSM/gpu-db-ddl-sync` revizyonu `d5c46d6eff90`. `README.md`, `pyproject.toml` ile `src/oracle_ddl_sync/` altında `oracle_client.py`, `metadata.py`, `state.py`, `writer.py`, `layout.py` ve `cli.py` incelendi. Araç, nesneleri `ALL_OBJECTS` ile listeliyor, `DBMS_METADATA` ile DDL okuyor, bağlantı ve tarama sınırları uyguluyor. Nesne klasörü düzeninde paket spec ve body ayrı, eski düz dosya düzeninde birleşik. Bağımlılık, yorum ve grant metadata'sı ayrı ele alınıyor. Değişiklik işareti ve dönemsel tam çıkarım birlikte kullanılıyor. Referans aracın Git yazımı ve iş tetiklemesi Cortex'e aktarılmadı. Repo ve Jenkins işi salt okunur kaldı.

Gerçek GPU ve SKY DDL depolarının şema manifesti, tablo DDL, paket spec/body ve bağımlılık JSON düzeni doğrulandı. Snapshot'ların Oracle ortamı için kanıt bulunmadığından ortam bilinmiyor. Cortex aynı Oracle ayrıştırıcısını, kanıt görünürlüğünü ve yayın kapısını kullanır. Kaydın edinim türü Oracle metadata olarak gösterilir. Yönetim migration 6 yalnız profil tablosu ekler. Var olan DDL satır tipi ve bilgi paketi şeması korunur. Paket manifestine edinim adaptörü, güvenilir ortam etiketi ve ilk snapshot sabitleme zamanı eklenebilir. Canlı kaynak ayrı bileşen ve bağlama alanı alır. Aynı canlı hedefte kesişen kapsam reddedilir. DDL Snapshot ve canlı kaynak birlikte seçildiğinde iki bileşen ayrı gösterilir ve aynı nesne kapsamı görüldüğünde paket uyarısı kaydedilir. Ortam eşliği otomatik çıkarılmaz.

Ortak `gpu.dev` kaydı, kullanıcının onayladığı ortak ayar dosyası ve GPU uygulamasının yerel DEV bağlantı tanımları aynı host, servis ve portla eşleşti. Mevcut bağlantı yöntemi Oracle Net TCP olarak doğrulandı. Kullanıcının kararıyla Cortex, yönetim hedef kaydındaki açık TCP seçimini kullanır. Bağlantı yöntemi kaynak formundan veya kullanıcı DSN'sinden gelmez. Önceden tanımlı TCPS profilleri aynı sertifika doğrulamasıyla çalışır. [Oracle JDBC bağlantı söz dizimi](https://docs.oracle.com/en/database/oracle/oracle-database/21/jajdb/oracle/jdbc/OracleDriver.html)

Oracle Thin sürücüsü yönetim ortamında `26.2.0` olarak sabitlenir. Kurum onaylı TCPS uçları için kaynak hostu, portu, service name, tam sertifika DN'si ve izinli IP kümesi dış hedef kayıt defterinden çözülür. Oracle 19c izin modeline göre nesne sahibinin DDL'i, yetkili diğer kullanıcıların DDL'inden farklı kurallara tabidir. `ALL_OBJECTS` görünürlüğü tek başına `GET_DDL` erişimi sağlamaz. Geniş katalog yetkisi ürün önkoşulu değildir. [Oracle DBMS_METADATA güvenlik modeli](https://docs.oracle.com/en/database/oracle/oracle-database/19/arpls/DBMS_METADATA.html) · [python-oracledb 26.2 bağlantı API'si](https://python-oracledb.readthedocs.io/en/v26.2.0/api_manual/module.html)

## Aşama 03 kurumsal UI ve konfigürasyon revizyonu

Aşama 02C, kullanıcı kararıyla PAUSED_BY_USER durumunda. Tek sürümde 29 vaka kalite kabulü açık. v11 GPU taraması iptal edildi. v11 SKY koşumunda 10/13 olumlu ve 2/2 olumsuz vaka, v12 odak koşumunda iki SQL vakası geçti. Aşama 03 bu koşumları yeniden başlatmaz. Önceki kapsam, kararlar ve ara sonuçlar b3e1cc9 sürümündeki AI/AKTIF_GOREV.md ile [işletim kaydında](18_ISLETIM_VE_KABUL.md#aşama-02c-gerçek-model-kalibrasyonu) korunur.

Aşama 03, beş ana ekranı ve yetkili proje seçicisini tek kabukta toplar. Proje düzenleme işlemlerinin erişilebilirliği sunucunun verdiği yetki bilgisine dayanır. Oluşturma ve düzenleme uçları proje kapsamını ayrıca doğrular. [Aktif görev ve kabul kapıları](AKTIF_GOREV.md)

## Aşama 02C kalibrasyon ve kanıt kapsamı

13.12.2026 tarihli küçük canlı denemede DeepSeek ve Qwen yapılandırılmış JSON üretti. Geçit metadata'sı reasoning ayarını açıkça bildirmedi. İstemci bu parametreyi göndermedi. Yeni analiz sözleşmesi her rol için beklenen görünür metni ayrıca hesaplar ve reasoning için ayrılan payı aynı çıktı sınırının içinde tutar. Önceki ücretli işler kendi istem sürümüyle devam eder.

GPU ve SKY kabul girdileri sabit kaynak hash'lerine bağlı 29 gerçek vakadır. Oracle dinamik SQL ifadelerinde yalnız statik komut konumu kanıta eklenir. Java'da açık import konumu mevcut nesnenin bağlamında tutulur. Kaynakta görülen import bir çağrı veya çalışma zamanı ilişkisi olarak yayımlanmaz. Aynı proje ve doğrulanmış kanıt kapsamı yayın öncesinde korunur.

## Aşama 02B uygulama kararı — 12.12.2026

Analiz birimlerinin kanıtı, tek sabit snapshot'a bağlı kompakt bir referans sözlüğüyle taşınır. Doğrulanmış aynı dosya yapısal bağları deterministik olarak muhasebeleştirilir. Kaynak, modül ve iş kuralı yoğunluğu uzman sırasını belirler. Kademeli sentez kayıtları alt iddia kimliklerini ve açık pencereleri tutar.

Model rolleri için istek üst sınırı ve ücret rezervasyonu, operatörün derleme bütçesinden ayrı hesaplanır. Sonucu belirsiz deneme rezervasyonu korunur. Ertelenen analiz aynı snapshot, model ve istem sürümüyle, operatörün yapılandırdığı daha yüksek bütçe altında aynı işte sürdürülebilir. Tamamlanmış uzman ve doğrulama sonuçları tekrar ücretli işleme gönderilmez.

## Aşama 02 uygulama kararı — 12.12.2026

Onaylı aşama, REA'nın kanıta bağlı sonuçlarını iddia ve doğrulama sözleşmesine taşıdı. Anthropic'in orkestratör ve işçi yaklaşımı mevcut SQLite görev, lease ve model muhasebesine uyarlandı. RepoAgent, CodeGraphContext ve Aider'daki sembol bağlamı, mevcut statik nesne ve ilişki grafiğinden seçilen sınırlı kanıt pencerelerine uygulandı. GraphRAG'in kademeli özet ilkesi, uzman iddialarını saklayan grup, bileşen ve kapsam sentezinde kullanıldı. Cartograph'taki yapısal keşif ayrımı, model erişimi olmadan da üretilebilen envanter planında uygulandı.

Model alt birimleri paket DB'sine ayrı bilgi kayıtları olarak yazılır. Aday çıkarımın bağımsız model desteği ile statik doğrulanmış ilişkinin dayanağı ayrı alanlarda izlenir. İş sınırı aşılırsa FTS'li aday paket ve açık analiz kapsamı korunur. İşler arası incremental analiz ve sonraki embedding/MCP aşamaları bu çalışma kapsamında ilerletilmez.

## Kararların Dayanağı

Kullanıcının kapsam kararı, incelenen kodun mevcut davranışı ve bu hazırlıkta seçilen tasarım farklı dayanaklardır. Aşağıdaki teknik seçimler geliştirmeyi başlatmak için belirlenmiştir; uygulandığı veya kurumca onaylandığı iddia edilmez. Mevcut örnek projeler üzerinde değişiklik yapılmamıştır.

| Karar | Seçim | Dayanak Ve Gerekçe |
|---|---|---|
| D01 | Ürün adı Cortex, repo önerisi cortex | Kullanıcının isim tercihini kabul etmesi; gerçek yeni repo henüz açılmadı |
| D02 | Yönetim/derleyici ile MCP runtime ayrılır | Kullanıcı MCP'yi küçük bilgi katmanı istedi; örnek katalog uygulamasının aynı süreçteki yapısı taşınmaz |
| D03 | Python yönetim, React + TypeScript arayüz, SQLite | Hafif işletim; kurum template'inin Python düzeni ve mevcut kaynaklarla uyum |
| D04 | Tek makinede tek kalıcı derleme worker'ı | İş kuyruğu SQLite'ta; ilk sürüm Redis/Celery gerektirmez |
| D05 | GPU ve SKY ayrı runtime, tek proje/tek etkin paket | Kullanıcı ortamları ayrı istedi; Partner GPU component'i |
| D06 | Tüm Git geçmişi yerine dağıtılmış güncel durum | Silinen ekran yeniden retrieval'a giremez; sürüm kanıtı manifestte kalır |
| D07 | Kaynak kontrolü değişikliği bildirir. Artımlı derleme ve yayın operatör kararıyla başlar | Varsayılan dalın son commit'i PROD metadata sürümünü belirlemez |
| D08 | Tam paket üretimi, kontrollü hesaplama önbelleği | Delta paket işletimi ve kırık bağımlılıklar azaltılır; artımlı analiz tam derleme ile karşılaştırılır |
| D09 | SQLite FTS5 + yönlü ilişki tabloları + isteğe bağlı BLOB vektör | Ayrı vector DB / graph DB kurulmaz; anlamlı minimum ürün |
| D10 | Önce yapısal çözümleme, sonra sınırlı LLM açıklaması | Model tüm repoyu yeniden yazmaz; kanıtsız bağ VERIFIED olamaz |
| D11 | Modelin SQL/INSERT üretimi tüketici tarafında taslak | MCP'de execute_sql veya run_script aracı yok |
| D12 | V1 canlı DB edinimi yok | DDL ve export yeterli başlangıç; eski konuşmadaki DB bilgileri teslimata kopyalanmaz |
| D13 | .env yerel sır girdisi; YAML yalnız referans ve ayar | .env Git'e/pakete/loga/embedding'e girmez. Yönetim SQLite'ı sır deposu değildir |
| D14 | LiteLLM sağlayıcı adaptörü; OpenAI zorunlu değil | Kullanıcı mevcut iç modelleri kullanacak; API uyumluluğu sağlayıcı lisansı/bağımlılığı anlamına gelmez |
| D15 | GLM varsayılan dışı | Verilen yapılandırmada blocked=true. Başarı/erişilebilirlik varsayılmaz |
| D16 | Bildirilmeyen token NULL; her deneme ayrı | Toplamı başarı gösteren hatalı muhasebeyi ve retry maliyetini gizlemeyi önler |
| D17 | Backend auth ve kapsam kontrolü | UI rol seçimi/LLM talimatı/araç annotation'ı yetki kaynağı değildir |
| D18 | Enjeksiyon için katmanlı kontrol ve negatif test | Prompt filtresi tek başına mutlak güvenlik garantisi vermez |
| D19 | UI mevcut ortak referansa dayanır | `sky-data-integrator/docs/UI_REFERANS_EKRANI_STANDARTLARI.md`; ayrıntı 11'de |
| D20 | AI klasörü altında Türkçe belgeler | `AKTIF_GOREV.md` dahil tek anlatım dili; AGENTS.md/JSON/Python alan adları teknik standart biçimde |
| D21 | Hazırlık paketi kaynak kod dağıtımı içermez | Sır yayılımını ve gereksiz kaynak çoğaltmayı azaltır; kaynak envanteri hash/konumla izlenir |
| D22 | MCP uyumluluk tabanı açıkça sabitlenir | Şablon isimleri uyumlu SDK garantisi değildir; 09'da protokol/SDK ayrımı |
| D23 | T01–T16 kesintisiz geliştirme | Kullanıcı tüm planı tek başlangıçla yürütmek istiyor; aktif görev checkpoint olarak tutulur, tekrar görev onayı yoktur |
| D24 | Birincil UI standardı semantic ikon–metin–renk uyumu | AKIŞ global anlam haritası tüm ekranlarda, tüm kayıt görünümlerinde ve temalarda korunur; Sorgula/Enter olağan etkileşim ayrıntısıdır |
| D25 | Gerçek LiteLLM yönetim anahtarı alias: `cortex-management` | Kullanıcının oluşturacağı kısıtlı kurum anahtarıyla bağlantı, smoke ve bütçeli benchmark yapılır; OpenAI zorunlu değildir |

## Önceki Araştırmadan Gelen Önerilerin Durumu

Önceki 12 araştırma dosyası korunur; bu paket son kullanıcı kararlarını somutlaştırır. PostgreSQL, ayrı vektör servisi, geniş ajan ağı veya kurum geneli çok kiracılı dağıtım V1 için gerekli değildir. Araştırma metnindeki olası DB metadata adaptörü mevcut V1'e otomatik eklenmez. Canlı SQL yürütme ve uygulama içinde ekran açtırma/formül kaydetme sonraki ürün aşamasıdır.

Araştırmanın önerdiği bilgi grafiği, Neo4j kurulumu anlamına gelmez. Burada `entity`, `relation`, `evidence` tablolarıyla temsil edilir. Ajan kullanımı ayrı kalıcı sunucular gerektirmez; iş adımı aynı worker'ın farklı sınırlı görev çağrısıdır.

## Güncellik İçin Somut Karar

Bir uygulama sürümü kaynak manifestiyle eşleşmeden bilgi paketi PROD için etkinleştirilemez. Çok repolu yayında her component'in commit'i veya export hash'i tutulur. ODI dosyası yeni değilse sadece backend güncellendi diye yeni ODI bilgisi varmış gibi davranılmaz. Eksik kaynak, beyan edilmiş sınırlı kapsama mı yoksa yayın engeline mi yol açacak, projenin kapsam politikasında yazılır.

Başarısız yeni paket, eski doğrulanmış paketin dosyasını bozmaz. Uygulama sürümü değişmişse eski bilgiye sessizce "güncel" denmez; runtime eşleşmez durumunu bildirir ve güncelliğe bağlı soruları durdurur. Eski paket varsa yalnız işletim geri dönüşü için çevrimdışı tutulur; kullanıcı araçlarından tarihsel sürüm seçilemez.

## Teknik Varsayımlar Ve Kurum Girdileri

Tasarım için kullanıcıdan yeni seçim beklenmiyor. Kodlama sırasında kurumun kimlik sağlayıcısı, ağ CA zinciri, LiteLLM erişim profili, Bitbucket sürümü ve gerçek uygulama dağıtım işaretinin biçimi entegrasyon girdisi olarak alınır. Bunların sahte değerle çalışıyor gösterilmesi yasaktır. `AI/12_DOGRULAMA_PLANI.md` bunları uygulanabilir testlere bağlar.

Doküman dosya adları ASCII Türkçe; içerik ve ekranlar Türkçedir. Teknik tablo/alan/model kimlikleri İngilizce snake_case veya sağlayıcının verdiği alias olarak korunur. Ürünün veri modeli için ortak DB kolon sıralaması ya da tüm tablolara UUID zorunluluğu doğrulanmış bir kurum standardı bulunmadığından böyle bir iddia yapılmaz. Yönetim kimlikleri UUID, türetilmiş bilgi kimlikleri deterministik hash, FTS rowid tamsayı seçimi bu ürüne ait teknik karardır.

## Son Kullanıcı Kararları

| ID | Karar | Sonuç |
|---|---|---|
| D26 | Cortex markası, `cortex` repo adı | GPU ve SKY ayrı runtime: `cortex-gpu`, `cortex-sky` |
| D27 | Yerel geliştirme, remote ve commit beklenmez | Jira anahtarı ve branch adı uydurulmaz; commit/merge/push yok |
| D28 | `cortex-management` ve `cortex-query` ayrı | Derleme ile soru/benchmark kullanımı ve maliyetler ayrılır |
| D29 | `%LOCALAPPDATA%/cortex/.env` | Gerçek secret repo dışı; ajan okumaz, uygulama çözer |
| D30 | Bitbucket token daha sonra | Yerel kaynaklarla devam; uzak erişim NOT_RUN/BLOCKED |
| D31 | Güncel ortak skill'ler | `innova-kurumsal-web` öncelikli; AKIŞ kesin alan ikon eşlemesi korunur; ortak repo değiştirilmez |

Ayrıntı ve öncelik: `17_SON_KARARLAR.md`.

## Yerel uygulama kararları

- FastMCP 4.2.9 ve Python 3.13.17 ile MCP 2025-11-25 Streamable HTTP doğrulandı. Runtime ayrı kilitli bağımlılık listesi ve ayrı süreç kullanır.
- SQLGlot ve Tree-sitter belirli sürümlerde sabitlendi. Statik bağ çözülmediğinde kaynak kapsamı kaydedilir. GPU ODI 11g için 64 MiB sınırında, yalnız kayıtlı yapısal alanları saklayan yol uygulandı.
- Statik Oracle SQL'de şema adı yazılmadığında yalnız PL/SQL başlığında açıkça belirtilen şema derleme bağlamı adayı olarak kullanılır. Kolon bağları yerel DDL envanterinde ve aynı kaynak kapsamında çözülür. Çalışma zamanındaki Oracle oturumu ile synonym çözümü ayrı kanıt gerektirir. [Oracle ad çözümleme kuralları](https://docs.oracle.com/en/database/oracle/oracle-database/19/lnpls/plsql-name-resolution.html)
- Kaynak snapshot'ı worker tarafından hazırlanır. Parser cache yalnız dosya düzeyindeki yapısal çıktıyı saklar. İlişki çözümü, kanıt, FTS ve etkinleştirme kapıları güncel girdilerle yeniden çalışır.
- Yerel release etkinleştirme, onaylanmış aday manifest hash'ini ve eksiksiz kaynak eşlemesini imzalayan Ed25519 makbuzuyla doğrulandı. Geri dönüşte aynı güvenilir uygulama release'inin eşleşmesi aranır.

## TLCSKY-11585 · Aşama 03B

- Uzman atamalarını yönetim SQLite sürümlerine bağla. Kaynak türü ve bilinen nesne türü arttıkça seçici önceliği artar. Aynı öncelikte kesişen etkin profiller kayıt sırasında reddedilir. İş oluşturulduktan sonra profil, talimat ve model sürümünü iş kaydından yükle.
- Derleme aşama durumlarını lease denetimli kalıcı olaylardan sun. Model denemesinin sonucu ve bağımsız incelemeden geçen birim sayısı ayrı ölçümlerdir. Tarihsel sonuç ekranı seçilen işe ait paketi kullanır.
- Bilgi Keşfi bağlantısında görünür nesne ve kenar aynı iş bağlamına bağlı kalır. Kaynak kanıtı nesne veya ilişki kapsamında seçilerek açılır.
- Normal yönetim sürecinin Bitbucket origin kontrolü canlı 03B kabulü için geçerlidir. Önceki UI04 süreç testi 03B kalıcı bağlantı kontrolünün yerine geçmez.

## TLCSKY-11585 · Günlük tek geçiş

- Uzman iddiasının yönü, ilişki türü ve bütün kaynak kanıtları mevcut doğrulanmış ayrıştırıcı veya referans bağıyla eşleşiyorsa aynı bağ için ek model incelemesi yapılmaz. Yapısal bağ ve kaynak kanıtı korunur. Modelin ilişki açıklaması yeni bilgi kaydı olarak yayımlanmaz. İş kuralları, dönüşümler, süreçler ve diğer ilişki iddiaları bağımsız incelemeden geçer. Aynı modüldeki yalnız yapısal bağları içeren sentez grupları atlanır, önceden oluşturulan sentez checkpoint'leri korunur.
- Günlük sentez modüller ve kaynaklar arası bulgulara odaklanır. Yerel uzman bulguları doğrudan bağımsız incelemeye gider. Çapraz kapsam yoksa en fazla bir yararlı yerel sentez grubu seçilir. Mevcut sentez checkpoint'leri aynı kimlikleriyle kullanılır. Bağımsız inceleme bir istekte sekiz iddiaya kadar gruplar ve istek bağlam şartını korur.
- Tamamlanmış günlük tarama sonrasında kullanıcı talebiyle aynı snapshot üzerinde hedefli onarım yapılabilir. Önceki katalog arşivi korunur, yalnız açık uzman birimlerine ve bekleyen incelemelere model çağrısı yapılır. Yeni ve eksik arama vektörleri tamamlanır. ODI fiziksel şema nitelikli adları DDL ile bire bir bağlanır. HTTP ortak yol öneki ve şeması belirsiz JPA adı aday bağ olarak tutulur. Model kapsamı MCP paketinde kaynak bazında açıkça gösterilir.
- ODI onarımında yerel XML kaydıyla ve doğrulanmış native bağla desteklenen doğrudan ayrıştırılmış filtre/dönüşüm ifadeleri kaynak olgusu olarak kaydedilir. Yalnız bütün kanıt penceresi kapsanan birim tamamlanır. Gerçek hedef, kanıt veya çelişki belirsizliği korunur. Önceden model isteği gönderilmiş karma grupların checkpoint kimliği değişmez; tamamen kaynakla kapsanan gruplar tekrar çağrılmaz.
- SKY onarım paketi 2.271.932.416 bayta ulaştığı için yerel bilgi dosyasının manifest üst sınırı 4 GiB olarak güncellendi. Dosya bütünlüğü, proje izolasyonu ve vektör biçimi denetimleri uygulanır. Worker kapanıştan önce kesilirse yazılmış paket ve kalıcı analiz checkpoint'i doğrulanarak model çağrısı yapılmadan arşivlenebilir.
- Kalan açık birimlerde SQL kaynak konumu ve ayrıştırılmış koşul/hesap, Java koşulu ve yöntem gövdesi, ODI ifadesi doğrudan kaynak olgusu olarak kullanılır. Gerçek hedef belirsizliği korunur. Önceki onarım zincirindeki bağımsız incelemeler tekrar çağrılmaz. Hazır paket checkpoint'i son kontrol öncesinde kalıcı yazılır.
- Oracle görüntü tanımının `FORCE`/`EDITIONABLE` niteleyicileri koşul ayrıştırmasında mevcut parser normalizasyonuyla işlenir. Doğrulanmış ODI native `maps_to` kanıtı, ifade metni olarak yeniden yorumlanmaz. Yalnız kanıt odaklı onarım yeni uzman çağrısı üretmeden kaynak olgularını ve bekleyen bağımsız incelemeleri tamamlar.
