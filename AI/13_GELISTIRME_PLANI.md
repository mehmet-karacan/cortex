# Codex Geliştirme Planı

## Aşama 08 · Açık kabul

13.12.2026 tarihli TLCSKY-11585 görevi, doğrulanmış 06 tabanı `873c5dc` üzerinden 08'i açtı. Sabit F01–F05 ölçütleri geçerlidir. GPU ve SKY başına 6 olumlu ve 2 olumsuz gerçek kaynak vakası, değişiklikten ve model çağrısından önce donduruldu. Eşikler her projede en az 5/6, toplam 11/12, olumsuzlarda 4/4 ve kritik hata 0 olarak kalır. Önceki 05 için exact 8/8, kanıt 24/24 ve ilk beşte en az 23/24 aranır. Gerçek hibrit ayrıca ölçülür.

Oracle snapshot ve artımlı muhasebenin ürün düzeltmesi ve yerel doğrulaması tamamlandı. LiteLLM dağıtım kimliği iki profilde gerçek yanıtla doğrulandı. GPU Git ve SKY Git adaylarının tam gerçek indeksleri ile üç ardışık 12/4 hibrit MCP koşumu geçti. Geniş adayların yayın kapsamı, tam anlamsal kapsam, SKY ODI girdisi, tarihsel Oracle arama vakalarının gerçek hibriti ve kurum kanıtları açık olduğu için 08 `COMPLETED` durumuna geçmedi. Güncel [model ve 12/4 kanıtları](16_DOGRULAMA_SONUCLARI.md#aşama-08--model-revizyonu-ve-124-devam-kontrolü) ile [F01–F05 kabul kapıları](16_DOGRULAMA_SONUCLARI.md#aşama-08--nihai-mcp-ve-yerel-kullanım) aynı göreve aittir. 07, PROD ve daha önce durdurulan 02C koşumu kapsam dışı kalır.

## Onaylı güncel sıra

TLCSKY-11585 için 04A.1 → 04B → 05 → 06 sırası geçerlidir. Her aşamada sabit zorunlu kabul kapıları geçtikten sonra doğrulanmış commit ve normal `origin/main` push tamamlanır. Açık FAIL, BLOCKED veya NOT_RUN varken sıradaki aşama başlamaz. 06 tamamlanınca yürütme durur. [Aktif görev ve kabul kapıları](AKTIF_GOREV.md)

04B yalnız ODI Smart Export XML ve güvenli ZIP içindeki XML girdileriyle çalışır. Canlı ODI repository erişimi, sürekli kurumsal dağıtım ve otomatik yayın kapsam dışıdır. 07 yol haritasından çıkarılmıştır. 02C tarihsel `PAUSED_BY_USER` durumundadır. 08 nihai MCP ve kurumsal kabulü için yeni talimat gerekir.

04A.1, 04B, 05 ve 06 kabulü tamamlandı. Cortex geliştirme yürütmesi 06'da durdu. Kalan planlı aşama 08, kurum güvenliği, gerçek tam anlamsal kalite, tam vektör kapsamı ve kontrollü yayın kabulünü içerir. [Son durum ve kabul kayıtları](AKTIF_GOREV.md#birleşik-görev-tamamlandı)

## Tarihsel çekirdek plan

Bu belgenin dosya numarası, ürünün 13. aşaması için hazırlanmış görev listesini belirtir. Aşağıdaki ürün görevleri bu hazırlıkta uygulanmış değildir. Görevler tek repoda küçük, gözden geçirilebilir değişiklikler halinde yürütülür. Gerekli kapı geçilmeden sonraki yetenek açılmaz.

## Uygulama Sırası

| Görev | İş Ve Çıktı | Bağımlılık | Tamamlanma Kanıtı |
|---|---|---|---|
| T01 | Repo omurgası, ayrı management/runtime bağımlılıkları, ortak contracts, test komutları | Hazırlık paketi | Import sınırı testi; runtime DB/Git/parser/LLM completion bağımlılığı almıyor; şemalar açılıyor |
| T02 | Proje/kaynak/connection profile, yerel .env/secret_ref, Bitbucket okuma adaptörü | T01 | Proje kapsamı, ref pinleme, token maskesi, izinli origin; mock + kurum smoke ayrı |
| T03 | Güvenli dosya import/karantina, kaynak snapshot ve hash envanteri | T01–02 | ZIP/XML/path/size kontrolleri; gerçek sır export'a girmiyor; kaynak scripti çalışmıyor |
| T04 | SQLite iş kuyruğu, worker lease/fence, checkpoint/iptal/devam, SSE | T01 | Süreç kesintisi, stale worker, retry/idempotency, Last-Event-ID replay |
| T05 | DDL/dependencies adaptörü ve canonical entity/evidence çekirdeği | T03–04 | GPU/SKY örnekleri; quoted identifier/schema ayrımı; unsupported sınırları |
| T06 | ODI 11g adaptörü ve yapısal referanslar | T03–05 | Gerçek XML seedleri, dataset zinciri ve iki farklı step kimliği; secret alan dışlama |
| T07 | Java/TS/JS kaynak adaptörleri ve seçili çapraz ilişkiler | T03–05 | Spring/UI fixture'ları; generated JS dışlama; dinamik akışlar UNRESOLVED |
| T08 | Tam güncel knowledge derlemesi, kanıt ve kapsam kapıları | T05–07 | Tüm verified kayıtlar kanıtlı; scope mirası; desteklenmeyen kaynak kapsam raporu |
| T09 | Exact/FTS ve sabit graph sorguları | T08 | Parametreli sorgu/FTS literal/limit testleri; current-only, ACL-before-limit |
| T10 | Beş MCP aracı, template modül düzeni, auth/transport sınırı | T01,T09 | tools/list/call input-output; audience/Origin/Host; generic SQL/shell yok |
| T11 | İç LiteLLM adaptörü, her deneme ölçümü ve bounded enrichment | T04,T08 | Smoke + usage fixtures; JSON/proof gating; blocked modeli çağırmama |
| T12 | Dense embedding ve opsiyonel hibrit retrieval | T09,T11 | Gerçek dimension/fingerprint; exact/FTS fallback; benchmark karşılaştırması |
| T13 | Yönetim UI ortak çekirdeği ve yedi ekran | T02,T04; paralel T08–12 | AntD/lucide ortak DataGrid; global semantic ikon–metin–renk uyumu; dört audit alanı; gerçek browser ve durum testleri |
| T14 | Immutable paket mühürleme, onay/yayın ve deployment receipt | T08,T10,T13 | Hash/scope/release kapıları; atomik geçiş; yanlış proje ve kısmi yayın reddi |
| T15 | Geçerli cache tekrar kullanımı ve silme invalidation | T14 | Tam derleme referansıyla mantıksal eşlik; silinen bilgi tüm indekslerden çıkıyor |
| T16 | Entegre güvenlik/kalite/kurum pilotu, işletim ve komite kanıtı | T02–15 | G01–G13 kapıları; rapor, SBOM, kalan risk; kurum kararları |

T11/T12 ilk işlevsel MCP için zorunlu değildir. T08–T10 ile model çağrısı yapmadan kanıtlı yapısal katalog çalışır. Sonra enrichment ve vektör eklendiğinde faydası aynı korpusta ölçülür. Bu sırayla ürün küçük bir çalışan çekirdekten büyür.

## Kesintisiz Uygulama Protokolü

T01–T16 planının tamamı tek başlangıç komutu ile uygulanır. Ayrıntılı yetki ve duruş sınırları kök `AGENTS.md` dosyasındadır. Her görevde küçük aktif görev dosyası güncellenir, testler çalıştırılır ve gerçek sonuçlar kaydedilir. Başarılı görevden sonra sıradaki uygulanabilir göreve otomatik geçilir. Bir dış servis engeli tüm planı durdurmaz; ilgili test ve bağımlı yetenek bloke işaretlenir, diğer işler devam eder. Son rapor tamamlanan, başarısız ve bloke işleri ayrı listeler. Kurumsal onay veya PROD etkinleştirme bu geliştirme yetkisiyle verilmiş sayılmaz.

## Her Görevin Çalışma Biçimi

Göreve başlarken `AI/AKTIF_GOREV.md`, ilgili tasarım belgesi ve sözleşme okunur. Bütün arşivler, bütün araştırmalar veya tüm AI dizini her çağrıda bağlama yüklenmez. Kaynak kod yalnız görevin gerektiği modüller üzerinden keşfedilir.

İlk yerel görev güncel SDK/API uyumluluğunu kurumun erişilebilir paket deposunda doğrular; dependency sürümleri kilitlenir. Bu hazırlıkta FastMCP, Python, Node veya tüm parser kütüphanelerinin kurumda kurulmuş belirli sürümü varmış gibi davranılmaz. Template mimarisi korunurken template'in import/auth/TLS/registration hataları kopyalanmaz.

Kod değişimiyle aynı değişiklik içinde davranışın kabul kanıtı ve aktif görev durumu güncellenir. Basit görsel düzeltme için anlamsız test yığını yazılmaz; kimlik, paket, güncellik, parser doğruluğu ve maliyet gibi kritik sınırlar için negatif test zorunludur. Hata gizlemek için güvenlik kapısı kapatılmaz veya fixture sonucu ürün testi diye raporlanmaz.

## İlk Dikey Dilim

T01'in ardından ilk işlevsel uçtan uca dilim T03/T05'in küçük DDL fixture'ı → T08 knowledge.sqlite → T09 exact/FTS → T10 MCP get_entity/get_evidence yoludur. Gerçek dış bağlantı gerektirmeyen bu yol kanıtlı cevabı gösterir. Tüm UI veya modellerin bitmesini beklemek gerekmez.

GPU ve SKY gerçek kaynaklarını aynı anda geniş kapsamlı parse etmeye başlamadan önce tek kaynak için kimlik/kanıt/coverage sözleşmesi geçmelidir. Sonraki adaptörlerin hedefi mevcut canonical tabloları doldurmaktır; kendi bağımsız bilgi deposunu oluşturmaları değildir.

## Sonraki Aşamanın Girdileri

Kurum ortamında T02/T10/T11/T14 için doğru Bitbucket auth türü, CA, SSO issuer/audience/scope eşlemesi, LiteLLM profili ve uygulama dağıtım receipt'i gerekir. Bunlar ürün yaklaşımını yeniden seçtiren sorular değildir; entegrasyon yapılandırmasıdır. Codex erişemediği sistemi başarılı varsaymadan yerel/mock kısmı tamamlar ve ilgili kapıyı NOT_RUN bırakır.

Yeni repo, kurum altyapısına deploy ve güvenlik onayı bu hazırlık içinde yapılmadı. Ürün geliştirme görevi başlatıldığında T01 uygulamasına geçilir. Git yazma/deploy yetkileri gerçek çalışma oturumu ve kurum süreciyle belirlenir; bu belgeler kendi başına dış sistem yetkisi vermez.

## Yerel Yürütme

T01–T16 tek onaylı plan; commit/merge/push ve PROD yayınından bağımsız tamamlanır. Jira ve Cortex remote'u yoksa yerel iş kaydı yeterli. T02 gerçek Bitbucket kimliği yoksa mock ve yerel kaynaklar ile tamamlanır; uzak tarama BLOCKED. T11 iki ayrı LiteLLM profilini sentetik smoke ile doğrular; query benchmark maliyeti ayrı izlenir. Geniş ücretli analiz için bütçe sınırı zorunludur. `AI/17_SON_KARARLAR.md` ek kararları ve geçerli secret adlarını tanımlar.
