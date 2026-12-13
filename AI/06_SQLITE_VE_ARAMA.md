# SQLite Veri Modeli Ve Arama

## İki Farklı Veri Yaşam Döngüsü

`management.sqlite` yönetim kayıtlarını ve iş geçmişini tutar. `knowledge.sqlite` tek projenin tek kaynak snapshot'ından üretilmiş, sonradan değiştirilmeyen bilgi paketidir. Yönetim tabloları bilgi paketine kopyalanmaz. İki dosyayı birbirine ATTACH edip runtime'dan ortak sorgulamak yoktur.

Uygulanabilir şema kaynakları `sozlesmeler/management.sql` ve `sozlesmeler/knowledge.sql` dosyalarıdır. Boş SQLite üzerinde çalıştırılabilen bu DDL, ürün DB migration'ı değildir. STRICT tablolara, JSON doğrulama işlevlerine ve FTS5'e sahip SQLite gerekir. Sürüm sayısı tek başına yeterli değildir; açılışta yetenek kontrolü yapılır. STRICT desteği 3.37.0'dan itibaren bulunur; hedef dağıtıma güvenlik yamalı sürüm sabitlenir. [S1]

## Yönetim Tabloları

| Tablo | Görevi | Önemli Kural |
|---|---|---|
| project | Proje ve görünen adı | Partner component olarak kalır |
| connection_profile | İzinli Git sunucusu ve kimlik türü | secret_ref tutulur; sır değeri dönmez |
| import_receipt | Dosya karantinası ve doğrulama kimliği | İstemci mutlak yol seçemez |
| source_config | Repo/dal/alt dizin ve credential_ref | Gizli değer yok |
| source_snapshot / source_snapshot_item | İşin tam kaynak kümesi | Snapshot başladıktan sonra girdileri değişmez |
| job | İş, lease, fence ve ilerleme | Tek idempotency_key; bilinmeyen total_units NULL |
| task | Ayrıştırma/model/paketleme alt görevi | job içinde task_key tekil |
| job_event | Monoton olay numarası, kısa güvenli mesaj | SSE yeniden oynatma, tam model metni yok |
| model_price_snapshot | Çağrı zamanındaki fiyat varsayımı | Tam sayı nanoUSD/token, kullanıcı ayarı kaynak bilgisi |
| model_call | Her model denemesi | NULL/0 ayrımı, retry zinciri, measured/estimated/missing |
| artifact_cache | Güvenli türetilmiş iş sonucu | Politika/model/parser/dependency fingerprint'e bağlı |
| build_artifact | Paket hash'i ve validasyon durumu | Başarılı job tek artifact üretir |
| deployment_record | Ortamın etkin paket kaydı | project+environment için tek ACTIVATED kayıt |
| audit_event | Kim, hangi işlemi, hangi sonuçla yaptı | Sır, prompt, iş verisi ve gizli akıl yürütme yok |

Yönetimde değiştirilebilir kayıtlarda `created_by`, `created_at`, `updated_by`, `updated_at` ayrı tutulur ve arayüzde dört ayrı alan olarak sunulur. Türetilmiş kaynak nesnesi için sahte kullanıcı audit'i üretilmez. Kaynağın revizyonu ile derlenme zamanı ayrı anlamlardır.

DDL bazı çapraz kuralları uygulama katmanına bırakır. Örneğin job, artifact ve snapshot project_id'lerinin eşitliği; yalnız geçerli durum geçişleri; approved_by için gerçek yayın yetkisi; safe_params_json alanlarında izinli anahtarlar ayrı doğrulanır. JSON alanının geçerli olması güvenli olduğu anlamına gelmez.

## Bilgi Tabloları

| Tablo | Görevi |
|---|---|
| package_metadata | Manifestle eşleşen tek paket/proje/snapshot kimliği |
| visibility_policy | Kapsam etiketi → tümü gerekli yetki kapsamları |
| source_snapshot_item | Kaynak kimliği, sabit revizyon ve component |
| source_file | Göreli dosya, hash, parser sürümü, parse durumu |
| entity | Tablo, kolon, ekran, endpoint, metot, ODI nesnesi gibi kimlik |
| evidence | Temiz alıntı, kaynaktaki konum, hash ve redaksiyon sürümü |
| entity_evidence | Varlık iddiasını destekleyen kanıtlar |
| relation / relation_evidence | Yönlü ilişki, yöntem, doğrulama ve kanıt |
| chunk / chunk_evidence | Aranacak küçük içerik ve kanıtları |
| chunk_fts | chunk metnine bağlı türetilebilir FTS5 indeksi |
| vector_model / chunk_vector | Tek model parmak iziyle üretilen sayısal vektörler |
| coverage | Kaynağın desteklenen, kısmi veya eksik bölümü |

