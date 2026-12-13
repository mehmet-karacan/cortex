# Aktif Görev: Cortex Kaynak Kalitesi, Bağlamsal Bilgi Erişimi ve Artımlı Güncelleme

**ONAYLI | 13.12.2026 | TLCSKY-11585 | 04A.1 → 04B → 05 → 06**

## Yürütme Yetkisi ve Kesin Sıra

Kullanıcı, 06 dahil kalan geliştirme aşamalarının tek aktif görev dosyasında toplanmasını ve 07'nin plan dışına çıkarılmasını onayladı. Başlangıçta GitHub `main` üzerinde görülen son revizyon `a6ed5c09bfc9e5a5864f53d9ce2c0e26eb3115ea`; 04A tamamlandı. 04A.1'in çalışma ağacındaki ilerlemesini ve varsa daha yeni commit'leri doğrula. Başarılı işi yeniden yapma. Bu dosya önceki 04A.1 görevini kapsar ve onun otomatik durma kuralını yalnız burada belirtilen sırayla ilerleme yetkisiyle değiştirir.

| Sıra | Aşama | Zorunlu çıktı | Başlangıç durumu |
|---|---|---|---|
| 1 | 04A.1 | GPU DEV tam yetkili uygulama metadata edinimi ve ölçeklenebilirlik | COMPLETED · S01–S04 PASS |
| 2 | 04B | ODI Smart Export XML ayrıştırma ve lineage kalitesi | COMPLETED · D01–D04 PASS |
| 3 | 05 | Contextual Embedding ve akıllı bilgi erişimi | COMPLETED · E01–E04 PASS |
| 4 | 06 | Artımlı analiz, invalidation ve doğrulanabilir bilgi güncelleme | COMPLETED · I01–I04 PASS |
| Sonraki | 08 | Nihai MCP ve kurumsal kullanım kabulü | Bu dosyanın dışında; yeni kullanıcı talimatı gerekir |

**07 iptal/ertelendi: bu yol haritasından çıkar.** Sürekli çalışan kurumsal sunucu, otomatik AI derleme döngüsü, daemon/service deployment, webhook, otomatik yayın veya LDAP/SSO geliştirme yok. Mevcut periyodik kaynak kontrolünü bozma; 06 yalnız kullanıcı tarafından başlatılabilen artımlı güncelleme ve gerekli iç mekanizmaları kapsar. ODI için yalnız Smart Export XML (mevcut güvenli XML/ZIP importu dahil); canlı ODI repository, ODI DB bağlantısı, profil, kimlik bilgisi, ODI ajanına bağlanma veya runtime log okuma yok. 11g/12c destek sınırları korunur. Canlı Oracle için mevcut onaylı GPU DEV TCP bağlantısı yeterli; TCPS/Wallet geliştirmesi veya kabulü yok.

Her aşamanın kabul senaryolarını kod değişikliğinden önce dondur. Aynı anda yalnız tek alt aşama ACTIVE. Önce o aşamanın tüm zorunlu kapılarını kapat, kanıtlarını kaydet ve doğrulanmış normal commit/push yap; sonra sıradakine otomatik geç. Her geçişte tekrar kullanıcı onayı isteme. FAIL/BLOCKED/NOT_RUN varsa kabulü düşürme, sonraki aşamaya sıçrama; mevcut aşamada bağımsız düzeltmeleri bitir, kalan engeli tek raporda kaydet ve dur. Kullanıcı kararıyla gerçek kapsam dışı bırakılmış maddeler ayrıca kayıtlı olmalı. 06 kabulünden sonra dur: 08 için görev üretme veya başlatma. 02C PAUSED_BY_USER olarak tarihsel kayıtta kalır; eski 29 vaka ya da tam proje model taraması bu görevde tekrar başlatılmaz. 08'de yeniden değerlendirilecek nihai kalite/kurum kabulü açıkça belirtilir, örtük PASS verilmez.

### 13.12.2026 çalışma kaydı

04A.1 geliştirmesi a6ed5c0 tabanlı bağlı çalışma ağacında. Canlı GPU DEV envanteri 2.753 nesne saydı ve seçilen 2.569 nesnenin 2.534 tanımı edinildi. Koruma filtresi 35 tanımı dışarıda bıraktı. Yapısal aday PARTIAL. Aynı snapshot üzerinde parser düzeltmeleri doğrulandı. 49 tablo tanımı için sözdizimi, bölümleme, LOB veya kısıt kapsamı açık. Gerçek model çağrısı sıfır.

Zorunlu S03 açık olduğundan çalışma 04A.1'de durdu. Commit ve push tamamlanma bekliyor. 04B, 05 ve 06 sırada. 08 onaylı yürütme sınırının dışında. [Sabit kabul sonuçları ve artifact kaydı](16_DOGRULAMA_SONUCLARI.md#aşama-04a1--tam-şema-kabulü)

### 13.12.2026 S03 hedefli düzeltme

35 dışlamanın tamamı yeniden incelendi. Yalnız yorum içinde eşleşen 32 nesnenin DDL'i güvenli yorum maskelemesiyle edinildi. SQL içerikli çok satırlı literal taşıyan üç paket gövdesi dışarıda. İlk snapshot ve hedefli girdilerle yerel adayda 2.566 DDL temsil edildi. Daha önce ayrıştırılamayan 49 tablo kolonlarıyla işlendi. Üç gövde nedeniyle S03 BLOCKED ve paket PARTIAL. Tam kriter kapanışı bekleyen 04A.1 değişiklikleri bağlı çalışma ağacında. [İnceleme ve yerel doğrulama](16_DOGRULAMA_SONUCLARI.md#s03-hedefli-inceleme-ve-yerel-yeniden-derleme)

### S03 son üç gövde

İki paket gövdesindeki eşleşmeler Oracle optimizer hint'lerindeki sorgu bloğu adlarına aitti. Yalnız doğrulanmış sorgu bloğu yorumları maskelendi. Gövdeler hedefli olarak yeniden edinildi ve yerel adayda 2.568 tanıma ulaşıldı. Son gövdedeki altı uzak veritabanı başvurusu SQL metninin etkin FROM ifadelerinde yer alıyor. Koruma filtresi bu gövdeyi dışarıda tutuyor. S03 BLOCKED. [Son kapsam kanıtı](16_DOGRULAMA_SONUCLARI.md#s03-optimizasyon-ipuçları-ve-son-gövde)

### S03 onaylı kapsam

Kullanıcı uzak veritabanı bağlantısı içeren tek paket gövdesini açıkça kapsam dışında bıraktı. Nesne sürümüne bağlı onay kaydı oluşturuldu. Güncel normal yönetim işi 2.568 kapsam içi DDL'in tamamını edindi. Dışlanan gövde pakette yer almadı. Sıfır model çağrısı, doğrulanmış paket ve 12 katalog örneğiyle S03 PASS. [Son kabul](16_DOGRULAMA_SONUCLARI.md#s03-onaylı-kapsam-kabulü)

### 04B başlangıcı

