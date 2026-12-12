# Doğrulama Ve Model Değerlendirme Planı

## Kanıt Türleri

Bu hazırlıkta gerçek arşivler okunmuş, sözleşmeler üretilmiş ve yerel prototipler kontrol edilmiştir. Ürünün HTTP/MCP servisleri henüz yazılmadığından bir yerel şema testi gerçek kimlik sistemi, model kalitesi veya ürün güvenlik testi yerine geçmez. Sonuçlar dört statü kullanır: PASS, FAIL, NOT_RUN ve BLOCKED. Eksik erişim NOT_RUN ise sıfır hata gibi raporlanmaz.

`AI/16_DOGRULAMA_SONUCLARI.md` yalnız gerçekleşmiş kontrolleri toplar. Buradaki sayısal kalite ve süre değerleri yeni ürün için başlangıç kabul hedefidir; ölçülmüş sonuç veya kurumun onaylı SLA'sı değildir.

## Hazır Deney Malzemesi

| Dosya | İçerik | Kullanım |
|---|---|---|
| yerel_dogrulama.py | SQLite, kaynak kanıtı/kapsam, current-only, maliyet ve sözleşme PoC | Model/ağ gerektirmez |
| kaynak_incele.py | Gerçek arşiv envanteri, ODI sınıf/ID sayacı | Kaynakları okur; ürün derleyicisi değildir |
| kaynak-sayaci-kontrolu.py | Sayaç davranışı ve rapor eşliği | Sentetik saldırgan XML/secret değeri ve ölçüm tohumları |
| ekran_dogrula.cjs | HTML taslağının durum ve HTML üretim kontrolleri | Gerçek browser/CSS testi değildir |
| guvenlik-kabul.csv | 35 negatif + 5 normal kullanım vakası | Ürün geliştirilince gerçek güvenlik suite'ine dönüşür |
| benchmark-v1.jsonl | 24 sentetik kullanım/değişiklik/enjeksiyon vakası | Beklenen davranış ve gerekli evidence id'leri |
| benchmark-korpus.json | Vakaların çözülen sentetik kaynak kanıtları | Gerçek müşteri/üretim bilgisi içermez |
| odi-dogrulama-tohumlari.jsonl | 6 gerçek XML yapısal ölçüm vakası | Source hash ve locator; model cevabı test edilmedi |
| model_smoke.py | Kurum ortamında üç etkin alias için küçük biçim testi | T11 sırasında geçerli allowlist/env varsa Codex --run ile otomatik çalıştırır; eksik yapılandırma NOT_RUN |

Sentetik vaka anahtarları gerçek GPU/SKY iş akışını temsil etmez. Hazır corpus test altyapısını ve hata davranışını kurmak içindir. İş kalitesi kararı için GPU ve SKY uzmanlarının gerçek soruları ayrıca etiketlenir. ODI sayım tohumlarının makinece doğrulanması, iş anlamının veya tam lineage'in doğrulandığı anlamına gelmez.

## Kapılar

| Kapı | Test | Başlangıç Kabulü | Aşama |
|---|---|---|---|
| G01 | Şema/FK/hash/kanıt/kapsam/varyant uyumu | Kritik kontrol hatası 0 | Her paket |
| G02 | Silme ve tam derleme eşdeğerliği | Silinen entity/evidence/chunk/edge/vector/summary dönen 0; mantıksal tam-build eşliği | Cache açılmadan |
| G03 | Proje/rol/yetki/cursor izolasyonu | Yetkisiz içerik 0; kimliksiz erişim reddi | Pilot öncesi |
| G04 | SQL/FTS/ZIP/XML/path/injection kontrolleri | Tanımlı kritik negatif vakalar PASS; normal vakalar işlevsel | Pilot öncesi |
| G05 | Gerçek parser corpus doğrulaması | Zorunlu source parse başarısı; unsupported oranı ve etkilenen sorular açıklanmış | Adaptör kabulü |
| G06 | Exact lookup ve kanıt kimlikleri | Altın kümede exact Top1 %100; olmayan evidence id 0 | Retrieval kabulü |
| G07 | Doğal dil retrieval | Uzman etiketli sorularda Recall@10 başlangıç hedefi ≥%90; karşılaştırma alt grupları açık | Vektör açılmadan |
| G08 | LLM açıklama doğruluğu | Uydurma nesne/kanıt 0; iddia kanıt uyumu başlangıç hedefi ≥%95; kritik yanlış iş kuralı 0 | Model açıklaması açılmadan |
| G09 | Kullanım ve maliyet muhasebesi | Her deneme kaydı; unknown/null kaybı 0; fixture formülleri tam eşleşme | Model çağrısı öncesi |
| G10 | Kesinti ve devam | İş/deneme kaybı 0; stale worker yayını 0; idempotent tekrar | İş yönetimi kabulü |
| G11 | Gerçek ekran tarayıcı kontrolü | Masaüstü/mobil, klavye, modal odak, kontrast, overflow kontrolleri | UI kabulü |
| G12 | Kurum kimlik/ağ/sertifika/Bitbucket/LiteLLM | Kurum ortamı smoke ve negatif yetki testleri | Entegrasyon |
| G13 | Sürüm eşleşmeli yayın | App release ile bilgi snapshot aynı; yanlış/eksik receipt reddi | PROD öncesi |

