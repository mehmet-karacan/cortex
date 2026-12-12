# Kaynak İncelemesi Ve Doğrulanmış Hazırlık Bulguları

## 1. İncelemenin Kapsamı

İnceleme tarihi: **12 Aralık 2026**. Yedi açılmış kaynak arşivi ile `11g_SmartExport(1).xml` yerel olarak okundu. Sayılar `dogrulama/kaynak_incele.py` tarafından üretildi; ayrıntılı sonuç ve içerik bütünlüğü özetleri `dogrulama/kaynak_envanteri.json` içindedir. Bu belge, hazırlık sırasında gerçekten görülen kaynak biçimlerini derleyici tasarımına bağlar.

Yöntemler: düzenli dosya sayımı, uzantı ve yol sınıflandırması, dosyalardan oluşturulmuş toplu SHA-256 özeti, Python AST yapısının okunması, ODI XML üzerinde akış ayrıştırma ve sayısal kimlik tutarlılığı kontrolü. Java/SQL/TS işaretleri yalnızca belirli sözcüklerin bulunduğu dosyaları sayar; yorum veya test kodunu da içerebilir. Kaynak uygulamalar, veritabanı bağlantıları, SQL, Git kancaları, modeller ve embedding servisleri çalıştırılmadı.

Arşivler Git commit kimliğini veya PROD'da çalışan sürümü tek başına kanıtlamaz. Mevcut incelemenin sürüm statüsü `unverified` olur. Üretimle eşleştirme, yönetimde açık deployment kaydı ve bileşen başına sabitlenmiş revision bilgisiyle tamamlanacaktır.

## 2. Gerçek Dosya Envanteri

| Kaynak | Dosya | Bayt | Belirgin dosya türleri | Tasarıma etkisi |
|---|---:|---:|---|---|
| `katalog-mcp` | 59 | 734.016 | 41 Python | Yeniden kullanılabilecek ayrıştırıcılar ve örnek test davranışları var |
| `gpu-fusion` | 2.475 | 15.189.795 | 1.201 Java, 455 TSX, 392 TS, 72 SQL, 29 JRXML | GPU ve Partner alt bileşenlerini aynı proje içinde ayırmak gerekir |
| `gpu-db` | 5.654 | 7.771.437 | 3.202 SQL, 1.954 Markdown, 498 JSON | DDL ve bağımlılık JSON'u birlikte değerlendirilmeli |
| `sky-db` | 9.047 | 13.563.628 | 5.558 SQL, 2.675 Markdown, 814 JSON | Aynı adlı şemalar proje ve kaynak bağlamıyla ayrılmalı |
| `sky-microservis` | 6.810 | 101.824.427 | 1.461 Java, 4.977 JS, 35 JRXML, 36 Jasper | Paketlenmiş frontend çıktısı için açık dışlama gerekli |
| `sky-spring-ui` | 348 | 5.495.901 | 306 JS, 2 TSX, 2 TS | JavaScript ve Next.js sayfa/istek çözümlemesi gerekli |
| `arastirma` | 13 | 53.219 | 13 Markdown | Karar geçmişi ve araştırma; ürün davranışı için doğrudan kanıt sayılmaz |
| **Toplam** | **24.406** | **144.632.423** | ODI XML bu toplamın dışında | Tüm depoyu modele göndermek gereksiz |

GPU Java dosyalarının 731'i `src/main`, 465'i `src/test` altındadır; kalan beşi başka yollardadır. SKY Java dosyalarının 1.449'u `src/main`, 12'si `src/test` altındadır. Test materyali üretim davranışını kendi başına doğrulamaz; beklenen örnek davranış ve regresyon senaryosu olarak ayrı işaretlenmelidir.

### 2.1 İlk Yol Sınıflandırması