Bir LLM önerisi `derivation_method=LLM` ise doğrudan VERIFIED olamaz. Deterministik doğrulayıcı öneriyi kaynak referanslarıyla çözebilirse yeni kanıtlı relation üretir. Sayısal model güven skoru doğrulama yerine kullanılmaz. VERIFIED, statik kaynaktaki somut iddianın doğrulandığını belirtir; üretim çalışmasının başarılı olduğunu belirtmez.

## Kimlik Ve Konum

Yönetim id'leri UUID biçiminde uygulama tarafından oluşturulur. Entity kimliği `project_id + component_id + source_key + language/namespace + kind + qualified_name + signature + native_key` kanonik bileşiminin SHA-256 değeridir. Native key gerektiğinde göreli dosya yolunu veya ODI sınıf/ID kimliğini içerir; aynı adlı iki rapor dosyası ya da GPU/Partner metodu yanlış birleşmez. İçeriğin her düzenlenmesinde mantıksal nesne kimliği değişmez; taşıma veya rename çözümlenemiyorsa yeni kimlik/eksik bağ açıkça kaydedilir. Kanıt kimliği ise kaynak revizyonu, konum ve temiz alıntı hash'ine bağlıdır. Aynı isimli farklı şema veya source_key nesneleri birleştirilmez.

`chunk.id` SQLite/FTS için yerel tamsayı rowid'dir. Dış kimlik `chunk_key` ve package_id birleşimidir. Farklı paketlerin rowid'leri karşılaştırılamaz. Qualified lookup anahtarında Oracle quoted identifier semantiği korunur; bütün dilleri körlemesine lower/upper yapmak yoktur.

Evidence locator satır aralığı, XML nesne sınıfı+ID, sayfa veya JSON pointer olabilir. Mutlak dosya yolu, keyfi fetch URL'si veya secret yer almaz. XML satır bilgisi yoksa sahte satır numarası verilmez; gerçek nesne seçicisi döner.

## Yetki Birleşimi

Her source_file/entity/evidence/relation/chunk bir visibility_scope taşır. Bu etiketin `required_scopes_json` kümesindeki bütün kapsamlar kullanıcıda olmalıdır. Bir özet üç kanıttan türediyse bu kanıtların gerekli kapsamlarının birleşimi özetin politikasında bulunur. Kaynakların birine erişim olması yeterli değildir.

Arama, ilişki uçları, evidence, sayımlar, cursor ve cache aynı politikayı uygular. Kapsam kontrolü sonuç limiti uygulanmadan yapılır; aksi halde yetkisiz sonuçlar ilk N'i doldurup yetkili sonuçları saklayabilir. Sunucu sorguları parametreli ve sabittir. Bilinmeyen policy etiketi reddedilir.

Ortak FTS indeksinde BM25 genel korpus istatistiklerini kullanır. Bu nedenle numeric skorlar istemciye verilmez ve V1, yetkisiz kaydın dönmemesini garanti eden erişim kapısıyla sınırlandırılır; istatistiksel yan kanal yokluğu ileri sürülmez. Güçlü gizlilik ayrımı gereken iş birimi/kaynak grupları için ayrı kapsam korpusu/paketi kabul kapısıdır. Ayrı GPU/SKY runtime'ı projeler arası ayrımı fiziksel olarak sağlar.

## Arama Sırası

