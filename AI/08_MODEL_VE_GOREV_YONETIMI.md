# Model Ve Görev Yönetimi

## 18.12.2026 yerel kullanım kararı

Günlük tarama kayıtlı model atamalarını, checkpoint'leri ve kullanım ölçümünü kullanır. Aşağıdaki bütçe ve rezervasyon akışı tarihsel işlere aittir. [Aktif görev](AKTIF_GOREV.md)

## Aşama 03 model yapılandırması

LiteLLM kataloğu, operatör isteğiyle geçidin liste ve izinli model bilgi uçlarından yenilenir. Model ayrıntıları güvenli alanlarla sınırlıdır. Sağlayıcı alias'ı korunur. Listeleme, metadata ve küçük sentetik çağrı ayrı durumlardır. Fiyat bilgisi yoksa çağrı yapılabilir ve tutar bilinmiyor olarak saklanır. Rol ayarı ve model profili kuyruğa girişte sabitlenir. Yeni işler bağlam, çıktı, aktarım, süre, eşzamanlılık ve sonlu yeniden deneme sınırlarıyla çalışır. Eski işlerin onaylı parasal sınırı ve istek sayısı tarihsel politika kaydında uygulanmaya devam eder.

## Aşama 03B uzman seçimi ve ilerleme

Yönetim SQLite dosyası Oracle, Uygulama, ODI ve Belge başlangıç profillerini sürümlü kayıtlara taşır. Ajanlar ve Görevler ekranında yetkili kullanıcı profilin adını, açıklamasını, bilinen teknoloji, kaynak ve nesne seçicilerini, model ve eforunu, talimat bağını ve etkinliğini yönetir. İki koşullu profil tek koşullu profilden, tek koşullu profil teknoloji varsayılanından önce gelir. Aynı öncelikte kesişen etkin seçiciler kaydedilemez. Eşleşme yoksa genel uzman devreye girer.

Yeni derleme profil sürümünü, model yeteneklerini ve talimat sürümü referanslarını iş oluşturulurken saklar. Devam sırasında bunları kayıtlı işten yükler. Talimat değişiklikleri yeni işin çağrı parmak izine girer. Başlangıç metinleri değişmez sürüm 0 olarak kullanılır. Talimat denemesi seçilen kaydedilmiş sürüm ve varsa profil modeliyle tek sentetik çağrı yapar. Deneme kaydı sonuca, kullanıma ve model ile efor bilgisine yer verir.

Worker sekiz aşamanın geçişlerini lease denetimi altında BUILD_PHASE olaylarıyla kaydeder. GET ve SSE aynı kayıtları kullanır. Geçmişte aşama kanıtı olmayan alanlar bilinmiyor gösterilir. Uzman başına planlı birim sayısı tam plan üzerinden hesaplanır. Doğrulaması tamamlanan birimler ve başarılı çağrı sayısı ayrı ölçümlerdir.

## 1. V1 Çalıştırma Kararı

Yönetim API'si kısa HTTP işlemleriyle kaynak config'i, snapshot, iş oluşturma, durum, iptal ve paket inceleme sunar. Uzun derleme işi SQLite'ta kalıcı `job`/`task` kayıtları ve ayrı **tek worker süreci** üzerinden yürür. UI React/TypeScript'tir; ilerleme SSE ile, gerekli durumda durum endpoint'iyle takip edilir. Redis/Celery/dağıtık kuyruk eklenmez.

