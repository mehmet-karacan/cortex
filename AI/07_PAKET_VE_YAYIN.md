# Paket Ve Yayın Sözleşmesi

## 18.12.2026 yerel kullanım kararı

Günlük taramanın taşıma birimi tek SQLite dosyasıdır. Paket üst verisi ve kaynak parmak izleri SQLite içinde saklanır. Aşağıdaki dağıtım ve makbuz sözleşmesi tarihsel akış içindir. [Aktif görev](AKTIF_GOREV.md)

**Tarih:** 12 Aralık 2026  
**Durum:** Uygulama öncesi bağlayıcı tasarım; üretim dağıtımı yapılmadı.  
**Makine sözleşmeleri:** `sozlesmeler/manifest.schema.json`, `sozlesmeler/manifest.ornek.json`, `sozlesmeler/knowledge.sql`.

## 1. Yayın Birimi

Her runtime tek projeye ve tek etkin bilgi paketine bağlıdır. GPU ile SKY ayrı dağıtılır; Partner, GPU paketinin `partner` bileşenidir. Yönetim uygulamasının FastAPI/React arayüzü, görev durumu veritabanı ve tek kalıcı derleme worker'ı runtime'dan ayrıdır. Runtime'a iş veritabanı sürücüsü, iş veritabanı bağlantı bilgisi veya derleyicinin kaynak erişim anahtarları konulmaz.

| Dosya | Zorunluluk | Görev |
|---|---|---|
| `manifest.json` | Zorunlu | Proje/paket kimliği, kaynak snapshot'ı, şema ve model uyumluluğu, hash, kapsam ve politika sürümleri |
| `knowledge.sqlite` | Zorunlu | Aynı snapshot'ın temizlenmiş nesne, ilişki, kanıt, chunk, FTS ve varsa vektörleri |
| `sbom.json` | İsteğe bağlı | Paket veya derleyici tedarik zinciri kaydı; yokluğu dış CI kanıtı ile ele alınır |
| `manifest.sig` | İmza politikası açıksa | Manifest'in tam UTF-8 baytlarına ayrık imza; güvenilen anahtar paketten alınmaz |

Asgari dağıtım iki dosyalıdır. Kaynak repolar, ham ODI export'u, `.env`, ayar şifreleme anahtarı, yönetim SQLite'ı, görev geçmişi, prompt oturumları ve erişim token'ları pakete girmez. Paket tüm çalışma verisini taşır; runtime eksik nesneyi ağdan veya eski paketten tamamlamaz. Paket kimliği DB hashinden türetilmez: önce atanır, DB içindeki metadata'ya yazılır; daha sonra kapalı DB'nin hash değeri manifest'e eklenir. Böylece kendine referans veren hash döngüsü oluşmaz.

## 2. Manifest Alanlarının Anlamı

| Alan | Kabul kuralı |
|---|---|
| `format_version` | Bu sözleşme için `1.0.0`; bilinmeyen major veya yapı reddedilir |
| `package_id`, `project_id` | DB `package_metadata` kaydı ve dağıtımın sabit proje kimliğiyle birebir eşleşir |
| `built_at` | UTC derleme zamanı; üretime alınma zamanı yerine geçmez |
| `source_snapshot.snapshot_id` | Paketin tüm tabloları, kanıtları ve model çıktıları için tek snapshot |
| `source_snapshot.items[]` | Mantıksal kaynak anahtarı, tür, sabit revizyon, içerik hash'i, bileşen ve varsa dağıtım işareti |
| `source_snapshot.production_status` | Yalnız doğrulanmış dağıtım kaydı varsa `current_deployment_verified`; aksi halde `unverified` |
| `compatibility` | Knowledge şema sürümü, MCP tabanı, runtime sözleşmesi ve uygulama yayın kimliği |
| `artifacts.knowledge` | Yalnız `knowledge.sqlite`, tam dosya SHA-256'sı ve bayt sayısı |
| `coverage` | Beklenen kaynak anahtarları, engelleyici sorunlar, çözülemeyen referanslar ve bilinen sınırlar |
| `security.visibility_policies` | Knowledge `visibility_policy` tablosuyla birebir aynı kapsam eşlemesi |
| `provenance` | Derleyici/parser/prompt sürümleri, model profili ve girdi envanterinin hash'i |

`source_manifest_sha256`, derleme girdilerinin belirlenmiş sırayla kanonik JSON gösteriminin hash'idir. Girdi envanteri kaynak anahtarı, tür, revizyon ve hash gibi sır içermeyen alanları kapsar; gizli bağlantı adresi veya parola içermez. Kanonikleştirme yöntemi derleyici sürümüyle sabitlenir: UTF-8, sıralı nesne anahtarları, boşluksuz ayraçlar, Unicode normalleştirmesiyle özgün kaynak adını değiştirmeme. Tam envanter yönetim tarafında korunur.