1. Kimliği, project_id'yi, etkin package_id'yi ve yetki kapsamlarını doğrula.
2. Tam qualified_name/id için exact lookup dene. Belirsiz kısa isimde adayları ayrı döndür.
3. Sınırlandırılmış kullanıcı metnini literal FTS terimlerine çevir. Serbest FTS operatörü/SQL verme.
4. Açık ve sağlıklıysa aynı embedding modelinden query vektörü al; izinli chunk'ları aynı model/boyutla cosine sırala.
5. Exact sonucu sabit öncelikle koru; FTS ve vektör sıralamalarını Reciprocal Rank Fusion ile birleştir. Başlangıç k=60 bir ayardır, ölçülmüş optimum değildir.
6. Varsayılan 10 sonucu döndür; search_catalog limit üst sınırı 30. Kaynak parçalarını ayrı get_evidence çağrısıyla getir. Dönen bağlam metni araç sözleşmesindeki byte/karakter sınırlarına uyar.
7. İlişkilerde varsayılan tek hop, azami üç hop; cycle visited set, kenar ve süre sınırı uygula. Kesilirse truncated=true ve nedeni döner.

FTS için SQL binding yapmak tek başına FTS operatörü enjeksiyonunu önlemez; uygulama literal terim derleyicisi de gerekir. Çok uzun sorgu ve patlayıcı ilişki genişlemesi reddedilir. Kesinti/eksik kapsam koşulunda model cevabı "bilgi bulunamadı" ile "etki yok" ayrımını korur.

## Vektör Seçimi

V1 ayrıca SQLite vektör eklentisi yüklemez. Normalize float32 little-endian BLOB'lar model kimliğiyle saklanır. Arama, yetkili chunk listesinden bloklar halinde okunan vektörlerde cosine/dot hesabıyla yapılır. Her vektörün byte uzunluğu, boyutu, sonlu olması ve normu paketleme kapısında doğrulanır. Sıfır vektör reddedilir.

BGE-M3 model kartı dense/sparse/multi-vector yeteneklerinden söz eder; OpenAI uyumlu `/embeddings` endpoint'inin hepsini döndürdüğü varsayılmaz. V1 yalnız doğrulanmış dense çıktıyı kullanır. İç endpoint'in dimension ve tokenizer davranışı gerçek smoke test kapısıdır. [S2]

## Paket Kapatma Ve Salt Okuma

Derleyici boş DB'yi tam güncel varlık kümesinden kurar. FTS external-content indeksi `rebuild` ile oluşturulur ve `integrity-check` rank=1 ile chunk tablosuna karşı doğrulanır. Bu eşleşmeyi SQLite uygulama sahibine bırakır; elle güncelleme unutulursa içerik ve indeks ayrışabilir. [S3]

Paket mühürlemeden önce FK, quick_check, şema allowlist, kanıt bütünlüğü, visibility birleşimi, vektör ve secret kontrolleri yapılır. WAL yan dosyaları taşınmaz; kapalı, checkpoint edilmiş DELETE modundaki knowledge dosyası hash'lenir. `mode=ro&immutable=1` yalnız değişmez, yeni sürümde üzerine yazılmayan paket dosyası için kullanılır. SQLite immutable modunda değişiklik algılama ve kilitlemeyi atladığı için canlı dosyayı yerinde değiştirmek güvenli değildir. [S4]

`management.sqlite` WAL'ı yalnız aynı host'ta kullanır. Yedek alınırken aktif dosyayı gelişigüzel kopyalamak yerine tutarlı SQLite backup API veya kontrollü kapanış kullanılır. Paket geçmişi yönetimde tutulabilse de runtime SQL tabloları current-only'dir; tombstone/soft-delete geçmişi aktif knowledge içine girmez.

## Kaynaklar

