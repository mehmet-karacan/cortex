# Ürün Kapsamı Ve Kabul Ölçütleri

## 18.12.2026 yerel kullanım kararı

Güncel ürün, kaynak seçimi kullanıcıya ait olan yerel bir yönetim uygulaması ve güncel SQLite dosyasına salt okunur erişen ayrı MCP sürecidir. [Aktif görev](AKTIF_GOREV.md)

## Amaç

Cortex, dağıtılmış bir uygulamanın güncel kaynaklarından kanıtlı bilgi paketi üretir. Analist, geliştirici, testçi, operasyon ve ürün ekibi aynı kaynakların kendilerine açık bölümüne MCP üzerinden erişir. Model önce konum ve ilgili nesneleri bulur, sonra gerekli kanıtları okur. Bütün depolar her konuşmada bağlama eklenmez.

Kaynak gerçekliğinin sahibi Git deposu veya onaylı dışa aktarımdır. Paket, bu kaynaklardan yeniden üretilebilen arama ve ilişki indeksidir. Elle tutulan ikinci bir iş bilgisi ansiklopedisi oluşturulmaz. Özetin hangi kaynak sürümünden çıkarıldığı her zaman izlenir.

Bu paket 13. aşamadaki ürün geliştirmesinin girdisidir. SQL dosyaları ve Python doğrulama betikleri hazırlık prototipidir. Yönetim ürünü, çalışan kurumsal MCP servisi, PROD dağıtımı veya güvenlik onayı teslim edildiği anlamına gelmez.

## İlk Sürüm

GPU ve SKY aynı yazılımın ayrı kurulumlarında çalışır. Her runtime yalnız kendi projesinin tek etkin paketini açar. Partner, GPU'nun bir bileşenidir. DIT ileride kaynak adaptörüyle kapsanabilecek uygulama örneğidir; DIT'in PostgreSQL kullanması bu ürünün PostgreSQL kullanmasını gerektirmez.

Yönetim uygulaması Git veya dosya kaynaklarını alır; temizler, ayrıştırır, ilişkileri çözer, gerekli parçaları kurum içi modellere gönderir, doğrular ve paketler. Proje, repo, varsayılan dal ve gerekiyorsa alt dizin yönetim ekranından seçilir. Kullanıcının bilgisayarındaki kök dizin bir ayardır. Repo bağlantıları mantıksal kimlikle tutulur; `C:\\innova\\projeler` ürünün varsayımı değildir.

MCP yalnız bilgi okur. Canlı uygulama veritabanına bağlanmaz, SQL veya INSERT çalıştırmaz, veri oluşturmaz. İstemci model kanıta dayanarak sorgu veya sentetik veri taslağı hazırlayabilir. Taslağı çalıştırmak V1 dışında kalır. 04A yönetim ve worker katmanında isteğe bağlı, yalnız onaylı Oracle nesne metadata'sını okuyan kaynak adaptörü ekler. DDL Snapshot deposu ve dosya/arşiv edinimi kullanılabilir. Runtime yalnız etkin paketi okur.

## Rolün Elde Edeceği Sonuç

| Rol | Kullanım | Cevabın Zorunlu Niteliği |
|---|---|---|
| Analist | Kolon değişikliğinin olası etkileri, hesaplama ve kaynak akışı | Doğrudan ve dolaylı bağlar ayrı; kanıt, sınır ve çözülemeyen bağlar görünür |
| Geliştirici | Endpoint, metot, ekran ve DB nesnesinin ilişkisi | Paket kimliği, kaynak revizyonu, dosya ve konum |
| Testçi | Etkilenen akışlardan regresyon önerisi, sentetik INSERT taslağı | Gerçek müşteri verisi yok; kısıt bilgisi eksikse açık eksiklik |
| Operasyon | ODI paket sırası, kaynağın hedefe taşınma mantığı | Statik akış; gerçek çalışmanın başarıyla tamamlandığı iddiası yok |
| PO / İş Birimi | Ekran, kural ve hesaplama açıklaması | Yetkili, onaylı iş açıklaması; teknik kaynağa yetkisiz erişim yok |

Bir role ad vermek yetki vermez. Kurumsal kimlik ile sunucu politikasının eşlemesi gerekir. Pilot varsayılanı kapalı erişimdir; tanımsız kullanıcı ve kapsam reddedilir. Kaynakta hassas bilgiye dayanan özet otomatik olarak iş birimine açılmaz.

## Gereksinim İzlenebilirliği