Vektör sözleşmesi knowledge şemasıyla aynı sınırı kullanır: `float32-le`, cosine, L2-normalize ve en çok 8.192 boyut. Manifest model alias’ı DB `model_alias` ile; güvenilir model/deployment kimliği `deployment_fingerprint` ile uzlaştırılır. `preprocessing_version` ile tokenizer sürümü farklı kavramlardır; metin temizleme/prefix/chunk biçimi değişikliği fingerprint’i ve vektör cache anahtarını değiştirmelidir. Alias aynı kalsa bile bu uyuşmazlıkta eski vektörler kullanılamaz.

JSON Schema tipleri ve zorunlu alanları denetler. Aşağıdaki çapraz dosya koşullarını tek başına kanıtlamaz:

1. Manifest'teki hash/boyut ile kapalı SQLite dosyasının gerçekten eşleşmesi.
2. Paket, proje, snapshot ve şema kimliklerinin DB'de yalnız bir metadata kaydıyla eşleşmesi.
3. Kaynak anahtarlarının tekil olması; `expected_source_keys` ile mevcut kaynak kümesinin, kayıtlı istisnalar dahil tutarlı olması.
4. Her source file'ın bir snapshot item'a, her kanıtın geçerli source file'a ve her ilişkinin mevcut iki nesneye bağlı olması.
5. Görünürlük etiketlerinin tanımlı olması; manifest ve DB politika kümelerinin tam eşitliği.
6. Chunk, özet, kenar ve vektörün aynı kaynak sürümünden türemesi; gereken bütün kaynak kapsamlarının korunması.
7. Varsa vektör sayısı, boyutu, byte düzeni ve model profilinin DB ile aynı olması.

Örnek manifest yalnız biçim örneğidir. Kimlikleri, revizyonları, hash'leri ve dosya boyutu sentetiktir. `activation_allowed=false` ve `production_status=unverified` değerleri bilinçlidir; gerçek PROD'un doğrulandığına ilişkin kanıt değildir.

## 3. Geçerli Uygulama Sürümünü Sabitleme

Bir repository'nin varsayılan dalındaki son commit, o anda çalışan PROD sürümü olarak kabul edilmez. ZIP dosya adındaki commit kısaltması kaynak snapshot'ını tanımlayabilir; tek başına dağıtım kanıtı sayılmaz. DB export'unun zamanı da uygulama yayınıyla otomatik eşleşmez.

Üretime etkinleştirme girdisi, kurum dağıtım kaydından alınan **uygulama yayın kimliği ve bileşen → revizyon eşlemesidir**. GPU çekirdek/Partner, SKY UI/mikroservis/DB/ODI kaynakları kendi mantıksal bileşenleriyle bu kayda bağlanır. Kısmi dağıtım varsa bileşen haritası bu gerçeği taşır; bütün kaynaklara hayali tek commit yazılmaz. Aynı GPU fusion reposunun backend, frontend ve Partner alt yolları benzersiz `source_key` ve `component_id` ile aynı sabit revizyona bağlanabilir; bu ayrım yeni proje yaratmaz. Kaynak türleri knowledge şemasıyla aynı `git`, `ddl_export`, `odi_export`, `document` sözlüğünü kullanır. Yalnız branch adı veya serbest metin bir onay notu yeterli değildir.

`activation_allowed=true` için dağıtım işareti, beklenen kaynak seti, uyumluluk ve yayın kapıları tamamlanmalıdır. Şema ayrıca `current_deployment_verified`, dolu `application_release_id` ve sıfır engelleyici sorun ister. Bu bayrak yetki belgesi değildir: hedef dağıtım denetleyicisi bütün kanıtları tekrar denetler.

Kaynak veya dağıtım kaydı eksikse paket **inceleme çıktısı** olarak üretilebilir; PROD için hazır gösterilmez. Runtime gerçek uygulamanın sürümünü kendiliğinden sorgulamaz. Dağıtım hattı `EXPECTED_PROJECT_ID` ve beklenen uygulama yayın işaretini güvenilir yapılandırmayla iletir; uyuşmazlıkta readiness kapalı kalır.

## 4. Derleme, Silinme Ve Mühürleme