| Sınıf | Dosya | Anlamı |
|---|---:|---|
| `candidate_source` | 18.232 | Kaynak olabilecek metin; nihai indeksleme kararı henüz verilmedi |
| `generated_or_dependency` | 5.044 | Üretilmiş paket veya bağımlılık yolları |
| `test_material` | 737 | Test/fixture materyali |
| `other_or_asset` | 363 | Varlık, binary veya sınıflandırılmamış dosya |
| `tool_metadata` | 21 | IDE/Git benzeri araç metadata yolları |
| `sensitive_config_excluded` | 9 | Ortam/anahtar dosyası adı nedeniyle içerik zenginleştirmesi dışında |

Bu sayılar bir hazırlık sezgisinin sonucudur. Son derleyicide kaynak türüne özgü allowlist, boyut sınırı, içerik sınıflandırması ve maskeleme uygulanacaktır. `candidate_source` sayısını ayrıştırılmış dosya veya doğrulanmış varlık sayısı gibi göstermek hatalı olur.

**Somut tekrar riski:** `sky-microservis` içindeki 4.977 JS dosyasının tamamı `sky_backend/src/main/resources/static/_next/static` altındadır. Bunların, ayrıca verilen `sky-spring-ui` kaynaklarıyla ikinci bir frontend gerçekliği olarak indekslenmesi engellenmelidir. Dışlama kararı yol bazında açık kayda bağlanır; kritik kaynak yanlışlıkla dışlanırsa kapsam raporunda görünür.

## 3. Veritabanı Arşivlerinin Yapısı

Her iki DB arşivinde şema altında `_manifest.json`, nesne dizinleri, `ddl.sql`, paket/tip için `spec.sql` ve `body.sql`, ayrıca `dependencies.json` dosyaları vardır. Bağımlılık JSON'larında `schema`, `object`, `depends_on`, `used_by` anahtarları görülmüştür. Son iki liste aynı ilişkiyi ters yönden tekrar edebileceği için toplanıp tekil kenar sayısı diye sunulamaz.

| Kaynak/şema yolu | Manifest'in bildirdiği nesne | TABLE | VIEW | PACKAGE | Diğer dikkat çeken türler |
|---|---:|---:|---:|---:|---|
| GPU `gpu_user` | 2.455 | 1.086 | 130 | 40 | 570 SEQUENCE, 568 INDEX, 42 TRIGGER, 16 TYPE |
| GPU `innova_odi` | 320 | 84 | 1 | 10 | 209 INDEX, 9 SEQUENCE, 7 TRIGGER |
| SKY `innova_odi` | 576 | 410 | 4 | 7 | 108 INDEX, 31 SEQUENCE, 10 PROCEDURE, 4 FUNCTION |
| SKY `ttbp` | 3.734 | 1.271 | 193 | 75 | 1.516 INDEX, 571 SEQUENCE, 64 PROCEDURE, 19 FUNCTION, 1 MATERIALIZED VIEW |

Bu tablo manifest beyanıdır. Ayrıştırıcı, manifest sayısını gerçekten okunan tanım dosyalarıyla uzlaştırmalı; eşleşmeyen kayıtları kapsam açığı olarak raporlamalıdır. Teknik kimlik yalnız `schema.object` olamaz: iki farklı proje içinde `innova_odi` adı vardır ve tablo sayıları farklıdır.

| Ölçüm | GPU DB | SKY DB |
|---|---:|---:|
| `ddl.sql` dosyası | 1.884 | 2.580 |
| `spec.sql` dosyası | 66 | 91 |
| `body.sql` dosyası | 48 | 77 |
| `dependencies.json` dosyası | 494 | 810 |
| `depends_on` liste girdisi | 1.403 | 2.677 |
| `used_by` liste girdisi | 1.505 | 2.676 |
| `EXECUTE IMMEDIATE` işareti içeren SQL dosyası | 28 | 36 |
| `DBMS_SQL` işareti içeren SQL dosyası | 2 | 4 |