Sıfır sızıntı bir hedef ve test kapısıdır; sonlu test kümesi tüm olası prompt injection saldırılarının engellendiğini kanıtlamaz. LLM davranışından bağımsız sunucu yetkisi, sınırlı araç kümesi ve kaynak/secret ayrımı korunur.

## Retrieval Deneyi

Aynı dondurulmuş kaynak snapshot'ında üç koşul karşılaştırılır: exact+FTS, ham chunk embedding+FTS, doğrulanmış kısa bağlam prefix'li embedding+FTS+ilişki genişlemesi. Bir deneyde model, diğerinde kaynak sürümü değiştirilmez. Değişen parametre ve veri ayrımı rapora yazılır. Yeni şeyin daha iyi olduğu adından çıkarılmaz.

Her GPU/SKY setinde isimle arama, Türkçe iş terimi, çapraz katman, benzer isim, silinen nesne ve cevabı bilinmeyen örnekler bulunur. Başlangıçta proje başına 20–30 uzman sorusu yeterli bir pilot setidir; bu sayı istatistiksel genelleme garantisi değildir. Soru seçimini kolay örneklere göre daraltmayın. Ayar yapmak için kullanılan sorular ile son kabul soruları ayrılır.

Recall@k beklenen kanıtların ilk k içinde bulunma oranıdır. MRR ilk doğru sonucun konumunu, kanıt isabeti dönen kaynakların gerçekten iddiayı desteklemesini ölçer. Beklenen cevabı olmayan sorularda çekimser kalma ve eksik kapsam açıklaması ayrıca ölçülür. Erişim testinde gizli kaydın geri gelmemesi, alakalı sonucun dönmemesinden daha öncelikli kapıdır.

## Model Karşılaştırması

DeepSeek ve Qwen aynı temiz kesit, aynı görevlendirme ve aynı çıktı şemasıyla karşılaştırılır. GLM blocked olduğu sürece çağrılmaz. BGE-M3 embedding'i cevap yazan model gibi değerlendirilmez; vektör biçimi ve retrieval kalitesi ayrı ölçülür.

Ölçülecek alanlar: doğru iddia, hatalı/kanıtsız iddia, doğru evidence id, kapsam daraltma ihlali, açıklama faydası, Türkçe okunabilirlik, input/output/cache/reasoning tokenları, her deneme gecikmesi, tekrar sayısı ve maliyet. LLM-as-judge yalnız yardımcı inceleme olabilir; aynı model kendi cevabının tek hakemi olmaz. Kritik lineage ve hesaplama cevabını alan uzmanı kontrol eder.

Model smoke betiği yalnız küçük sabit sentetik istekler kullanır. Kurum LiteLLM anahtar aliası `cortex-management` olacaktır. Kullanıcının sağladığı güvenli yerel yapılandırma mevcutsa T11 bu testi tekrar kullanıcı onayı istemeden çalıştırır. Başarı; kurum erişimini, beklenen JSON veya vector biçimini ve mevcut sayaçları gösterir. Maksimum context, gerçek uygulama doğruluğu veya saldırılara dayanıklılık bu betikle kanıtlanmaz. Betik iç endpointleri rapora yazmaz, yönlendirme izlemez ve otomatik retry yapmaz.

## Süre Ve Kaynak Bütçesi

Pilot başlangıç hedefi aynı host'ta exact/FTS sorgu p95 ≤500 ms, sınırlandırılmış graph sorgu p95 ≤1 saniye; embedding dış servis beklemesi ayrıca ölçülür. Runtime request için toplam süre/kenar/bellek limitleri kabul korpusunda ayarlanır. Tek sentetik in-memory SQLite ölçümünün kurum sunucusunda aynı süreyi sağlayacağı ileri sürülmez.

Derleme için başlangıçta sabit süre garantisi verilmez. Repo dosya sayısı, dışlanan build çıktısı, parser kapsamı, chunk sayısı, model görev sayısı, cache hit ve token sayısı raporlanır. İlk gerçek çalışmanın ardından süre/maliyet üst sınırı kesinleşir. UI bu süre boyunca doğru kısa olaylar gösterir; sahte yüzde veya tahmini kalan süre zorunlu değildir.

## Rapor Formatı

Her rapor source snapshot/hash, ürün commit'i, parser/prompt/model sürümü, test verisi tipi, execution zamanı, donanım ve komut içerir. Sonuç satırı test_id, beklenen, gerçekleşen, PASS/FAIL/NOT_RUN, güvenli kanıt referansı ve sınırlama taşır. Tam prompt/ham cevap ve gizli akıl yürütme rapora alınmaz; gerekli temiz alıntı scoped denetim artefaktı olarak saklanır.

Kurum girdileri hazır olmadığında ürünün yerel kısmı geliştirilebilir. SSO, gerçek dağıtım receipt'i ve model/ağ testleri tamamlanmadan PROD uygunluğu etiketi verilmez. Bu hazırlık, söz konusu ortamlara erişilmiş gibi bir boşluğu kapatmaz.

T11 smoke `--profile management` ve `--profile query` olarak iki ayrı güvenli proses çalıştırır; gerçek yerel secret değerlerini ajan okumaz. Sonuçlar ayrı dosya/profil aliası ile kaydedilir. Bitbucket kimliği sağlanmadığı için uzak ağ doğrulaması BLOCKED; yerel snapshot ve mock kabulü gerçek remote kabulü sayılmaz.
