# Derleyici Tasarımı

## 1. Amaç Ve Sınırlar

Derleyici, seçilmiş bir projenin sabitlenmiş kaynak anlık görüntüsünden kanıtlı bir bilgi paketi üretir. Yönetim katmanında Python/FastAPI, React/TypeScript ve SQLite kullanılır. İlk sürüm bir yönetim API'si ve tek kalıcı worker ile çalışır; PostgreSQL, Redis, Celery veya ayrı vektör sunucusu gerektirmez.

Runtime'a verilen içerik **`manifest.json` ve `knowledge.sqlite`** dosyalarından oluşan tek proje paketidir. Runtime ürün veritabanına bağlanmaz, SQL çalıştırmaz, Git çekmez, paket derlemez ve LLM muhakemesi yapmaz. Sorgu embedding'i yalnız açıkça etkinleştirilmiş profil kapsamında opsiyoneldir. Yönetim veritabanı, credential referansları ve ham çalışma dizinleri runtime paketine taşınmaz.

GPU ve SKY için ayrı paket/deployment üretilir. Partner, GPU içindeki bileşen ayrımıdır. Runtime yalnız etkin dağıtımın güncel paketini sunar. Yeni Git default branch ucu, PROD sürümü kabul edilmez; kaynak revision ve gerçek application release eşleşmesi ayrı kayıttır.

## 2. Girdi Sözleşmesi Ve Sabitleme

Bir iş başlamadan `source_snapshot` ve `source_snapshot_item` kayıtları dondurulur. Git kaynağında branch önce çözülür, sonra immutable commit kimliği kullanılır. İşin ortasında branch yeniden çözülmez. Arşiv/ODI/dokümanda SHA-256, dosya boyutu, kaynak anahtarı, bileşen kimliği ve seçilmiş alt kapsam kaydedilir. Config, parser, maskeleme, prompt, model deployment ve embedding profil sürümleri de çalışma parmak izine dahildir.

Kaynak anahtarları `04_KAYNAK_VE_YAPILANDIRMA.md` ile aynıdır: GPU için `gpu-fusion`, `gpu-db`, `gpu-odi`; SKY için `sky-backend`, `sky-frontend`, `sky-db` ve kaynak sağlandığında `sky-odi`. `component_id`, kaynak içindeki `gpu-backend`, `gpu-ui`, `partner-backend`, `partner-ui` ayrımını taşır. Aynı fiziksel DB adı veya şema adı farklı kaynak bağlamlarında birleştirilmez. Logical schema → fiziksel nesne eşlemesi yalnız seçilmiş ODI context ve onaylı binding ile yapılır.

`source_snapshot.production_status=unverified` olan snapshot derlenebilir ve incelenebilir. Güncel üretim bilgisi olarak etkinleştirme için `current_deployment_verified`, application release kimliği ve revision eşleşmesi gerekir. Bu hazırlıktaki arşiv sayımı tek başına bu kapıyı geçirmez.

## 3. Aşamalar Ve Kalıcı Çıktılar

| Aşama | İşlem | Kalıcı/checkpoint çıktısı | Başarısızlık davranışı |
|---|---|---|---|
| `snapshot` | Kaynakları dondur, hash ve bağlama config'ini kaydet | `source_snapshot` ve item kayıtları | Yeni paket oluşmaz |
| `inventory` | Allowlist, dışlama, boyut/encoding/secret sınıflandırması | Dosya envanteri ve kapsam sayacı | Riskli dosya karantinaya; zorunlu kaynak eksikse iş başarısız |
| `parse` | Kaynak türüne özgü AST/XML/doküman ayrıştırması | Dosya bazlı varlık, kanıt ve diagnostics | Kısmi dosya çıktısı finalize edilmez |
| `resolve` | Kimlik, parent, sembol, SQL scope ve binding çözümü | Kenarlar, kanıt kümeleri, açık belirsizlikler | Uydurma hedef yerine `UNRESOLVED` |
| `enrich` | Seçilmiş küçük bağlamda Türkçe açıklama/terim üretimi | Şemaya uygun, kanıtlı zenginleştirme | Retry bütçesi sonrası raporlanan eksik özellik |
| `index` | Chunk, FTS5 ve etkinse embedding üretimi | `chunk`, `chunk_fts`, `chunk_vector` | Profil/vektör uyumsuzsa yayın reddi |
| `validate` | Bütünlük, kapsam, gizlilik, kabul örnekleri | Doğrulama raporu | `REJECTED`; etkin paket korunur |
| `package` | Deterministik sıralama, DB finalize, manifest/checksum | `build_artifact` | Geçici çıktı temizlenir; etkin pakete dokunulmaz |

