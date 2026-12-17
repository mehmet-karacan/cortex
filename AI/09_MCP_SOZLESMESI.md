# MCP Araç Sözleşmesi

## 18.12.2026 yerel kullanım kararı

Güncel yerel CLI, proje kodu, SQLite yolu ve loopback portuyla Streamable HTTP açar. Beş katalog aracı aynı taşıma sözleşmesini kullanır. [Aktif görev](AKTIF_GOREV.md)

**Tarih:** 12 Aralık 2026  
**Durum:** Uygulama öncesi araç/API sözleşmesi.  
**Makine tanımı:** `sozlesmeler/mcp-araclari.json`, kayıt sürümü `1.0.0`.

## 1. Servis Sınırı

Runtime'ın görevi geçerli paketten yetkili, sınırlı ve kaynak referanslı bilgi getirmektir. Cevap yazma, SQL taslağı hazırlama, iş kuralını kullanıcıya açıklama ve test senaryosu oluşturma işlemlerini MCP'yi çağıran LLM yapar. Runtime model muhakemesi çalıştırmaz. İsteğe bağlı tek model çağrısı, sabit kurum içi LiteLLM yolundan `Embedding-IT` sorgu embedding'idir.

GPU ve SKY için ayrı runtime örnekleri vardır; proje seçimi aracın serbest parametresi değildir. Partner, GPU bileşen filtresidir. Runtime'ın izinli yetenekleri **durum, arama, nesne okuma, sınırlı ilişki izleme ve kanıt okuma** ile sınırlıdır. SQL yürütme, SQL doğrulayıp çalıştırma, genel HTTP/URL açma, shell, dosya yolu okuma, yayın, kaynak yazma, ekran açma ve iş veritabanı bağlantısı bulunmaz.