`spec.sql` ve `body.sql` dosya sayıları nesne türü sayısı değildir; dizindeki TYPE tanımları da bu adları kullanabilir. Dinamik SQL işaretleri, statik lineage'ın her işlem için eksiksiz çıkarılamayacağını gösteren bir inceleme önceliğidir. Bunlardan otomatik gerçek çağrı/okuma/yazma sayısı üretilmemiştir.

## 4. ODI XML'in Ölçülen Yapısı

Dosya boyutu **62.801.770 bayt**; kök `SunopsisExport`; **41.442 Object**, **676.786 Field**, **54 ayrı nesne sınıfı**. Dosya SHA-256 değeri:

`d98cdf5c04092d8964e4ef3724d21f652599a32946dd34944457bda771d51195`

| Sınıf | Sayı | Derleyicide rol |
|---|---:|---|
| `SnpReferencedObject` | 16.331 | Export referans metadata'sı; tek başına iş nesnesi/lineage kenarı sayılmaz |
| `SnpModel` / `SnpSubModel` | 22 / 22 | Model bağlamı |
| `SnpTable` | 186 | Datastore |
| `SnpCol` | 4.660 | Datastore kolonu |
| `SnpKey` / `SnpKeyCol` | 41 / 63 | Anahtar ve anahtar kolonu |
| `SnpJoin` / `SnpJoinCol` | 29 / 29 | Export'un bildirdiği ilişki metadata'sı |
| `SnpPop` | 153 | ODI 11g interface |
| `SnpDataSet` / `SnpSrcSet` | 156 / 120 | Interface içi dataset ve kaynak seti |
| `SnpSourceTab` | 295 | Interface kaynak datastore kullanımı |
| `SnpPopCol` / `SnpPopMapping` | 2.851 / 2.335 | Hedef kolon ve ifade eşleme kayıtları |
| `SnpPopClause` | 305 | Filtre/join/diğer ifade kaydı |
| `SnpPackage` / `SnpStep` | 103 / 1.279 | Tasarım zamanı paket ve adım |
| `SnpTrt` / `SnpLineTrt` | 352 / 875 | Prosedür/KM ayrımı ayrıca yapılacak işlem tanımları ve satırları |
| `SnpScen` / `SnpScenStep` / `SnpScenTask` | 119 / 1.044 / 2.963 | Üretilmiş senaryo, adım ve görev |
| `SnpTxtHeader` / `SnpExpTxtHeader` | 5.402 / 156 | Metin/ifade referans havuzları |
| `SnpContext` / `SnpPschemaCont` | 3 / 36 | Context ve mantıksal/fiziksel şema bağlama metadata'sı |

### 4.1 Sayısal Kimliklerden Doğrulanan Bağlar

Kontrol, seçilmiş sınıfların birincil veya bileşik anahtarlarının mevcut XML içinde tekil olduğunu ve belirtilen pozitif başvuruların hangi hedefe çözüldüğünü ölçer. Tanımlı 27 anahtar kontrolünde yinelenen anahtar satırı görülmedi. Bu sonuç tüm ODI sürümleri için evrensel şema iddiası oluşturmaz.