Artımlı analiz derleme süresini azaltabilir; yayın her zaman kendi başına eksiksiz snapshot'tır. Eski paket üzerine eksik dosya yaması gönderilmez. Silinen veya kapsamdan çıkarılan bir nesnenin entity kaydı, iki yönlü kenarları, kanıt bağlantıları, chunk'ları, FTS kaydı, vektörü, türetilmiş özeti ve paketle ilişkili cache girdileri yeni yayından çıkarılır. Kaynağı silinen bilginin özette yaşamaya devam etmesi kabul edilmez.

Önerilen mühürleme sırası:

1. Worker yalnız kendine ait staging dizinine yazar; etkin paket değişmez.
2. Normalleştirme, parser, ilişkiler, kanıtlar, görünürlük, isteğe bağlı zenginleştirme ve embedding tamamlanır.
3. Kaynak kapanışı, silinme ve referans bütünlüğü kapıları çalışır. `CANDIDATE` semantik iddia `VERIFIED` yapılmaz; çözülmeyen kayıtlar açıkça sayılır.
4. Yazılabilir staging DB'de gerekli checkpoint yapılır; yayın biçimi `journal_mode=DELETE` olarak kapatılır. Bütün yazıcı bağlantılar kapatılır. `-wal`, `-shm` veya geçici journal'a bağımlı paket yayımlanmaz.
5. Şema allowlist'i, `foreign_key_check`, `integrity_check`, FTS/vektör eşleme kontrolü ve secret taraması tamamlanır. Tüm kontrol sonuçları raporlanır.
6. Kapalı DB için hash ve boyut hesaplanır. Manifest yazılır, şema/çapraz dosya denetimi yapılır; varsa ayrık imza üretilir.
7. Dosyalar ve desteklenen platformda dizin kaydı dayanıklı depolamaya aktarılır; staging için yazma yetkisi kaldırılır. Sonradan değişiklik yeni paket kimliği gerektirir.