FastAPI `BackgroundTasks`, yanıt sonrasındaki süreç içi işlere yöneliktir. Bu tasarımda yeniden başlatma, checkpoint ve uzun görev dayanıklılığı worker/SQLite protokolüyle sağlanır. Uygulama HTTP sürecinin belleğindeki bir coroutine işin kalıcı kaydı kabul edilmez. [FastAPI Background Tasks](https://fastapi.tiangolo.com/tutorial/background-tasks/)

Model kullanımı derleme/zenginleştirme katmanındadır. Salt okunur MCP runtime'ında LLM muhakemesi yoktur. Opsiyonel query embedding'i ayrı, açıkça etkinleştirilmiş profil ile sınırlıdır. OpenAI sağlayıcısı, OpenAI API anahtarı veya OpenAI SDK'sı zorunlu değildir; kurumun LiteLLM ağ geçidine standart HTTP adapter'ı yeterlidir.

## 2. Kurum Config'inden Gelen Model Envanteri

Aşağıdaki alias, limit ve fiyatlar kullanıcının sağladığı kurum config'inin beyanıdır. Bu hazırlıkta gerçek servis çağrısı yapılmadı; erişim, kalite, hız, bağlam sınırı, cache davranışı ve fiyatlandırma uygulaması test edilmedi. Fiyatları güncel dış sağlayıcı tarifesi gibi sunmayın.

| Alias | Rol | Girdi USD/1M | Çıktı USD/1M | Cache girdi USD/1M | Beyan edilen limit | V1 durumu |
|---|---|---:|---:|---:|---|---|
| `deepseek-ai/DeepSeek-V4.1-Flash-IT` | Varsayılan zenginleştirme adayı | 0,30 | 1,20 | 0,30 | 1.048.576 bağlam | Yetki/özellik smoke testi sonrası etkin |
| `Qwen3.8-27B-IT` | Karşılaştırma ve açık fallback adayı | 0,425 | 3,10 | 0,425 | 262.144 bağlam | Aynı fixture'larla kalite/maliyet karşılaştırması sonrası |
| `GLM-5.3-Flash-IT` | Config'de görülen seçenek | 0,15 | 0,50 | 0,03 | Doğrulanmış limit yok | `blocked=true`; default/fallback listesinden dışarıda |
| `Embedding-IT` | BGE-M3 embedding profili | 0,01 | 0 | 0,01 | 8.192 giriş tokenı | Gerçek boyut ve çıktı biçimi ölçülecek; beklenen 1.024 |

Alias adı veya beyan edilen büyük context penceresi, her isteğin o boyuta gönderilebileceği anlamına gelmez. Etkin context limiti `min(beyan, doğrulanmış gateway limiti, görev limiti)` olur. Çıktı üst sınırı ayrıca doğrulanır. Modelin behind-alias deployment'ı değişirse `deployment_fingerprint` değişir ve ilgili cache geçersizleşir.

`blocked=true` olan model otomatik retry, fallback veya deneme çağrısına alınmaz. Profil değişikliği yetkili ayar değişikliği olarak audit'e yazılır. Model alias'ının yayıncıya doğrudan giden bir API adı olduğu varsayılmaz; bütün çağrılar onaylı kurum gateway profilinden yapılır. Anahtar/host/IP değeri belge, browser, SSE, manifest veya runtime paketinde yer almaz.

### 2.1 Gerçek Kurum LiteLLM Bağlantısı

Yönetim/derleyici için LiteLLM key alias: `cortex-management`. Bu ad bir API anahtarı veya model adı değil, yönetim ekranındaki anahtar etiketidir. Kurum gateway'inde yalnız `deepseek-ai/DeepSeek-V4.1-Flash-IT`, `Qwen3.8-27B-IT` ve `Embedding-IT` yetkileri verilir. GLM kapalı kalır. Anahtarın süre, harcama ve hız sınırları kurum politikasına göre tanımlanır; Kullanıcı anahtarları hazırladığını belirtmiştir; çalıştıkları doğrulanmış sayılmaz. Gateway URL'si (model backend URL'si değil), key ve izinli HTTPS origin yalnız repo dışındaki `%LOCALAPPDATA%/cortex/.env` veya kurum secret store'dan okunur. API key chat, görev dosyası, shell argümanı, log, Git veya knowledge.sqlite içine yazılmaz. PROD runtime bu yönetim anahtarını kullanmaz; ileride izinli query embedding gerekirse ayrı kısıtlı anahtar düşünülür.

Codex, geçerli yapılandırma ve kullanıcı tarafından oluşturulan anahtar sağlandığında üç alias için mevcut küçük sentetik smoke betiğini T11'de yeniden onay istemeden çalıştırır; sonraki benchmark ve gerçek kaynak derlemesi yalnız onaylı veri kapsamı, konfigüre edilmiş maliyet/token sınırları ve kaynak temizliği ile yürütülür. Bütçe yoksa ücretli geniş tarama başlatılmaz; ilgili iş bloke kaydedilir ve bağımsız işler tamamlanır. Başarılı bağlantı kalite kabulü değildir. Ağ/anahtar yoksa sonuç NOT_RUN, reddedilen çağrı FAIL olarak raporlanır.

## 3. Görev Türü Ve Model Seçimi

| Görev | Model ihtiyacı | Karar |
|---|---|---|
| Dosya envanteri, AST/XML extraction, ID/parent/SQL scope çözümü | Yok | Deterministik parser görevleri |
| Kaynak kesitinin kısa Türkçe açıklaması ve iş terimleri | Evet | Başlangıçta DeepSeek adayı; kalite kapısından sonra varsayılan |
| Karmaşık fakat kanıtı sınırlı açıklama | Gerekirse | Aynı görev zarfıyla Qwen karşılaştırması; otomatik gerçek kabulü yok |
| Yeni ilişki önerisi | Gerekirse | Yalnız `CANDIDATE`; mevcut kanıt allowlist'i dışına çıkamaz |
| Embedding | Etkin profilde | `Embedding-IT`; boyut/sonluluk/normalizasyon kontrolü |
| JSON tamiri | En fazla bir ek deneme | Ayrı `model_call`; yeni kanıt veya kapsam eklenemez |
| Runtime arama/nesne/lineage cevabı | Muhakeme modeli yok | Hazır paketten deterministik sonuç |

Qwen'in DeepSeek'ten daha iyi veya hızlı olduğu bu aşamada bilinmiyor. Fallback; doğrulanmış erişim, uygun veri kapsamı, görev bütçesi ve açık profile bağlıdır. Başarısız ilk çağrıdan sonra farklı modele bütün repo gönderilmez. Farklı modelin cevabı da aynı JSON/kanıt/kapsam kontrollerinden geçer.

## 4. Bağlam Ve Token Bütçeleri

Başlangıç görev sınırları, gerçek servis ölçümleriyle değiştirilebilen muhafazakâr config değerleridir:

| Görev | Tercih edilen giriş | Giriş üst sınırı | Çıktı üst sınırı | Kesit seçimi |
|---|---:|---:|---:|---|
| Tek varlık açıklaması | 2.000–6.000 token | 12.000 | 2.000 | Bir metot/query/mapping ve gerekli parent bilgisi |
| Kanıtlı akış açıklaması | 4.000–12.000 | 24.000 | 4.000 | En fazla iki doğrulanmış graph adımı; kesit sayısı sınırlı |
| Doküman bölüm özeti | 2.000–8.000 | 16.000 | 2.000 | Bölüm ve başlık bağlamı; bütün belge gönderilmez |
| JSON tamiri | İlk görevle aynı veya daha küçük | İlk görev sınırı | İlk görev sınırı | Geçersiz cevap + hata kodu; kanıtlar genişletilmez |
| Embedding chunk'ı | 300–800 | 1.200 | Uygulanmaz | Kısa bağlam prefix'i dahil token sayılır |

Token bütçesi sistem talimatı, JSON şeması, kaynak kesitleri, context prefix ve rezerve çıktı miktarını kapsar. İstek öncesi aynı modelin tokenizer'ı varsa kullanılır. Yoksa muhafazakâr tahmin ve karakter/boyut üst sınırı uygulanır; tahmin `MEASURED` diye işaretlenmez. Büyük dosya metod/SQL blok/XML object/doküman bölüm sınırından bölünür. Kesme nedeniyle eksilen bağlam `coverage` ve görev çıktısında belirtilir; yarım expression'dan kesin kural üretilmez.

Normal başlangıçta aynı anda bir model çağrısı yapılır. Model concurrency, token/time budget ve HTTP timeout config'te ayrıdır. İlk ölçümde concurrency artırmak kalite veya maliyet sorununu gizlemek için kullanılmaz. Bir iş için maksimum token, tahmini maliyet ve deneme sayısı job planında dondurulur. Kullanıcı tanımlı hard bütçe yoksa sınırsız ücretli iş başlatılmaz; hazırlık paketinin testleri gerçek ücretli çağrı içermez.

## 5. İki Farklı Cache

**Yerel türev cache'i:** Başarılı ve doğrulanmış enrichment/embedding çıktısı `artifact_cache` üzerinden tekrar kullanılır. Anahtar; project/scope, bütün bağımlı kaynak hash'leri, prompt/output schema sürümü, parser ve maskeleme politikası, model alias + deployment fingerprint, parametreler ve embedding profili üzerinden üretilir. Yanlış kapsam veya eksik dependency fingerprint, cache miss demektir. Ham prompt, tam cevap veya gizli düşünce zinciri varsayılan audit verisi olmaz.

**Sağlayıcı prompt cache'i:** Gateway yanıtının ölçtüğü cache tokenlarıyla kaydedilir. Kullanılan prefix'in benzer olması cache hit olduğunu kanıtlamaz. Kurum config'inde DeepSeek/Qwen/Embedding cache girdi fiyatı normal girdiyle aynıdır; yalnız bu config'e göre hit, ücret indirimi anlamına gelmez. LiteLLM bazı sağlayıcılar için cache sayaçlarını normalize eder; gerçek gateway sürümünde adaptasyon fixture'ı gerekir. [LiteLLM Prompt Caching](https://docs.litellm.ai/docs/completion/prompt_caching)

Yerel cache hit'inde API çağrısı yapılmadıysa yeni ücretli `model_call` kaydı üretilmez; task `SKIPPED` veya cache'ten başarılı sonuç olarak gerekçesiyle kaydedilir. UI bunu "cache'ten tekrar kullanıldı" diye ayırır. Önceki çağrının maliyeti yeni işte yeniden faturalandırılmış gibi toplamlanmaz. Embedding alias/boyut/normalizasyon değişikliği aynı vektör uzayında kabul edilmez; etkilenen vektörler yeniden üretilir.

## 6. Her Model Denemesinin Kaydı

`model_call` tablosunda her gerçek HTTP denemesi ayrı satırdır. Aynı task'ın retry/repair/fallback denemeleri `attempt_no` ve `retry_of` ile birbirine bağlanır. `task.attempt_count` monoton artar. Başarısız, timeout, iptal veya sonucu bilinmeyen çağrı maliyet hesabından silinmez.

| Alan/kavram | Kural |
|---|---|
| `model_alias`, `deployment_fingerprint` | İstek yapılmadan kaydedilir; cevapta dönen model kimliği güvenli adapter metadata'sıyla uzlaştırılır |
| `price_snapshot_id` | Çağrı anındaki immutable fiyat beyanını işaret eder |
| `provider_request_id` | Varsa ilişkilendirme için; kullanıcı veya kaynak içeriği yerine geçmez |
| `status` | `STARTED`, `SUCCEEDED`, `FAILED`, `CANCELLED`, `OUTCOME_UNKNOWN` |
| Tokenlar | `input_tokens`, `output_tokens`, `cached_input_tokens`, `reasoning_tokens`; bilinmeyen `NULL` |
| `usage_status` | `MEASURED`, `ESTIMATED`, `PARTIAL`, `MISSING`, `INCONSISTENT` |
| `cost_status` | `CALCULATED`, `ESTIMATED`, `UNKNOWN` |
| `usage_adapter_version` | Sağlayıcı sayaçlarının nasıl normalize edildiğini yeniden değerlendirmeyi sağlar |
| Süre/hata | `duration_ms`, güvenli `error_code`, başlangıç/bitiş zamanı |

Ölçüm adapter'ı input'u cache hit dahil toplam input, output'u varsa reasoning dahil toplam output şeklinde normalize eder. Gateway reasoning'i toplam output içinde zaten veriyorsa tekrar eklemez; ayrı veriyorsa sağlayıcı sözleşmesine göre tam bir kez toplar. Cache, input'un alt kümesidir; input'a tekrar eklenmez. Sayaçlar çelişirse `INCONSISTENT` kaydı ve bilinemeyen maliyet gösterilir. Şemadaki `cached_input_tokens <= input_tokens` ve `reasoning_tokens <= output_tokens` kontrolleri normalize edilmiş bu anlamı uygular.

Yanıt/usage gelmeden bağlantı kesilirse kullanım sıfır yazılmaz. Çalışma kesintisinde `OUTCOME_UNKNOWN` ve `usage_status=MISSING` tutulur; sağlayıcı işlemi yapmış ve ücretlendirmiş olabilir. Yerel tokenizer tahmini varsa ayrı statüyle gösterilir; sağlayıcı faturası gibi sunulmaz. Provider request ID ile sonradan uzlaştırma mümkünse safe alanlar güncellenir ve audit olayı oluşturulur.

Modelden gizli düşünce zinciri istenmez veya kaydedilmez. `reasoning_tokens` yalnız varsa sayısal kullanım metrikidir. Log/SSE/audit içinde tam prompt, tam ham cevap, API anahtarı, gateway IP'si veya kaynak kullanıcı değerleri tutulmaz. Paket için gerekli maskelenmiş enrichment çıktısı, kanıt ve görünürlük kontrollerinden sonra saklanabilir.

## 7. Fiyat Ve Maliyet Hesabı

`model_price_snapshot`, USD fiyatlarını **nanoUSD/token** tam sayısıyla tutar. Config kaynağı `user_supplied_internal_config` olarak işaretlenir. Örneğin 0,30 USD/1M token = 300 nanoUSD/token; 0,425 = 425; 1,20 = 1.200; embedding 0,01 = 10'dur. Float yuvarlama hatası biriktirilmez.

Normalize kullanım ve cache oranı eksiksizse:

```text
uncached_input = input_tokens - cached_input_tokens
cost_nano_usd = uncached_input * input_rate
              + cached_input_tokens * cache_rate
              + output_tokens * output_rate
```

Cache sayısı eksik ve cache fiyatı normal girdiyle aynıysa toplam input üzerinden aynı maliyet hesaplanabilir; cache metriği yine `NULL` kalır. Cache fiyatı farklı ve cache sayısı bilinmiyorsa kesin ayrıştırılmış maliyet hesaplanmaz; muhafazakâr tahmin `ESTIMATED`, yeterli veri yoksa `UNKNOWN` olur. Özel cache-write/ayrı reasoning ücretleri görülürse adapter/fiyat sözleşmesi genişletilmeden mevcut basit formüle zorla sığdırılmaz.

Yalnız matematik örneği: **100.000 input + 10.000 output**, cache indirimi olmadan bu config ile DeepSeek **0,042 USD**, Qwen **0,0735 USD** eder. **100.000 embedding input** ise **0,001 USD** eder. Bunlar corpus üzerinde ölçülmüş iş maliyetleri değildir; retry, ek görev ve provider davranışını kapsayan fatura tahmini yerine kullanılmamalıdır.

İş ekranı; gerçekleşen/hesaplanabilen maliyet, yerel tahmin, sonucu bilinmeyen denemeler, cache'ten atlanan görevler ve model başına token toplamını ayrı gösterir. Hard bütçe kontrolü çağrı öncesinde rezerve maksimum maliyetle yapılır. Sonucu bilinmeyen çağrının rezervasyonu körlemesine serbest bırakılıp sınırsız retry yapılmaz. Config/fiyat değişikliği geçmiş maliyeti yeniden yazmaz.

## 8. Kalıcı Job/Task Modeli

Gerçek SQL sözleşmesi `sozlesmeler/management.sql` içindedir. Ana tablolar: `project`, `connection_profile`, `import_receipt`, `source_config`, `source_snapshot`, `source_snapshot_item`, `job`, `task`, `job_event`, `model_price_snapshot`, `model_call`, `artifact_cache`, `build_artifact`, `deployment_record`, `audit_event`. Kaynak/bağlantı değişikliklerinde `resource_version`/If-Match kontrolü, çalışmakta olan frozen snapshot'ı değiştirmez.

Job durumları: `QUEUED → RUNNING → SUCCEEDED | FAILED | INTERRUPTED`. İptal istenirse `RUNNING → CANCELLING → CANCELLED`. Henüz başlamamış `QUEUED` iş doğrudan `CANCELLED` olabilir. `INTERRUPTED`, tamamlandığı doğrulanamayan çalışma kesintisidir. Resume aynı snapshot/config ile checkpoint'leri kontrol ederek yeniden `QUEUED` durumuna geçer; state transition bir audit olayıdır. `FAILED` işte retry edilebilir hata varsa kullanıcı retry komutu aynı frozen plan üzerinde yeni task attempt'leri oluşturur; snapshot değişikliği yeni job gerektirir.

Task durumları: `PENDING`, `RUNNING`, `SUCCEEDED`, `FAILED`, `CANCELLED`, `SKIPPED`. Task kimliği `(job_id,task_key)` ile tekildir. Checkpoint dosya veya varlık grubu bazında sonlanmış çıktı hash'ini ve sürümünü gösterir. Başarılı çıkışın checksum'ı doğrulanmadan task tamamlandı sayılmaz. Kısmi yazılmış dosya, bölünmüş JSON veya yarım embedding batch'i geçerli checkpoint değildir.

`job.idempotency_key`; actor'a göre yetki kontrolü sonrası proje, snapshot, frozen config ve build mode'dan türetilir. Aynı create isteğinin ağ retry'ı yeni ücretli build üretmez. Bilinçli `full_reference` karşılaştırması veya yeni config ayrı anahtardır. Bu HTTP idempotency kuralı model sağlayıcısında exactly-once garanti sağlamaz.

## 9. Tek Worker Lease Ve Fencing

Worker task başına kısa transaction kullanır; model HTTP isteği veya uzun parse boyunca SQLite transaction açık tutulmaz. Yönetim DB'si aynı host üzerinde WAL kullanır; SQLite'ta aynı anda bir writer bulunur ve WAL ağ dosya sisteminde kullanılmamalıdır. [SQLite WAL](https://www.sqlite.org/wal.html)

Lease alanları SQL ile aynı isimdedir: `lease_owner`, `lease_token`, `lease_expires_at`, `heartbeat_at`. Önerilen başlangıç süreleri: 60 saniye lease, 15 saniyede heartbeat; gerçek işletim koşullarına göre config'ten ayarlanır.

1. Worker kısa `BEGIN IMMEDIATE` transaction içinde uygun en eski `QUEUED` işi seçer; `RUNNING` yapar, owner atar ve `lease_token` artırır. Transaction içinde checkpoint/event kaydı da oluşturulur.
2. Worker token'ı bellekte taşır. Her checkpoint, stage geçişi, task sonucu ve job finalize güncellemesi `job.id + lease_owner + lease_token + etkin lease` koşulunu karşılamalıdır. Etkilenen satır sıfırsa worker sahipliği kaybetmiştir ve sonucu yayınlayamaz.
3. Heartbeat ayrı kısa transaction'dır. Uzun parse, heartbeat'i sürdürebilen çalışma yapısıyla yürütülür; v1 tek iş worker'ı, gerekirse yalnız parser sandbox alt sürecini kullanabilir.
4. API/worker yeniden başladığında süresi geçmiş `RUNNING` iş önce `INTERRUPTED` olur. Yeni owner/token almadan tamamlandı varsayılmaz. Eski `STARTED` model denemeleri uzlaştırılamıyorsa `OUTCOME_UNKNOWN` olur.
5. Resume, geçerli tamamlanmış task'ları fingerprint/checksum ile tekrar kullanır. Lease'i kaybeden eski süreçten gelen geç cevap aktif paketi değiştiremez; güvenli uzlaştırma/audit yolu dışında state yazamaz.

SQLite işlemi ve harici model servisi arasında ortak transaction yoktur. Tam çağrı-sonrası/commit-öncesi çökmede çift ücret riski ancak provider idempotency destekliyorsa azaltılabilir; destek varsayılmaz. Retry politikası bu belirsizliği görünür tutar.

## 10. Retry, İptal Ve Hata Sözleşmesi

| Durum | İşlem |
|---|---|
| 429 veya geçici 5xx | `Retry-After` varsa uy; jitter'lı sınırlı backoff; her deneme ayrı kayıt |
| Bağlantı hatası/timeout | Provider işlemi yapılmış olabileceğinden outcome/kullanım belirsizliğini koru |
| Kimlik doğrulama/izin hatası | Otomatik aynı anahtarla retry döngüsü yok; yapılandırma hatası |
| Geçersiz JSON | Bir şema tamir denemesi; başarısızsa task fail/opsiyonel feature eksikliği |
| Content/context limit | Bağlamı deterministik küçült veya parçala; sınırsız token artırma yok |
| Unsupported parser syntax | Kaynak konumlu `UNRESOLVED`/kapsam kaydı; LLM ile kesin kenar uydurma yok |
| Worker çökmesi | Lease expiry, `INTERRUPTED`, checkpoint doğrulaması, güvenli resume |
| Bütçe dolması | Yeni çağrı başlatma; iş/feature politikasına göre güvenli duruş ve açıklama |

Başlangıç üst sınırı görev başına toplam üç ağ denemesi, JSON tamiri için en fazla bir ek çağrıdır; ikisi birlikte frozen job maliyet sınırını aşamaz. Fallback ayrı model denemesidir ve aynı toplam bütçeye dahildir. Üst sınırlar config'te tek yerde tanımlanır; gizli SDK retry'ları devre dışı bırakılır veya aynı attempt muhasebesine açık biçimde entegre edilir.

İptal, `cancel_requested_at` ve olay kaydıyla kalıcıdır. Worker yeni task/model çağrısı başlatmaz; güvenli checkpoint sınırında durur. Ağ çağrısını iptal etmek provider ücretinin durduğu garantisini vermez. Çağrı yanıtı alınmışsa ölçüm kaydedilir; alınmamışsa bilinmeyen kullanım korunur. İptal edilen build runtime'a deploy edilmez; önceki geçerli paket dosyası korunur. Gerçek uygulama sürümü değişmişse güncellik eşleşmesi yine zorunludur; eski paket güncel diye sunulmaz.

Hata kodları sabit İngilizce teknik kimlikler olabilir (`SOURCE_INCOMPLETE`, `PARSER_UNSUPPORTED`, `MODEL_TIMEOUT`, `MODEL_USAGE_MISSING`, `BUDGET_EXCEEDED`, `LEASE_LOST`, `PACKAGE_VALIDATION_FAILED`). UI Türkçe açıklama ve sonraki yapılabilir adımı gösterir. Exception metnine gömülü ham connection string veya kaynak kesiti UI'ya aktarılmaz.

## 11. SSE İlerleme Ve Tekrar Oynatma

`job_event.id` global monoton cursor'dır; sorgu her zaman yetkilendirilmiş `job_id` ile filtrelenir. Event kalıcı DB transaction'ında stage/task değişikliğiyle birlikte yazılır. API sadece mevcut olayları iletir; SSE bağlantısının açık olması worker'ın çalışması için gerekli değildir.

Örnek olay:

```text
id: 1842
event: progress
data: {"id":1842,"job_id":"job_example","task_id":"task_example","event_type":"progress","message_code":"PARSING_FILES","message":"Kaynak dosyaları ayrıştırılıyor.","completed_units":120,"total_units":300,"emitted_at":"2026-12-12T10:00:00Z"}

```

İstemci tekrar bağlanırken `Last-Event-ID` gönderir; sunucu izin kontrolünden sonra yalnız o işin daha büyük ID'li olaylarını sıralı ve sınırlı gruplarla tekrar oynatır. `id` ve reconnect davranışı SSE standardının parçasıdır. `event` alanı OpenAPI `JobEvent.event_type` enum'undan, `data` alanı tam `JobEvent` nesnesinden oluşur. [WHATWG Server-Sent Events](https://html.spec.whatwg.org/multipage/server-sent-events.html)

UI duplicate event ID'lerini idempotent işler; bağlantı kopması işi tekrar başlatmaz. Cursor event saklama aralığının dışında kalmışsa sunucu akışı başlatmadan HTTP **410** döner. İstemci `GET /api/v1/jobs/{job_id}` ile güncel Job snapshot'ını ve `last_event_id` değerini alır; ekranı bu duruma getirir ve yeni cursor ile tekrar bağlanır. Ayrı bir `reset_required` SSE olayı tanımlanmaz. `GET job` durumu ile event cursor aynı tutarlı okumadan alınır. HTTP 410/401/403 durumlarını ayırabilen güvenli fetch tabanlı streaming istemcisi tercih edilir; reconnect işlemi aynı yetki ve cursor kurallarını uygular. Uzun SSE akışı boyunca açık SQLite read transaction tutulmaz; aksi durumda checkpoint büyümesi riski oluşur.

15 saniyelik SSE heartbeat bir yorum satırı olabilir; kullanıcıya sahte ilerleme gibi gösterilmez. İlerleme stage bazında iş birimi sayısıdır. Toplam henüz bilinmiyorsa yüzde yerine "kaynaklar sayılıyor" gösterilir. Stage toplamı değişirse önceki tamamlanan iş birimleri geri azaltılmaz; aşama adı ve yeni payda görünür tutulur. Model süresi ve bekleme ilerlemesi ayrı metrik olur.

SSE kimlik doğrulaması session cookie veya mevcut güvenli streaming istemcisiyle yapılır; query string'e token konmaz. Yeniden bağlantıda yetki yeniden kontrol edilir. Event parametreleri allowlist'tir; kaynak dosya içeriği, secret, tam model cevabı veya ayrıntılı hassas nesne bilgisi içermez. SSE kullanılamazsa yetkili durum endpoint'i düşük sıklıkta polling ile aynı kalıcı veriyi sunar.

## 12. İlk Gerçek Model Doğrulama Kapısı

Kodlama sonrası kurum erişimi mevcut olduğunda küçük ve maskelenmiş bir fixture setiyle şu ölçümler yapılır:

1. Her etkin alias için izin, timeout, beklenen JSON/embedding çıktı biçimi ve gateway model kimliği.
2. Embedding gerçek boyutu, sonlu değerler, boş/çok uzun girdi davranışı ve normalizasyon kararı; 1.024 boyut beklentisi ancak ölçümle kesinleşir.
3. Aynı kanıt setinde DeepSeek/Qwen açıklama doğruluğu, desteklenmeyen iddia oranı, kanıt kimliği geçerliliği ve Türkçe okunabilirlik.
4. Prompt-injection fixture'ı, sahte evidence ID, scope genişletme ve gizli bilgi döndürme talebinin reddi.
5. Başarı, 429, timeout, bozuk JSON, ağ kopması ve tekrar denemede kullanım/maliyet kayıtlarının eksiksizliği.
6. 1–2 küçük gerçek görevle latency/token gözlemi; daha büyük pilot bütçe kararı bundan sonra.

Bu hazırlık paketinde bu API deneyleri çalıştırılmadı. Gerçek çalıştırma raporu ayrı tarih, gateway adapter sürümü ve model deployment fingerprint'i taşımalıdır. Mock/fixture başarısı, gerçek model kalite değerlendirmesi olarak etiketlenmez.

## Query Profili

`cortex-management` (`LITELLM_API_KEY`) derleme, doğrulama ve embedding içindir. `cortex-query` (`LITELLM_QUERY_API_KEY`) yönetim tarafındaki soru-cevap/benchmark istemcisine aittir. Her ikisi DeepSeek, Qwen ve Embedding-IT için ayrı, sınırlı smoke testinden geçer. Model çağrıları amaç (COMPILATION/QUERY_BENCHMARK), profil aliası ve çağrı denemesi bazında ayrılır. Gerçek anahtar değerleri saklanmaz. Query anahtarı PROD MCP içine gömülmez. Runtime semantik arama açılırsa yalnız ayrı embedding yetkisi değerlendirilir; varsayılan kapalı kalır. Geniş çağrı için uygulama hard bütçesi yoksa ilgili test/iş bloke kalır; bağımsız işler sürer.
## Aşama 02 model işi davranışı

Analiz planı, sabit snapshot üzerinde statik çözümlemeden sonra `analysis_plan` görevine yazılır. Checkpoint yalnız envanter ve sonuç sayımlarını, plan kimliğini ve içerik özetini tutar. İş birimi, kanıt kimliği ve bağımlılık dizini yönetim çalışma alanında kalır. Kaynak pencereleri izin ve hash doğrulamasından sonra istek anında hazırlanır. Ham model yanıtları, istemler ve reasoning metni kaydedilmez.

`discovery`, `analysis`, `synthesis`, `verification` ve `vectorize` mevcut `task` ve `model_call` tablolarını kullanır. Yeni SQL şeması gerekmez. Uzman işçi sayısı Ayarlar'dan veya `CORTEX_BUILD_ANALYSIS_WORKERS` ile 1–8 arasında belirlenir. Varsayılan 2'dir. Lease, iptal, hash, ortak rezervasyon ve sonuç belirsizliği kontrolleri mevcut yönetim katmanında uygulanır. Uzman sonuçları plan sırasıyla birleştirilir ve bilgi paketi tek yazıcıyla güncellenir.

İş raporu `GET /api/v1/jobs/{job_id}/analysis` üzerinden proje kapsamına bağlıdır. `job:read` iş durumuna, ek `usage:read` ölçümlere erişim verir. Kullanım tüm denemelerden hesaplanır. Sağlayıcının bildirmediği değerler boş kalır. Ertelenen uzman işleri için tahmini rezervasyon, gerçekleşen maliyetten ayrı tutulur. Birlikte tamamlanamayan vektör indeksi geri alınır ve metin araması kullanılabilir kalır.

## Aşama 02B iş tahmini ve devam

Kompakt model yanıtında yerel referanslar sabit paket ve snapshot kimliklerine çözülür. Ücret üst sınırı istek metni için muhafazakâr UTF-8 tahmini ve istenen çıktı tokenı ile hesaplanır. HTTP JSON boyutu ayrıca sınırlandırılır. Kullanım hesabı sağlayıcının ölçtüğü değerlerle yapılır. Küçük uzman isteklerinin çıktı payı reasoning için 1.530 tokena çıkarıldı. Sonuç belirsizse başlangıç rezervasyonu sayılır. Biçim veya açık istek reddinde en fazla iki düzeltme yapılır. Güvenlik ve yabancı referans reddi yeniden denenmez.

`POST /api/v1/jobs/{job_id}/resume?continue_budget=true` ertelenen işin yükünü aynı snapshot ve model profiliyle sürdürür. İşlem `job:create`, `settings:manage` ve `usage:read` ister. Operatörün etkin derleme bütçesi önceden kayıtlı sınırları azaltamaz ve en az bir sınırı artırmalıdır. Kullanım aynı iş üzerinden birikir. Daha önce onaylanmış adaylar bu yola girmez. Yeni aday, bütünlük denetimi ve lease doğrulaması bitince mevcut bekleyen adayın yerini alır. Eski sürümün bitmiş ölçümleri okunabilir. Önceki analiz sözleşmesiyle yarıda kalmış model görevleri yeni aday sözleşmesiyle yeniden ücretlendirilmez ve checkpoint uyumsuzluğu açık kaydedilir.

## Aşama 02C model sınırları ve bütçe devamı

Kurulum tavanı ile iş bütçesi ayrı değerlerdir. `CORTEX_BUILD_CEILING_NANO_USD` ve `CORTEX_BUILD_CEILING_ATTEMPTS` yalnız süreç ortamından yönetilir. Varsayılanlar 1 USD ve 20.000 istektir. Mutlak güvenlik tavanları 1.000 USD ve 250.000 istektir. İşin açık harcama ve istek izinleri Ayarlar veya mevcut `CORTEX_BUILD_MODEL_MAX_NANO_USD` ve `CORTEX_BUILD_MODEL_MAX_ATTEMPTS` değerlerinden gelir. Kurulum tavanı artırıldığında bir işin harcama izni kendiliğinden artmaz. Worker ve atomik SQLite rezervasyonu iki sınırı birlikte uygular.

Yeni v4 işlerinde her rol beklenen görünür JSON için iş boyutuna göre çıktı payı, gözlenen reasoning için ayrı tahmini pay kullanır. Tek `max_tokens` değeri iki payın toplamıdır. Gösterilen model listesi ve model metadata'sı yetenek beyanıdır. Küçük canlı JSON denemesi iki izinli modelde çalıştı. Reasoning ayarı geçit tarafından açıkça bildirilmediği için isteğe eklenmedi. Uzman bağlamı mümkün olduğunda mevcut kanonik bağın izinli hedef tanım kanıtını da taşır. Reasoning çıktının tamamını kullanırsa hata ayrı kaydedilir ve aynı sınırla ücretli çağrı tekrarlanmaz.

Keşif, uzman, sentez, inceleme ve vektör indeksinin bütçe ertelemesi ayrı sayılır. Devam işleminde yeni v4 işlerindeki uzman kaynak ipucu sabit envanterden gelir. Böylece sonraki keşif sonucu bitmiş uzman checkpoint'ini değiştirmez. Önceki v3 işlerinin istem sürümü ve geçmişte keşif çalışmadan kullanılan kaynak ipucu korunur. Model çağrısına hiç ulaşmamış eski keşif işi yeni bütçeyle tekrar kuyruğa girebilir. Sözdizimi ayrıştırıcısı veya snapshot değişirse girdi yeniden planlanır. Kullanım ekranı ölçülmüş maliyeti, etkin rezervasyonu, sonucu belirsiz tutarı ve kalan bütçeyi ayrı gösterir. Semantik veya indeks eksikleri aday pakette açıkça görünür ve onay/yayın kapısını geçemez.