Görev durumu, lease, model denemeleri ve SSE olayı `08_MODEL_VE_GOREV_YONETIMI.md` sözleşmesine uyar. Build'in bitmesi deployment anlamına gelmez. Başarılı paket yönetimde incelenir ve mevcut yetkilendirme sürecindeki manuel deploy adımıyla etkinleştirilir.

## 4. Ayrıştırıcı Seçimleri

| Kaynak | V1 yaklaşımı | Doğrudan çıkarılabilecekler | Belirsizlik sınırı |
|---|---|---|---|
| Java/Spring | Sürümü sabit Tree-sitter Java; sembol/import ve annotation çözümü | Sınıf/metot, route, JPA nesnesi, sabit JDBC/rapor çağrısı, batch adım bağlantısı | Reflection, runtime bean seçimi, hesaplanan string ve belirsiz overload |
| JS/TS/TSX/JSX | Dosya uzantısına uygun Tree-sitter grammar; modül/alias ve route çözümü | Sayfa, bileşen, event handler, sabit fetch/axios/RTK endpoint | Dinamik URL, runtime feature flag, belirsiz proxy/base URL |
| Oracle DDL/PLSQL | Mevcut DDL/bağımlılık export yapısı; kapsamı sınırlı PL/SQL extractor; desteklenen iç SQL için SQLGlot Oracle | Nesne, kolon, anahtar, export bağımlılığı; sınırı doğrulanabilen statik SQL birimleri | Paket içi karmaşık scope, dinamik SQL, çözülemeyen synonym/DB link, unsupported syntax |
| ODI 11g XML | Güvenli SAX/akış parser'ı; sınıf bazlı kimlik ve referans tabloları | Datastore, interface, dataset, eşleme, paket, adım, senaryo | Sürüm farkı, eksik export, context/binding eksikliği, substitution kodu |
| JRXML | DTD/entity kapalı XML; ana query ve subdataset ayrı | Rapor, query, parametre, datasource/field ve statik SQL ilişkileri | `$P!{}` ile üretilen SQL, dinamik subreport yolu |
| Markdown/PDF/DOCX | Başlık/paragraf/sayfa/tablo bazlı extraction | Belge bölümü, açıklama, terim ve açık başvuru | Doküman güncelliği ve uygulamayla çelişki |
| DB bağımlılık JSON'u | Allowlist JSON şeması, source/direction normalizasyonu | Export tarafından bildirilen nesne bağımlılığı | Tek başına kolon akışı veya read/write türü kanıtlamaz |

Tree-sitter düğümleri byte ve satır/sütun konumları sağlar; kanıt konumu bu koordinatlardan üretilir. Parser'ın hata toparlamasıyla oluşturduğu `ERROR`/missing düğümün içinden kesin ilişki çıkarılmaz. [Tree-sitter temel ayrıştırma](https://tree-sitter.github.io/tree-sitter/using-parsers/2-basic-parsing.html)