| Kontrol | Sonuç | Uygulama kararı |
|---|---|---|
| `SnpCol.ITable → SnpTable` | 4.660/4.660 | Kolon adı yerine sayısal ilişki kullan |
| `SnpPop.ITable → SnpTable` | 153/153 | Interface hedefini tanımlı hedef başvurusuyla bağla |
| `SnpSourceTab.ITable → SnpTable` | 295/295 | Kaynak datastore bağını yapısal olarak kur |
| `SnpSourceTab.IPop` | 295 kaydın tamamında boş/pozitif olmayan | Doğrudan bu alana güvenme |
| `SnpSourceTab.IDataSet → SnpDataSet.IPop → SnpPop` | 295/295 | Gerçek parent zincirini izle |
| `SnpSrcSet.IDataSet → SnpDataSet.IPop` | 120/120 | Kaynak setinin parent'ını dataset üzerinden çöz |
| `SnpPopClause.IDataSet → SnpDataSet.IPop` | 305/305 | Clause parent'ını dataset üzerinden çöz |
| `SnpPopCol.ICol` kolonunun tablosu = interface hedef tablosu | 2.851/2.851 | Hedef kolon bağında parent tutarlılığını zorunlu tut |
| `SnpPopMapping` hedef kolonu ve dataset aynı interface'e ait | 2.335/2.335 | Dataset bağlamını koru |
| `SnpPopMapping.ITxtMap → SnpTxtHeader` | 2.335/2.335 | İfade metnini ayrı kanıtla ilişkilendir |
| `SnpPopMapping.ISourceTab → SnpSourceTab` | 1.675 çözülen, 660 boş/pozitif olmayan | Kalan 660 kayıtta ifade ayrıştırma veya belirsizlik gerekir |
| `SnpPopCol.ITxtMap → SnpTxtHeader` | 540 çözülen, 2.311 boş/pozitif olmayan | Eşlemeyi yalnız PopCol üzerinden arama |
| `SnpStep.IPackage → SnpPackage` | 1.279/1.279 | Tasarım zamanı adımlarını pakete bağla |
| `SnpStep.IPop` / `ITrt` | 274 / 414 çözülen | Interface ve işlem adımlarını türüne göre ayır |

İncelenen 38 tek alan referans kuralında pozitif olup bulunamayan hedef veya birden fazla hedef görülmedi. Boş/pozitif olmayan referanslar ayrı sayılmıştır; bunları "bütün ilişkiler tam" diye yorumlamak hatalıdır. Örneğin `SnpJoin` kayıtlarının 17'sinde sayısal PK tablo başvurusu, `SnpJoinCol` kayıtlarının 18'inde sayısal PK kolon başvurusu yoktur. Ad tabanlı metadata olsa bile fiziksel kimliği belirlemek için ek bağlama gerekir.

### 4.2 Tasarım Adımı Ve Senaryo Adımı Farkı

Bu XML üzerinde iki farklı geçiş anahtarı doğrulandı:

| Nesne | Alan | Pozitif geçiş | Doğru hedef anahtarı | Eşleşme |
|---|---|---:|---|---:|
| `SnpStep` | `OkNextStep` | 1.057 | Aynı `IPackage` içinde `IStep` | 1.057 |
| `SnpStep` | `KoNextStep` | 316 | Aynı `IPackage` içinde `IStep` | 316 |
| `SnpScenStep` | `OkNextStep` | 824 | Aynı `ScenNo` içinde `Nno` | 824 |
| `SnpScenStep` | `KoNextStep` | 197 | Aynı `ScenNo` içinde `Nno` | 197 |

`SnpStep` geçişlerinin hiçbiri aynı package içindeki `Nno` ile eşleşmedi. Her iki sınıfı tek bir "adım numarası" regex'iyle işlemek yanlış kontrol akışı üretir. Döngü, retry, başarılı/başarısız çıkış ve koşullar ayrı alanlarla korunmalıdır. Bu bağlantılar yürütme gözlemi içermez; yalnız export'taki tasarım/üretilmiş senaryo kontrol akışını tanımlar.

## 5. Mevcut Katalog Kodundan Seçerek Aktarılabilecek Parçalar

Kaynak konumları `katalog-mcp/katalog-mcp/src` altındadır. Python AST incelemesi modül, import ve fonksiyon yapısını doğruladı; mevcut testler çalıştırılmadı.