SQLite'ın `immutable=1` seçeneği dosyanın değişmeyeceğini varsayar; dosya yine de değiştirilirse yanlış sonuç veya bozulma oluşabilir. WAL kullanan DB'yi bağımsız salt okunur görüntüye dönüştürmek için yayın öncesi DELETE journal biçimi tercih edilir. Bu nedenle `immutable=1` bir bütünlük doğrulaması veya dosya koruma mekanizması olarak kullanılmaz. [SQLite URI](https://www.sqlite.org/uri.html), [SQLite WAL](https://sqlite.org/wal.html)

## 5. Güvenli Etkinleştirme

### Dosya Yerleşimi

Dağıtım denetleyicisi `releases/<package_id>/manifest.json` ve aynı dizindeki `knowledge.sqlite` dosyasını değişmez birim olarak yönetir. Runtime yalnız bu dizinleri okur. `current.json` küçük bir kontrol kaydıdır: `package_id`, `manifest_sha256`, `application_release_id` ve artan `activation_sequence` içerir. Kullanıcı/model bu yolu veya paket kimliğini seçemez.

### Hazırlama Ve Doğrulama

Paket önce benzersiz bir staging dizinine alınır. İzinli dosya adları dışındaki içerik, symlink/hardlink, mutlak yol, üst dizine çıkış ve dosya adının büyük/küçük harf çakışmaları reddedilir. JSON boyutu, SQLite boyutu ve doğrulama süresi sınırlıdır. Manifest duplicate key içeriyorsa reddedilir. Doğrulayıcı, bu işlem için açtığı SQLite bağlantılarını final dizin taşımasından önce kapatır.

Hash **bütünlük** sağlar; dosyanın güvenilir kişiden geldiğini kanıtlamaz. İmzasız pakette de kimliği doğrulanmış yayın kanalı ve güvenilir dağıtım kaydından alınan beklenen digest gereklidir. Digest'in paketin yanındaki saldırgan tarafından değiştirilebilir metinden okunması kaynak doğrulaması değildir. İmza kullanılırsa güvenilen key ID/politika deployment yapılandırmasında tutulur; paket içindeki anahtara güvenilmez. İmza doğrulaması da kapsam ve uygulama uyumluluğu kapılarını atlatmaz.

### POSIX Ve Windows İçin Ortak Protokol

1. Tek yayın kilidi alınır. İstek, beklenen önceki `package_id` ve `activation_sequence` ile karşılaştırılır; arada başka yayın olmuşsa işlem çakışma hatası verir.
2. Hazır staging dizini aynı dosya sistemi içindeki **yeni ve mevcut olmayan** release dizinine taşınır. Var olan release dizini veya açık DB dosyası üzerine yazılmaz.
3. Yeni release'ten ayrı bir `PackageHandle` hazırlanır: doğrulanmış manifest, onun DB'si, politika kümesi ve model profili tek nesneye bağlanır. Uyumluluk/readiness kontrolü başarısızsa eski handle etkin kalır.
4. Yeni `current.json` geçici dosyaya yazılır ve kapatılır; aynı disk üzerinde atomik replace ile kontrol kaydı değiştirilir. Windows'ta kontrol dosyası açık tutulmaz. Sharing violation veya replace hatasında eski pointer korunur; yarım etkinleştirme başarılı sayılmaz. Platform/dosya sistemi atomik rename ve dayanıklılık koşulları test raporunda ayrı gösterilir.
5. Runtime yeni isteklere verilecek handle'ı tek süreç içi kilit altında değiştirir. Her istek başında **bir** handle alır; manifest başka, DB başka yayından okunmaz. Sürüm değişimi sırasında başlamış istek kendi eski handle'ıyla tutarlı biçimde tamamlanır.
6. Eski DB bağlantıları istek referansları sıfıra indiğinde kapatılır. Eski dizin ancak kullanım kalmadığı doğrulandıktan ve saklama politikasına göre kaldırılır. Windows'ta açık dosya silme/replace davranışına güvenilmez.

SQLite açık dosyanın yeniden adlandırılması veya kaldırılmasıyla ilgili riskleri açıkça belgeler. Bu tasarım yalnız küçük kontrol kaydını değiştirir; açık `knowledge.sqlite` dosyasına dokunmaz. [SQLite Bozulma Koşulları](https://sqlite.org/howtocorrupt.html)

Pointer ve süreç içi referans iki farklı ortam olduğu için aralarında evrensel tek transaction iddiası yoktur. Çökme sonrası yeniden başlatma yalnız tam, hash'i doğru `current.json` kaydını ve işaret ettiği release'i açar. Pointer yazıldıktan sonra süreç çökerse yeni süreç yeni release'i doğrular; geçici dosya veya pointer'sız staging etkin sayılmaz. Varsayılan minimum işletim tek runtime sürecidir. Çok replica gerektiğinde aynı paket digest'ine bağlı readiness ve kontrollü trafik geçişi eklenir; dosya değişimi bütün replica'ların aynı anda değiştiği anlamına gelmez.

## 6. Geri Alma Ve Cache

Geri alma, arşiv dosyasını etkin DB'nin üzerine kopyalamak değildir; aynı kabul/etkinleştirme protokolüyle eski bir **tam** paketi aday göstermektir. Adayın kaynak revizyonları halen çalışan uygulama yayınıyla eşleşmelidir. Uygulama kodu yeni sürümdeyken eski bilgi paketi tutarlılık kapısını geçemiyorsa önce uygulama/bilgi yayını birlikte hizalanır.

MCP yalnız geçerli paketi sunar. Araçlarda eski paket sorgulama veya kullanıcının bir arşiv seçmesi yoktur. `expected_package_id` eşleşmiyorsa `PACKAGE_MISMATCH` döner; eski snapshot'a sessiz yönlendirme yapılmaz. Cursor ve cevap cache'i paket, proje, sunucu tarafından doğrulanmış kapsam parmak izi, politika sürümü, araç ve kanonik argümanlarla ayrılır. Etkinleşmede eski cache yeni isteklerde erişilemez. Yetki iptalinde politika epoch'u değişir; kısa TTL tek savunma olarak görülmez.

## 7. Yayın Kapıları

| Kapı | Geçiş ölçütü | Bu hazırlıktaki durum |
|---|---|---|
| Paket biçimi | JSON Schema + manifest/DB/hash/policy eşitliği | Sözleşme hazır; ürün implementasyonu bekleniyor |
| Revizyon tutarlılığı | Kaynak seti gerçek uygulama dağıtımıyla eşleşir | PROD kaydı sağlanmadı; doğrulanmış sayılmaz |
| Kaynak kapanışı | Eksik dosya/silinmiş nesne/özet/vektör sızıntısı yok | Negatif senaryolar tanımlı |
| Yetkilendirme | Tüm araçlar ve cache scope izolasyonu sağlar | Ürün testi `NOT_RUN` |
| Platform geçişi | POSIX/Windows açık SQLite ve crash testleri geçer | Ürün testi `NOT_RUN` |
| Model uyumu | Alias, gerçek model revizyonu, boyut ve preprocessing aynı | Embedding varsayılan kapalı |
| Tedarik zinciri | Sabit bağımlılıklar, SBOM, secret scan, CI test kanıtı | Ürün CI'ı henüz yok |

Schema doğrulamasının başarılı olması runtime güvenliği, semantik doğruluk veya PROD uyumluluğu testinin geçtiği anlamına gelmez. Bu dosyanın uygulanması Codex geliştirme aşamasının işidir.