04A.1 commit'i aff62056514931e78aa77eaed8715db21ce583f3 olarak origin/main üzerinde doğrulandı. 04B, GPU 11g Smart Export başlangıç ölçümü ve dondurulmuş D01–D04 kapılarıyla başladı. Sonraki kabul için model çağrısı yok.

GPU 11g başlangıcındaki 1.092 açık kaydın 818'i giderildi. Nesne ve ilişki kanıtı kaybı sıfır. Gerçek 11g ve 12c XML normal yönetim hattında ve MCP'de, 11g ayrıca Edge'de doğrulandı. 274 açık kayıt gerekçeli kaynak, güvenlik ve kapsam sınırlarıyla izleniyor. [04B kabul kaydı](16_DOGRULAMA_SONUCLARI.md#aşama-04b--odi-smart-export-ve-lineage-kabulü)

### 05 başlangıcı

04B commit'i 1f490cbe9c4f6523609b8596397cffdaef53c2f6 olarak origin/main üzerinde doğrulandı. 05 araştırma ve aynı GPU/SKY korpusuyla başlangıç ölçümünden ilerliyor. [Bağlamsal arama teknik dayanakları](06_SQLITE_VE_ARAMA.md#aşama-05--bağlamsal-arama)

24 pozitif sorguda exact 8/8 ve kanıt 24/24 korundu. Bağlamsal FTS ve graph Recall@5 0,3333'ten 0,9583'e çıktı. Gerçek GPU/SKY worker akışında iki embedding isteği, sekiz vektör ve önbellek tekrarında sıfır çağrı ölçüldü. [05 kabul kaydı](16_DOGRULAMA_SONUCLARI.md#aşama-05--bağlamsal-arama-kabulü)

### 06 başlangıcı

05 commit'i 628c6f78f4fcea6b9bb08a32bc280b2423878d85 olarak origin/main üzerinde doğrulandı. 06 için I01–I04 senaryoları, önceki kaynak ve temiz tam referansla donduruldu. Aynı snapshot karşılaştırmasında nesne, ilişki, kanıt, ACL, FTS ve uyumlu vektör eşliği zorunlu. Değişiklik yokken yeni aday veya model çağrısı sıfır. Dar örnekte yalnız etki alanının ve yeni içeriğin işlenmesi ölçülür. Eksik erişim, belirsiz Oracle sinyali, ACL değişimi, sürüm uyuşmazlığı, döngü, eşzamanlı kaynak değişikliği, yeniden başlatma ve iptalde önceki geçerli aday korunur. Gerçek girdiler 04A.1 ve 04B adayları ile 05 SKY kaynak kesitinden gelir. Kontrol değişiklikleri yerel kopyalara uygulanır.

### Birleşik görev tamamlandı

04A.1, 04B, 05 ve 06'nın zorunlu kapıları geçti. GPU Oracle ve ODI yerel kesitinde aynı snapshot'ın temiz tam derlemesiyle nesne, ilişki, kaynak kanıtı, ACL ve FTS eşliği doğrulandı. Gerçek SKY no-op işi sıfır çağrı ve sıfır yeni paketle tamamlandı. Dar değişiklikte beş vektörün üçü korundu ve kalan ikisi tek embedding isteğinde üretildi. [06 kabul kaydı](16_DOGRULAMA_SONUCLARI.md#aşama-06--artımlı-güncelleme-kabulü)

Yürütme 06 kabulünde tamamlandı. 07 yol haritası dışında ve 02C tarihsel olarak kullanıcı kararıyla duraklatılmış durumda. Nihai MCP/kurum güvenliği, gerçek tam anlamsal kalite, tam vektör kapsamı ve yayın kabulü 08'in açık sınırlarıdır. 08 başlatılmadı.

### Ortak çalışma ve kabul disiplini

- AGENTS.md ve AI/00_DOSYA_HARITASI.md öncelikli. İlgili güncel kaynak, karar, güvenlik, model, retrieval, UI, paket, API ve işletim sözleşmelerini aşama bazında oku. AI/13_GELISTIRME_PLANI.md ve çelişen eski otomatik ilerleme/duruş/ODI/07 kayıtlarını bu son kullanıcı kararıyla uyumlu güncelle. Arşivleri aktif görev gibi çalıştırma. Güncel kurulu gpu-ai-skills ortak agent, Git, yazım, innova-kurumsal-web ve gerekiyorsa enterprise-work-context referanslarını kullan; ortak depoyu değiştirme.
- FastAPI, React/TypeScript, Ant Design, Lucide, SQLite/WAL, mevcut compiler/worker, ayrı salt okunur MCP ve beş mevcut araç korunur. GPU/SKY ayrı proje; Partner GPU bileşeni. Yeni harici vektör/graph DB, Redis, Celery, genel agent framework, yeni MCP aracı, framework rewrite yok. Model ve proje kimliği hardcode edilmez. Normal UI/API/worker yolunu kullan; yalnız bağımsız PoC teslimi kabul edilmez.
- Güvenlik: kaynak ve proje ACL'leri sorgu/sıralama/limit öncesinde uygulanır; kanıt, immutable snapshot, yetkili metadata-only Oracle erişimi, secret loader, onaylı origin ve ağ sınırları korunur. İş verisi SELECT, DDL/DML, arbitrary SQL, DB link çalıştırma, dış servis veri aktarımı, canlı ODI erişimi, PROD veya yetki genişletme yok. Sır, ham prompt/cevap, iç kaynaklar ve gerçek yerel paketler Git'e girmez. Runtime yalnız onaylı etkin paket ile izinli query embedding profiline erişir; yönetim anahtarı ve completion yok. Sır dosyalarını ajan okumaz/yazdırmaz; uygulama güvenli yükleyiciyle çözer.
- LiteLLM sınırsız; parasal bütçe/toplam istek kotası geri gelmez. Teknik timeout, token/context, rate-limit, sonlu retry, backpressure, cancel, checkpoint ve OUTCOME_UNKNOWN korunur. 04A.1 ve 04B'de sıfır gerçek model çağrısı; 05 ve 06'da yalnız dar, ölçümlü gerçek embedding smoke veya hedefli küçük değerlendirme. Tam GPU/SKY anlamsal analiz, on binlerce istek veya eski 29 vaka yok. Girdi değişmediyse geçerli fingerprint ile cache kullan. Gerçek çağrı sayısı, rol/model, süre, token ve mevcutsa maliyet ayrı kaydedilir. Bilinmeyen değer sıfır sayılmaz. Başarılı küçük sabit kabul senaryosu aynı sürümde üç bağımsız ardışık PASS sonrası durur; büyük gerçek veri edinimini ya da tüm regresyonu sırf üç tekrar için çalıştırma.
- Yalnız Cortex origin/main için normal commit/push onaylıdır. TLCSKY-11585 ve Türkçe ASCII commit başlığı/gerekli açıklayıcı gövde; gerçek remote/branch kontrolü, kullanıcı dosyalarını koruma. Force push, merge, global Git değişimi, diğer repo/Jenkins yazımı ve PROD dağıtımı yasak. Her aşama için AI/16_DOGRULAMA_SONUCLARI.md ve AI/18_ISLETIM_VE_KABUL.md içinde sabit kabul, ürün revizyonu, komut, fixture/gerçek ayrımı, sonuç, ölçüm, kalan sınır ve yerel güvenli artifact kaydı; ilgili karar/sözleşmeler güncellenir. Mevcut aktif görevin durum tablosu ve checkpoint'i güncel tutulur. Yerel ekran ve gerçek kaynak kanıtı Git'e eklenmez.

---

## Aşama 04A.1 — Oracle Tam Şema Edinimi ve Ölçeklenebilirlik

**Aşama 04A.1 | ONAYLI | 13.12.2026 | TLCSKY-11585**

Başlangıç: `mehmet-karacan/cortex`, `origin/main`, `a6ed5c09bfc9e5a5864f53d9ce2c0e26eb3115ea`. 04A, dar gerçek GPU DEV kabulüyle tamamlanmıştır; 03/03B kabulü ve 02C `PAUSED_BY_USER` kaydı korunur. Güncel uzak uç ve çalışma ağacını doğrula; yeni kullanıcı değişikliklerini koru. Bu bölüm birleştirilmiş aktif görevin ilk aşamasıdır.

#### 1. Hedef ve kesin kapsam

Kullanıcı, GPU DEV veritabanının tamamının metadata bakımından okunmasını ve Cortex'in doğrulanabilir kaynak snapshot'ı ile yapısal bilgi paketinin üretilmesini onayladı. Tek tablo veya birkaç nesnelik pilot bu görevin gerçek kabulü değildir. GPU DEV'in onaylı uygulama şemalarında, mevcut kimliğin erişebildiği tüm nesnelerin envanterini çıkar; desteklenen tüm metadata/DDL kapsamını eksiksiz edin ve mevcut parser ile işle. Bir şema için operatörün nesneleri küçük gruplara ayırıp onlarca kaynak oluşturması gerekmesin. Tam kapsam, sistem şemaları veya iş verileri dahil tüm fiziksel veritabanı anlamına gelmez. Yetki genişletme, başka kimlikle erişim veya sistem şemalarına tarama yok. Onaylı hedef kaydı gerçekten tüm hedeflenen uygulama şemalarını kapsamıyorsa farkı sayısal olarak göster; eksik kapsamı tam kabul etme. Güvenli erişim sınırında gereken operatör girdisini tek toplu engel olarak bildir.

Mevcut çalışan, onaylı GPU DEV Oracle Net TCP profili kullanılacak. **TCPS/Wallet/Thick, sertifika veya hat şifrelemesi geliştirmesi ve TCPS canlı testi bu görevin kapsamı veya kabul koşulu değildir.** Mevcut TCPS kodunu ve güvenlik kontrollerini bozma; çalışan TCP profiline zorla TCPS uygulatma. TCP erişimi hat şifrelemesi kanıtı sayılmaz. Mevcut onaylı hedef, proje, kullanıcı ve ağ sınırları geçerlidir; yeni hedef veya PROD erişimi yok.

**Sıfır gerçek LLM isteği.** Yapısal edinim, parser, ilişki çözümleme, deterministik indeks/arama ve aday paket. Embedding dahil model çağrısı, tam anlamsal analiz, 29 vakalık 02C koşumu, ODI, contextual embedding ve tam incremental bilgi motoru bu **alt aşamada** kapsam dışı. Webhook, otomatik yayın, LDAP/SSO, başka veritabanı motoru ve PROD dağıtımı bütün birleşik görevde kapsam dışıdır. Mevcut etkin bilgi paketini otomatik değiştirme.

#### 2. Başlangıç ve çalışma kuralları

- `AGENTS.md`, `AI/00_DOSYA_HARITASI.md`, ilgili 04A kararları, kaynak/işletim/güvenlik/UI sözleşmeleri ve `AI/16_DOGRULAMA_SONUCLARI.md`, `AI/18_ISLETIM_VE_KABUL.md` kayıtlarını oku. Önceki görevin tam metni başlangıç revizyonunda korunur. Önce gerçek ürün kodundaki sınırları yeniden üret. `oracle_metadata.py`, `oracle_sources.py`, `pipeline.py`, `source_checks.py`, snapshot/cache/lease ve compiler katmanlarını izle.
- Güncel ortak `gpu-ai-skills` içindeki agent/Git/yazım, `innova-kurumsal-web` ve gerektiğinde `enterprise-work-context` referanslarını gerçek konumundan kullan. Önceki görevde incelenen `SKYRSM/gpu-db-ddl-sync` revizyonu `d5c46d6eff90` ve ilgili metadata/state/manifest yaklaşımı referanstır; gerekirse güncel yerel kodunu incele. Referans repo/Jenkins işini değiştirme veya tetikleme. Yeni harici hizmet veya zorunlu dış senkronizasyon aracı ekleme.
- FastAPI, React/TypeScript, Ant Design, Lucide, SQLite/WAL, mevcut snapshot, worker, lease, checkpoint ve ayrı salt okunur MCP mimarisi korunur. Oracle sürücüsü management/worker'da kalır. GPU/SKY ayrı proje; kodda özel şema, nesne, adres veya kullanıcı adı gömülmez. Genel edinim mekanizması diğer Oracle kaynaklarına da uygulanabilir.
- Yalnız mevcut onaylı, sabit ve bind parametreli metadata SELECT/metadata API sorguları. İş tablolarında SELECT, örnek veri, DML/DDL, kullanıcı prosedür/fonksiyon çalıştırma, DB link üzerinden sorgu, Oracle job veya grant işlemi yasak. Sır dosyasını ajan okumaz/yazdırmaz; uygulama onaylı loader ile çözer. Sır, kurum DDL/kod, adres, ham metadata, ekran görüntüsü ve yerel veritabanı/paket Git'e eklenmez. Kurum yetkileri ve zorunlu araç izinleri aşılmaz.
- Doğrulanmış adımları Cortex `origin/main` hedefine normal commit/push ile kaydet. Repo, branch ve remote'u doğrula; TLCSKY-11585, Türkçe ASCII başlık, gerektiğinde açıklayıcı gövde. Force push, merge, başka repo yazımı, global Git ayarı ve PROD işlemi yok. Önceki kaynaklar, kayıtlar, aday ve etkin paketler korunur.

#### 3. Yapılacak işler

#### 3.1 Tam envanter ve sayfalı metadata edinimi

Başlangıç kodunda `MAX_OBJECTS=512`, `FETCH FIRST 513 ROWS ONLY`, `MAX_DDL=2_000_000`, `MAX_SNAPSHOT_BYTES=48*1024**2`, `session` toplam 75 saniye sınırı bulunuyor. Bu değerleri yalnız büyütmek veya sınırsız tek sorgu/oturum açmak çözüm değildir.

- Onaylı GPU DEV hedefinin izinli uygulama şemalarını ve erişilebilir nesne türlerini normal yönetim akışında belirle. Desteklenen türlerin tamamını sayfalı, kararlı sıra ve güvenli bind parametreleriyle listele. Benzersiz owner/type/name/object kimliği, quoted identifier, case, paket spec/body ve aynı adlı farklı şema/tür ayrımı korunur. Sayfa sınırında kayıt atlama/tekrar yok. Dahili sistem/geri dönüşüm nesneleri ile kapsam dışı türleri açıkça sınıflandır; desteklenmeyen türleri sessizce gizleme. Şema bazında gerçek sözlük envanteri ve seçili kapsam muhasebesi oluştur. Büyük yorum ve bağımlılık listelerinde de 512 satır gibi sınırlarla veri kaybetme; sayfalama ya da açık eksik kapsam.
- Envanter, DDL, PL/SQL, yorum ve bağımlılık edinimini sonlu, ölçülü gruplara böl. Bağlantı ve sorgu başına timeout, sınırlı bellek, ölçülü fetch ve paralellik/backpressure, iptal ve lease kontrolü devam eder; 75 saniye bütün şema için ölümcül toplam süre olmasın. Grup bazında oturum yeniden açılabilir. Büyük LOB'ları parça parça güvenli okuma, içerik adresli disk store ve atomik yazım kullan. Tek DDL/snapshot boyutu ile ilgili gerçek parser/ingest/transport sınırlarını uçtan uca incele; yalnız adaptör sınırını yükseltip aşağı katmanda kesme yapma. Gerçekten desteklenmeyen büyük nesne açık gerekçeli eksik kayıttır, metni sessizce kesme veya başarı sayma. Disk/iş yükü sınırı, kullanıcıya açıklayıcı hata ve güvenli devam.
- Mevcut destekli tablo, kolon, PK/FK/constraint, indeks, view, sequence, synonym, package spec/body, procedure, function, trigger, yorum ve bağımlılık metadata'sını koru. Mevcut sözlükten görülebilen diğer nesne türleri için envanter ve destek durumu kaydet; yeni genel parser ailesi geliştirme. Gizli/uzak/wrapped/invalid/erişilemeyen tanımlar mevcut güvenlik politikasına göre açık kapsam durumuyla ayrılır; sahte ilişki ve sessiz veri kaybı yok.

#### 3.2 Kalıcı ilerleme, kesinti ve tutarlılık

- İşe özgü immutable kapsam/target/profile/source versiyonu, envanter manifesti, bekleyen/tamamlanan/hatalı nesneler, içerik hash'leri, güvenli checkpoint ve yeniden başlatma durumu mevcut yönetim store'unda ve repo dışı artifact alanında saklanır. Eski lease sonucu yeni işi etkileyemez. Aynı işte resume ile tamamlanmış sağlam edinimler tekrar GET_DDL çağrısına gönderilmez; hash ve kapsam doğrulaması gerekir. Ağ hatası, iptal, süreç yeniden başlatma, bağlantı yenileme ve geçici hata için sonlu tekrar ve kullanıcıya anlamlı durum.
- Canlı Oracle eşzamanlı değişebilir. Envanter başlangıç/bitiş kontrolü ve edinilmiş nesne kimliği/metadata sinyali doğrulaması; tutarsızlıkta yalnız etkilenen grubu güvenli yeniden edin veya işi açık/kısmi/hatalı bırak. Tek SCN garantisi doğrulanmadıkça iddia etme. LAST_DDL_TIME eşitliği içerik eşitliği değildir. Değişiklik sinyali yokken kesin UNCHANGED üretme. Tamamlanan DDL içeriği hash'lenir; geçici veya erişilemeyen nesneyi silinmiş varsayma. Kısmi veya tutarsız iş önceki tam paketi ezmez. Eski paket, cache ve source check semantiği korunur.
- Periyodik 10/15/30/60 dk ve manuel kontrol büyük envanter için de sayfalı/ölçülü çalışır; her yoklamada tam DDL çekme veya AI işi yok. `UNKNOWN` ve `POSSIBLY_CHANGED` gerçek anlamıyla kalır. Tam incremental içerik doğrulama ve otomatik analiz sonraki görevdir.

#### 3.3 Normal uygulama akışı ve teslim edilen bilgiler

- Kaynaklar'da mevcut Oracle profili, şema seçimi, yapısal tarama ve kaynak kontrolüyle tek bir tam kapsamlı iş başlatılabilsin. Seçili izinli şema(lar), toplam keşfedilen nesne, desteklenen, edinilen, hariç, erişilemeyen, hatalı, ayrıştırılan/tam-kısmi, açık bağımlılık ve oluşan paket görünür. Gerçek sayılar ve iş/nesne kapsamına dayalı ilerleme; tahmini yüzde veya sahte tamlık yok. 03B görsel aşama akışı, iptal/devam ve geçmiş korunur; büyük liste scroll/sayfalama ile sınırlıdır. Büyük şema için teknik sınır mesajı operatörü manuel parçalamaya zorlamaz.
- GPU DEV'in gerçek tam yetkili uygulama kapsamı için deterministik snapshot, manifest, DDL/spec-body ve metadata kanıtları, yapısal aday bilgi paketi üret. Çıktı mevcut güvenli yerel artifact düzeninde saklanır; seçili kaynağın kapsam ve paket kimliği üzerinden Bilgi Keşfi ve Genel Bakış'tan erişilir. Mevcut artifact erişimi yeterliyse ayrıca dışa aktarma UI/ZIP özelliği icat etme. Nesne tanımı, sütun, kanıt konumu ve ilişkiler gerçek kaynakla örneklem kontrolü; referans GPU DDL Snapshot'ı ile ortam farkı dikkate alınarak karşılaştırma. Canlı ve Git snapshot kanıtları ayrı tutulur; aynı ortam varsayımı veya sessiz iki kat sayım yok. Yeni canlı kaynak ekleme mevcut kaynakları silmez; mevcut kapsamla kesişme varsa bilinçli seçim/uyarı.
- Kaynak envanteri ile parser'daki teknik nesne (kolonlar vb.) sayaçlarını birbirine karıştırma. Her keşfedilen in-scope kaynak nesnesi için edinim sonucu muhasebeleştirilsin. Gerçek kapsam açıkları sınıflandırılsın: yetki/kaynak/sistem hariçleri, destek dışı tür, parser veya ürün hatası. Kapasite/sayfa/timeout kaynaklı atlanan nesne kabul edilmez; giderilebilir edinim hatası sonraki göreve taşınmaz. Kaynakta gerçekten eksik/erişilemeyen veya güvenlik gereği hariç tanımlar dürüstçe raporlanır; kapsamın tamamı okunamadıysa `PARTIAL`/`BLOCKED` sonucu başarı diye yazma. Kullanıcıya tam erişilebilir uygulama metadata kapsamının ne olduğu ve gerçekten edinilen miktar gösterilir.

#### 4. Sabit kabul kapıları

| Kapı | Zorunlu kabul |
|---|---|
| S01 | 512'yi aşan kontrollü Oracle envanteri (en az 1.500 benzersiz nesne, çok sayfa, farklı tür/şema, sayfa sınırı) kayıpsız ve tekrarsız işlenir. Büyük DDL ve toplam snapshot eski sınırlarını aşan uygun kontrollü veriyle uçtan uca edinim, parser ve kanıt kontrolü; bellek/disk/sorgu ölçümü. |
| S02 | Ağ/süreç kesintisi, iptal, lease değişimi, restart/resume ve eşzamanlı metadata değişimi kontrollü senaryolarda doğrulanır. Sağlam tamamlanan DDL'ler gereksiz tekrar edilmez, tutarsız/kısmi paket eskisini ezmez. Kaynak yoklaması büyük kapsamda da model işi ve tam DDL çekimi açmaz. |
| S03 | **Gerçek GPU DEV tam yetkili uygulama şeması edinimi** mevcut onaylı TCP bağlantısıyla normal UI/API/worker üzerinden tamamlanır. Tek nesne kabulü veya 512 nesnelik kesit geçerli değildir. Şema/tür bazında sözlük envanteri ve edinim sonucu eşliği, bütün desteklenen erişilebilir nesnelerin snapshot ve yapısal paket teslimi, gerçek eksiklerin açık listesi, örnek DDL/kanıt/ilişki kontrolü. Gerçek LLM çağrısı 0. Kaynak kapsamı veya erişim yetersizse açık kabul; başka hedefle ikame etme. |
| S04 | Mevcut kurumsal UI, Oracle/Bitbucket/DDL/ODI/belge kaynak regresyonu, güvenlik/proje izolasyonu, migration, yönetim/runtime/Edge testleri, TS/Vite ve mevcut beş salt okunur MCP aracı doğrulanır. Sabit küçük sayfalama/resume senaryolarında aynı revizyonda üç bağımsız ardışık PASS; tek gerçek tam GPU DEV başarılı edinimi yeterlidir. Tam şemayı sırf üç tekrar için tekrar indirme. |

Gerçek GPU DEV okuması yalnız onaylı metadata scope ve mevcut izinli bağlantıyla yapılır. Canlı DB'de test amaçlı değişiklik yapılmaz. Başarılı tam koşum sonrası tekrar tarama yok; yalnız gerektiğinde dar read-only örnek kontrol ve yerel artifact doğrulaması. Gerçek süre, sorgu/nesne sayısı, edinilen bayt, peak bellek veya elde edilemeyen ölçüm, başarısız nesne nedenleri, parser kapsamı ve sıfır model kullanımı kaydedilir. Kurum kapasite/izin sınırlarında güvenli dur; yapay başarı yazma.

#### 5. Kapanış ve sonraki aşama sınırı

- `AI/02_KARAR_KAYDI.md`, ilgili kaynak/UI/snapshot/işletim sözleşmeleri, `AI/16_DOGRULAMA_SONUCLARI.md`, `AI/18_ISLETIM_VE_KABUL.md` ve aktif göreve test komutu, commit, gerçek/fixture ayrımı, şema ve tür bazında güvenli toplu ölçümler, PASS/FAIL/BLOCKED/NOT_RUN, güvenli yerel artifact konumu ve açık sınırlamalar ekle. Kurum içi nesne adı/DDL ve sırları Git'e yazma.
- **S01–S04 tamamlanmadan COMPLETED yazma.** Eksikleri aynı görevde düzelt. Dış engelde bağımsız işleri bitir ve açık kapıyı kaydet. Kullanıcı kapsamı değiştirmedikçe kabulü küçültme. S01–S04 geçince 04A.1 kabulünü kaydet, doğrulanmış commit/push yap ve aşağıdaki 04B aşamasına geç. Bu geçiş kullanıcı tarafından bu birleşik dosyada önceden onaylanmıştır. Canlı ODI, yeni MCP ve kurumsal dağıtım açılmaz.

---

## Aşama 04B — ODI Smart Export XML Ayrıştırma ve Lineage İyileştirmeleri

### Hedef ve başlangıç kanıtı

04A.1 kabulü kapandıktan sonra başla. Mevcut ODI 11g/12c parser ve XML importu korunarak gerçek GPU 11g Smart Export içindeki kanıtlanabilir veri akışı, koşul ve dönüşüm ilişkileri iyileştirilecek. **Yalnız XML dosyası; canlı ODI repository yok.** Mevcut ZIP desteği yalnız güvenli XML taşıma biçimi olarak korunur. SKY ODI export'u henüz mevcut değil; gerçek SKY ODI kabulü yapılmış gibi gösterme. 12c için mevcut gerçek izinli export varsa kullan, yoksa fixture ile regresyonu koru ve gerçek kabul sınırını yaz. Kullanıcı yeni dosya yüklemeden dış sistemden ODI veri toplamaya çalışma.

Başlangıç dayanağı: AI/16_DOGRULAMA_SONUCLARI.md içindeki 04A öncesi UI04 GPU ODI kabulü ve kapsam raporu, `1e3a533` revizyonu. Gerçek GPU 11g girdisinde 14.447 nesne, 24.633 doğrulanmış ODI bağlantısı, 153 eşleme, 294 benzersiz mantıksal okuma ve 153 mantıksal yazma raporlanmıştı. Açık kayıtlar: 35 join hedefi eksik (17 tablo, 18 kolon), 391 ifade/kolon dönüşümü (51 SnpPopClause, 189 SnpPopCol, 151 SnpPopMapping), 666 fiziksel ilişki (19 okuma, 22 yazma, 625 dönüşüm). 391'in 289'u filtre/parse problemi; kalan 102'si desteklenmeyen biçim veya çözümleme. Fiziksel 666'nın 396'sı mantıksal şema uyuşmazlığı, 270'i FILE teknolojisi. Bunlar geçmiş ölçümlerdir; tam olarak aynı hash/versiyonda yeniden baseline oluştur, güncel veriler farklıysa farkı kaydet. Kullanıcının gerçek XML dosyasını yetkili yerel kayıtlardan çöz; rastgele aynı adlı başka export'u kullanma. Önceki kanıtı silme.

### Uygulama

1. Mevcut parser, test_t06 ve lineage/coverage raporlarını, gerçek Smart Export yapısını ve izinli ODI dokümanlarını incele. 11g interface/dataset/step ve 12c mapping nesnelerini ayrı tanı; sürüm, internal ID, proje/folder, model/datastore/kolon, topology context, logical schema/physical schema eşleme kurallarını kaynaktan çıkar. XML nesnesinin kimliği, scope ve export manifesti korunur. XML güvenliği (XXE/DTD/external entity, entity expansion, ZIP path/size, gizli alanlar) ve sır filtreleri gevşetilmez. Kaynak SQL/ifade sadece parse edilir, çalıştırılmaz.
2. 35 eksik join referansında yalnız kanıtlı alternatif ilişki (ör. parent join metadata) varsa çöz; eksik hedef kolon tahmin etme. 391 ifade kaydını hata nedenine göre kümelendir; gerçek Oracle SQL ifade biçimleri, fonksiyon, koşul, dönüşüm, alias, şema nitelemesi, substitution/ODI makro ve placeholder, quoted identifier ve çoklu kaynak belirsizliğini incele. Parser AST veya güvenli sınırlı dil ile desteklenebilenleri çöz. Filtreyi kaldırarak tehlikeli veya çözümsüz metni VERIFIED yapma. Kanıt bulunmayan expression/operand/target UNRESOLVED veya CANDIDATE. Kaynak konumu ve ifade metninin güvenli referansı korunur. 666 fiziksel bağda mapping/model logical schema, context ve physical schema ilişkisini gerçek XML'den takip et; birden fazla context/ortam varsa açık scope, tahmin yok. FILE teknoloji için XML'de tanımlı fiziksel dosya/datastore ve yönü temsil et; dosya sistemine erişme veya dosya içeriği okuma. Eksik topology, uzak sunucu veya şema uyuşmazlığında kesin bağ uydurma. GPU/SKY veri akışlarını kodda hardcode etme.
3. Önce/sonra aynı gerçek GPU XML'de nesne, ilişki-kanıt çiftleri, read/write/transform ve açık kayıtlar için karşılaştırılabilir envanter oluştur. Her 1.092 başlangıç açığının sonucu: doğrulandı, kaynak eksik, erişim/kanıt eksik, bilinçli destek dışı veya ürün hatası. Ürün hatası giderilebilir durumdaysa sonraki aşamaya devretme. Kaynak eksikliği nedeniyle 1.092'nin tamamını doğrulanmış yapma hedefi yok; çözümün anlamlı doğruluk kazanımını ve yeni yanlış bağ sayısının sıfır olduğunu dondurulmuş örneklerle kanıtla. Mevcut geçerli nesne/kanıt/ilişki kaybı yok; düzeltilecek eski yanlış bağ varsa kanıt ve regresyonla gerekçelendir.
4. Normal XML yükleme → snapshot → yapısal derleme → Genel Bakış/Bilgi Keşfi ve mevcut MCP paket sorgusu ile gerçek XML'de kanıtlı lineage incelemesi. UI'da logical/physical kapsam, context ve unresolved durumlarını doğru göster; yeni ana ekran yok. Yapısal edinim ve parser için gerçek model çağrısı sıfır. Tam gerçek XML bir başarılı koşum yeterli, küçük fixture kabulünde üç bağımsız PASS.

### Kabul kapıları

| Kapı | Zorunlu kabul |
|---|---|
| D01 | Aynı GPU XML hash'ine bağlı tekrar üretilebilir baseline ve 1.092 açık kaydın neden/sonuç muhasebesi; 11g/12c güvenli import ve mevcut nesne/kanıt regresyonu. |
| D02 | Dondurulmuş olumlu/olumsuz join, expression, alias, koşul, mapping, logical/physical context ve FILE vakalarında kanıtlı bağlar doğru; eksik, çapraz scope ve belirsiz hedefler doğrulanmış olmaz. Giderilebilir parser/çözümleme hataları kapatılır; gerçek kaynak eksikliği gerekçeli kalır. |
| D03 | Gerçek GPU XML normal yönetim hattından işlenir. Önce/sonra ilişki-kanıt farkı, sınıflandırılmış açıklar ve seçili lineage kanıtı UI/MCP'de eşleşir; sıfır gerçek LLM çağrısı. SKY/12c gerçek veri yoksa ayrı NOT_RUN kapsam notu; zorunlu GPU kabulü yerine geçmez. |
| D04 | Yönetim/runtime/UI, XML güvenliği, ACL, kısmi paket ve önceki kaynak regresyonu; sabit küçük senaryolarda üç bağımsız PASS. |

D01–D04 geçince 04B'yi tamamla, commit/push ve 05'e geç. Canlı ODI geliştirmesini hiçbir aşamada başlatma.

---

## Aşama 05 — Contextual Embedding ve Akıllı Bilgi Erişimi

### Amaç ve araştırma

04B kabulünden sonra başla. Cortex'in mevcut yapısal/kanıtlı bilgi paketinden daha anlamlı arama ve bağlam üretmek; yeni genel LLM analiz motoru yazmak değil. 02C kalibrasyonunu yeniden açma. Mevcut exact/FTS/graph/vector retrieval, paket SQLite şeması, chunk ve embedding üretimi, cache, ACL ve beş MCP aracının gerçek kodunu ve benchmark'ı önce incele. Gerçek GPU DEV snapshot/ODI XML ile GPU ve mevcut SKY kaynakları kabul korpusu olabilir; mevcut onaylı paketler ve güvenli yerel kaynaklar kullanılacak, tam analitik model taraması yok.

Geliştirmeden önce güncel resmi veya orijinal kaynaklardan Anthropic Contextual Retrieval, Microsoft GraphRAG, RAPTOR, BGE-M3, Late Chunking ve RRF yaklaşımlarını araştır. Erişim mümkünse ilk kaynak/repo ve sürüm, fayda, model/altyapı gereksinimi, maliyet ve Cortex'e uygunluk matrisi oluştur. Tüm yöntemleri uygulama zorunluluğu yok. `Embedding-IT` alias'ının gerçek metadata ve smoke ile bilinen yeteneğine dayan; altta BGE-M3 varmış veya late-chunking/çoklu vektör destekliyormuş varsayma. Kurum dışına gerçek kod/metadata gönderme. Contextual Retrieval'in LLM ile her chunk'ı açıklama yaklaşımını doğrudan kopyalama; öncelik deterministik ve kanıta dayalı bağlamdır.

### Uygulama

- Chunk oluşturmayı semantik nesne sınırlarına uyumlu hale getir: Oracle schema/package/routine/table/column, Java/TS sınıf/metot/route, ODI mapping/step/transform, belge başlığı ve paragraf. Üst-alt hiyerarşi, gerçek nitelikli isim, bileşen/kaynak türü, snapshot ve kanıt konumu, yalnız doğrulanmış ilgili çağrı/dependency/iş kuralı bilgisi. Kanıtlı olmayan açıklama, model tarafından çıkarılmış olsa bile VERIFIED bağlamına dönüştürülmez; aday bilgi ayrı. DDL/kod/ifade kesitlerini token boyutu ve anlam sınırıyla parçalayıp komşuluk/parent kimliğini koru; büyük nesnenin sonunu sessizce kesme. Kaynak metin ve retrieval enrichment ayrı alanlarda, orijinal kanıt değişmez. Teknik bağlam ile iş anlamı ayrılır. Tekrarlı chunk/embedding üretimini önle, büyük bağlamı her nesneye kopyalama.
- Embedding girişinin sürümlü, deterministik canonical metni; hash kimliği, chunker/context sürümü, model alias/gerçek revision (bilinmiyorsa güvenli fingerprint), dimension, normalizasyon/mesafe, token/transport sınırı. Aynı geçerli girdi bir kez vektörlenir; mevcut cache ve job checkpoint korunur. Batch endpoint destekliyorsa ölçülü batch, tek istek/çok parça muhasebesi, timeout, retry, belirsiz sonucu körlemesine tekrarlamama. Farklı model veya dimension vektörleri karışmaz. Eski paket okunmaya devam eder, yeni indeks ayrı adayda hazırlanır, güvenli migration/activation sözleşmesi korunur. Fiyat/metadata bilinmiyorsa uydurma. Başlangıç araştırmasına dayanarak ayrı context-generation çağrısı gerekli görülürse otomatik tüm chunk'larda çalıştırma; bu görev deterministik context + küçük kontrollü kıyas ile sınırlandırılmıştır.
- Hybrid retrieval: exact/qualified-name ve FTS koru; doğal dil/terim sorgusunda vector adayları, kaynak/nesne filtresi, graph komşuları ve gerekiyorsa seçilmiş sıralama birleştirmesi (ör. RRF) ile kanıta bağlı sonuçlar. Exact nesne ismi için semantik benzerlik doğru sonucu aşağı itmesin. Aynı evidence/chunk tekrarını azalt, kararlı tie-break, proje ve ACL filtreleri limit/sıralama öncesinde. Graph genişleme yön/derinlik/sonlu aday ve token limitleriyle sınırlı; yanlış yön, uzak ilgisiz nesne, yabancı proje yok. Reranking yalnız mevcut onaylı yetenek ve ölçüm destekliyorsa; harici reranker/LLM completion runtime'a ekleme. Model geçidi yoksa veya indeks kısmi ise exact/FTS/graph güvenli fallback ve açık kapsam etiketi. MCP beş araç sözleşmesini koru, sadece geriye uyumlu isteğe bağlı metadata gerekirse ekle. UI arama ve kaynak kanıtı mevcut ortak standartla çalışır; yeni dashboard veya yeni ana menü yok.
- Benchmark geliştirmeden önce dondurulur. Önerilen sabit küçük gerçek veri seti: GPU ve SKY'dan en az 24 kanıtlı sorgu (exact isim, doğal dil iş/teknik davranış, cross-component ilişki, ODI yalnız mevcut GPU, homonim/yanlış hedef, eksik/negatif kapsam ve yetki). Yapısal kaynakla kanıtlanamayan iş kuralı için olumlu sonuç uydurma; beklenen kanıt ve alternatif geçerli sonuçları önceden kaydet. Eski baseline exact/FTS ve mevcut hybrid ile aynı corpus, ACL, k ve sorgu setinde kıyasla. Recall@5, MRR@10, kanıt eşliği, exact başarı, kritik yanlış/yabancı kanıt, sorgu gecikmesi, chunk/token/vektör sayısı ve model çağrılarını ayrı ölç. Başlangıçtan sonra hedefi değiştirme. Önerilen sabit kalite kapısı: exact ve mevcut doğru kanıtlar korunur, kritik yanlış/yetkisiz kanıt 0, hybrid doğal dil/çapraz ilişki alt setinde baseline'a göre en az bir ek doğru ilk-5 sorgu (baseline zaten tavandaysa tavanda kal ve MRR/kanıt eşliği gerilemesin), genel Recall@5 ve MRR@10 düşmez. Üç bağımsız küçük kabul koşumu; cache replay gerçek bağımsızlık kanıtı değildir, fakat deterministik fixture'da gerçek model tekrarına gerek yok. Korpusun tam vektörlenmesi bu görevin zorunlu koşulu değildir; mevcut uyumlu vektör cache'ini koru ve seçili temsilî kesitte küçük gerçek embedding partileriyle normal hattı doğrula. Büyük proje vektörleme/model çağrı sayısını önceden tahmin et ve ölç; tamamlanmamış tam proje kapsamını PARTIAL göster. Kalite geçmiyorsa aynı aşamada kök neden gider, metrik gevşetme yok.

### Kabul kapıları

| Kapı | Zorunlu kabul |
|---|---|
| E01 | Kaynak araştırması, mevcut baseline ve dondurulmuş benchmark; deterministic contextual chunk kimliği, parent/child/evidence, güvenli boyut ve ACL; mevcut kaynak parser ve paketin korunması. |
| E02 | Normal worker'da seçili gerçek GPU/SKY kanıt kesitleriyle desteklenen gerçek embedding profili doğrulanır; doğru dimension/fingerprint, batch/cache, restart/iptal ve uyumsuz profil/indeks reddi. Gerçek geçit yoksa ilgili canlı kapı BLOCKED. Tam proje model koşumu yok. |
| E03 | Exact/FTS/vector/graph kıyası sabit benchmark kapısını geçer; kanıt eşliği ve yetki negatifleri, current-only paket, partial/unknown ve model kesintisinde fallback. Gerçek veri ile sentetik sonuç ayrılır. |
| E04 | UI/API/worker ve beş mevcut MCP aracı, paket migration/aktivasyon sınırı, regresyon ve üç bağımsız küçük kabul. Ölçülen çağrı ve kullanım raporu; gereksiz tekrar yok. |

E01–E04 geçince 05 kabulünü kaydet, commit/push ve 06'ya geç.

---

## Aşama 06 — Artımlı Analiz ve Bilgi Güncelleme

### Amaç ve sınır

05 kabulünden sonra başla. Kaynak değiştiğinde her şeyi baştan taramak/AI ile analiz etmek yerine gerçek değişikliği tespit eden ve yalnız etkilenen bilgiyi yeniden üreten güvenli güncelleme motoru. Bu görev kullanıcı tarafından başlatılan manuel artımlı derleme ve mevcut worker entegrasyonudur. Mevcut kaynak kontrolü değişiklik bildirir; kendiliğinden sürekli AI tarama, sürekli çalışan kurumsal dağıtım (07), webhook veya otomatik yayın yok. Aktif runtime paketinin otomatik değiştirilmesi yok. 02C tam model kalite kabulü burada yapılmaz.

### Uygulama

1. Mevcut snapshot, job idempotency/cache, source_checks, analysis_plan, analysis_engine, contextual chunk/vector cache, compiler, graph/FTS ve release mekanizmalarını incele. Önce aynı korpusla tam yapısal derleme referansı ve kontrollü tam anlamsal fixture referansı üret. Snapshot/manifest tabanlı diff: ekleme, değişiklik, silme, rename/move ancak içerik/kimlik kanıtı ile, değişmeyen kaynak. Bitbucket commit ve dosya hash; Oracle onaylı metadata envanteri ve gerektiğinde seçili nesne içerik hash; ODI XML'de iç nesne kimliği + canonical içerik diff (tek XML değişince tüm ODI nesnelerini değişmiş sayma); belge dosya/bölüm hash. Oracle LAST_DDL_TIME tek başına kesin içerik eşitliği değildir, güvenli belirsizlik korunur. Sinyal belirsizse seçili kapsamı içerik kontrolüyle doğrula veya tam güvenli yapısal edinime düş; silme/izin kaybını karıştırma. Kaynak yok/erişilemiyor/eksik import ile gerçek silmeyi ayır. Kararlı, immutable önceki ve yeni snapshot, tam ve kısmi kapsam ayrımı.
2. Değişiklikten etkilenen nesneleri deterministik ilişki grafiği ve kanıt referanslarıyla hesapla: doğrudan nesne, parent/child, çağrı, FK/column, veri akışı, ODI eşleme, çapraz bileşen ilişkileri, bağlı iş kuralı/iddia, sentez grubu, contextual chunk ve embedding. Referans değişince karşı uç ve ilgili kanıtı yeniden değerlendir. Yön/derinlik ve closure gerçek relation semantiğine göre; döngü güvenli, kapsam sonlu. Sınırlı veya kanıtsız grafikte yanlış biçimde etkilenmedi varsayma; açık risk ve güvenli daha geniş yapısal yeniden derleme fallback'i. Değişmeyen kanıtı ve model sonucunu ancak source content/ACL/model/prompt/profile/chunker/parser/version/fingerprint eşleşiyorsa yeniden kullan. Model veya talimat değişikliği kapsamını sınıflandır, bütün projeyi sessizce yeniden analiz etme; önce gerçek etki/plan bildir. Yeni kaynağın analiz sonucu gerekli ise sadece etkilenen birimleri normal uzman/sentez/doğrulama hattında işle; kullanıcı ayrı bir tam model analizi başlatmadıkça geniş AI çalışması yok. Eski açık veya kısmi anlamsal kapsam otomatik tamamlanmış sayılmaz.
3. Silinen veya değişen bilginin eski entity/relation/evidence, FTS, vector, candidate summary, claim ve graph sonuçlarında hayalet kayıt bırakmaması; source scope ve ACL değişiminde eski erişim sızıntısı yok. Eski immutable paketleri tarihsel kanıt olarak koru, yeni aday paket atomik ve tutarlı oluşturulsun. Kısmi/başarısız/cancelled güncelleme mevcut tam geçerli paketi ezmez, eski aktif runtime hizmet verir. Yayın yalnız mevcut yetki ve paket doğrulama/aktivasyon kapısıyla operatör kararıyla. Başarılı incremental sonucu aynı yeni snapshot'tan temiz tam referans derlemeyle mantıksal olarak eşdeğer (teknik job/timestamp/id farkı hariç); entity, relation, evidence, ACL, FTS ve uyumlu vector fingerprint setleri karşılaştırılır. Model fixture ile semantik eşlik; gerçek model nondeterminism varsa kanıtlı anlam ve kapsam kıyası, bit düzeyinde eşitlik iddiası yok. Eklenen/güncellenen/kaldırılan/yeniden kullanılan/yeniden analiz edilen sayıları gerçek kayıtla hesapla.
4. Normal Kaynaklar/Derlemeler akışına kullanıcı kontrollü 'Artımlı Güncelle' (veya mevcut tarama menüsünde uygun seçenek), önceki güvenli baseline, fark ve etki özeti, gerçek ilerleme ve yeniden kullanım ölçümleri. Baseline yoksa ilk yapısal derleme; uyumsuz parser/model/şema varsa kullanıcıya açık gerekçe ve güvenli plan, otomatik büyük AI taraması yok. Kaynaklar periyodik kontrolü devam eder; değişiklik yokken yeni derleme/model çağrısı yok. Kesinti, lease fencing, idempotency ve restart/resume; tamamlanan iş parçalarını doğrulamadan yeniden gönderme. Bir kaynak hatası bağımsız kaynağı bozmasın; tam aday kapısı gerektiren eksik kapsam açık kalır. Artımlı işlem kaynak yapılandırmasını, onaylı bağlantıyı ve geçmişi korur.
5. Dondurulmuş test matrisi: no-op, tek dosya/metot, PL/SQL package/kolon, silme, rename, çapraz bileşen bağı, ODI XML tek mapping, Oracle metadata sinyali belirsizliği, değişen ACL, model/talimat/chunker sürümü, cycle, failed acquisition, concurrent change, restart/lease/cancel ve eski paket korunması. Gerçek GPU/SKY kaynaklarının yerel izinli kopyalarından güvenli kontrollü değişiklik üret; gerçek Bitbucket'a push veya GPU DEV'e DDL/DML yok. Sabit önce/sonra snapshot'ı aynı tam referansla kıyasla. En az bir gerçek GPU Oracle snapshot kesiti ve gerçek GPU XML kesiti, SKY uygulama/DDL kesiti kullan; tam canlı GPU DEV'i tekrar okumak gerekmez. Model tarafında controlled fixture ile çağrı sayısı ve invalidation; gerekli en küçük gerçek embedding smoke, yeni tam model taraması yok. No-op sıfır yeni model/embedding isteği, dar etki senaryosunda değişmeyen nesnelerin yeniden işlenmemesi ve tam referansa göre daha az yeniden analiz/embedding; süre ve iş miktarı raporlanır. Güvenli geniş fallback gerekli ise bunu hız kazanımı diye sunma.

### Kabul kapıları

| Kapı | Zorunlu kabul |
|---|---|
| I01 | Deterministik diff ve doğrulanabilir kaynak revizyonu: Bitbucket, Oracle metadata, ODI XML ve belge; no-op, ekle/değiştir/sil, rename, erişim kaybı ve kısmi kapsam ayrımı. |
| I02 | Etki closure, yeniden kullanım ve invalidation: dar değişiklikte yalnız etkilenen birimler, cache fingerprint ve ACL; silinen kayıt hiçbir güncel arama/graph/vector sonucu üretmez. Temiz tam referans ile mantıksal eşlik. |
| I03 | Normal UI/API/worker üzerinden artımlı aday üretimi, kaynak güncelliği, yeniden başlatma ve iptal; gerçek yerel GPU/SKY/ODI kesitleri ile güvenli karşılaştırma; mevcut aktif paket etkilenmez. No-op sıfır çağrı, dar etki ölçülen kazanç. |
| I04 | Yönetim/runtime/Edge, TS/Vite, güvenlik, paket ve mevcut beş MCP aracı; üç bağımsız küçük senaryo PASS, gerçek ve fixture ölçümleri ayrılır. Büyük gerçek model koşumu ve otomatik yayın yok. |

I01–I04 geçince 06 ve birleşik görev COMPLETED. Son doğrulanmış commit/push ile dur.

---

## Son Teslim ve Duruş

Aşama bazında durum tablosunu gerçek kanıtla güncelle. 04A.1, 04B, 05 ve 06 için kabul sonuçları, commit, önemli sayaçlar, önce/sonra kalite/çağrı ölçümleri ve açık kaynak/kurum sınırları raporlanır. 07'nin çıkarıldığını, ODI'nin XML-only olduğunu, 02C'nin tarihsel PAUSED_BY_USER durumunu ve 08 nihai MCP/kurumsal kabulünün kalan tek planlı aşama olduğunu AI/13_GELISTIRME_PLANI.md ve ilgili karar kayıtlarına işle. 08'de değerlendirilmek üzere nihai anlamsal kalite, gerçek tam vektör/indeks kapsamı, kurum güvenliği ve yayın kabulü sınırlarını açıkça kaydet; burada PASS verme. Başka aktif görev üretme veya başlatma. Sonuçları kullanıcıya bildir.
