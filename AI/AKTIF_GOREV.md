# Aktif Görev — Cortex Nihai Teknik ve MCP Kabulü

**Aşama 08 | TLCSKY-11585 | AÇIK | 17.12.2026**
**Başlangıç:** `dd5326cfcbe5d179e66c8df6a2ea2bd107b2ac9a` (14.12.2026, doğrulanmış Cortex `origin/main`).

F03 `PASS`. F01, F02, F04 ve F05 `BLOCKED`. SKY ODI `OUT_OF_SCOPE`. Depo ve dağıtım kayıtları dondurulmuş v16 adaylarıyla karşılaştırıldı. Linux runtime container derleme ve çalışma kontrolü Cortex GitHub Actions koşumunda geçti. [Nihai kabul raporu](16_DOGRULAMA_SONUCLARI.md#aşama-08--nihai-teknik-kabul)

`GPU-03` sabit kaynak hash'leri ve normal worker doğrulamasıyla `PASS` oldu. F02 için GPU Git, GPU DEV karma ve SKY Git kapsamlarının dondurulmuş v16 girdileriyle tam uzman koşumları başlatıldı. [F02 koşum kaydı](16_DOGRULAMA_SONUCLARI.md#f02--dondurulmuş-kaynaklarla-uzman-koşumu)

Oracle v16, `COUNT(*)` ve nitelemesiz `ROWNUM` için fiziksel kolon bağı aramıyor. GPU Git, GPU DEV karma ve SKY Git adaylarında toplam 373 açık yapısal DB kaydı çözüldü. Önceki nesne, ilişki ve kanıtlar korundu. 180.411 vektör yeniden kullanıldı. Geniş yayın için GPU'da altı, SKY'da üç zorunlu kaynak engeli sürüyor.

V16 gerçek hibrit koşumu üç ardışık tekrarda 12/12 olumlu ve 4/4 olumsuz vaka verdi. Üç Oracle DEV vakası dahil Aşama 05'in ilk beş ve kaynak kanıtı ölçütleri 24/24, exact ilk sıra 8/8 ve olumsuz 4/4. [Eksik kanıtlar](16_DOGRULAMA_SONUCLARI.md#eksik-kanıtlar)

## 1. Amaç ve yetki

Bu, Aşama 08'in nihai devam görevidir. Yeni aşama veya özellik açma. Mevcut Cortex'i gerçek GPU ve SKY kaynakları üzerinde doğrulanmış, güvenli, güncel bilgi paketi üreten ve ayrı MCP servislerinden kullanılabilen son teknik teslim durumuna getir. Önceki tamamlanmış aşamaları yeniden başlatma. Açık teknik sorunları sadece raporlamakla kalma; kök nedenlerini gider, test et ve aynı görevde devam et.

Kullanıcının 17.12.2026 tarihli kararıyla **SKY ODI ilk teslimin zorunlu kapsamından çıkarılmıştır**. SKY ODI desteği kodda korunur; eksik SKY ODI girdisi `OUT_OF_SCOPE` olarak kaydedilir, yayın/kabul engeli sayılmaz. Bu tek kaynak kapsamı değişikliğidir. GPU ODI zorunludur. Önceden kapsam dışına alınan 07, canlı ODI repository, LDAP/SSO geliştirmesi ve PROD yayını yeniden açılmaz. 02C'nin açık uçlu model kalibrasyonu `PAUSED_BY_USER` kalır; nihai anlamsal kabul için gerekli sabit gerçek vakaların hedefli tamamlanması bu görevdedir.

Doğrulanmış her iç adımın kodunu, testini ve kanıt kaydını TLCSKY-11585 önekli commit ile yalnız Cortex `origin/main` hedefine normal push yap. Mevcut yerel değişiklikleri ve diğer projeleri koru. Force push, dış repo push, PROD, kurum güvenlik onayı verme, uygulama DB'sinde işlem yapma ve yetki genişletme yasaktır. Mevcut depo ve dağıtım kayıtlarını kullan. Doğrulanamayan kanıtları nihai raporda tek listede kaydet.

## 2. Başlangıç ve sabit kapsam

Repo kökündeki AGENTS.md, AI/00_DOSYA_HARITASI.md, AI/13_GELISTIRME_PLANI.md, AI/16_DOGRULAMA_SONUCLARI.md ve AI/18_ISLETIM_VE_KABUL.md üzerinden ilgili bölümleri oku. Güncel `origin/main`, mevcut çalışma ağacı, yerel paketler, job/checkpoint'ler ve doğrulama kanıtlarının hash/sürüm eşliğini kontrol et. Önceki aşama 04A.1, 04B, 05 ve 06 sonuçları ile 03/03B UI kabulünü tarihsel olarak koru.

| Proje | Zorunlu kaynaklar |
|---|---|
| GPU | gpu-fusion (backend, frontend ve Partner bileşenleri), gpu-db Git DDL, onaylı GPU DEV Oracle metadata snapshot'ı, mevcut GPU ODI 11g Smart Export XML |
| SKY | sky-microservis, sky-spring-ui, sky-db Git DDL; ODI kapsam dışı |

Partner ayrı proje değildir. GPU Git DDL adayı ve GPU DEV karma adayını farklı, açıkça tanımlı kaynak kapsamlarında değerlendir; aynı Oracle nesnesini iki kez birleştirip çelişkili kaynak üretme. Gerçek bir sürümle eşleştirilmeyen DEV/Git verisini PROD bilgisi sayma. Mevcut kaynakların seçili Git revizyonları, XML hash'leri ve erişim politikalarını temel al; kapsam veya revizyon farkı oluşursa eski/yeni kanıtı karşılaştır ve yalnız gerekli işi tekrar et. Sabit dizin, dil veya teknolojiye bağımlı proje varsayımı ekleme.

Mevcut v12 GPU Git 61.482/61.482 ve SKY Git 46.833/46.833 vektör kabulü, üç ardışık 12 olumlu/4 olumsuz gerçek hibrit sonucu ve v13 yapısal adayları geçerli başlangıç kanıtlarıdır. v13 için önceki ölçümde GPU 241 ve SKY 495 yeni eşsiz vektör girdisi belirlenmiştir; bu bir tahmindir, kesin üst sınır değildir. Son kapsamı yeniden ölç. Mevcut tüm doğrulanmış girdileri koru.

## 3. Tamamlanacak işler (aynı görev içinde sırayla)

### 3.1 Kaynak kapsamı ve yayın engelleri

- Aşama 08 v13 raporundaki altı GPU ve üç SKY zorunlu kaynak engelini kayıt türü, kök neden, kanıt ve etkisine göre ayır. GPU DB 12.828 ve SKY DB 27.802 bulgunun her birini bağımsız hata sayma; ortak parser/kural eksiklerini grupla. Aynı nedene tek genel çözüm ve regresyon testi yaz.
- Oracle DDL/PLSQL söz dizimi, constraint, supplemental log, tablo/kolon, paket/rutin, okuma-yazma, join, filtre, hesaplama ve dönüşüm lineage eksiklerini gerçek kaynaklarla gider. Export yönetim JSON'larını içerik ve işlevine göre doğru sınıflandır; teknik girdi muhasebesini gizleme.
- Backend, frontend ve Partner güvenlik filtresi işaretlerini incele. Güvenli normalizasyonla gereksiz yanlış pozitifleri gider; gerçek sır ve zararlı içerik karantinasını koru. Dinamik URL, Spring route, proxy/yol öneki, servis ve DB bağı için sürümle eşleşen kaynak kanıtını ara. Kesin ilişkileri doğru yönle üret.
- GPU pilotunda yerel takip edilen master kaynakları üzerinde dokuz yanlış alarm sözdizimiyle çözüldü. ODI profili yalnız 11g. Paket ve kalan kapsam için [pilot doğrulaması](16_DOGRULAMA_SONUCLARI.md#17-aralık--gpu-master-karantina-ve-odi-11g-pilotu) geçerlidir.
- Sonraki koşumda yedi dosya, yedi aynı kaynak içi rota ilişkisi, bir JSX ayrıştırma açığı ve bir Oracle tip bildirimi işlendi. Beş zorunlu yayın engeli için [güncel sonuç](16_DOGRULAMA_SONUCLARI.md#17-aralık--gpu-master-beş-yayın-engeli) geçerlidir.
- GPU bilgi paketi için mevcut gpu-fusion master kodu, gpu-db master DDL girdisi ve ODI 11g Smart Export kullanılır. YAML ve ağ yönlendirme dosyaları kaynak kapsamı dışındadır.
- GPU ODI 11g için mevcut Smart Export XML'i, native anahtar, alias/dataset, expression, mapping, physical/logical schema ve context bağlarını kullanarak çöz. XML'de gerçekten bulunmayan hedefi uydurma. Yerelde mevcut tamamlayıcı yetkili kaynakları araştır; canlı ODI bağlantısı kurma.
- Dinamik SQL, belirsiz hedef, eksik XML alanı, kaynak filtresi veya kanıtsız yönlendirme için sınırı açık kaydet. Kanıtsız ilişkiyi VERIFIED yapma. Var olan onaylanmış dışlama ve güvenlik politikasını uygula; salt sayaç düşürmek için zorunlu kaynağı isteğe bağlıya alma, blokeri gizleme, kabul kontrolünü gevşetme veya aday içeriğini elle düzenleme.
- Aynı gerçek kaynaklar üzerinde önce/sonra envanter, nesne/ilişki/kanıt kimliği ve açık bulgu karşılaştırması yap. Mevcut doğrulanmış kayıtlarda açıklanmamış kayıp, sahte ilişki ve yetki sızıntısı 0. Tüm kapsam içinde çözülebilen teknik engelleri kapat; gerçekten eksik kaynak, kanıt veya harici yetki varsa kalan kayıt ve gerekli girdiyi ayrı göster. Normal onay kapısının sonucunu ölç.

### 3.2 Gerçek uzman analizi ve anlamsal kalite

- Normal yönetim API → worker → keşif → teknoloji/bileşen uzmanları → sentez → bağımsız doğrulama → indeks → paket hattını kullan. GPU DEV karma adayı ve seçili GPU/SKY kapsamlarının tam anlamsal analiz boşluklarını tamamla. Önceden doğrulanmış işi geçerli hash, profil, talimat, efor ve kanıt eşliğinde tekrar kullan.
- Yapısal katalogdan çıkarılabilen olguları ayrı model çağrısıyla tekrar sorma. Birim ve benzer kaynakları güvenli kanıt sınırında gruplandır; model çağrısını yalnız anlamsal katkı gerektiren açık birimlere yap. Bağlam veya model cevabı doğrulaması eksikse ilgili birimi hedefle; tüm projeyi yeniden derleme.
- Gerçek model profili ve sürümünü yönetim ayarlarından al. Uzman, sentez ve bağımsız doğrulama rollerinin mevcut sözleşmesini koru. Gerçek çıktı ve kaynak kanıtı olmadan tamamlanmış durum verme; ANALYSIS_INCOMPLETE engelini gerçekten çöz. İş kuralları, hesaplama, kaynak-hedef lineage, çağrı/etki analizi ve test verisi taslağı gibi rol senaryolarında doğru bilgi ve kanıtı sınayarak sonuçları kaydet.
- Mevcut 02C sabit 29 gerçek vaka kaydını incele; nihai kaliteye bağlı önceki başarısız/eksik veya geçerliliğini yitirmiş vakaları hedefli tamamla. Tarihsel eşikleri, dondurulmuş vaka kimliklerini ve kaynak dayanaklarını düşürme; rastgele model yarışması veya yeniden kapsamlı kalibrasyon açma. Aşama 08'in 12/4 kaynağa dayalı MCP kabulünden ayrı olarak nihai üretilen yanıtın doğruluğunu ölç. Model iddiasını kendi kendisiyle doğrulanmış sayma.
- Model erişimi sınırsız bütçelidir; yeni toplam istek/para kotası koyma. Ancak gereksiz çağrı, sonsuz tekrar, her modelde tekrar ve tam projeyi defalarca analiz etme yok. Çağrılar ölçümlensin (model/rol, girdi-çıktı/cache tokenı, süre, durum, biliniyorsa maliyet). Gateway rate limit, model context ve gerçek güvenlik sınırlarına uy; checkpoint/resume ile başarılı işi yeniden çağırma. Süreğen hatada yöntemi düzelt; değişmeyen bir hatayı körlemesine tekrarlama. Sabit kabul üç ardışık başarı verdiğinde o koşumu bitir.

### 3.3 Tam güncel indeks ve bilgi paketi

- Nihai gerçek GPU Git, GPU DEV karma ve SKY Git kapsamlarına ait doğrulanmış paketleri normal üretim hattında hazırla. GPU/SKY proje izolasyonu, ayrı runtime kökü ve Partner'in GPU altında kalması zorunlu.
- Contextual Embedding, exact/FTS, graph ve vektörleri birlikte oluştur. Aynı kaynak, kapsam, ön işleme ve doğrulanmış LiteLLM dağıtım fingerprint'ine sahip vektörleri kullan. Yalnız yeni/değişmiş eşsiz girdileri çağır. Oracle DEV karma adayının açık gerçek embedding/model koşumunu tamamla. Değişen dağıtım kimliğini, vektör boyutunu veya kapsamı uyumsuz cache ile karıştırma.
- Her son adayda uygun parça/vektör kapsamı %100, 1.024 boyut ve normalize vektör (mevcut Embedding-IT sözleşmesi), manifest hash, SQLite bütünlüğü, FTS, kaynak kanıtı, yetki kapsamı ve güncel sürüm eşliği. Silinen bilgi aktif katalogdan kalkmalı; eski release ve önceki geçerli paketin güvenliği korunmalı.
- Artımlı işi temiz tam derleme referansıyla karşılaştır. Değişikliksiz işte yeni model çağrısı ve yeni paket 0. Rate limit, iptal, kesinti, yeniden başlatma ve lease değişiminde doğru checkpoint sürsün.
- Tek etkin güncel paket ilkesini koru. Aday paketi otomatik PROD kabul etme. Normal paket onay/yayın kontrolünü ve yerel test makbuzuyla gerçek geniş paket aktivasyonunu çalıştır; kapsamı açık adayı bypass ile aktive etme.

### 3.4 Son MCP, güvenlik ve işletim doğrulaması

- Ayrı GPU ve SKY runtime süreçlerinde gerçek nihai paketleri normal CLI/Streamable HTTP üzerinden aç. Mevcut beş MCP aracını gerçek istemciyle doğrula; Codex istemcisi ve desteklenen OpenCode yapılandırmasındaki açık entegrasyon sorununu araştırıp ürün kaynaklıysa gider. Gerçek sorgu profiliyle hibrit arama, exact önceliği, graph yönü, kaynak kanıtı, paket sabitleme ve model kesintisinde sözcüksel fallback; zorunlu hybrid isteğinde açık bağımlılık hatası.
- Aşağıdaki sabit kabul senaryolarını son paket sürümünde ve gerçek model ile tamamla. Üç tarihsel Oracle DEV arama vakasını Git adayına zorla uyarlama; doğru DEV snapshot/paket ve kaynak hash'leriyle çalıştır. Son kaynak kanıtı ve sonuç derecesini bağımsız doğrula.
- Runtime salt okunur SQLite bilgi katmanıdır. Canlı iş DB'sine bağlantı, kullanıcı SQL/DDL/DML veya shell çalıştırma yok. Yönetim/worker yalnız onaylı Oracle hedefinde sabit, parametreli metadata okuması yapabilir. SQL/INSERT yalnız taslak olarak üretilir; test verisi sentetiktir.
- Mevcut güvenlik kabul matrisinin tamamını aynı son ürün revizyonunda kapsayan kontrollü testleri gerçekleştir. Prompt ve SQL injection, yetki/proje/kanıt izolasyonu, sır sızıntısı, Host/Origin/auth, paket bütünlüğü, ZIP/XML/path saldırıları, SSRF ve sahte doğrulama negatiflerini koru. Önceki geçerli paketin korunması, yayın çatışması ve geri dönüşü doğrula. HTTPS/TLS'yi kurum şablonuna uygun, yerel kontrollü test veya mevcut yetkili non-PROD altyapıyla sınayarak yerel HTTP pilotundan ayır; kurum sertifikası/SSO/kurul onayı yoksa uydurma.
- UI mevcut kurumsal ikon–metin–renk, DataGrid ve audit standartlarını korumalı. Proje seçimi; Genel Bakış ve mimari harita; kaynaklar, toplu/seçili tarama; LiteLLM model/rol/efor ve talimatlar; derleme/analiz ilerlemesi ve gerçek model kullanım kayıtları; Bilgi Keşfi ve kanıt gösterimi gerçek son paketle incelensin. Yeni ekran/özellik açma; sadece gerçek hata ve kabul eksiklerini düzelt. Masaüstü, dar görünüm, açık/koyu tema ve temel klavye davranışlarını koru.
- Ayrı yönetim/runtime Python regresyonu, UI TypeScript/Vite derlemesi, ilgili Edge/Playwright testleri, bağımlılık kontrolleri ve güncel SBOM; mevcut ortamın izin verdiği container/CI kontrolü. Normal kurulum/çalıştırma komutlarını ve yeniden üretilebilir gerçek kabul kayıtlarını güncelle.

## 4. Değişmez nihai kabul kapıları

| Kapı | Son teknik kabul |
|---|---|
| F01 | GPU Git ve GPU DEV karma kaynaklar, GPU ODI 11g ve SKY Git kod/DDL normal gerçek akışta; gerekli gerçek model koşumları ve kapsam/kanıt eşliği tamam. SKY ODI kapsam dışı. |
| F02 | Son adaylarda tam uygun embedding kapsamı; doğrulanmış uzman/sentez/bağımsız inceleme kapsamı, eksik analizlerin doğru muhasebesi; kayıp kanıt, izinsiz içerik ve sahte VERIFIED bağ yok. |
| F03 | Nihai gerçek hibrit MCP, gerçek istemci, beş araç, aşağıdaki sabit eşikler ve üç ardışık başarı. Üç Oracle DEV vakası dahil. Üretken yanıt kalitesi ayrıca kanıtlanır. |
| F04 | Geniş son paketler normal yayın kapsamı ve bütünlük kapısından geçer, ayrı yerel test imzasıyla normal etkinleştirme/geri dönüş doğrulanır. Güvenilir kurumsal non-PROD makbuz ve güvenlik kararı ayrıca gerçek kanıtla değerlendirilir. |
| F05 | Son revizyonun tüm zorunlu yerel ürün testleri, gerçek UI, kapsam, güvenlik ve işletim kabulü geçer; F01–F04 kanıtları ile kapanış kaydı tamam. |

**Mevcut dondurulmuş kabulü değiştirme:**

- Aşama 08 korpusu: 12 olumlu (GPU 6, SKY 6) ve 4 olumsuz (ikişer) gerçek vaka. Her projede en az 5/6, toplam en az 11/12; olumsuzlar 4/4; kritik hata 0. Üç ardışık koşumda aynı eşikler geçmeli. Önceki 12/12 seviyesi korunmaya çalışılmalı.
- Aşama 05 korpusu: 24 olumlu, 4 olumsuz; exact Top1 8/8, kaynak kanıtı 24/24, Recall@5 en az 23/24; negatifler 4/4. Gerçek hibrit ölçümü ve üç tarihsel Oracle DEV vakası zorunlu; kontrollü/sentetik vektör veya yalnız lexikal sonuç gerçek hibrit yerine geçmez.
- Sabit vaka setleri, beklenenler, kaynak hash'leri, izin kapsamı ve eşikler ilk model çağrısından önce kontrol edilir. Sadece SKY ODI kapsam dışı kararı uygulanır; mevcut GPU/SKY kabul vakalarını silme/değiştirme/kolaylaştırma. Aynı son ürün revizyonu / doğrulanmış paket ve dağıtım kimliğiyle üç başarılı tekrardan sonra yeni tekrar yapma. Kod, kaynak veya model değişirse etkilenen kabulü yeniden doğrula; geçmiş geçişi güncel koşum gibi sunma.
- Birim testlerinin izole runtime'da çalıştırılanları gerçek sonuçlarıyla ayır; beklenen skip ile çözülmemiş skip'i karıştırma. Hiçbir zorunlu yerel test FAIL/BLOCKED/NOT_RUN kalamaz; kurumun dış bağımlı kapıları ayrı ve dürüst gösterilir.

## 5. Kapanış ve teslim

Her doğrulanmış adımda checkpoint, test komutu/sonuçları, kaynak ve paket özeti, gerçek model kullanım muhasebesi ile aynı aktif görevde ilerlemeyi kaydet; commit/push yap. Ham kaynak, iç ağ bilgisi, model promptu, parola/token, gerçek paket veya gizli veri Git'e taşınmayacak. Mevcut repo dışı güvenli yapılandırmayı uygulamanın secret loader'ı üzerinden kullan; yeni anahtar isteme veya sır dosyasını çıktıya alma.

Aşağıdaki belgeleri güncelle: AI/AKTIF_GOREV.md, AI/13_GELISTIRME_PLANI.md, AI/16_DOGRULAMA_SONUCLARI.md, AI/18_ISLETIM_VE_KABUL.md, kapsam kararı için AI/02_KARAR_KAYDI.md ve README.md. Tarihsel ölçümleri silme; güncel durumlarla çelişen eski özetleri, yanlış bağlantıları ve eskimiş kurulum komutlarını düzelt. Ortak skill repo'sunu değiştirme.

Son raporda F01–F05'in her biri için PASS/BLOCKED/NOT_RUN/OUT_OF_SCOPE ve somut kanıt; GPU/SKY kapsam ve yayın engellerinin önce/sonrası; gerçek model ve embedding muhasebesi; üç ardışık kabul tablosu; bağımsız runtime/UI/güvenlik testleri; son commit/push ve çalıştırma komutları bulunmalı.

**Duruş kuralı.** SKY ODI kapsam dışıdır. Güvenlik ve yayın kontrollerini koru. Teknik olarak tamamlanabilen her işi bitir. Tüm zorunlu teknik kabul geçerse teknik teslimi tamamlandı olarak kaydet. Eksik güvenlik kararı ve güvenilir non-PROD makbuzu gibi kanıtları `BLOCKED/NOT_RUN` olarak kaydet. Aşama 08 için `COMPLETED` yalnız F01–F05 geçtiğinde kullanılır. Açık teknik koşulların nedenini ve eksik kanıtı tek son raporda göster. Son doğrulanmış commit'i normal push ile teyit et. Yeni aşama başlatma.

## 6. Doğrulanmış adımlar

### 17.12.2026 · F03 nihai kabulü

Son ürün davranışı ve v15 adaylarında üç ardışık Git/ODI koşumu 12/12 olumlu, 4/4 olumsuz ve 0 kritik hata verdi. Ayrı GPU DEV adayının üç gerçek Oracle vakasıyla birleştirilen 05 sonucu üç kez ilk beş 24/24, kaynak kanıtı 24/24, exact ilk sıra 8/8 ve olumsuz 4/4. Gerçek Codex ve OpenCode aday doğrulaması, model kesintisi, proje/kanıt izolasyonu ve paket sabitleme geçti. F03 `PASS`. [Birleşik nihai kabul raporu](16_DOGRULAMA_SONUCLARI.md#aşama-08--nihai-teknik-kabul)

### 17.12.2026 · Geniş aday istemcileri ve gerçek GPU uzman sonuçları

Codex, son GPU ve SKY Git v15 adaylarını iki ayrı salt okunur yerel MCP sürecinde açtı. Her iki adayda beş araç, hibrit ilk sıra, kaynak kanıtı ve paket sabitleme geçti. OpenCode 2.5.1 aynı iki aday bağlantısını doğruladı. Adaylar etkinleştirilmedi.

Önceki GPU panelinde açık olan on vaka gerçek kaynak hash'i ve normal uzman hattıyla tekrar değerlendirildi. `GPU-04`–`GPU-11` geçti. `GPU-NAMESPACE-01` önceki tek vaka koşumunda yeni Qwen sözleşmesiyle geçti. Birleşik GPU işinde `GPU-03` ve `GPU-NAMESPACE-01` eşleşmesi bulunamadı. `GPU-03` iki sabit kaynak dosyasındaki ayrı gerçek hedefli işte de `FAIL_NO_MATCH` verdi. Beklenen yapısal okuma ve kaynak kanıtı `CANDIDATE` olarak korundu. Vaka bazında tarihsel ve güncel kanıt 28/29. Tam panel ve geniş uzman kapsamı açık.

### 17.12.2026 · Son GPU DEV karma paketi

v15 karma aday normal worker hattında 63.126/63.126 uygun vektörü DEV v14 indeksinden yeniden kullandı. Yeni embedding isteği 0. Paket, 1.024 boyut, L2, SQLite ve kaynak hash kontrollerini geçti. Normal onay `PACKAGE_COVERAGE_BLOCKED` döndürdü. Üç tarihsel Oracle DEV vakası güncel DEV kaynak hash'i ve eşdeğer kanıt konumuna bağlandı.

Bağımsız gerçek sorgu profili üç DEV vakasını üç ardışık koşumda ilk sırada ve beklenen kaynak kanıtıyla buldu. Üç yeni sorgu vektörü ve toplam 59 giriş tokenı ölçüldü. Bu üç vaka 05 toplamına DEV karma adayından eklenir.

### 17.12.2026 · DEV v14 ara indeksi ve iki dondurulmuş 02C odağı

Onaylı mevcut DEV snapshot, Git kod ve iki zorunlu GPU ODI girdisi ile v14 karma aday 63.126/63.126 vektöre ulaştı. 2.139 gerçek embedding isteğinde 6.425.329 giriş tokenı ölçüldü. Normal onay altı zorunlu kaynak engelini korudu. v15'in artımlı işi bu doğrulanmış ara indeksi temel alır. Dondurulmuş `SKY-JAVA-01` ve `GPU-NAMESPACE-01` vakaları gerçek uzman, sentez ve bağımsız doğrulamayla geçti. İki hedefli koşum 36 gerçek istek kaydetti. Geniş uzman ve 29 vaka kapanışı ayrı izlenir.

### 17.12.2026 · Runtime OCI taban imajı

Mevcut Python 3.13.17 slim tabanı Docker Official Image çok mimarili manifest özetine sabitlendi. Registry gövdesi, SHA-256 başlığı ve Linux amd64/arm64 girişleri doğrulandı. Bu ortamda container motoru ve kurum CI runner'ı erişilebilir olmadığından imaj derleme ve CI çalıştırma kanıtı `NOT_RUN`.

### 17.12.2026 · Runtime veri çıkışı ve yerel yayın kesintisi

Model sorgusu e-posta, telefon kalıbı veya uzun kişisel tanımlayıcı içerdiğinde embedding taşımasına geçmeden yerel sözcüksel aramaya düşer. Açık hibrit isteği bağımlılık hatası döndürür. Ayrı runtime ortamında 17/17 test geçti. Rol alanları ve kayıt dışı araçlar paket açılmadan reddedildi. Embedding isteğinde yalnız model hizmeti kimliği görüldü. Yayın testlerinde kayıt dışı SQLite görünümü engellendi. Sentetik yayın süreci pointer değişiminden hemen önce ve hemen sonra kesildi. Yeniden başlatılan runtime doğrulanmış tam paketi açtı. Kesilmiş süreçten kalan yayın kilidi, sürecin sonlandığı doğrulandıktan sonra operatör tarafından kaldırıldı. Geniş adayların yayın kapsamı bu testlerle değişmedi.

### 17.12.2026 · Kapsam ve başlangıç doğrulaması

`origin/main` ucu ve çalışma tabanı `dd5326cfcbe5d179e66c8df6a2ea2bd107b2ac9a` ile eşleşti. Ana yerel çalışma ağacındaki kullanıcı değişiklikleri korunarak mevcut Aşama 08 çalışma ağacı kullanıldı. Dondurulmuş 12/4 vaka dosyasının ve tarihsel hibrit raporun SHA-256 özetleri [önceki kanıt kaydıyla](16_DOGRULAMA_SONUCLARI.md#aşama-08--nihai-mcp-ve-yerel-kullanım) eşleşti. Eski v12/v13 adayları ve vektör önbelleği yerelde bulundu.

Başlangıç revizyonunda yönetim regresyonu 214 başarılı ve 7 ayrı runtime bağımlılığına ait atlama verdi. Ayrı runtime sözleşme ve MCP koşumu 14/14 geçti. TypeScript/Vite, 14 genel Edge senaryosu ve 3 ayrı Oracle/analiz fixture senaryosu geçti. Yönetim, runtime ve UI bağımlılık taramalarında araçlar bilinen açık bildirmedi. İki LiteLLM profili model kataloğuna erişti ve Embedding-IT kaydı görüldü. Bu adımın üretken model/embedding isteği 0. Son adaylara ait F01–F05 işlemleri açık.

### 17.12.2026 · Oracle Git DDL ve sürüm eşliği

Kapsam ve başlangıç kaydı `fa70832` olarak doğrulanan Cortex `origin/main` hedefine gönderildi. Normal yönetim API ve worker, aynı sabit GPU/SKY kaynak snapshot'larından v14 yapısal adaylarını üretti. Oracle export görünüm ve indeks ayrıştırması ile teknik envanter sınıflandırması eklendi. Kaynak, nesne, ilişki ve kanıt eşliği ile kalan kapsam [güncel doğrulama kaydında](16_DOGRULAMA_SONUCLARI.md#17-aralık--oracle-git-ddl-ve-yeniden-kullanım). Zorunlu kaynak engelleri GPU'da 6, SKY'da 3. Model işinden önce dondurulmuş kabul seti ve iki profilin dağıtım özeti eşleştirildi. Sabit girdide eski derleyiciye ait tamamlanmış işin dönmesi giderildi. Güncel vektör koşumu aynı yetkili kapsam ve dağıtımın doğrulanmış girdilerini kullanır.

### 17.12.2026 · Oracle kısıtları ve yerel MCP istemcileri

`69f2dc8` gönderimi doğrulandı. v15 yapısal işinde kısıt durumu, supplemental log ve basit indeks kolonları gerçek GPU/SKY Git kapsamlarında kanıtla işlendi. Geniş yayın retleri sürüyor. Codex, OpenCode ve TLS testleri ayrı etkin yerel pilotlarda geçti. Edge iki gerçek yapısal adayın 60 ekran durumunu kontrol etti. [Kaynak, araç ve test kaydı](16_DOGRULAMA_SONUCLARI.md#17-aralık--oracle-kısıt-ve-ek-log-kanıtları)

### 17.12.2026 · Birleşik Edge regresyonu

`db5fcd0` gönderimi doğrulandı. 13 yönetim senaryosundan sonra Aşama 03 senaryosu, sanallaştırılan kaynak seçicide ilk görünen satırların dışında kalan sabit kaynağı bulamadı. Test, aynı kaynağı seçicinin ad filtresiyle arayacak şekilde düzeltildi. Birleşik Edge koşumu 14/14 geçti. Kapsam, beklenen kaynak ve ekran doğrulamaları korundu.

### 17.12.2026 · Güncel Git indeksi ve ölçek kontrolü

`56db072` gönderimi doğrulandı. GPU ve SKY Git v15 adaylarında uygun parçaların tamamı 1.024 boyutlu ve normalize. Normal yayın onayı zorunlu kaynak kapsamı nedeniyle iki adayı da reddetti. Aynı girdilerle artımlı çalışmada iki projede de yeni paket ve model isteği 0. İlk geniş hibrit denemesi GPU'da kapasite sınırına takıldı. Düzeltilen arama, ilk tam koşumda dondurulmuş 12/4 ve Git/ODI kapsamına uyan 05 vakalarını geçti. Oracle DEV araması ve sonraki tekrarlar ayrı kanıtlanıyor.

### 17.12.2026 · Üretken yanıt ve uzman biçimi

`a827750` gönderimi doğrulandı. Git adaylarında kapasite düzeltmesinden sonra üç ardışık 12/4 koşumu tamamlandı. 05'in uygulanan 21 vakası her koşumda beklenen kaynak kanıtını ve ilk beşi korudu. Üretken yanıtta ilk 16 vakanın 14'ü geçti. ODI hedef etiketi ve yanlış namespace kontrolü için üç hedefli denemeyle kalan iki vaka geçti. Dondurulmuş kaynak ve vaka beklenenleri korunarak 19 gerçek sorgu-model isteği ölçüldü. Geniş uzman analizi ve Oracle DEV gerçek hibrit kontrolü bu adımın dışında açık kalır.

Qwen uzman isteklerinde görülen biçim retleri için yeni işlerin yapılandırılmış yanıt biçimi sabitlendi. Sunucu kanıt, kapsam, kaynak hash'i, ilişki yönü ve bağımsız inceleme denetimlerini sürdürür. İzinli yönetim geçidinde küçük gerçek şema isteği geçti. Önceden kuyruğa alınan iş kendi kayıtlı biçimiyle sürer.