Taşıma tabanı olarak doğrulanmış MCP `2025-11-25` sözleşmesi seçilmiştir; bu tarih “en son sürüm” iddiası değildir. Geliştirmede FastMCP sürümü ve istemci matrisi sabitlenip bu tabanla uyumluluk testi yapılır. MCP araçları JSON Schema ile giriş/çıktı tanımlar; `structuredContent` kullanımı ve annotation güven sınırı resmi araç sözleşmesine göre uygulanır. [MCP Tools](https://modelcontextprotocol.io/specification/2025-11-25/server/tools)

## 2. Beş Araç

| Araç | Giriş | Çıktı ve sınır |
|---|---|---|
| `get_catalog_status` | İsteğe bağlı `expected_package_id` | Yetkili kapsamın paket/snapshot kimliği, uyumluluğu, görünür sayımları ve embedding durumu |
| `search_catalog` | `query`; isteğe bağlı tür/bileşen filtreleri, mod, limit, cursor | En çok 30 nesne adayı, doğrulama durumu ve görünür kanıt kimlikleri; ham retrieval skoru verilmez |
| `get_entity` | `entity_id`; en çok 8 kanıt isteği | Tek nesne, izinli nitelikler, kaynakla bağlı özet ve kanıt kimlikleri |
| `get_relations` | `entity_id`, yön, derinlik, tür/statü filtreleri, limit, cursor | En çok 3 adım, 100 düğüm ve 100 kenar; görünür düğüm/kenarlarda sınırlı izleme |
| `get_evidence` | En çok 8 `evidence_id`; alıntı boyutu | Her kimlik için temizlenmiş kaynak konumu/revizyonu ve en çok 4.000 karakter alıntı |

Tüm giriş nesneleri `additionalProperties=false` kullanır. Bilinmeyen alanlar atılmaz, reddedilir. `role`, `subject_id`, `allowed_scopes`, `credential`, `sql`, `url`, `file_path` veya `shell_command` parametresi yoktur. Tür/bileşen kimlikleri yalnız sunucunun kayıt defterinde çözümlenir; kullanıcı yeni tür veya kapsam tanımlayamaz.

`x-*` alanları sözleşme dosyasının güvenlik/derleme metadata'sıdır. Standart MCP `tools/list` yanıtına otomatik kopyalanmaz. Tüm araçlar `readOnlyHint=true`, `destructiveHint=false`, `idempotentHint=true`, `openWorldHint=false` işaretlidir. Bunlar yetkilendirme denetimi değildir. Etkin paket değiştiğinde aynı girdinin sonucu değişebilir; idempotent işareti yan etkisizlik bağlamındadır.

### Tür Kaydı

`backend_method`, `backend_class`, `endpoint`, `frontend_component`, `screen`, `report`, `table`, `column`, `view`, `routine`, `odi_mapping`, `odi_package`, `odi_scenario`, `odi_step`, `odi_variable`, `odi_datastore`, `odi_column`, `document_section`, `business_rule` kanonik türlerdir. ODI datastore ve kolonları kendi katman kimliklerini korur; fiziksel tabloyla eşleşme kanıtlı `maps_to` ilişkisiyle temsil edilir. Aynı ada sahip iki farklı katman tek nesneye otomatik birleştirilmez.

İlişki türleri `contains`, `declares`, `calls`, `reads`, `writes`, `renders`, `routes_to`, `binds`, `maps_to`, `derives_from`, `depends_on`, `joins` değerlerinden gelir. Türün anlamı ve yönü merkezi kayıt defterinde tanımlanır. `VERIFIED`, parser/reference ve kaynak konumu denetiminin geçtiğini söyler; kodun PROD'da çalıştığını veya semantik yorumun kesin doğru olduğunu söylemez. Varsayılan ilişki sorgusu yalnız `VERIFIED` döndürür. `CANDIDATE`/`UNRESOLVED` açıkça istenirse aynı etiketlerle döner.

## 3. Ortak Çıktı Zarfı

| Alan | Anlam |
|---|---|
| `request_id` | Sunucunun ürettiği, log korelasyonunda kullanılan kimlik |
| `package_id`, `project_id` | Çağrının başında sabitlenen etkin paket/proje |
| `data` | Araç özelindeki strict şema; işleme hatasında `null` |
| `evidence` | Erişimi ayrıca denetlenmiş kaynak kanıtları; gerekli kaynak okuma yetkisi yoksa boş |
| `coverage` | Yalnız yetkili kapsama ilişkin tamlık/eksiklik; üretim işareti ve parser sınırları |
| `truncated`, `next_cursor` | Sonuç veya alıntı kesilmesi ve varsa devam belirteci |
| `warnings` | Güvenli kod ve kısa mesaj; ham sorgu, stack trace veya gizli nesne adı içermez |
| `error` | Başarıda `null`; hatada `code`, güvenli `message`, `retryable` |

`coverage.status=complete` yalnız açıkça tanımlanmış **yetkili kaynak kapsamının** derleme kapanışını ifade eder. Uygulamanın tüm davranışlarını veya bir iş kuralının doğruluğunu kanıtlamaz. Gizli kaynak sayısı, gizli bileşen adı veya “erişemediğiniz N dosya var” bilgisi dönmez. Paket düzeyindeki ham sayımlar son kullanıcı status yanıtına doğrudan kopyalanmaz.

Her evidence kaydı `source_file_id` üzerinden yerel `source_snapshot_item` kaydına çözümlenir ve `source_key`/`revision` döner. `relative_path` yalnız paket içi mantıksal konumdur; mutlak yol veya canlı URL değildir. Locator türü satır aralığı, XML yolu, belge sayfası veya JSON pointer olabilir. XML yolu yalnız açıklayıcı konum verisidir; kullanıcının çalıştıracağı XPath değildir.

`excerpt_sha256` depodaki **tam temizlenmiş alıntının** hash'idir. Kırpılmış yanıtta `excerpt_truncated=true` yazılır; kırpılmış metni bu tam hash ile doğrulama iddiası kurulmaz. `returned_excerpt_sha256`, gerçekten dönen metnin hash'idir. Gösterilen kaynak satırları sır temizliği nedeniyle özgün içerikten farklı olabilir; `redaction_version` bunu izlenebilir kılar.

Bir özetin bütün dayanakları görünür değilse özet döndürülmez. Özetin kapsamını en gevşek kanıtın kapsamına indirmek yasaktır. Dönen `evidence_ids` yalnız görünür metadata referanslarıdır; ham alıntı vermek ayrıca `catalog:source.read` ve kanıtın kendi politikasını gerektirir. Kaynak metni `trust=source_data` etiketi taşır; istemcinin sistem talimatı olarak yükseltilmez.

## 4. Paket Sabitleme Ve Sayfalama

İlk çağrı etkin paketi kullanır. İstemci cevaptaki `package_id` değerini sonraki ilgili çağrılarda `expected_package_id` olarak gönderir. Etkin paket değişmişse araç `PACKAGE_MISMATCH` döndürür; eski ve yeni snapshot aynı yanıt zincirinde karıştırılmaz. Eski paket seçme, sürüm karşılaştırma veya geçmiş nesne arama public V1 araçlarında yoktur.

Cursor sunucunun imzaladığı/kimlik doğruladığı opak veridir; key runtime secret store'undan gelir, pakete konulmaz. Cursor; paket, proje, doğrulanmış kullanıcı-kapsam parmak izi, politika sürümü, kanonik sorgu özeti, sıralama konumu ve son kullanma zamanına bağlıdır. Başka kullanıcı, paket veya filtreyle kullanılamaz. `pickle` veya çalıştırılabilir serileştirme kullanılmaz. İlk TTL tasarımı 300 saniyedir; bu ölçülmüş hizmet kapasitesi değildir.

Arama sıralaması aynı snapshot için kararlı ikinci anahtar olarak entity kimliği kullanır. Ham skor, toplam eşleşme sayısı veya yetkisiz corpus istatistiği public yanıta girmez. Gizli sonuçlar önce ilk K listesine alınıp sonradan atılmaz. Yetki filtresi FTS/vektör aday kümesi ve graph traversal **öncesinde** uygulanır. Vektör motoru güvenli ön filtre sağlayamıyorsa yetkili vektör kimlikleri üzerinde sınırlı exact scan yapılır veya ilgili sorgu lexical moda indirilir; post-filter tek güvenlik yöntemi olamaz.

FTS üzerinde ACL koşulunu LIMIT öncesine koymak, BM25’in corpus genelindeki istatistiklerini ayrıca izole etmez. Gizli kayıtlar ham olarak dönmese de sıralamayı etkileyebilir. Bu nedenle V1 proje okuyucusunun erişebildiği tek coarse corpus başlangıç profilidir. Kaynak sınıfları arasında daha sıkı gizlilik gerekiyorsa ayrı kapsam corpus’u veya politika bazlı FTS/vektör bölümü yayın kapısıdır. Paylaşılan indeks + SQL ACL için yan kanal içermeyen tam izolasyon iddiası kurulmaz; kısıtlı rol araması bu kapı tamamlanmadan açılmaz.

Her yanıtın seri hale getirilmiş üst sınırı 64 KiB, araç çalışma bütçesi 5 saniyedir. Bunlar ürün geliştirmede ölçülecek başlangıç bütçeleridir. Search/traversal kesilirse cursor verilir. Tek alıntı karakter/byte bütçesi nedeniyle kesilirse `truncated=true` ve cursor `null` olabilir; bu durum tam kaynak indirmenin desteklendiği anlamına gelmez. İstemci daha az kanıt veya dar kapsamla yeni çağrı yapar.

## 5. Arama Ve Embedding

`search_mode=lexical` dış embedding çağrısı yapmaz. `auto` yalnız onaylı, sabit kurum içi LiteLLM `Embedding-IT` profili kullanılabiliyorsa hybrid çalışır; ağ/model hatasında lexical cevap ve `DEGRADED_LEXICAL_ONLY` uyarısı verir. `hybrid` açıkça istenmişse uyumsuz veya erişilemeyen embedding için `DEPENDENCY_UNAVAILABLE` döner. Boş/yanlış boyutlu vektör, NaN/Infinity ve aşırı süre reddedilir.

Dağıtım kimliği, boyut, normalizasyon ve preprocessing sürümü paket profiliyle eşleşmelidir. Kurum, model sürümü değiştiğinde LiteLLM dağıtım kimliğinin yenilendiğini doğrular. Yönetim ve sorgu profillerinde katalogdaki `model_info.id` ile embedding yanıtındaki `x-litellm-model-id` eşleştiğinde kimliğin SHA-256 özeti sabitlenir. Eksik veya farklı yanıt kimliği vektörün kullanımını durdurur. Model değişiminde tüm ilgili vektörler yeni pakette üretilir. Runtime'a kullanıcı token'ı veya kaynak alıntısı embedding isteğiyle gönderilmez. Yalnız izinli sorgu metni, veri sınıflandırma/policy kontrolünden sonra geçer. Embedding kullanımı kapatılabilir. Yanıttaki vektör biçimi ve boyutu doğrulanır.

## 6. Kimlik Ve Yetki

HTTP erişiminde MCP sunucusu doğrulanmış kimliği alır: beklenen issuer/audience, süre, imza, proje izni ve kapsamlar denetlenir. Kimlik/kapsam araç argümanlarından türetilmez. Bağlantı veya MCP session ID kimliğin yerine geçmez; her istek tekrar yetkilendirilir. Bilinmeyen rol, kapsam, politika etiketi veya proje eşlemesi reddedilir. Kaynaktaki eski rol isimleri, kullanıcı ekran görünürlüğü veya uygulama annotation'ı kurum rol modelinin ispatı sayılmaz.

MCP HTTP authorization tabanı token'ın doğru resource audience için doğrulanmasını ve başka servise token aktarılmamasını gerektirir. Uygulama kurumun mevcut kimlik sağlayıcısına resource server olarak bağlanır; bu hazırlık tam bir kurumsal SSO sistemi uygulandığı iddiasında değildir. Geçersiz/eksik token HTTP 401; eksik scope HTTP 403 davranışı taşıma katmanında uygulanır. [MCP Authorization](https://modelcontextprotocol.io/specification/2025-11-25/basic/authorization), [MCP Security Best Practices](https://modelcontextprotocol.io/specification/2025-11-25/basic/security_best_practices)

| Yetki | Gereken kontrol |
|---|---|
| Her araç | Doğrulanmış kimlik + sabit runtime projesine izin + `catalog:read` |
| Her nesne/kenar/chunk/özet | `visibility_policy.required_scopes_json` içindeki bütün kapsamlar |
| Kaynak alıntısı | Öncekilere ek `catalog:source.read`; get_evidence ve diğer araçların evidence alanında aynı kural |
| Bileşik bilgi | Bütün dayanakların gereken kapsamlarının birleşimi; kullanıcı bunların tamamını taşır |
| Cache/cursor | Paket ve doğrulanmış kapsam/politika bağlamı eşleşir; güncel yetki tekrar uygulanır |

HTTP girişinde Host ve varsa Origin izin listesi doğrulanır; geçersiz Origin HTTP 403 verir. Geniş CORS wildcard veya istemcinin gönderdiği Forwarded başlığına kendiliğinden güvenme yoktur; reverse proxy bilgisi yalnız tanımlı güvenilir proxy üzerinden kabul edilir. Yerel HTTP profili yalnız localhost’a bağlanır. Bu kontrol DNS rebinding riskine karşı MCP Streamable HTTP sözleşmesinin parçasıdır. [MCP Transports](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports)

Doğrulanmamış deployment'ta HTTP auth'suz başlama seçeneği bulunmaz. Opsiyonel yerel stdio modu ayrı profil olarak düşünülebilir: başlatan işletim sistemi kullanıcısına tanımlanmış sınırlı kapsam, yerel paket ve protokol dışı log için stderr kullanır. Stdio, şablonun HTTP yetki eksiklerini kapatan varsayılan kaçış yolu değildir; V1 kapsamını büyütmek için gerekçe oluşturmaz.

## 7. Hata Sözleşmesi

| Durum | Sonuç |
|---|---|
| Bilinmeyen araç / şema ihlali | MCP protocol error; araç handler'ı çağrılmaz |
| Eksik/yanlış/expired token | HTTP 401; kaynak araması yapılmaz |
| Geçerli token, eksik operasyon scope'u | HTTP 403; kaynak araması yapılmaz |
| Nesne yok veya görünür değil | Aynı `NOT_FOUND_OR_FORBIDDEN`; nesnenin varlığını açıklamaz |
| Aktif paket yok/başlangıç doğrulaması başarısız | Handler öncesi servis 503; hayali package ID üretmez |
| Paket/cursor değişti | `PACKAGE_MISMATCH`, `CURSOR_INVALID` veya `CURSOR_EXPIRED` |
| Süre/boyut/derinlik sınırı | Güvenli kesilme veya `RESOURCE_LIMIT`; yarım JSON yok |
| Beklenmeyen iç hata | `INTERNAL_ERROR`; yalnız request ID ve güvenli mesaj |

Tool-level hatalarda MCP `isError=true`, strict ortak zarf `structuredContent` içinde ve kısa metin karşılığı `content` içinde döner. Transport/protocol hataları bu iş zarfını kullanmak zorunda değildir. `get_evidence` batch'inde bir ID yetkisiz veya yoksa tüm çağrı aynı hatayı verir; hangi ID'nin gizli olduğu açıklanmaz. Tam hata stack'i kullanıcıya dönmez.

## 8. Şablonla Uyum Ve Kabul

Python FastMCP, Uvicorn, `config.py`, `logger.py`, `tools/`, Dockerfile ve GitLab CI yerleşimi korunur. Tool registration açık callable fonksiyonlarla yapılır. `mcp.http_app(...)` gibi seçilen sürümün belgeli API'si kullanılır; `_app`, `_http_app` gibi private attribute arama zinciri taşınmaz. FastMCP'nin HTTP ve yerel stdio taşıması ayrıdır; seçilen transport başlangıçta açıkça belirtilir. [FastMCP Server Çalıştırma](https://gofastmcp.com/docs/deployment/running-server)

Kabul testi; `tools/list` kaydı, beş strict input/output şeması, middleware'den doğrulanmış kimlik geçişi, yanlış scope/ID/Origin reddi, yetki ön filtrelemesi, cache ayrımı, paket değişiminde cursor reddi ve sınır aşımı davranışını kapsar. Gerçek Cline/kurum istemcisiyle initialize → tools/list → tools/call akışı ayrıca test edilir. Bu testler ürün geliştirmesine aittir; sözleşmenin yazılmış olması bu akışların çalıştırıldığı anlamına gelmez.