- [S1: SQLite STRICT](https://www.sqlite.org/stricttables.html).
- [S2: BAAI BGE-M3](https://huggingface.co/BAAI/bge-m3).
- [S3: SQLite FTS5](https://www.sqlite.org/fts5.html).
- [S4: SQLite URI / immutable](https://www.sqlite.org/uri.html).
- [Parametreli sqlite3 Kullanımı](https://docs.python.org/3/library/sqlite3.html).
## Aşama 05 · Bağlamsal arama

13.12.2026 · TLCSKY-11585 · Başlangıç 1f490cb.

| Yaklaşım | Girdi ve yarar | Gereksinim ve Cortex kararı |
| --- | --- | --- |
| Anthropic Contextual Retrieval, 2024 | Parçaya belge bağlamı ekler. Açıklama dense ve BM25 aramasında kullanılır. | Kaynak kimliği, nesne hiyerarşisi ve doğrulanmış ilişkinin deterministik açıklaması indeks bağlamı olarak planlandı. Parça başına üretim çağrısı kapsam dışı. [Anthropic Contextual Retrieval](https://www.anthropic.com/research/contextual-retrieval) |
| Microsoft GraphRAG, resmî indeks belgeleri | Metinden varlık, ilişki ve iddia çıkarır. Topluluk özetleri geniş sorulara bağlam verir. | Cortex mevcut kanıtlı SQLite ilişkileriyle sınırlı graph genişlemesini değerlendirir. Topluluk özetleri ve haricî vektör deposu kapsam dışı. [GraphRAG Indexing](https://microsoft.github.io/graphrag/index/overview/) |
| RAPTOR, arXiv 2401.18059 | İçeriği kümeleyip farklı soyutlama düzeylerinde özetler. | Birden çok embedding ve özet üretimi gerektirir. Mevcut Oracle, Java, TypeScript, ODI ve belge hiyerarşilerinin yapısal bağları yeterli başlangıç. [RAPTOR](https://arxiv.org/abs/2401.18059) |
| BGE-M3, arXiv 2402.03216 | Dense, sparse ve multi-vector erişimi model düzeyinde destekler. | Bu yetenekler Embedding-IT alias'ına taşınmış sayılmaz. Mevcut doğrulanmış çıktı tek normalize edilebilir 1.024 boyutlu dense vektör. Gerçek alt model ve revision bilinmiyor. [BGE-M3](https://arxiv.org/abs/2402.03216) |
| Late Chunking, arXiv 2409.04701 | Uzun metnin token temsillerini birlikte hesaplayıp pooling'i parçaya göre yapar. | Token temsillerine ve model içi pooling'e erişim gerekir. Onaylı kurum geçidi parça başına vektör döndürüyor. [Late Chunking](https://arxiv.org/abs/2409.04701) |
| Reciprocal Rank Fusion, SIGIR 2009 | Farklı puan uzaylarının sıralarını birleştirir. | Mevcut lexical ve dense RRF, karşılaştırma tabanıdır. Exact isim önceliği korunur, graph yalnız sabit testte faydası ve kanıt eşliği doğrulanırsa birleşime katılır. [RRF](https://cormack.uwaterloo.ca/cormack/cormacksigir09-rrf.pdf) |

Mevcut SQLite paketi kaynak kanıtını `evidence` içinde tutuyor. Derleyici nesne başına bir tanım parçası üretiyor. FTS5 şemasında `context_prefix` hazır, yapısal tanım üreticisi bu alanı doldurmuyor. Vektörleyici başlık ve metni birleştiriyor, ölçülü transport seçildiğinde metin byte sınırında kesiliyor. Runtime boyut, fingerprint ve ön işleme sürümü uyumuyla ACL filtreli dense tarama ve FTS sonuçlarını RRF ile sıralıyor. Graph sorgusu ayrı araçta çalışıyor. Bu davranış mevcut kabul tabanıdır.

Korpus 24 pozitif ve dört negatif sorguyla donduruldu. Kapsam eski GPU/SKY yapısal paketleri, 04A.1 Oracle ve 04B GPU ODI 11g paketlerinden oluşuyor. 24 pozitif sonucun kaynak kanıtı gözden geçirildi. Exact ilk sonuç 8/8, Recall@5 ve MRR@10 0,3333, yerel p95 24,281 ms, kritik negatif sonuç sıfır. Bu yapısal paketlerde vektör dizini bulunmadığı için 27 hybrid denemesi uyumlu lexical fallback verdi. Ölçümde gerçek embedding çağrısı sıfır. Gerçek kalite ve kontrollü vektör kıyası ayrı kapılardır.

Kabulde exact ve mevcut doğru kanıtlar korunur. Genel Recall@5 ve MRR@10 düşmez. Doğal dil ve çapraz ilişki kümesinde en az bir yeni doğru ilk beş sonuç gerekir. Yetkisiz veya yabancı scope sonucu sıfır, kanıt eşliği zorunludur. Yerel dondurma dosyası %LOCALAPPDATA%/cortex/kanit/05-contextual-20261213/benchmark-korpus-v1.json, SHA-256 1feda75de86268aa82206908cf0bcf039ad17b9481248f31b1e03d7781d73814. e01-baseline.json ölçüm özeti SHA-256 8c9e7e0b9d3acecbaf11ddcc4a1e3b52c3bc25deaee5a0d566372ab50e199c5c.