| Kimlik | Gereksinim | Tasarım / Sözleşme | Kabul Kanıtı |
|---|---|---|---|
| K01 | İhtiyaç kadar bağlam | 05, 09; beş dar MCP aracı | Sınırlı sonuç, sayfalama, kanıt okuma testi |
| K02 | GPU ve SKY ayrılığı | 03, 07; package.project_id | Yanlış proje paketi reddi |
| K03 | Partner GPU bileşeni | 04; component_id | Ayrı proje kaydı üretilmemesi |
| K04 | Dağıtılmış güncel sürüm | 07; deployment_marker | Eski ekran/ilişki/vektör/özet sorgusunun sonuç vermemesi |
| K05 | Kaynak ve bilgi paketi tutarlılığı | manifest şeması, 07 | Commit/hash/release eşleşme kapısı |
| K06 | SQL yalnız taslak | 09, 10 | Araçlarda SQL yürütme olmaması; runtime bağımlılık denetimi |
| K07 | Canlı iş verisi yok | 03, 10 | Paket sır/veri taraması, bağlantı/egress incelemesi |
| K08 | SQLite ile küçük başlangıç | 06; iki DDL | Şema, FK, FTS ve read-only PoC |
| K09 | Komisyon template mimarisi | 03, 10 | Modül eşleme, auth/transport entegrasyon testi |
| K10 | Ortak ekran ve tablo dili | 11; ekran-taslagi.html | UI akışı, filtre, audit ve durum kontrolleri |
| K11 | Git + varsayılan dal | 04, yönetim API | Ref çözümleme, pinned snapshot, credential sızmaması |
| K12 | Otomatik değişiklik tespiti | 05, 08 | Aynı hash idempotent; birleştirilen bildirim; otomatik PROD yok |
| K13 | Gerçek ilerleme | 08; job_event | Kalıcı olay, yeniden bağlanma, bilinen toplam |
| K14 | Model/token/maliyet kaydı | 08; model_call | Deneme bazlı muhasebe, null/0 ayrımı, maliyet formülü |
| K15 | İç LiteLLM, OpenAI zorunlu değil | 08, ayarlar örneği | Kurum içi smoke test ve kısıtlı egress |
| K16 | Kanıtlı statik lineage | 05, 14 | ODI ID bağları, kaynak yeri, bilinmeyen etiketleme |
| K17 | Enjeksiyon savunması | 10, 12 | SQL/FTS, kaynak talimatı, yetki ve sızıntı negatif testleri |
| K18 | Secret yönetimi | 10, ayarlar/.env örnekleri | Export/log/model girdi taraması |
| K19 | Dosya dilinde tutarlılık | AGENTS.md; bu AI dizini | Türkçe içerik, standart teknik adların korunması |
| K20 | Codex'e uygulanabilir devir | AKTIF_GOREV, 13 | Bağımlılık sıralı görev ve kabul koşulları |
| K21 | Güvenlik komitesi incelemesi | 10, 12, 15 | Kanıt dosyaları, test durumları ve kalan kurum girdileri |
| K22 | Ağ kesilse bilgiye erişim | 03, 06, 09 | Exact/FTS/graph modunun model çağrısı olmadan çalışması |

Tablodaki kabul kanıtı tanımı, testin geçtiği iddiası değildir. Gerçek koşum sonucu `dogrulama/yerel_sonuclar.json` ve `AI/16_DOGRULAMA_SONUCLARI.md` dosyalarındadır.

## Kabul Sınırları

Kaynakta görünmeyen dinamik SQL, reflection, dinamik yönlendirme, dış sistem ve çalışma zamanı seçimi eksik kapsam olarak işaretlenir. Kaynağın bulunmaması, etkilenme olmadığı anlamına gelmez. Nullable kolon eklenmesi her kullanımın bozulduğunu göstermez; `SELECT *`, pozisyonla eşleme, insert kolon listesi, ORM doğrulaması ve ODI hedef eşlemesi ayrı değerlendirilir.

Ürüne kabul için sabit çekirdek sorgularda doğrulanmış kanıtla doğru nesneye erişim, erişim politikasının tüm araçlarda uygulanması, güncellik kapısı ve yayını engelleyen güvenlik negatif testleri zorunludur. Model destekli özet veya vektör kalitesi bu çekirdeğin yerine geçmez. Kurum ağı testleri bitmeden ölçülmüş model performansı veya üretim uygunluğu ileri sürülmez.