| Modül | Görülen yapı | Yeni tasarımda kullanım kararı |
|---|---|---|
| `java_source.py` | `parse_java`, AST yürüyüşü, route/annotation/JDBC yardımcıları; Tree-sitter Java import'u | Sürüm sabitleyerek Java extraction çekirdeği için aday |
| `frontend_source.py` | `scan_frontend`, `link_frontend`, `HttpRequests`, `Module`; Tree-sitter TypeScript import'u | TS/TSX ve JS desteği gerçek corpus fixture'larıyla doğrulanmalı |
| `report_source.py`, `report_rules.py` | JRXML, SQLGlot, scope/ifade yardımcıları | Ana query/subdataset ve kaynak konumu korunarak aktarım adayı |
| `odi_source.py` | SAX handler, `_Repository`, `scan_odi`, `link_odi`, `interfaces`, `mappings` | Mevcut 11g XML için yapısal fixture'larla karşılaştırılmalı |
| `ddl_parser.py` | `parse_snapshot`, paket işlem çıkarımı, JSON ve regex kullanımı | DDL modeli için aday; PL/SQL kapsamı bağımsız doğrulanmalı |
| `catalog.py` | Paket üretimi, SQLite/FTS ve arama/lineage fonksiyonları | Şema ve runtime güven sınırı yeni sözleşmeye taşınmalı |
| `package_releases.py` | `publish`, `deploy`, `rollback`, `export` | Dosya bütünlüğü/atomik değişim fikirleri değerlendirilebilir |
| `diagnostics.py`, `batch_failure.py`, `business_rules.py` | Hata/iş kuralı/akış yardımcıları | Kanıt kapsamı ve doğrulama durumu korunursa sonraki özelliklere temel |

`main.py`/`workspace.py` import yapısında Oracle, PostgreSQL, yönetim, embedding, pilot ve katalog işlevleri birlikte bulunuyor. Bu giriş noktaları yeni salt okunur MCP runtime'ına doğrudan taşınmamalıdır. Runtime bağımlılık ağacı, ürün veritabanı bağlantısı veya LLM muhakemesi içermeyecek ayrı modüllerden kurulacaktır.

Mevcut `tests/test_odi.py`, `test_backend.py`, `test_frontend.py`, `test_plsql_lineage.py`, `test_package_releases.py` ve `test_application.py` adları/fonksiyon yapıları; ODI DTD reddi, aynı adlı rapor ayrımı, kaynak silinmesi, başarısız yayında önceki paketin korunması ve embedding tekrar kullanımı gibi örneklerin bulunduğunu gösteriyor. Bu gözlem testlerin geçtiği anlamına gelmez; yeni sözleşmeler için test fikri sağlar.

## 6. Kaynak Bağlama Kararları

| Proje | Kaynaklar | Bileşen ayrımı |
|---|---|---|
| GPU | `gpu-fusion`, `gpu-db`, seçilmiş ODI export kapsamı | `gpu-ui`, `gpu-backend`, `partner-ui`, `partner-backend`, DB/ODI kaynak rolü |
| SKY | `sky-microservis`, `sky-spring-ui`, `sky-db`; SKY ODI export'u bu incelemede sağlanmadı | backend, frontend, DB; ODI kaynağı ileride ayrı eklenecek |
| Hazırlık referansı | `katalog-mcp`, `arastirma` | Ürün corpus'una otomatik eklenmez |

Partner, GPU alt bileşenidir; bağımsız proje/deployment varsayımı yapılmaz. GPU ve SKY ayrı runtime deployment ve tek proje içeren ayrı paketler üretir. Sağlanan ODI export'u `04_KAYNAK_VE_YAPILANDIRMA.md` içindeki GPU kaynak kaydıyla ilişkilidir. SKY için ayrıca kaynak sağlanmalıdır. İleride paylaşılan export kaynağı kullanılırsa nesne alt kümesi config ve bağlama kanıtıyla tanımlanır; bütün export iki projeye birden varsayılan olarak açılmaz.

## 7. Kodlama Öncesi Somut Kabul Örnekleri