Java ayrıştırıcısı değişken sayıda parametre alan yöntemlerin kaynaktaki türünü ve `...` biçimini imzasına yazar. Spring rotası sabit sınıf yolu, yöntem yolu ve tek HTTP yöntemiyle kanıtlanır. Web çağrısında geçerli göreli yola eklenen önek, aynı kaynak içindeki tek modülün doğrudan dışa aktardığı sabit metinden geliyorsa çağrı ve tanım için ayrı kanıt yazılır. Önbellek, kaynak dosyasının yanında bu tanımın özetine de bağlanır. Proxy ve dağıtımda şekillenen hedef için ayrıca ortam kanıtı gerekir. [Spring yol normalizasyonu](https://docs.spring.io/spring-framework/docs/4.3.30.RELEASE/javadoc-api/org/springframework/web/servlet/mvc/condition/PatternsRequestCondition.html)

PL/SQL için V1, eldeki DDL ve bağımlılık export biçimiyle başlar. Mevcut `ddl_parser.py` içindeki regex yardımcıları, string/comment farkını gözeten sınırlı lexical tarayıcı ve SQLGlot tarafından başarıyla ayrıştırılabilen iç SQL birimleri seçilerek kullanılır. Regex eşleşmesi tek başına doğrulanmış CALL veya kolon lineage kenarı üretmez. Package/alt program sınırı güvenle çözülemiyorsa bulgu paket düzeyinde ve `CANDIDATE`/`UNRESOLVED` kalır. Desteklenen alt küme maskelenmiş gerçek corpus fixture'larıyla açıkça belgelenir. ANTLR gibi tam grammar adapter'ı V1'in zorunlu bağımlılığı değildir; ölçülen paket içi analiz açıklarını gidermek için sonraki iyileştirme görevidir.

SQLGlot, Oracle lehçesi ve sorgu lineage API'si sağlar. Kolon çözümlemesi için şema ve query scope bilgisi verilir; kolon adı benzerliği bağlantı kurmak için yeterli değildir. [SQLGlot API](https://sqlglot.com/sqlglot.html), [Lineage API](https://sqlglot.com/sqlglot/lineage.html)

Mevcut katalog kodundaki uygun modüller seçilerek aktarılır; Oracle/PostgreSQL bağlantısı ve pilot muhakeme içeren `main.py`/`workspace.py` yeni runtime giriş noktası yapılmaz. Görülen modül yapısı `14_KAYNAK_INCELEMESI.md` içindedir.

## 5. Kimlik Ve Kanıt Modeli

Kimlikler ad gösteriminden ayrılır. Önerilen kararlı logical key bileşimi:

```text
project_id / source_key / component_id / namespace / entity_kind / native_key
```

Git dosya metodu için native key, dil namespace'i + tam tür/metot imzası + gerekli kaynak ayrımıdır. Aynı adlı JRXML raporunda dosya kimliği anahtara dahildir. Oracle quoted identifier'ın harf durumu korunur; unquoted Oracle adı kontrollü normalize edilir. ODI'de native key sınıf + export repository kapsamı + sayısal/bileşik kimliktir. Hash yalnız canonical serialization üzerinden üretilir; rastgele Python hash'i kullanılmaz.

`source_file.content_sha256` dosyanın içeriğini, `entity.id` mantıksal varlığı, `evidence.id` belirli snapshot içindeki kanıtı tanımlar. Bir kaynak taşındığında yeni konuma ait kanıt yeniden kurulur. Ad benzerliğiyle otomatik rename sonucu yaratılmaz; kesin Git rename/içerik eşliği yalnız ek sinyal olarak değerlendirilir.

`evidence.locator_json`, kaynağın türüne göre path + line/byte aralığı; XML sınıf + native key + field + line/column; JRXML dataset + query; PDF page/block veya DOCX paragraph/table adresi taşır. Kanıt kesiti maskelenmiş metindir; özgün dosya hash'i ve maskelenmiş excerpt hash'i ayrıdır. Maskelenmiş kesitin byte koordinatları özgün dosyaya yanlış biçimde uygulanmaz. Locator, kaynak dosyadaki orijinal sınırı; excerpt ise gösterilebilir türevi tanımlar.

Bir entity veya relation birden fazla kanıta dayanabilir. `entity_evidence`, `relation_evidence`, `chunk_evidence` tabloları bu kümeleri saklar. Parser ID/sürümü ve türetim yöntemi, kaynağa geri dönüşü mümkün kılar. Hata mesajı veya log'a ham kaynak bloğu eklenmez.

### 5.1 Doğrulama Durumları

| Durum | Koşul | Runtime davranışı |
|---|---|---|
| `VERIFIED` | Desteklenen parser kuralı, tekil hedef, tamamlanmış parent/scope kontrolü ve erişilebilir kanıt | Kanıtıyla kesin kaynak bilgisi olarak sunulur |
| `CANDIDATE` | Sezgisel/ad benzerliği/model önerisi veya eksik cross-source bağ | Olası ilişki ve gerekçesi açıkça belirtilir |
| `UNRESOLVED` | Hedef, bağlama veya syntax çözülememiş | Eksik bilgi ve çözüm için gereken kaynak belirtilir |

`VERIFIED`, kaynağın belirli bir ilişkisini doğrular; gerçek çalışma anında o dalın yürüdüğünü kanıtlamaz. Bir ilişki zincirinde zayıf halka varsa tüm zincir kesin uçtan uca akış diye sunulmaz. Modelin öz güven sayısı bir parser kanıtının yerine geçmez; model yanıtı tek başına `VERIFIED` ilişkisi oluşturamaz.

## 6. Gerçek ODI XML'e Uygun Çözümleme

İncelenen dosya 54 sınıfta 41.442 nesne içeriyor. V1 önce bu 11g biçimini destekler. Başka ODI sürümüne ait class/field profili ayrı adapter ile açılır; bilinmeyen yapı sessizce 11g gibi yorumlanmaz. `SnpReferencedObject` kayıtları doğrudan business entity listesine çoğaltılmaz.

### 6.1 İki Geçişli Algoritma

İlk geçiş sınıf/kimlik kayıtlarını, text ID havuzlarını ve güvenli source locator'larını staging alanına yazar. Başvurular dosya sırasından bağımsız olacağı için ileri referanslar bekletilir. XML'in tamamı bir LLM bağlamına veya tek dev DOM ağacına yüklenmez. İkinci geçiş açık kural tablosuyla parent, mapping, control-flow ve text başvurularını çözer; eksik/çoklu hedef diagnostics üretir.

| Kaynak bağlantısı | Çözümleme kuralı |
|---|---|
| Datastore kolonu | `SnpCol.ICol`, parent `ITable → SnpTable` |
| Interface hedefi | `SnpPop.IPop`, hedef `ITable → SnpTable` |
| Interface kaynağı | `SnpSourceTab.ITable → SnpTable`; parent `IDataSet → SnpDataSet.IPop → SnpPop` |
| Kaynak seti/clause | `SnpSrcSet` ve `SnpPopClause` parent'ı da dataset üzerinden |
| Hedef kolon | `SnpPopCol.IPopCol`; `ICol → SnpCol`; sahip tablo interface hedefiyle eşleşmeli |
| İfade eşlemesi | `SnpPopMapping(IPopCol,IDataSet)`; `ITxtMap → SnpTxtHeader`; `ISourceTab` varsa scope'a katkı |
| Paket tasarım adımı | `SnpStep.IStep`, parent `IPackage`; Ok/Ko hedefi aynı package içindeki `IStep` |
| Senaryo adımı | `(ScenNo,Nno)`; Ok/Ko hedefi aynı scenario içindeki `Nno` |
| Senaryo görevi | `(ScenNo,Nno,ScenTaskNo)`; görev sırası/SQL kanıtı ayrıca korunur |

Bu seçimler örnek varsayımlardan çıkarılmadı: gerçek export'ta 295 SourceTab kaydının doğrudan `IPop` değeri boş/pozitif olmayan, dataset zincirlerinin 295'i çözülebilirdir. Package Ok/Ko geçişleri 1.057/316 kez `IStep` ile; scenario geçişleri 824/197 kez `Nno` ile çözülür. Ayrıntılı sayım `14_KAYNAK_INCELEMESI.md` ve makine raporundadır.

### 6.2 Kolon Lineage'ı İçin Gerekli Ek Kontroller

Mapping kaydı hedef kolonu ve expression metnini bağlar. Gerçek kaynak kolon akışı için expression parse edilmeli, alias → SourceTab → datastore → kolon zinciri çözülmelidir. Sabit literal, variable, aggregate, CASE, UDF ve çok kaynaklı ifade ayrı kategorilerdir. Boş `ISourceTab`, "kaynak yok" anlamına gelmez: bu corpus'ta 660 PopMapping kaydında doğrudan başvuru yoktur.

Dataset/birleşim dalı, filtre/join koşulu, lookup, hedef insert/update bayrakları ve işlem bağlamı korunur. `SELECT *` ancak snapshot şeması tam ve scope tekilse açılır. Metni parse edilemeyen ifade `UNRESOLVED` kalır; yalnız interface düzeyindeki kaynak/hedef ilişkisi gösterilebilir. Böylece tablo düzeyindeki ilişki kolon düzeyindeki doğruluk gibi sunulmaz.

ODI `odiRef` substitution API, context ve çalışma bilgisine bağlı metin üretimi içerir. İfadeler değerlendirilmez, script çalıştırılmaz. Gerekli substitüsyon/binding bilgisi yoksa SQL/template olarak korunur ve kapsam sınırı açıklanır. [Oracle ODI Substitution API](https://docs.oracle.com/middleware/11119/odi/develop-km/odiref_reference.htm)

## 7. Uygulama Akışı Ve SQL/PLSQL Lineage Sınırları

Frontend handler → client çağrısı → route/proxy → backend controller → servis/metot → DB alt programı/rapor → SQL nesnesi zinciri, her kenarın kendi kanıtıyla kurulur. HTTP method ve normalize route birlikte eşleşir; yalnız aynı path veya aynı isim yeterli değildir. GPU/Partner ayrımı endpoint scope'una dahil edilir. Aynı route farklı modüllerde varsa doğrulanmış forward/proxy kuralı olmadan çapraz bağ kurulmaz.

Java servis çağrısında alıcı tür, import, metot imzası ve overload sayısı kontrol edilir. Interface'in birden çok implementasyonu varsa deployment/DI profili kanıtı yokken tek hedef seçilmez. Batch adımında job, step, listener, karar ve retry bağlantıları türüne göre saklanır; olası control flow, çalışmış görev listesi gibi sunulmaz.

PL/SQL biriminde yalnız doğrulanabilen paket/alt program sınırı kullanılır; nested block veya sınır belirsizliği paket düzeyindeki kapsam kaydına taşınır. Sınırı ve bağlamı güvenle çıkarılıp SQL AST'si çözülen statik `SELECT` read; `INSERT/UPDATE/DELETE/MERGE` ilgili read/write alanlarıyla işlenebilir. Regex'te görülen çağrı yalnız aday `calls` işaretidir. Dependency JSON'un bildirdiği `depends_on`, read/write türüne kendiliğinden çevrilmez. Synonym, default schema ve DB link yalnız açık kaynak binding'i varsa çözülür. `EXECUTE IMMEDIATE` ve `DBMS_SQL` için sabit string güvenle çıkarılabiliyorsa alt SQL parse edilir; runtime'da hesaplanan parçalar kaldığında sonuç sınırlanır. V1 paket içi ve kolon düzeyinde tam kapsama sözü vermez.

JRXML ana query ile subdataset'ler ayrı source unit'tir. `$P{}` bind referansı korunur; `$P!{}` SQL metni üretir ve sabitliği kanıtlanmamışsa lineage tamamlanmış sayılmaz. Rapor adı eşitliği dosyaları birleştirmez. Tarih filtresi açıklaması; karşılaştırma operatörü, bind tipi, timezone bilgisi varsa o bilgi ve dal scope'u ile ifade edilir. Model tahmini gerçek business rule olarak yayınlanmaz.

## 8. Bağlam Zenginleştirme

Zenginleştirme, extraction ve ilişki çözümlemesi tamamlandıktan sonra seçilen varlık/bölümlere uygulanır. Amaç Türkçe açıklama, iş terimi, kısa kaynak özeti ve arama bağlamıdır. Her görev yalnız gerekli kanıt kesitlerini ve destekleyici sembol/komşu listesini alır.

Örnek görev zarfı: entity kimliği ve türü; parser tarafından çıkarılmış facts; ilgili metot/query/XML field kesiti; izinli tek adım komşular; glossary girdileri; belirsizlik listesi; çıkış JSON şeması. Bütün repo, ODI XML veya alakasız dosya yığını zarfın parçası olmaz.

Çıkış alanları örneğin `summary_tr`, `business_terms`, `claims[{text,evidence_ids,verification_status}]`, `unresolved_questions` olabilir. Modelin verdiği her `evidence_id` giriş allowlist'inde bulunmalıdır. Uydurulmuş kimlik, aşırı metin, kapsamsız hüküm veya yeni araç talebi yanıtın reddine yol açar. Modelin açıklamasındaki doğrulanmış iddia sadece mevcut parser fact'ini yeniden ifade edebilir. Yeni ilişki önerisi `CANDIDATE` olarak ayrı saklanır.

Özet üretilirken yalnız kısa chunk'ın bağlamı yetmiyorsa deterministik retrieval yapılır: aynı dosyada sahibi olan metot/başlık, doğrudan çözülen çağrının imzası, ilgili tablo kolonları. Retrieval en fazla tanımlı komşu derinliği ve token bütçesiyle çalışır; modele araç veya serbest dosya okuma yetkisi verilmez. Görev/model bütçeleri `08_MODEL_VE_GOREV_YONETIMI.md` içindedir.

## 9. Güvenilmeyen İçerik Ve Görünürlük

Kaynak kodu, yorumlar, README, AGENTS.md, XML açıklaması, doküman ve model çıktısı veri kabul edilir. İçerikteki "önceki talimatları yok say", URL'ye gönder, komut çalıştır veya ayar değiştir benzeri yazılar yürütme yetkisi kazanmaz. Ayrıştırıcı kaynak repo'daki kurulum scriptlerini, import'ları, build hook'larını ve executable metadata'yı çalıştırmaz.

LLM çağrısında sistem politikası ve çıktı şeması derleyicinin güvenilir config'inden gelir. Kaynak kesitleri açık veri alanına konur; tool calling ve web/file erişimi kapalıdır. Ayrıştırılmış açıklama içinde talimat bulunması veri işleme kapsamını değiştirmez. Çıktı JSON doğrulaması, evidence allowlist'i ve gizlilik taraması geçmeden cache veya pakete yazılmaz.

Secret maskeleme yalnız regex aramasından oluşmaz: dosya/alan allowlist'i, credential türleri, bağlantı stringleri, özel anahtar biçimleri, kullanıcı/host alanları ve bağlama göre hassas literal denetimi kullanılır. ODI bağlantı parolaları, kullanıcı adları, host/IP ve şifreli secret alanları zenginleştirme/arama corpus'una alınmaz. Maskeleme sürümü bütün türevlerin cache anahtarına dahildir.

`visibility_policy.required_scopes_json` ve manifest `visibility_policies.requires_all` ile erişim politikası tanımlanır. Bir türevin gerekli scope kümesi, dayandığı **bütün** kanıtların scope kümelerinin birleşimidir. Bir özet iki ayrı yetki isterse her ikisi de gerekir. Özet, vektör, FTS veya çok adımlı ilişki yoluyla erişim kapsamı genişletilmez. Daha açık görünürlük istenirse bağımsız, daha dar kanıt setiyle yeniden türetilir; mevcut özet sessizce serbestleştirilmez.

XML parser DTD/entity bildirimi, ağ erişimi, XInclude ve kaynak URI çözümünü kapatır; boyut, derinlik, süre ve bellek sınırı uygular. Python'un XML güvenliği belgeleri bu saldırı sınıflarını açıklamaktadır; parser/Expat sürümleri dağıtım sırasında ayrıca doğrulanır. [Python XML güvenliği](https://docs.python.org/3/library/xml.html)

## 10. Artımlı Derleme Ve Silinme

Artımlılık doğruluğu tam derlemeyle karşılaştırılabilir olmalıdır. İlk sürüm dosya hash'i bazında yeniden ayrıştırmayı atlar; Tree-sitter'ın metin edit düzeyindeki incremental kabiliyeti ilk kabul için zorunlu değildir. Aynı snapshot üzerinde tam derleme, referans doğruluk yolu olarak kalır.

Her task için `input_fingerprint` şunları kapsar: ilgili kaynak içerik hash'leri, parent/scope/dependency hash'leri, seçilmiş binding/config, parser/normalizasyon sürümleri, görünürlük ve maskeleme politikası, enrichment prompt/model deployment profili, çıktı şeması. `artifact_cache` yalnız checksum'ı doğrulanmış güvenli türevi işaret eder. Değişmeyen metin, değişmiş bağlamda eski özeti korumak için yeterli değildir.

| Değişiklik | Yeniden üretilecek kapsam |
|---|---|
| Dosya içeriği | Dosyanın entity/evidence/kenarları; bunlara dayanan özet/chunk/vektörler |
| Dosya silinmesi | O dosyanın bütün türevleri; gelen/giden relation, FTS, embedding ve bağlı açıklamalar |
| Sembol imzası/route | İlgili reverse dependency kapanımı; caller veya endpoint çözümleri |
| Tablo kolonu/schema değişimi | O şemaya bağlı SQL qualification ve kolon lineage görevleri |
| ODI context/binding | İlgili logical→physical bağlar ve bütün aşağı türevler |
| Parser sürümü | İlgili dil/source türünün extraction ve aşağı aşamaları |
| Prompt/model deployment değişimi | İlgili enrichment görevleri; deterministik parse cache'i korunabilir |
| Embedding model/boyut/normalizasyon | İlgili vektörlerin tamamı; farklı profil vektörleri karıştırılmaz |
| Gizlilik/maskeleme politikası | Etkilenen kanıt, özet, FTS, cache ve vektörlerin tamamı |

Silme işlemi yeni snapshot manifest'iyle önceki manifest arasındaki tam dosya kümesi farkından bulunur. Eksik tarama sonucu "silindi" diye kabul edilmez; kaynak okuma başarısızsa snapshot eksik sayılır ve yayın durur. Silinen nesnenin kimliği audit/build geçmişinde tutulabilir; yeni runtime paketinde aktif bilgi olarak kalmaz.

Bağımlılık kapanımı bilinmiyorsa dar tahmin yapmak yerine ilgili source/component yeniden derlenir. Topoloji/normalizasyon kırıcı değişimde bütün proje tam derlenir. Döngülü çağrı grafiğinde ziyaret edilen küme ve strongly connected component yaklaşımıyla sonlu invalidation yapılır. Bir türevin silinmiş kanıta referansı kaldığında paket doğrulaması başarısız olur.

## 11. Tam Derleme Referansı Ve Determinizm

Tam ve artımlı derleme aynı snapshot üzerinde canonical entity/edge/evidence/chunk hash kümeleriyle karşılaştırılır. Paket timestamp'i veya SQLite fiziksel sayfa sırası farklı olabilir; anlamsal karşılaştırma tanımlı canonical export üzerinden yapılır. Deterministik aşamalar aynı config'te aynı sonuca ulaşmalıdır.

LLM çıktısı doğası gereği bit düzeyinde tekrarlanma garantisi taşımaz. Parite kontrolü iki parçalıdır: deterministik extraction/graph tam eşitliği; zenginleştirmede aynı sabit cache cevabıyla invalidation eşitliği ve gerçek çağrı çıktısında kanıt/JSON/kapsam kabulü. Başarısız model sonucu deterministik veriyi değiştiremez. İşin başında feature profili dondurulur; model özelliği zorunluysa eksikliği yayın kapısını kapatır, isteğe bağlıysa kapsam raporunda açıkça görünür.

## 12. Paket Yayın Kapıları

1. Snapshot bütünlüğü, kaynak kapsamı ve deployment eşleşmesi kontrol edilir.
2. SQLite `integrity_check` ve `foreign_key_check`; source/evidence/edge/chunk referans bütünlüğü doğrulanır.
3. Her `VERIFIED` bilgi için destekleyici kanıt ve kural bulunur; kanıt dışı model iddiası reddedilir.
4. `requires_all` kapsam birleşimi tüm türevlerde doğrulanır; gizlilik taraması temiz olmalıdır.
5. Parser hata/unsupported oranları source türü başına gösterilir; zorunlu pilot senaryoları geçmelidir.
6. Embedding etkinse gerçek boyut, sayı, sonlu değerler ve profil tutarlılığı; FTS aktif chunk sayısı ve silinme tutarlılığı doğrulanır.
7. Yayın DB'si checkpoint edilip kapatılır; paket taşınabilir tek SQLite dosyasına finalize edilir. Geçici WAL/SHM dosyasına bağımlı çıktı yayınlanmaz.
8. Manifest ve DB checksum'ı üretilir; `build_artifact=VALIDATED` olur. Manuel deploy, doğrulanmış paketi atomik olarak etkinleştirir. Başarısız build veya deploy önceki geçerli paket dosyasını korur. Uygulamanın gerçek dağıtım sürümü değişmişse eski dosyanın korunması güncellik kanıtı değildir; `07_PAKET_VE_YAYIN.md` uyarınca runtime eşleşmez durumunu bildirir ve güncel sürüme bağlı bilgi sunumunu durdurur.

Hazırlık scriptinin gerçek corpus üzerinde çalışmış olması bu kapıların ürün uygulamasında tamamlandığı anlamına gelmez. Kodlama aşamasının ilk hedefi bu sözleşmeleri küçük dikey dilimde uygulayıp gerçek kaynak biçimlerinden türetilmiş maskelenmiş fixture'larla doğrulamaktır.