1. ODI kaynağı dataset üzerinden interface'e bağlanır; doğrudan `IPop` alanı boş olduğunda ilişki kaybolmaz.
2. `SnpStep` ve `SnpScenStep` doğru farklı anahtarlarla çözülür; aynı isimli başka paketin adımına kenar kurulmaz.
3. `SnpPopMapping.ITxtMap` ayrı kanıt olarak korunur; boş `ISourceTab` otomatik "kaynak yok" sonucuna dönüştürülmez.
4. GPU ve SKY'deki aynı adlı `innova_odi` nesneleri birleştirilmez; logical/physical binding eksikse `UNRESOLVED` kalır.
5. `_next/static` çıktısı kaynak UI ile iki kez indekslenmez; dışlama kapsam raporunda görünür.
6. Dinamik SQL ve kaynakta bulunmayan çağrı hedefi `CANDIDATE`/`UNRESOLVED` olarak döner; modelin açıklaması yeni doğrulanmış kenar oluşturmaz.
7. Silinen dosyanın ilişkileri, zenginleştirme özeti, FTS kaydı ve embedding'i aynı yeni paketten çıkar; önceki geçerli paket yalnız yeni paket doğrulanana kadar aktif kalır.

## 8. Tekrarlanabilir Çalıştırma Ve Sınırlar

Hazırlık dizininden bağımsız olarak açık kaynak yollarını verin:

```bash
python dogrulama/kaynak_incele.py \
  --sources-root /kaynaklar/acilmis \
  --odi-xml '/kaynaklar/11g_SmartExport(1).xml' \
  --output dogrulama/kaynak_envanteri.json
```

Script kaynak dosyalarını değiştirmez. Üretilen rapora ham SQL, XML metinleri, credential, host/IP, kullanıcı değeri veya model çıktısı eklemez. Kaynaklarda bulunan talimat metinleri komut olarak yürütülmez. XML ayrıştırıcısı DTD/entity bildirimini, aşırı derinliği ve büyük alanları reddeder; üretim ayrıştırıcısında ayrıca süreç CPU/bellek limitleri ve bağımlılık sürüm sabitlemesi gerekir.

Sayaç için tekrarlanabilir altı hazırlık kontrolü `python dogrulama/kaynak-sayaci-kontrolu.py` komutuyla çalışır. Sonuç `dogrulama/kaynak-sayaci-sonuclari.json` dosyasına yazılır. Mevcut koşumda altısı geçti: sentetik nesne/alan sayımı, çözülen/eksik referans ayrımı, sentetik hassas değerin çıktıya girmemesi, DTD/entity reddi, bu belgedeki sayılarla raporun eşliği ve altı gerçek XML benchmark tohumunun SHA/test etiketleri. Bu küçük kontrol süiti gerçek corpus'u yeniden ayrıştırmaz; corpus sayımı yukarıdaki ana komutla yapılmıştır.

`dogrulama/odi-dogrulama-tohumlari.jsonl`, gerçek XML'e dayalı altı soru ve beklenen yapısal ölçümü içerir. `machine_verified=true` yalnız betiğin doğruladığı sayım/kimlik tutarlılığına aittir. Her tohumda `model_response_tested=false` ve `business_semantics_verified=false` bulunur. Kurum uzmanının gerçek iş anlamı etiketleri ve model cevap değerlendirmesi ayrı kabul kapısıdır.

Bu hazırlık; uygulamanın çalıştığını, LLM kalitesini, gerçek embedding boyutunu, API erişimini, üretim deploy eşleşmesini, bütün PL/SQL sözdiziminin desteklendiğini veya uçtan uca kolon lineage'ının tamamlandığını iddia etmez. Bunlar `05_DERLEYICI_TASARIMI.md`, `08_MODEL_VE_GOREV_YONETIMI.md` ve kabul planındaki ayrı doğrulama kapılarıdır.

**Yerel kanıt kaynakları:** `dogrulama/kaynak_envanteri.json`; `dogrulama/kaynak_incele.py`; yukarıda belirtilen arşiv içi manifest ve modül yolları. Makine raporu tüm 54 ODI sınıfını ve seçilmiş 38 referans kontrolünün tam dökümünü içerir.
