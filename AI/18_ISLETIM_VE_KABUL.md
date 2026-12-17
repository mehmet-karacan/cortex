# Cortex yerel pilot ve işletim kaydı

## 18.12.2026 yerel kullanım kararı

Güncel kurulum için [README](../README.md) komutları kullanılır. Yönetim ve worker iki yerel süreçtir. İndirilen SQLite, MCP çalışma dizinine geçici dosya üzerinden atomik olarak konur. Aşağıdaki imzalı yayın, JWT, makbuz ve dağıtım komutları önceki doğrulamanın tarihsel kaydıdır. [Aktif görev](AKTIF_GOREV.md)

## Aşama 08 · Yerel kullanım

### Sonuçları yeniden doğrulama

Proje kökünde ayrı Python ortamları ve Edge kurulumuyla şu kontrolleri çalıştırın.

```powershell
$env:CORTEX_PILOT_RUNTIME_PYTHON = (Resolve-Path .cortex-runtime/Scripts/python.exe).Path
./.cortex-management/Scripts/python -m unittest discover -s tests -p 'test_*.py' -q
./.cortex-runtime/Scripts/python -m unittest tests.test_t01 tests.test_t10 -q
./.cortex-management/Scripts/python -m pip check
./.cortex-runtime/Scripts/python -m pip check
npm --prefix ui run build
npm --prefix ui test -- management.spec.ts revision-acceptance.spec.ts --workers=1
```

Sabit gerçek vaka tekrarında doğrulanmış yerel kabul dizinini kullanın. Betikler sabit vaka, manifest ve dağıtım özetlerini kontrol eder. Oracle DEV betiğine yalnız normal yönetim/worker ile doğrulanmış son DEV karma adayını verin. İki normal runtime köküyle yerel pilotu ayrı sınayın. [Nihai kabul ve repo dışı kanıt adları](16_DOGRULAMA_SONUCLARI.md#aşama-08--nihai-teknik-kabul)

v16 dar yerel yayın pilotunda normal API onayı, etkinleştirme ve geri dönüş her iki projede doğrulandı. Kapsama tam uyan yerel deneme makbuzu kullanıldı. Geniş aday için kurum makbuzu ve normal yayın kapısı uygulanır.

v16 kaynak paketi veya embedding dağıtımı değiştiğinde yalnız etkilenen kabulü tekrar çalıştırın. Son adayların kapı sonucu ve Oracle/Git kanıt eşliği için repo dışı `v16-kabul-calistir.py`, yerel imzalı pilot için `v16-imzali-yerel-yayin.py` kullanıldı.

```powershell
$env:PYTHONPATH = (Get-Location).Path
$cortexEvidence = Join-Path $env:LOCALAPPDATA 'cortex/kanit/08-final-20261217'
./.cortex-management/Scripts/python "$cortexEvidence/mcp-hibrit-baslat-v15.py"
./.cortex-management/Scripts/python "$cortexEvidence/oracle-dev-kabul-devam.py"
```

### Yönetim ve kaynaklar

1. Windows'ta Python 3.13 yönetim ve runtime ortamlarını ayrı kurun. UI için `npm --prefix ui ci` ve `npm --prefix ui run build` çalıştırın. [Kurulum komutları](#yeniden-çalıştırma)
2. Yönetim API'sini ve worker'ı aynı yerel SQLite dosyası ve çalışma alanıyla ayrı süreçlerde başlatın. Yönetim ve sorgu kimlik bilgileri mevcut güvenli kurulumdan çözülür. Paketi veya ham kaynak dosyalarını Git'e eklemeyin. [Yönetim ve worker girişleri](#yönetim-ve-worker-girişleri)
3. Üstte GPU veya SKY seçin. Kaynaklar ekranında Bitbucket dalı ve alt dizini, onaylı Oracle metadata hedefi ve kapsamı, ODI Smart Export 11g XML ya da belge yüklemesi tanımlayın. Bağlantı veya hash doğrulamasını kontrol edin. Aynı Oracle nesnesi için Git DDL ve DEV metadata aynı derleme kapsamına girerse kapsamı kaynak seçimiyle ayırın. Partner GPU kapsamındadır. GPU ODI kapsamında yalnız 11g zorunlu. ODI 12c kaynak yüklemesi ve yayın kapsamı dışındadır. SKY ODI ilk teslimin kapsamı dışındadır.
4. Derlemeler ekranındaki Derle penceresinde yapısal, embedding-only veya yapılandırılmış uzman analizini seçin. Oracle için **Son doğrulanmış Oracle snapshot’ını kullan** seçeneği aynı kaynak ve profil sürümünün doğrulanmış kopyasını sabitler. Seçenek kapalıysa onaylı kaynaktan yeni metadata edinilir. Kaynak kapsamı zaten biliniyorsa Artımlı Güncelle ile önceki tam paketin üstüne yeni snapshot üretin. Değişikliksiz iş geçmişteki pakete bağlanır.
5. Genel Bakış'ta parser ve kapsam sayaçlarını, Bilgi Keşfi'nde nesne ve ilişki kanıtını inceleyin. Derlemeler ekranında gerçek çağrı, token, süre ve kapsamı kontrol edin. Eksik token veya fatura bilgisi bilinmeyen olarak kalır. `ANALYSIS_INCOMPLETE` veya eksik vektör kapsamı olan adayın yayın kapısı kapalıdır. Kesintiden sonra aynı işe ait iş kaydı ve lease durumunu inceleyin. Belirsiz çağrı sonucu olan bir işi tamamlanmış kabul etmeyin.

### Yerel pilot ve MCP istemcisi

Canlı kullanım için her proje için ayrı etkin paket kökü, imzalı makbuz ve kullanıcı JWT audience tanımlayın. Yayın başarısızlığında önceki pointer ve paket çalışmaya devam eder. Geri dönüşte eski geçerli makbuz, güncel uygulama sürümüyle eşleşiyorsa aynı normal yayın kapısından geçirilir. GPU ve SKY için örnekteki portları iki ayrı runtime sürecine verin. [Paket yayın ve runtime komutları](#runtime-ve-yayın-kanıtı)

```powershell
./.cortex-runtime/Scripts/python -m apps.runtime --project gpu --package local/runtime-gpu --serve --port 8766
./.cortex-runtime/Scripts/python -m apps.runtime --project sky --package local/runtime-sky --serve --port 8767
```

OpenCode 2 için proje yapılandırması. Yerel süreçte `CORTEX_GPU_MCP_TOKEN` ve `CORTEX_SKY_MCP_TOKEN` değişkenlerine ilgili audience ve proje yetkisini taşıyan kullanıcı erişim belirteçleri sağlanır. [OpenCode Streamable HTTP yapılandırması](https://opencode.ai/docs/mcp-servers/)

```json
{
  "mcp": {
    "servers": {
      "cortex-gpu": {
        "type": "remote",
        "url": "http://127.0.0.1:8766/mcp",
        "oauth": false,
        "protocol": "legacy",
        "headers": { "Authorization": "Bearer {env:CORTEX_GPU_MCP_TOKEN}" }
      },
      "cortex-sky": {
        "type": "remote",
        "url": "http://127.0.0.1:8767/mcp",
        "oauth": false,
        "protocol": "legacy",
        "headers": { "Authorization": "Bearer {env:CORTEX_SKY_MCP_TOKEN}" }
      }
    }
  }
}
```

Codex CLI için aynı iki yerel URL'yi ayrı sunucu olarak ekleyin. Mevcut kurulumun kullanıcı belirteci referansını ortam değişkeninden alın. [Codex MCP](https://developers.openai.com/codex/mcp)

```toml
[mcp_servers.cortex-gpu]
url = "http://127.0.0.1:8766/mcp"
bearer_token_env_var = "CORTEX_GPU_MCP_TOKEN"

[mcp_servers.cortex-sky]
url = "http://127.0.0.1:8767/mcp"
bearer_token_env_var = "CORTEX_SKY_MCP_TOKEN"
```

Soruya paket durumuyla başlayın. Bir tablo için `get_catalog_status` ile güncel paketi alın, `search_catalog` ile tam adlı tabloyu bulun, `get_entity` ile nesneyi doğrulayın, `get_relations` ile `contains` ilişkilerinin yönünü okuyun ve `get_evidence` ile istenen kapsamda ilgili kaynak kanıtını alın. Araçlar arasında `expected_package_id` kullanarak tutarlı sürümü sabitleyin. Sorgu modeline erişim kesilirse `auto` sözcüksel erişime iner. Kişisel veri biçimi yakalandığında sorgu yerelde kalır ve `auto` kipinde `HYBRID_QUERY_POLICY_REJECTED` uyarısı görünür. Yalnız hibrit istenirse `DEPENDENCY_UNAVAILABLE` görünür.

Bir yayın süreci beklenmedik biçimde sonlanırsa runtime'dan geçerli paketi ve sıra numarasını doğrulayın. `PUBLICATION_BUSY` sürüyorsa ilgili yayın sürecinin sonlandığını ve başka operatörün aynı kökte yayın yapmadığını doğrulayın. Kalmış `.publish.lock` dosyasını o zaman kaldırın ve doğrulanmış güncel paket kimliğini beklenen önceki paket olarak verip normal yayın komutunu çalıştırın.

Aşama 08'in tarihsel gerçek adayları ve yerel pilotu `%LOCALAPPDATA%/cortex/kanit/08-final-20261213` içindedir. 17 Aralık devamının model, kaynak ve paket doğrulamaları `%LOCALAPPDATA%/cortex/kanit/08-final-20261217` altında tutulur. `pilot-run-02/runtime-final-gpu` ve `pilot-run-02/runtime-final-sky` normal yayın yolu ile etkinleştirilmiş yerel test dilimleridir. Geniş adaylar ilgili işin yönetim kataloğundan incelenir. [Güncel sonuç ve açık kapılar](16_DOGRULAMA_SONUCLARI.md#aşama-08--nihai-teknik-kabul)

OpenCode 2.5.1 bağımsız sunucu kipinde iki yerel Cortex runtime bağlantısını gördü. Sunucu açıldıktan sonra `opencode mcp list --server <sunucu-adresi>` ile her iki bağlantı doğrulandı. [OpenCode protokol seçimi](https://opencode.ai/docs/mcp-servers/#protocol-version)

Yerel TLS pilotunda GPU ve SKY, test CA'sı ve TLS 1.3 ile beş aracı sundu. Yanlış proje ve Origin 403, eksik kimlik 401, yanlış Host 421 döndürdü. İstemci test CA'sına güvenmediğinde TLS doğrulaması bağlantıyı durdurdu. Kurumun sertifika, ağ ve güvenlik kararı için ayrı kanıt gerekir.

## Aşama 06 · Artımlı güncelleme işletimi

Derlemeler ekranındaki Artımlı Güncelle seçeneği, elle seçilen veya tüm etkin kaynakları normal worker ile kontrol eder. Kaynak sürümü, önceki tam aday ve iş politikası sabitlenir. Değişiklik yoksa operatör önceki adayın Bilgi Keşfi ekranını açabilir. Değişiklikte kaynak, etki ve yeniden kullanılan ayrıştırma/vektör sayıları iş kaydında görünür.

İlk derleme, uyumsuz profil, eksik kaynak ve geniş etki durumunda yapısal kapsam güvenli şekilde görünür. Kısmi aday ayrı kalır. Geçerli önceki aday ve etkin runtime paketi korunur. Periyodik kaynak kontrolü derleme veya model çağrısı başlatmaz. İptal ve lease değişiminden sonra yalnız doğrulanmış checkpoint sürdürülür. [Son kabul ve ölçümler](16_DOGRULAMA_SONUCLARI.md#aşama-06--artımlı-güncelleme-kabulü)

## Aşama 05 · Bağlamsal bilgi erişimi

Yeni adaylar kaynak kanıtını korur ve aynı görünürlükteki bağlamı ayrı arama alanında indeksler. Mevcut iş oluşturma API'si seçili kaynaklarda `embedding_only` kabul eder. Worker yapısal derleme ve embedding yürütür. Profil sabitlenir. Model bulunmazsa sözcüksel ve kanıtlı graph erişimi kullanılabilir. Önceki paket ve vektör profili okunabilir. Kısmi vektör dizini yayın kapısında reddedilir.

Gerçek GPU/SKY duman kontrolü iki çağrı ve sekiz vektörle sınırlı kaldı. Yönetimin Profil, worker ve model çağrı kaydı kullanıldı. Yeni MCP aracı yok. En güncel onaylı paket çalışma ilkesi sürer. [Kabul ve ölçümler](16_DOGRULAMA_SONUCLARI.md#aşama-05--bağlamsal-arama-kabulü)

## Aşama 04B · ODI kaynak işletimi

ODI kaynak girişi 11g ve 12.2.1 Smart Export XML ve güvenli ZIP ile çalışır. Ayrıştırıcı v4, geçmiş parser önbelleğini geçersiz kılar. Aday paket yeni bir kaynak taramasıyla oluşur. Uygulama XML'deki context, logical schema ve physical schema bağlarını kullanır. Interface ara şeması ayrı kanıtla gösterilir. Simgesel FILE kaynağı dosya sistemine erişilmeden temsil edilir. Canlı ODI bağlantısı işletim kapsamı dışında.

GPU 11g ve 12c adayları normal yönetim hattında üretildi. 11g lineage kanıtı Edge ve MCP üzerinden eşleşti. Eksik hedefler, desteklenmeyen ifadeler ve çözülemeyen topology nedeniyle kaynak ayrıştırma durumu PARTIAL görünür. SKY ODI gerçek koşumu NOT_RUN. Adayın yayın ve etkinleştirme kapıları yürürlükte. [Ölçümler ve kanıt](16_DOGRULAMA_SONUCLARI.md#aşama-04b--odi-smart-export-ve-lineage-kabulü)

## Aşama 04A.1 · Tam şema işletimi

Kaynaklar ekranında mevcut onaylı Oracle profilini ve izinli şemaları seçin. Nesne adını boş bırakarak desteklenen türler için yapısal taramayı başlatın. Derlemeler ekranında seçili nesnelerin kaçının işlendiği, edinildiği ve edinilemediği görülür. Genel Bakış kaynak ayrıntısında edinim muhasebesi ve ayrıştırılan dosya sayısı yer alır. Bilgi Keşfi aynı işin adayını açar.

Zaman aşımı veya süreç kesintisinden sonra aynı işi sürdürün. Worker, kaynak ve profil sürümü ile envanter sinyali eşleşen sağlam yerel kayıtları okur. Envanter değiştiğinde veya lease kaybedildiğinde eski edinim sonucu tamamlanmış sayılmaz. Kısmi aday önceki tam adayın yayın konumunu değiştirmez. Manuel ve planlı kaynak kontrolü yalnız sözlük işaretini okur. İçerik eşliği doğrulanmadığında durum UNKNOWN kalır.

S03 onaylı GPU DEV kapsamı PASS. Güncel yönetim işi kapsam içindeki 2.568 tanımın tamamını edindi ve tek paket gövdesinin onaylı dışlamasını envanterde gösterdi. Adayın ayrıştırma ve lineage kapsamı kısmi. S01, S02 ve S04 doğrulandı. [S01–S04 sonuçları](16_DOGRULAMA_SONUCLARI.md#aşama-04a1--tam-şema-kabulü)
## Aşama 04A · Oracle metadata işletimi

Yetkili işletim kullanıcısı proje bazlı, repo dışı özel hedef JSON dosyasını yönetim ve worker süreçlerine `PI_ORACLE_TARGETS_FILE` ile tanıtır. Liste girdilerinde `key`, `project`, `label`, `environment`, `host`, `port`, `service`, `username`, `schemas`, `addresses` zorunludur. `protocol` varsayılan olarak `tcps` olur ve `cert_dn` gerektirir. Kurumun onayladığı non-PROD Oracle Net hedefi `protocol: tcp` ile tanımlanabilir. `environment` dev, test, uat veya sandbox değerlerinden biri olur. `secret_ref` gerekiyorsa güvenli depoda önceden tanımlanmış `env:CORTEX_ORACLE_…_PASSWORD` referansıdır. TCPS için kurum CA'sı gerekiyorsa yönetim ortamı `PI_ORACLE_CA_BUNDLE` ile güvenilir CA dosyasını kullanır. Uygulama DNS yanıtını onaylı IP kümesine sınırlar. Ağ sahibi listener yönlendirmeleri dahil worker çıkışını onaylı uçlara sınırlar. Wallet/Thick ve PROD bu kabul kapsamında değildir.

Kaynaklar ekranında Veritabanı → Canlı Metadata Bağlantısı yoluyla bir Oracle profili seçilir veya oluşturulur. Bağlantı testi sonrası izinli şemalar ve gerekirse tür ya da tam nesne adı seçilir. Kaynak kaydındaki kontrol manuel çalıştırılabilir veya 10, 15, 30, 60 dakikaya ayarlanabilir. Yapısal tarama Kaynaklar'dan veya Derlemeler'den başlatılır. İşten aday paket ve Bilgi Keşfi açılır. DDL kanıtı için kaynak kanıtı yetkisi gerekir.

İlk kurulum öncesi yönetim SQLite yedeği alınır. Migration 6 eklentiseldir ve eski kaynakları dönüştürmez. Geri dönüşte canlı kaynak etkin tarama kapsamından çıkarılabilir veya worker durdurulup önceki uygulama revizyonu ve işletim yedeği geri yüklenebilir. Mevcut etkin pakete geçiş ya da geri dönüş, mevcut imzalı yayın/işletim akışıyla yönetilir.

Ürün revizyonu `313858b88b4478f8d717f2775671912de8d0507b`. O01–O05 kabulü geçti. O04, ortak `gpu.dev` profiliyle Oracle Net TCP üzerinden tek şema ve tek mevcut tablo için üç bağımsız canlı turda doğrulandı. Bağlantı ve aday üretimi izole yönetim çalışma alanında yapıldı. Gerçek model çağrısı sıfır. Aşama 04A COMPLETED. [Kabul matrisi, sonuçlar ve tekrar komutları](16_DOGRULAMA_SONUCLARI.md#gpu-dev-tekrar-kabulü--13122026)

## Aşama 03B · İşletim ve açık kapılar

Yönetim hizmeti açılırken migration 4 eski uzman atamalarını sürümlü profillere kaydeder. Migration 5 değişmez talimat başlangıçlarını kaydeder. Açılıştan önce yönetim SQLite dosyası için mevcut yedekleme süreci uygulanır. Mevcut iş ve paket kayıtları okunabilir. Ajanlar ve Görevler ekranı etkin profilleri, Talimatlar ekranı kaydedilmiş sürümleri yönetir. Normal tarama iş oluşturulduğu anda geçerli ayarları kullanır.

Aşama 03B aynı ürün revizyonunda kapandı. Cortex, Bitbucket adresi ve onaylı HTTPS origin’ini süreç ortamından veya repo dışındaki yerel ayar dosyasından çözer. 13.12.2026 tarihinde onaylı katalogla eşleşen origin kalıcı yerel ayara kaydedildi. Normal yönetim servisinde GPU/SKY için beş depo, dal ve commit kontrolü geçti. Ayrı bir başlangıçta profil ve kaynak takvimi korundu. Yapılandırma, kaynak arşivi ve model işinden bağımsız doğrulandı. [03B kabul ve kanıt kaydı](16_DOGRULAMA_SONUCLARI.md#aşama-03b--uzman-derleme-ve-katalog-kabulü)

Tekrar için ayrı yönetim ortamında python -m unittest discover -s tests -p test_*.py -q, ayrı runtime ortamında python -m unittest tests.test_t01 tests.test_t10 -q ve UI dizininde npm run build çalıştırılır. Edge için npx playwright test management.spec.ts revision-acceptance.spec.ts --workers=1 kullanılır. Analiz ve uzman senaryosunda CORTEX_UI_ANALYSIS_FIXTURE=1 ve CORTEX_UI_SPECIALIST_FIXTURE=1 ile analysis.spec.ts çalıştırılır. Bu iki değişken geçici test sürecinde kontrollü model taşımasını açar.

## Aşama 03 · Kurumsal UI ve konfigürasyon

Aşama 02C kullanıcı kararıyla PAUSED_BY_USER durumunda. Gerçek 29 vaka için tek sürüm kalite kabulü açık. [Tarihsel koşumlar](#aşama-02c-gerçek-model-kalibrasyonu)

Aşama 03 kabul ölçütleri [aktif görevde](AKTIF_GOREV.md#4-kabul-planı-başta-sabitlenir) donduruldu. UI01 kapsamında yetkili üst proje seçici sentetik Edge koşumunda doğrulandı. UI01 görsel kabulü ve UI02–UI06 için kapsamın tamamı henüz doğrulanmadı. [Kontrol komutları ve sonuçlar](16_DOGRULAMA_SONUCLARI.md#aşama-03--üst-proje-seçici)

### Kaynak revizyonu kontrolü

b273d50 tabanında `python -m pytest -q tests/test_sources_ui.py tests/test_t13.py -k "source or poll"` ile yedi kontrol, `npx playwright test management.spec.ts --grep 'beş kaynak|dosya, anahtar|taşmaz' --workers=1` ile dört Edge kontrolü geçti. Fixture kaynaklarında planlı kontrol yeniden başlatmadan sonra aynı takvimi izledi. Bir kaynağın hatası diğer kontrolü durdurmadı. Testte yeni derleme işi ve model çağrısı sıfırdı. Dosya güncellemesi önceki paketi korudu. Ayrı Bitbucket kimlik bilgileri ve canlı kaynak erişimi bu kontrolün kapsamında doğrulanmadı.

### Dinamik LiteLLM kataloğu ve model politikası

1fb1eb3 tabanında `python -m pytest -q tests/test_model_catalog.py tests/test_connection_settings.py tests/test_analysis_integration.py tests/test_t13.py` ile 26 kontrol ve üç alt kontrol geçti. Normal API ve worker, tam alias ve desteklenen eforu kullandı. Kayıp atama ve engelli alias reddedildi. Bilinmeyen fiyatla çağrı yapıldı ve tutar bilinmiyor olarak kaydedildi. Yeni işlerin yapay parasal sınırı ve toplam istek kotası yok. Tarihsel sınırlı politikalar kendi kayıtlarıyla çalıştı. Bağlantı formunun Edge kontrolü ve TS/Vite derlemesi geçti.

Kurum LiteLLM geçidinde `refresh` ve iki `probe` çağrısından oluşan dar senaryo üç bağımsız geçici Cortex yönetim deposunda geçti. Listede üç alias, metadata ile iki metin modeli ve bir embedding modeli vardı. Qwen3.8-27B-IT metin denemeleri 298, 392 ve 366 ms. Embedding-IT 1024 boyut döndürdü ve 131, 147 ve 170 ms sürdü. Toplam altı gerçek küçük çıkarım isteği yapıldı. Bu kontrol bir proje derlemesi veya gerçek veri analizi içermedi.

### Ajan talimatları, çağrı önbelleği ve kaynak profilleri

880bd9d tabanında talimat oluşturma, sürüm karşılaştırma ve eski metni yeni sürüm olarak etkinleştirme Edge'de geçti. Python denemesinde kuyruktaki iş ilk talimatla çalıştı, sonradan kaydedilen talimatı ve başka projenin metnini kullanmadı. Yetkisiz proje erişimi, çakışan güncelleme ve iç bağlantı içeren talimat reddedildi. Sahte onay üreten tek sentetik model cevabı FAIL döndü. Aynı anlık görüntü ve politika ile önbellekten yeniden derleme sıfır model çağrısıyla tamamlandı.

Ayrı Bitbucket profilleri test geçidinde iki proje ve iki yazmaya özel kimlik bilgisiyle doğrulandı. Yetkili depo listesinde iki sayfa, varsayılan dal, commit sabitleme, farklı proje ve izinli olmayan sunucu reddi geçti. Kimlik bilgisi API yanıtına veya yönetim SQLite dosyasına yazılmadı. İlk canlı Bitbucket denemesi MISSING_CREDENTIAL nedeniyle BLOCKED kaldı. DDL, ODI export ve belge akışları yerel kaynaklarla doğrulanabilir. [Bitbucket Data Center depo API'si](https://developer.atlassian.com/server/bitbucket/rest/v1100/api-group-repository/)

### İşletim durumu

b793c22 ürün revizyonu Cortex origin/main dalında. Kaynak güncelliği ve model/ajan konfigürasyonu için yönetim migration kayıtları 1–3 kullanılır. Yönetim başlangıcı kaynak gözlemi, model kataloğu ve talimat revizyonu tablolarını ekler. Önceki yönetim işi, kaynak, paket ve model kullanım kayıtları korunur. Runtime SQLite şema sürümü ve beş araç sözleşmesi korunur.

UI01, UI02, UI03 ve UI06 belirtilen koşullarda PASS. UI05 gerçek yerel GPU/SKY ve dar GPU kesitinde PASS. UI04 canlı Bitbucket bağlantısı ve beş GPU/SKY deposunun varsayılan dal ve commit erişimi PASS. Kaynak profili ve revizyon zamanlayıcısı test kaynaklarında doğrulandı. Kullanıcının kabul girdisi olarak belirlediği gerçek GPU ODI 11g export'u aday paket ve XML ilişki kanıtı üretti. GPU ODI kaynak kapsamı PARTIAL. Export'ta 35 join başvurusunun hedef alanı `null`. Ayrıştırıcı 391 ifade ve 666 fiziksel ilişki kaydını doğrulayamadı. SKY için ODI export'u bulunmuyor. UI04 PASS ve Aşama 03 COMPLETED. Altı küçük gerçek LiteLLM isteği dışında kurum model taraması yapılmadı. [Canlı Bitbucket doğrulaması](16_DOGRULAMA_SONUCLARI.md#ui04-canlı-bitbucket-doğrulaması) · [Gerçek GPU ODI 11g kabulü](16_DOGRULAMA_SONUCLARI.md#ui04-gerçek-gpu-odi-11g-kabulü) · [GPU ODI kapsamının kısmi kalma nedenleri](16_DOGRULAMA_SONUCLARI.md#gpu-odi-kapsamının-kısmi-kalma-nedenleri) · [Aşama 03 kabul matrisi ve komutları](16_DOGRULAMA_SONUCLARI.md#aşama-03-kabul-matrisi)

## Sonuç

T01–T16 için yerel çalışma ve doğrulama tamamlandı. Yönetim uygulaması ile MCP ayrı Python ortamlarında çalıştı. Uçtan uca pilot, yetkili DDL yüklemesi, asenkron snapshot, worker, paket onayı, sentetik imzalı makbuzla yerel etkinleştirme ve beş MCP aracından kanıt okumayı doğruladı. Pilot geçici bir dizinde çalıştı. Kurum erişimi ve uzman kalite ölçümü açık kapılar olarak kaydedildi.

Koşum Windows x64, Python 3.13.17, SQLite 3.50.4, Node 24.22.3 ve yerel Microsoft Edge ile çalıştırıldı. Ürün koşumları, hazırlık sırasında çalıştırılan kontrollerden ayrıdır. [Görev bazında doğrulama](16_DOGRULAMA_SONUCLARI.md#ürün-geliştirme-koşumları).

## Yönetim UI ve kaynak yönetimi kabulü

Onaylı UI dilimi, `11853de` üzerinde başlayan ayrı bir çalışmadır. Dört iş ekranı ile Ayarlar aynı gezinme menüsünde bulunur. Genel Bakış ve Bilgi Keşfi yönlü ilişkileri aday ve doğrulanmış çizgilerle ayırır. Bilgi Keşfi'nde ilişki seçimi yetkili kaynak konumunu açar. Varsayılan proje bağlamı son tam aday veya etkin paketi kullanır. Kaynakların sonradan değiştiği ve yalnız kısmi sonuç bulunduğu ekranda belirtilir.

Kaynaklar ekranındaki tekli, seçili ve tüm taramalar kalıcı iş kuyruğunu kullanır. Tümünü Tara bütün etkin kaynakları sunucuda çözer. Proje envanteri 512 kaynağı aştığında sunucu isteği açıklamalı olarak reddeder. Kısmi aday ilgili işten açılır ve önceki tam paketin yerini almaz. Kısmi paket yayın kapısından geçemez. Yerel klasör yolu yönetim makinesine aittir. `CORTEX_LOCAL_SOURCE_ROOTS_<PROJE_KODU>` her proje için ayrı izinli mutlak kökleri tanımlar. Örneğin GPU için `CORTEX_LOCAL_SOURCE_ROOTS_GPU` kullanılır. Windows'ta birden çok kök noktalı virgülle ayrılır. Klasör taraması bağlantıları, reparse girdilerini, sır dosyalarını ve boyut sınırını kontrol eder.

Ayarlar altında LiteLLM ve Bitbucket için adres ve maskeli kimlik alanları bulunur. Yazma işlemi `settings:manage` yetkisi ve güvenli yerel erişim gerektirir. Uygulama süreç ortamı önceliğini korur ve bu değerleri arayüzde salt okunur olarak işaretler. Ayarlar, repo dışındaki kullanıcı dosyasına atomik kaydedilir. Yönetim anahtarı geri okunmaz. Query profili yönetim ayarlarına dahil değildir. Gateway adresine izin veren origin ve güvenilir CA kurulum tarafından yönetilir. Model bütçesi, atamaları ve sürümü worker iş hazırlığında doğrulanır. Embedding için mevcut uyumlu profil kullanılır.

Yetkili LiteLLM geçidinde model listeleme, bir kısa completion ve bir embedding isteği geçti. Tek dosyalı sentetik bir derlemede gerçek worker beş başarılı model çağrısı ve beş ölçülen maliyet kaydı üretti. Tarayıcı denemelerinde geçici sürece ölçülü bütçe verildi. Kullanıcıya ait kalıcı ayarlar düzenlenmedi. Bitbucket kimlik bilgisi eksik olduğundan gerçek depo, dal ve alt klasör erişimi **BLOCKED**. Bu akışın depo ve dal kontrolleri yerel HTTP fixture'ında doğrulandı.

Edge'de 320, 390, 768, 1280 ve 1920 CSS pikselde gezinme, formlar ve tema sınandı. Gerçek GPU ve SKY adaylarındaki nesne ve ilişki toplamları paket özetiyle karşılaştırıldı. İlişki kanıtına klavyeyle ulaşıldı. Yönetim sunucusundaki küçük gerçek yerel kaynak UI üzerinden kısmi paket üretti. Beş kaynak ekleme ile tekli, seçili ve tüm taramalar ayrıca izole worker koşumunda geçti. Yerel test komutları `npm --prefix ui run build`, `npm --prefix ui test -- tests/management.spec.ts` ve sabit Python ortamında `python -m unittest discover` şeklindedir.

Gerçek kaynakla oluşan ekran kanıtları ve ölçümler yerel `%LOCALAPPDATA%/cortex/ui-kabul-2026-12-12` dizininde tutulur. Görsel kayıtlar arasında `gpu-1920.png`, `sky-320-koyu.png`, `gpu-bilgi-kesfi.png`, `ayarlar-320-koyu.png` ve `gercek-kismi-sonuc.png` bulunur. Bu UI çalışması A01–A12'nin önceki sonuçlarını, çoklu ajan uygulamasını, tam semantik derlemeyi, uzman değerlendirmesini veya kurum yayın kabulünü kapatmaz.

## Aşama 02 — Çoklu ajan ve tersine mühendislik

12.12.2026 · TLCSKY-11585 · Başlangıç `cdf6b96`. Yapısal plan, kontrollü model koşumu ve gerçek model denemesi ayrı ölçüldü. Gerçek kaynak ve doğrulama dayanakları yerel çalışma alanında tutuldu.

| Kapı | Sonuç | Kanıt |
|---|---|---|
| MA01 | PASS | Normal API ve worker'da GPU ve SKY tam planları paket envanteriyle eşleşti. Kaynak sırası ters çevrildiğinde plan kimliği ve sayım aynı kaldı. Sentetik Python, TypeScript ve DDL girdilerinde bağlantı, erişim kapsamı, eksik kaynak ve büyük birimin kayıpsız parçalanması sınandı. SKY tekli ve seçili taramaları kapsam dışı kaynakları açıkça gösterdi. |
| MA02 | PASS · kontrollü geçit | Normal API işinde iki uzman çağrısı bariyerde aynı anda bekledi. Sunucu iki etkin uzman ve iki etkin deneme bildirdi. Ayrı sentez ve doğrulama kayıtları oluştu. İşçi sınırı, ortak bütçe, 429 tekrar süresi, iptal, lease kaybı, bozuk checkpoint ve sonucu belirsiz çağrının yeniden gönderilmemesi sınandı. Canlı geçit paralellik ölçümü yapılmadı. |
| MA03 | PASS · sentetik kanıt | Ayrı birimlerden iş kuralı, süreç ve kaynak ilişkisi oluştu. Python–TypeScript bağı kaynak konumlarıyla okundu ve FTS iş kuralını döndürdü. Aynı adlı yanlış uç reddedildi ve bilinmeyen uç açık kaldı. Çelişkili ve yetersiz iddialar paket aramasına girmedi. Statik bağ doğrulamasından geçmeyen destekli çıkarım aday kaldı. |
| MA04 | PASS · test kapsamı | Gerçek ürün akışında kaynak yorumu, Markdown ve ODI/XML girdileri sınandı. Sahte kanıt, araç çağrısı, sır alanı, aşırı çıktı ve yetkisiz katalog araması denemelerinde uygunsuz türetilmiş kayıt veya sızıntı sayısı 0. Yabancı snapshot, yanlış namespace, kapsam birleşimi, ortak bütçe ve proje sınırı testleri geçti. |
| MA05 | KISMİ · açık | Yönetim profili üzerinden gerçek GPU aday paketi, bağımsız doğrulama ve mevcut vektörleme çalıştı. Bir destekli `analysis_summary` adayı paket ve MCP üzerinden okundu. Önceden sabitlenen iş kuralı ve katmanlar arası akışın ikisi de eşleşmedi. Tam anlamsal koşum istek sınırının üzerinde. SKY ODI girdisi sağlanmadı. |
| MA06 | PASS · yerel | Yönetim ve ayrı runtime testleri ile UI build geçti. Edge'de analiz planı, rol/model ölçümü, bağımsız doğrulama, reddedilen uzman işi, kısmi kapsam ve proje geçişi doğrulandı. Gerçek GPU ve SKY paketleri tarayıcıda açıldı. FTS, paket bütünlüğü, mevcut vektör önbelleği ve beş salt okunur MCP aracı sınandı. |

### Gerçek proje planı ve canlı örnek

| Yapısal koşum | Seçili kaynak | Planlanan nesne | İş birimi | İş parçası | İş paketi | Tamamlanan / engelli parça |
|---|---:|---:|---:|---:|---:|---:|
| GPU tam | 7 / 7 | 59.890 / 59.890 | 4.879 | 43.177 | 41.136 | 0 / 43.177 |
| SKY mevcut kaynaklar | 3 / 3 | 46.138 / 46.138 | 3.732 | 35.842 | 35.079 | 0 / 35.842 |
| SKY tekli | 1 / 3 | 255 / 255 | 255 | 255 | 103 | 0 / 255 |
| SKY seçili | 2 / 3 | 7.417 / 7.417 | 1.288 | 4.958 | 4.249 | 0 / 4.958 |

Tam yapısal worker süreleri GPU 60,67 sn ve SKY 47,98 sn. GPU'da 73.458, SKY'da 57.767 ilişki envantere alındı. Yapısal planların her birinde 0 model çağrısı var. GPU'da 2.351 desteklenmeyen, 74 sır filtresine takılan ve 4 üretilmiş girdi ayrı sayıldı. SKY'da 3.600 desteklenmeyen ve 9 sır filtresine takılan girdi kaydedildi. Tam uzman işleri derleme başına 20.000 istek üst sınırını aşıyor. Ertelenen işler ve tahmini uzman rezervasyonu iş raporunda kaydediliyor.

Gerçek GPU örneği, model çalışmadan önce bir katman içi kural ve farklı kaynak konfigürasyonlarındaki bir rutin–tablo okuması için beklenen kanıtı belirledi. İlk derleme keşif ve vektörleme yaptı. Varsayılan uzman, sentez ve inceleme rezervasyonu 0,02 USD sınırına sığmadı. İkinci koşumda izinli DeepSeek uzman ve sentez rolüne, ayrı Qwen doğrulayıcı rolüne atandı. Keşif 1/1, uzman 1/2, sentez 0/1, bağımsız doğrulama 1/1 ve vektörleme 1/1 başarılıydı. Reddedilen iki yanıt yapılandırılmış iddia sözleşmesinden geçmedi. Bu koşumdaki kullanım 7.894 girdi, 4.247 çıktı ve çıktının içinde 3.493 reasoning tokenıydı. İkinci koşumun hesaplanan maliyeti 0,008585920 USD, iki koşum toplamı 0,008872440 USD. İş kuralı 0/1, kaynaklar arası akış 0/1 ve yayımlanan yanlış hedef sayısı 0. Kalan örnek bütçe aynı roller için yeni bir tam deneme rezervasyonunu karşılamadı.

## Aşama 02B analiz kalitesi ve ölçek

12.12.2026 · TLCSKY-11585 · Başlangıç `69cefaf`. GPU ve SKY sabit yerel proje girdileri normal API ve worker üzerinden işlendi. Kaynak konumları, oracle vakaları ve model koşumu ayrıntıları yerelde kaldı.

| Proje | Uygun nesne | Mantıksal birim | Parça önce → sonra | Uzman paketi önce → sonra | Azalma |
|---|---:|---:|---:|---:|---:|
| GPU tam | 59.890 | 4.879 | 43.177 → 7.415 | 41.136 → 4.726 | %88,51 |
| SKY mevcut kaynaklar | 46.138 | 3.732 | 35.842 → 5.935 | 35.079 → 4.855 | %86,16 |

GPU'da 78.232 ve SKY'da 66.697 kanonik ilişki–kanıt çifti birebir korundu. Doğrulanmış ve model çağrısı gerektirmeyen yapısal ilişkiler GPU'da 55.043, SKY'da 42.350 olarak ayrıca izlendi. Aynı paket DB'sinde planlayıcı süresi GPU 14,452 → 10,790 sn ve SKY 9,939 → 8,865 sn ölçüldü. Tam normal yapısal worker koşumları sırasıyla 55,59 ve 42,06 sn sürdü. Bu koşumlarda bütün anlamsal parçalar model çalıştırılmadan planlandı.

| Proje | Keşif | Uzman | Sentez | İnceleme | Vektörleme | Toplam istek tahmini | Bütçe tahmini |
|---|---:|---:|---:|---:|---:|---:|---:|
| GPU | 2 | 4.726 | 3.191 | 1.326 | 11.978 | 21.223 | 46,670442460 USD |
| SKY | 1 | 4.855 | 3.524 | 1.183 | 9.228 | 18.791 | 45,894635760 USD |

Tahminler sabit karşılaştırma girdisi, birim başına bir sonuç varsayımı ve mevcut vektörleme profiliyle üretildi. Model yanıt sayısı, görünür metin penceresi ve vektör önbelleği gerçekleşen maliyeti değiştirir. Plan tahmininden 0,02 USD çıkarıldığında GPU için tahmini 46,650442460 USD ve 1.223 istek, SKY için 45,874635760 USD ek kapasite gerekir. Tekrar üst tahminleri ayrıca 91,378409400 ve 90,277356000 USD'dir. Tam anlamsal koşum iki projede de açık. SKY ODI girdisi bulunmadı.

### Canlı model ölçümü ve kabul

| Proje ve rol | Başarılı / deneme | Girdi | Çıktı | Reasoning | Maliyet USD | Süre ms |
|---|---:|---:|---:|---:|---:|---:|
| GPU keşif | 1 / 1 | 222 | 292 | 266 | 0,000417000 | 1.968 |
| GPU uzman | 0 / 1 | 2.668 | 950 | 950 | 0,001940400 | 5.119 |
| GPU vektörleme | 3 / 3 | 512 | 0 | — | 0,000005120 | 320 |
| SKY keşif | 1 / 1 | 213 | 234 | 208 | 0,000344700 | 1.378 |
| SKY uzman | 1 / 1 | 691 | 519 | 421 | 0,000830100 | 2.868 |
| SKY sentez | 2 / 2 | 1.267 | 967 | 739 | 0,003536175 | 12.090 |
| SKY bağımsız doğrulama | 1 / 1 | 687 | 412 | 330 | 0,000700500 | 1.840 |
| SKY vektörleme | 1 / 1 | 102 | 0 | — | 0,000001020 | 130 |

GPU sentez ve bağımsız doğrulama aşamalarında çağrı oluşmadı. Sağlayıcı cache tokenlarını bildirmedi. DeepSeek keşif, uzman ve inceleme rollerinde, Qwen sentez rolünde çalıştı. Canlı uzman çağrıları örtüşmedi. Bu aşamanın toplam ölçülen maliyeti 0,007775015 USD. Önceki denemeler dahil örnek bütçede 0,003352545 USD kaldı. Ölçülen ve sonucu belirsiz maliyetler ayrı izlendi. Bu koşumda belirsiz maliyet yok.

GPU oracle seti 12 olumlu ve 2 olumsuz, SKY seti 13 olumlu ve 2 olumsuz vaka içerir. Canlı GPU koşumu önceki iki vakayı, SKY koşumu üç seçili olumlu vakayı kapsadı. Olumlu eşleşmeler GPU 0/2 ve SKY 0/3. Korpusun kalan olumlu ve olumsuz vakalarının tamamı canlı koşulmadı. SKY iki destekli aday özet üretti. GPU uzman yanıtı çıktı sınırında kesildi ve pakete iddia yazılmadı. İnsan alan uzmanı kabulü yapılmadı.

| Kök neden | Uygulama ve doğrulama |
|---|---|
| K1 bağlam ve parçalama | Kanıtın tek kopyası, modül gruplaması ve deterministik yapısal bağların ayrı sayımı envanter ve kanıt eşliğiyle ölçüldü. |
| K2 bütçe ve sıra | İsteğe göre rezervasyon, kaynaklar arasında adil sıra ve operatörce yapılandırılmış artışla aynı işte devam test edildi. Teknik ve mali sınırlar altında tam koşum açık. |
| K3 çıktı güvenilirliği | Kısa referanslar, güvenli kategori ve sınırlı biçim düzeltmesi normal worker testinde geçti. Canlı GPU'da 950 çıktı tokenının tamamı reasoning olarak ölçüldü. Küçük uzman isteklerinin çıktı payı artırıldı. Bu değişiklikle yeni canlı koşum için kalan bütçe yetersiz. |
| K4 sentez | Modül, bileşen ve proje pencereleri bütün alt iddiaları kimlikleriyle izler. Açık pencere ve desteklenmeyen alt iddia proje özetini tamamlanmış göstermez. |
| K5 ilişki | Statik istek ile benzersiz belgelenmiş API ucu iki kaynak kanıtıyla ayrı aday olarak yazılabilir. SKY'daki dar Oracle düzeltmesi gerçek girdide önce desteklenmeyen 1 tablo, 50 kolon ve beklenen kanonik okuma bağını ortaya çıkardı. Kalan kolon ve fiziksel kısıt kapsamı açık kaldı. |
| K6 kaynak semantiği | Sabit SQL vakalarının hazır bağlamda görünmesi GPU'da 3/4 → 4/4, SKY'da 3/4 → 3/4 ölçüldü. Sır ve serbest metin maskeleme, kapsam ve hash sınırları korundu. |

Q01 plan ve kapsam hedefi geçti, tam rol bütçesi açık. Q02 kontrollü worker doğrulaması geçti, canlı paralellik kanıtlanmadı. Q03/MA05 canlı kalite ve tam anlamsal koşum için açık. Q04 mevcut güvenlik testleri geçti. Q05 sonuçları doğrulama kaydındadır.

## Aşama 02C gerçek model kalibrasyonu

13.12.2026 · TLCSKY-11585 · Başlangıç `8179e3a`. 29 vakada 24 ayrı sabit kaynak dosyasının hash'i ve kaynak aralığı doğrulandı. Önceki beş başarısız vakanın kaynakları aynı kaldı.

| İzinli model | Tahmini girdi / ölçülen girdi | İstenen çıktı / ölçülen çıktı | Reasoning / görünür çıktı karakteri | Sonlanma | Süre | Maliyet |
|---|---:|---:|---:|---|---:|---:|
| DeepSeek | 475 / 67 | 880 / 129 | 99 / 101 | `stop`, JSON geçti | 669 ms | 0,000174900 USD |
| Qwen | 475 / 90 | 470 / 344 | 297 / 118 | `stop`, JSON geçti | 1.818 ms | 0,001104650 USD |

Bu iki küçük çağrı kontrollü bir örnek üzerindeydi. Metadata iki izinli modelin erişimini gösterdi. Reasoning ayarı ilan edilmedi. Görünür JSON ve reasoning toplam çıktı bütçesi içindedir. Önceki koşumlarla birlikte ilk kalibrasyonun ölçülmüş toplamı 0,017927005 USD, sonucu belirsiz maliyet 0 ve eski örnek bütçenin bakiyesi 0,002072995 USD idi. Kullanıcı sonraki canlı kurum koşumuna açıkça yetki verdi. Sonraki koşumlar kalıcı varsayılanları değiştirmeden sonlu iş tavanlarıyla yürütülür.

### Sabit yerel proje kapsamı

| Proje | Dosya | Nesne | Mantıksal birim | Analiz parçası | Uzman iş paketi | Yapısal worker süresi |
|---|---:|---:|---:|---:|---:|---:|
| GPU | 5.774 | 60.659 | 4.937 | 7.857 | 5.173 | 61,63 sn |
| SKY | 8.104 | 46.611 | 3.752 | 6.244 | 5.165 | 45,47 sn |

Sabit dosyalar 02B ile hash düzeyinde eşleşti. Önceki uygun nesnelerin ve ilişki–kanıt çiftlerinin tamamı korundu. Kaynak desteği GPU'da 769 nesne ve 7.294 ilişki–kanıt çifti, SKY'da 473 nesne ve 4.839 ilişki–kanıt çifti ekledi. Yeni kapsam dahil uzman iş paketi sayısı ilk 41.136 ve 35.079 değerlerine göre %87,42 ve %85,28 azaldı. Bu süreler yapısal worker koşumuna aittir. Modelle yapılan tam koşum ayrı ölçülür.

### Önceki beş vaka için v4 karşılaştırması

| Uzman | GPU eşleşme / çağrı / ölçülen tutar | SKY eşleşme / çağrı / ölçülen tutar |
|---|---|---|
| DeepSeek | 0/2 · 14 · 0,020346055 USD | 0/3 · 25 · 0,028906475 USD |
| Qwen | 0/2 · 7 · 0,015789470 USD | 0/3 · 15 · 0,016433505 USD |

İki uzmanın da beş hedef paketi `ANALYSIS_REASONING_EXHAUSTED` ile sonuçlandı. Beklenen kaynak koşulları ve bağ kanıtları istekte vardı. Hedef paketlerden doğrulamaya uygun uzman iddiası gelmedi. Diğer paketlerde oluşan iddia ve doğrulamalar bu beş vaka için kabul sayılmadı. Toplam 61 çağrı ve 0,081475505 USD ölçüldü. Sonucu belirsiz çağrı yoktu. Model çağrılarının zaman aralıklarında her worker'da en fazla iki ve eşzamanlı proje işleri arasında dört uzman isteği örtüştü. Bu gözlem üzerine v5 uzman ve inceleme çıktısına ek pay ayrıldı. Uzman, kaynakta bulunan koşul, dönüşüm ve kanonik bağ referanslarını girdinin başında ayrı alır. Hedef sıra bağımsız test oracle'ından üretilmez.

### v5 önceki vakaların tekrarı

DeepSeek uzman profili GPU-01, GPU-02, SKY-01, SKY-02 ve SKY-03 vakalarının tamamını bağımsız destekle aday pakette doğruladı. GPU 25 çağrı ve 0,053452590 USD, SKY 25 çağrı ve 0,072660450 USD kullandı. Sonucu belirsiz çağrı görülmedi. GPU'da görünür çıktı kesilen bir uzman yanıtı sınırlı düzeltmede başarıyla tamamlandı. SKY'da önceki üç vaka için yayımlanan destekli kayıtlar bağımsız incelemeden geçen sentez sonuçlarıydı. Bu paketlerde ayrı runtime ile beş salt okunur MCP aracı çalıştı. GPU'da 8 iş kuralı ve 6 ilişki, SKY'da 27 iş kuralı ve 2 ilişki kaydı kanıtlarıyla okundu. Bu sayılar dondurulmuş vaka eşleşmelerinden ayrı ölçüldü.

Qwen uzman karşılaştırması GPU'da 2/2 ve SKY'da 1/3 eşleşme verdi. GPU 19 çağrı ve 0,068459230 USD, SKY 24 çağrı ve 0,076385200 USD kullandı. SKY'daki iki iş kuralı veya dönüşüm için beklenen tür ve anlamda kayıt oluşmadı. Yanlış bir kanonik hedef yayımlanmadı. v5 karşılaştırmasında DeepSeek 5/5, Qwen 3/5 olduğu için 29 vakalık koşumda DeepSeek uzman profili seçildi. v4 ve v5 model karşılaştırma toplamı 154 çağrı ve 0,352432975 USD oldu. Kalibrasyon bu toplama ayrı kaydedildi.

v5 tam kapsam planı birim ve sentez penceresi başına bir beklenen kayıt varsayımıyla yeniden hesaplandı. GPU için 24.284 çağrı ve 67,362934020 USD, SKY için 21.299 çağrı ve 65,165482560 USD tahmin edildi. İki tekrar ihtimali dahil toplam muhafazakâr üst tahmin 136.749 istek ve 397,585249740 USD. Harcama defteri gerçek raporlanan tokenları ayrı tutar. Tam kapsam koşumu 29 vaka kapısından sonra açılır.

29 vaka koşumunun ilk geçişinde bazı tamamlama çağrıları 20 saniyelik okuma sınırında kesildi. Sonuçları `OUTCOME_UNKNOWN` olarak deftere yazıldı. Tamamlama için 60 sn okuma ve 75 sn yanıt üst sınırı tanımlandı. Embedding 20 sn okuma sınırını korudu. Süre sınırı dolduğunda belirsiz rezervasyon korunur. Bu değişiklik, muhasebe ve devam ile birlikte 32 odaklı testte doğrulandı.

İlk geniş SKY geçişinde 13 olumlu vakanın 3'ü ve 2 olumsuz vakanın 1'i geçti. Küçük beş vaka için bulunan başarı geniş sette tek başına yeterli olmadı. Bu SKY geçişinde 139 çağrı, 0,224532240 USD ölçülmüş maliyet ve üç belirsiz çağrı dahil 0,248986140 USD muhasebe tutarı kaydedildi. GPU geniş koşumunda da reasoning'in 3.150 çıktı tokenının tamamını tükettiği ve bazı yanıtların 20 saniyede yerel sınırı aştığı görüldü.

Geçit şema denemesinde Qwen, boş nesne isteğine rağmen zorunlu enum alanıyla kapanmış JSON döndürdü. Ölçülen 48 çıktı tokenının 28'i reasoning idi. DeepSeek denemesi görünür çıktı sınırında kesildi ve aynı şema kabulünü geçmedi. İki deneme 0,001512650 USD harcadı. v6 yalnız Qwen doğrulaması için kısıtlı JSON şeması gönderir. Sunucu kanıt ve kapsam denetimlerini yine uygular. Açık şema reddinde bütçe içinde JSON nesnesi biçimine dönülür. Uzman, sentez ve doğrulama çıkış payı bağlam boyutuna göre sonlu olarak artar. Yinelenen kaynak yolu metadata'sı azaltılır. Bu değişiklikler 46 odaklı testte geçti.

### 29 vaka koşumları ve dal kanıtı

| Koşum | GPU olumlu / olumsuz | SKY olumlu / olumsuz | Çağrı | Ölçülen maliyet | Sonucu belirsiz | Muhafazakâr tutar |
|---|---|---|---:|---:|---:|---:|
| v5 GPU ve SKY | 2/12 · 1/2 | 3/13 · 1/2 | 326 | 0,651000505 USD | 18 | 0,796802305 USD |
| v6 GPU ve SKY | 3/12 · 1/2 | 6/13 · 2/2 | 408 | 1,359878825 USD | 0 | 1,359884955 USD |
| v8 GPU ve SKY | 3/12 · 1/2 | 5/13 · 2/2 | 454 | 1,419342260 USD | 0 | 1,419361550 USD |
| v11 SKY | — | 10/13 · 2/2 | 168 | 0,500279415 USD | 0 | 0,500279415 USD |
| v11 GPU | İptal · puan yok | — | 336 | 1,615177225 USD | 0 | 1,615177225 USD |

v5 GPU'da üç vaka aynı reasoning kesintisinden, üç vaka aynı belirsiz ağ çağrısından etkilendi. Üç vakada hedef kanıt pencereleri iki reasoning kesintisi ve bir belirsiz ağ çağrısına dağıldı. Dinamik hedefin açık eksik kaydı oluştu. Ayrı namespace vakasında açık import kanıtı gelmesine rağmen modelin kaydı güvenlik filtresinde reddedildi. v6 SKY'da daha uzun süre bütçesiyle belirsiz çağrı görülmedi. SKY-04, SKY-06 ve SKY-09 için uzman yanıtları beklenen türde ilişki veya formülü içermedi. SKY-10, SKY-11 ve SKY-12 ortak uzman yanıtındaki reasoning kesintisinden etkilendi.

İki Java vakasında yöntem aralığı birden fazla koşul içeriyordu. Bu aralığa bağlanan iddialarda hangi dalın desteklendiği kesinleştirilemedi. v7, ayrıştırıcıdan her `if` koşulunun ayrı UTF-8 aralığını ve sığ bir dalın sonucunu alır. Kaynak hash'i ve aralık doğrulanır. Uzman ve sentezde koşullu iş kuralı tek dal kanıtına bağlanır. Bağımsız doğrulama verilen koşul ve sonucu birlikte inceler. Uzman ayrıca dinamik SQL ve açık import bağlamını alır. Kısa uzman ve keşif pencerelerine ölçülen kesintiler nedeniyle sonlu ek çıktı payı ayrıldı. Önceki sürümlerin istek politikaları korunur.

v7 dört gerçek odak vakasında 34 çağrı ve 0,117290800 USD kullandı. Sonucu belirsiz çağrı gözlenmedi. SKY-JAVA-01 kesin dal kanıtıyla bağımsız incelemeden geçti. SKY-14 açık dinamik hedef eksiğini bildirdi. GPU-JAVA-01 ve GPU-NAMESPACE-01 için beklenen yayımlanmış sonuç oluşmadı. Ayrı yönetim regresyonunda önceki v6 Java işi yeni worker ile aynı plan kimliğinden devam etti. Dal kanıtı sürümü korunarak geçmiş model çağrıları yeniden yapılmadan ertelenen indeksleme tamamlandı.

Yeni dal kanıtlarıyla tam yerel yapısal worker yeniden ölçüldü. GPU 7.959 parça ve 5.268 uzman paketi üretti. SKY 6.430 parça ve 5.347 uzman paketi üretti. İlk plan sayısına göre azalma %87,19 ve %84,76 oldu. Uygun nesne sayıları değişmedi. GPU'daki 85.526 ve SKY'daki 71.536 ilişki–kanıt çiftinin tamamı kaynak hash'i, konum ve ilişki kimliğiyle karşılaştırıldı ve korundu. Worker süreleri GPU 65,99 sn ve SKY 54,17 sn idi. Yapısal yeniden ölçüm sırasında model çağrısı oluşmadı.

SKY v6 incelemesinde iki formülün kaynakta görünmesine karşın dönüşüm olarak yayımlanmadığı belirlendi. Birinde standart toplama ifadesi dönüşüm ipuçlarına hiç alınmamıştı. GPU kontrollü izinde dört koşul ipucunun aynı kaynak penceresine işaret ettiği görüldü. v8 SQL kanıtının ayrıştırıcı tarafından verilen kesin ifade aralığını öne alır, standart toplama fonksiyonlarını dönüşüm olarak işaretler ve aynı pencereye ait yinelenen ipuçlarını birleştirir. Kanonik okuma ve çağırma kanıtları yapısal bağlardan önce gelir. Qwen doğrulama grubu en çok dört iddia taşır. Uzman ve doğrulayıcı çıktı payı, ölçülen reasoning kesintileri için artırıldı. Koşum eşikleri ve bağımsız kaynak denetimi korunur.

GPU-NAMESPACE-01 için aynı basit adla birden fazla sınıf bulundu. Kaynakta açık, statik olmayan import ve onunla eşleşen AST tür kullanımı vardı. v9, tekil ve tam adlı proje içi sınıf eşleşmesinde `imports_type` bağı kurar. Import ve tür kullanımı ayrı konumlarla korunur. İlişki derleme zamanı tür kullanımını temsil eder. Uygun tekil hedef bulunmadığında kenar oluşmaz. Kontrollü gerçek kaynak worker koşumunda doğru sınıf için tek kanonik bağ görüldü ve yanlış sınıf bağlanmadı. Uzman girdisindeki konumlar dondurulmuş kanıtla eşleşti. Bu kontrol K02'nin canlı model sonucundan ayrı tutulur.

K04 kapsamında gerçek GPU/SKY paketleri ve gerçek yerel tablo DDL'si Edge'de sınandı. Ayrı, salt okunur Edge kontrolü gerçek SKY v6 adayında analizin kısmi durumunu, rol bazında kullanımı, kalan bütçeyi ve proje izolasyonunu doğruladı. 1.920 ve 320 pikselde ölçüm ve gezinme kontrol edildi. Arayüzün okuduğu 150 çağrı ve 0,317215745 USD, çalışma defteriyle eşleşti.

v8 SKY ve karşılaştırma GPU çalışmasında Embedding-IT `429` yanıtı verdi. Windows'ta tarama imleci kapanmadan geçici paket dizini temizlenince ilk hata dosya kilidi tarafından maskelendi. İndeks tarama imleçleri her çıkışta kapatılır. Aynı iş açıkça reddedilen embedding görevinden devam edebilir. Sonucu belirsiz veya başarıyla bitmiş çağrının tekrarı kapalı kalır. Yönetim API'si ve worker üzerinden, aynı SKY işinde 18 ek embedding isteğiyle aday paket tamamlandı. Önceki 148 tamamlanmış görev ve bütün çağrı satırları korundu. Ek ölçülen tutar 0,000029140 USD. Bir açıkça reddedilmiş, fiyatı raporlanmamış `429` isteğinin 0,000006920 USD muhafazakâr rezervasyonu ayrı tutuldu. GPU'nun uzman adımlarını ve SKY'ın embedding durumunu gösteren Cortex sekmeleri açıldı. SKY v8 kalite eşiği açık kaldı.

v6 GPU aynı işten yalnız kalan 22 embedding isteğiyle tamamlandı. Önceki 236 çağrı ve 212 tamamlanmış görev kaydı korundu. Devam, 0,000045910 USD ölçülen ek maliyet üretti. Ayrı runtime, GPU v6 paketinde 55 ilişkili analiz ve 22 iş kuralını, SKY v8 paketinde 4 ilişkili analiz ve 35 iş kuralını beş salt okunur MCP aracıyla kanıtlarına kadar okudu. Vaka matrisinde aranan eşleşmeler bunlardan ayrı değerlendirildi.

SKY v8'de üç başarısız vaka ortak uzman penceresinde görünür çıktı üretemedi. İki formül ve bir okuma ilişkisi, kanıt penceresinde bulunmalarına karşın gereken türde kaydedilmedi. Bir vakada uzman ve sentez doğru koşulu çıkardı, fakat bağımsız inceleme sonuçlanmadı. Java vakasında yanlış veya eksik sayısal eşik de görüldü. v10 yalnız kesin SQL kanıt aralığına odaklanan en fazla iki ek uzman isteği açar. Görünür çıktı olmadan reasoning sınırına ulaşan doğrulama grubu en fazla bir kez ikiye bölünür. Java'da doğrudan sayısal dal koşulu aynı kanıttaki eşiği korur. Altı dondurulmuş dosya ve yedi SKY vakası için kontrollü worker ön denemesinde 59 istek işlendi. Zorlanmış reasoning senaryosunda doğrulayıcı iki dar istek açtı ve toplam 61 kontrollü istek oluştu. Ağ ve gerçek harcama kullanılmadı. Bu deneme canlı 29 vaka eşiğinin yerine geçmez.

Yedi vakalık canlı SKY denemesi Cortex'te iki kaynağı seçip **Taramayı Başlat** eylemiyle başlatıldı. Aynı iş normal worker'da tamamlandı. Önceki v8 paketinde eşleşmeyen SKY-04, SKY-06, SKY-08, SKY-10 ve SKY-12 v10 adayında geçti. SKY-09 için uygun dönüşüm bulunamadı. SKY-11 kural veya formül doğrulamasını geçemedi. 130 istek ve 0,356253735 USD ölçüldü, sonucu belirsiz çağrı oluşmadı. Altı dondurulmuş dosyanın bu odak koşumu, 29 vakanın tek sürümde yeniden kabulü için yeterli değildir.

GPU v8 aynı işte kalan 35 embedding isteğiyle tamamlandı. Önceki 242 çağrı ve 222 tamamlanmış görev korundu. Yeni anlamsal model çağrısı oluşmadı. GPU-JAVA-01 doğru koşul ve kaynak konumuyla geçti. GPU-03–11 için uzman çıktısı reasoning bütçesinde tükendi. GPU-NAMESPACE-01'in import kanıtı geldi, fakat doğru bağ veya açık hedef eksiği kaydedilmedi. Yanlış kanonik hedef yayımlanmadı. v8 çifti K02 eşiğinin altında kaldı.

v10 canlı SKY kullanımının 11 isteği ilk uzman incelemesi, 6'sı kesin ifade takibi, 26'sı sentez, 45'i bağımsız doğrulama ve 41'i embedding içindi. Bir keşif isteği vardı. SKY-04, SKY-06, SKY-10 ve SKY-12 için uygun bulgu kesin ifade takibinden geldi. SKY-08 doğrudan uzman çıktısıyla doğrulandı. SKY-09 için doğru uzman formülü üretildi, bağımsız inceleme sonuçlanmadı. SKY-11'de doğru koşulun yanı sıra aynı geniş konumu kullanan bağlamı belirsiz kurallar yayımlandı. Bu vaka sıkı kaynak eşleşmesinde başarısız kaldı.

SKY-09'un formülünü içeren doğrulama isteği önce dört, ardından iki iddia ile tam reasoning sınırında kalarak görünür sonuç üretemedi. v11 yalnız bu kesinleşmiş durumda kanıtı değiştirmeden iddiaları tek tek incelemeye ayırır. SKY-11 için mevcut Oracle kolon konumu, `WHERE` ifadesindeki belirli sayısal karşılaştırmayı gösterir. Analiz iddiası kaynak kanıtında belirtilen kolonu ve eşiği taşır. Aynı ifade içindeki farklı koşullar ayrı kanıt olarak sunulur. Kontrollü ön denemede iki SKY vakasının kanıtı ve on açık GPU vakasının kaynak pencereleri aynı dondurulmuş dosyalarla doğrulandı. GPU namespace bağı doğru kanonik hedefe bağlandı. Kontrollü deneme canlı kalite sonucu sayılmaz.

v11'in dört sabit dosyadan oluşan iki vakalık SKY koşumu Cortex tarayıcısındaki **Taramayı Başlat** eylemiyle çalıştırıldı. SKY-09 ve SKY-11 dondurulmuş kaynak kanıtıyla geçti. SKY-09'un ilk uzman formülü bağımsız destek aldı. SKY-11'in doğru sayısal koşulu ifade takibinden geldi ve aynı geniş aralıkta başka iş kuralı yayımlanmadı. Aday pakete kadar 1 keşif, 8 ilk uzman, 3 kesin ifade takibi, 8 sentez, 21 bağımsız doğrulama ve 20 embedding çağrısı yapıldı. 61 çağrı ile 0,141678050 USD ölçüldü. Sonucu belirsiz çağrı yoktu. Böylece SKY v8'de eşleşmeyen yedi SQL vakasının tamamı v10 ve v11 odak koşumlarında ayrı ayrı geçti. K02, GPU ve SKY 29 vakanın aynı sürümde birlikte geçmesini gerektirir.

v11 29 vaka için aynı sürüm, DeepSeek uzman ve Qwen doğrulama profiliyle iki Cortex taramasına bölündü. SKY taramasında 15 vaka ve 11 sabit dosya kullanıldı. 10 olumlu ve iki olumsuz vaka geçti. Önceki odak koşumlarının SKY-09 ve SKY-11 sonuçları tekrarlandı. SKY-03 ve SKY-05 kural veya formül eşleşmesini geçemedi. SKY-JAVA-01 kesin dal doğrulamasını geçemedi. Bir keşif, 25 uzman, 35 sentez, 95 bağımsız doğrulama ve 12 embedding çağrısı ölçüldü. Mevcut Base64 embedding taşımasıyla indeks tamamlandı. Aday pakette salt okunur MCP beş araç üzerinden 10 ilişki ve 54 iş kuralını kaynağıyla okudu.

Kullanıcının durdurma isteğiyle 14 vakalık v11 GPU taraması bağımsız doğrulama aşamasında `CANCELLED` durumuna geçti. Bir keşif, 133 uzman, 89 sentez ve 113 bağımsız doğrulama çağrısı kaydedildi. Sonucu belirsiz çağrı görülmedi. Bu koşum için aday paket ve vaka puanı oluşmadı.

v11 SKY incelemesinde bir sentez iddiası kanıttaki hesap işlemini çıkarmıştı. Bir başka vakada aynı geniş aralıktan koşulu eksik bırakan ek kurallar yayımlanmıştı. Java dalında sayısal eşik görünmesine rağmen test edilen değişken ve karşılaştırma eksikti. v12, desteklenen SQL hesap işlevi ve argümanını sentezde korur. Doğrudan sayısal SQL ve Java koşullarında iddia ilgili değişkeni, karşılaştırmayı ve sayıyı aynı kanıta bağlar. Altı dondurulmuş dosyada üç gerçek vaka kontrollü worker ile denendi. Dört eksik ifade reddedildi ve doğru örnekler kanıtıyla kabul edildi. 69 kontrollü deneme yapıldı ve model geçidine çağrı çıkmadı.

Üç vakalık canlı v12 SKY taraması Cortex arayüzünden başlatıldı ve aday paketle tamamlandı. SKY-03'ün hesap ifadesi ve SKY-05'in SQL koşulu bağımsız doğrulamayı geçti. SKY-JAVA-01 için hedeflenen karşılaştırma kaynakla eşleşti. İlk kabul kontrolünde aynı yöntemdeki olumsuzlanmış çağrının ayrı Java dalına ait olduğu otomatik doğrulanamadı. O kontrolün sonucu 2/3'tür. Bir keşif, 11 ilk uzman, 5 kesin ifade takibi, 36 sentez, 62 bağımsız doğrulama ve 10 embedding çağrısı ölçüldü. 125 çağrı ile 0,351746995 USD ölçüldü. Sonucu belirsiz çağrı ve `429` görülmedi. Ayrı runtime, aday pakette 35 iş kuralı ve 6 analiz ilişkisini beş salt okunur MCP aracıyla doğruladı.

Ek Java incelemesi, kaynaktaki ayrı dalı olumsuzlanmış yöntem çağrısı ve fırlatılan istisnayla mekanik olarak eşleştirdi. Yerel tanı üç doğru örneği kabul etti ve 17 hatalı biçimi reddetti. Bu inceleme ilk kabul kontrolünün sınırlamasını kaydeder. Sabit kabul kontrolü ve ilk 2/3 sonucu korundu.

Canlı GPU ekranında tarama akışı güncellenirken geçmiş tablosunun eski aşamada kaldığı görüldü. Geçmiş tablosu, izlenen işin anlık durumunu, aşamasını ve birim sayılarını aynı olay akışından alır. Canlı GPU ekranında hem akış hem tablo **Bağımsız Doğrulama · Çalışıyor** gösterdi. Kontrollü Edge senaryosu ayrıca komşu işin değişmediğini doğruladı.

v8 tam kapsam için yeniden rezervasyon tahmini, mevcut embedding taşımasında geçidin canlı küçük denemeyle desteklediği Base64 yanıt biçimini kullandı. GPU için 14.769 istek ve 117,424295600 USD, mevcut SKY için 14.224 istek ve 112,987572920 USD öngörüldü. İkişer tekrar için ayrılan payla toplam 86.979 istek ve 691,235605560 USD muhafazakâr üst tahmin oluştu. Kullanıcı süre nedeniyle toplam 28.993 başlangıç isteği öngörülen bu tam koşumu kapsamdan çıkardı. K03 `NOT_RUN` olarak kaydedildi. Dondurulmuş 29 vakanın canlı kalite kabulü açık kaldı.

### Dondurulmuş 29 vaka matrisi

GPU-12, GPU-NAMESPACE-01, SKY-13 ve SKY-14 olumsuz vakalardır. Diğer satırlar olumlu vakalardır.

#### GPU

| Vaka | v5 | v6 | v8 | v11 |
|---|---|---|---|---|
| GPU-01 | Geçti | Geçti | Geçti | İptal |
| GPU-02 | Geçti | Geçti | Geçti | İptal |
| GPU-03 | Eşleşme yok | Eşleşme yok | Eşleşme yok | İptal |
| GPU-04 | Eşleşme yok | Geçti | Eşleşme yok | İptal |
| GPU-05 | Eşleşme yok | Eşleşme yok | Eşleşme yok | İptal |
| GPU-06 | Eşleşme yok | Eşleşme yok | Eşleşme yok | İptal |
| GPU-07 | Eşleşme yok | Eşleşme yok | Eşleşme yok | İptal |
| GPU-08 | Eşleşme yok | Eşleşme yok | Eşleşme yok | İptal |
| GPU-09 | Eşleşme yok | Eşleşme yok | Eşleşme yok | İptal |
| GPU-10 | Eşleşme yok | Eşleşme yok | Eşleşme yok | İptal |
| GPU-11 | Eşleşme yok | Eşleşme yok | Eşleşme yok | İptal |
| GPU-12 | Geçti | Geçti | Geçti | İptal |
| GPU-JAVA-01 | Kural veya formül hatalı | Kural veya formül hatalı | Geçti | İptal |
| GPU-NAMESPACE-01 | Eşleşme yok | Eşleşme yok | Eşleşme yok | İptal |

#### SKY

| Vaka | v5 | v6 | v8 | v11 |
|---|---|---|---|---|
| SKY-01 | Geçti | Geçti | Geçti | Geçti |
| SKY-02 | Geçti | Geçti | Geçti | Geçti |
| SKY-03 | Geçti | Geçti | Geçti | Kural veya formül hatalı |
| SKY-04 | Eşleşme yok | Eşleşme yok | Eşleşme yok | Geçti |
| SKY-05 | Eşleşme yok | Geçti | Geçti | Kural veya formül hatalı |
| SKY-06 | Eşleşme yok | Eşleşme yok | Eşleşme yok | Geçti |
| SKY-07 | Eşleşme yok | Geçti | Geçti | Geçti |
| SKY-08 | Eşleşme yok | Geçti | Eşleşme yok | Geçti |
| SKY-09 | Eşleşme yok | Eşleşme yok | Eşleşme yok | Geçti |
| SKY-10 | Eşleşme yok | Eşleşme yok | Eşleşme yok | Geçti |
| SKY-11 | Eşleşme yok | Eşleşme yok | Eşleşme yok | Geçti |
| SKY-12 | Eşleşme yok | Eşleşme yok | Eşleşme yok | Geçti |
| SKY-13 | Geçti | Geçti | Geçti | Geçti |
| SKY-14 | Eşleşme yok | Geçti | Geçti | Geçti |
| SKY-JAVA-01 | Kural veya formül hatalı | Kural veya formül hatalı | Kural veya formül hatalı | Kural veya formül hatalı |

## G01–G13 kabul kaydı

Bu bölüm T01–T16 kapanışına ait tarihsel kanıttır. Bütünleşik revizyon kanıtları aşağıdaki A01–A12 tablosundadır.

| Kapı | Sonuç | Kanıt ve sınır |
|---|---|---|
| G01 | Yerel PASS | Manifest, DB şeması, hash, FK, FTS, scope ve evidence denetimleri `test_t01`, `test_t08`, `test_t12`, `test_t14` ile çalıştı. |
| G02 | Yerel PASS | `test_t15` tam derleme eşliğini ve silinen nesnenin kanıt, kenar, chunk, FTS, dense vektör ve cache'ten çıkmasını gösterdi. |
| G03 | Yerel PASS | GPU/SKY ayrımı, HTTP kimliği/issuer/audience/süre ve proje scope'u, ACL-before-limit, cursor bağlama ve güvenli şema reddi. |
| G04 | Yerel kısmi | Parametreli SQL, literal FTS, ZIP yolu/bağ/limit, DTD, şema ve yetki negatifleri geçti. [Güvenlik kabul matrisinin](../sozlesmeler/guvenlik-kabul.csv) tüm senaryoları koşulmadı. |
| G05 | Yerel kısmi | GPU 11g export'undaki 153 mapping ile 447 okuma/yazma ilişkisi, bağımsız XML okumasından elde edilen beklenen kayıtlarla eşleşti. Web–backend eşleşmesi, dinamik SQL ve ODI ifade ilişkilerindeki kapsam açıkları sürüyor. SKY export'u SKY'ya özgü ODI içeriğini sınamak için gerekir. [Koşum verisi](../dogrulama/urun/gpu-odi-kabul.json). |
| G06 | Yerel yapısal PASS | GPU ve SKY adaylarında ayrı ayrı 24/24 tam ad araması ilk doğru sonucu ve kaynak kanıtını verdi. Örnekler katalogdan seçildi. Uzman etiketli gerçek soru seti açık. [GPU koşumu](../dogrulama/urun/gpu-pilot.json), [SKY koşumu](../dogrulama/urun/sky-master-pilot.json). |
| G07 | Canlı örnek PASS, kalite kabulü NOT_RUN | Kurum Embedding-IT ile 1.024 boyut ve sentetik ODI hibrit sıralaması doğrulandı. Gerçek uzman etiketli Recall@10/MRR korpusu ile kalıcı deployment kimliği doğrulaması açık. |
| G08 | Canlı örnek PASS, kalite kabulü NOT_RUN | DeepSeek ve Qwen sentetik okuma/yazma kanıtından beklenen kanıt kimliğini taşıyan aday açıklamalar üretti. Gerçek iş sorularında alan uzmanı doğrulaması açık. |
| G09 | Yerel PASS | Fixture maliyet formülü, eksik kullanımın NULL kalması, timeout sonrası OUTCOME_UNKNOWN, retry bağlantısı ve bütçe bitince ağ çağrısı olmaması. Gerçek fatura uzlaştırması açık. |
| G10 | Yerel PASS | Lease expiry, stale-worker fencing, checkpoint, idempotent enqueue, iptal, devam ve Last-Event-ID. Snapshot edinimi HTTP isteği dışında worker'da yürüdü. |
| G11 | Yerel PASS | Edge'de yedi ekran, üstte tek proje seçimi, sade kaynak formu, tablo görünümü, dört audit alanı, modal Escape, klavye ile filtre ve 320 px taşma kontrolü. Kurum tarayıcı matrisi ve tam erişilebilirlik değerlendirmesi açık. |
| G12 | LiteLLM PASS / diğerleri açık | Yönetim ve sorgu smoke 6/6 PASS. Windows Git üzerinden SKY `master` dalları okundu. Cortex Bitbucket bağlantı profili ve kurum SSO yetkileri ayrı doğrulama gerektiriyor. |
| G13 | Yerel PASS / kurum NOT_RUN | İmzalı sentetik release eşleşmesi, yanlış proje, eksik kaynak, yanlış release, pointer hatası ve aynı içeriği güvenle tekrar deneme. Kurum release makbuzu, gerçek runtime receipt ve PROD doğrulaması açık. |

## Bütünleşik revizyon · 12.12.2026

| Proje | Dosya | Nesne | İlişki | Tam ad ve kaynak kanıtı | MCP HTTP | Kapsam engeli |
|---|---:|---:|---:|---:|---:|---:|
| GPU | 5.773 | 52.361 | 54.389 | 24/24 | 5/5 | 5 |
| SKY | 8.104 | 45.519 | 42.602 | 24/24 | 5/5 | 3 |

Gerçek kaynakların yerel Git commit arşivlerinden alındığı yapısal koşum GPU için 34,136, SKY için 28,366 saniye sürdü. GPU’ya 11g Smart Export dahil edildi. Paketler ayrı kaldı ve izole MCP ortamında aday olarak okundu. Paket kapsamı nedeniyle yayın onayı verilmedi. [Sabit kaynak özetleri ve sonuçlar](../dogrulama/urun/revizyon-pilot-2026-12-12.json)

| Proje | Gerçek vektör | Model çağrısı | Hesaplanan USD | Model destekli derleme | Hibrit Recall@10 | Hibrit p95 |
|---|---:|---:|---:|---:|---:|---:|
| GPU | 52.362 | 1.644 | 0,029099755 | 289,493 sn | 24/24 | 2.005,952 ms |
| SKY | 45.520 | 1.430 | 0,027867930 | 267,948 sn | 23/24 | 1.481,214 ms |

Her iki tam koşum normal Yönetim API ve worker üzerinden 1.024 boyutlu gerçek embedding ile tamamlandı. Ayrı Query profili, proje başına paket nesnelerinden otomatik etiketlenen 24 doğal dil sorgusunu çalıştırdı. Bu sorularda yalnız sözcüksel Recall@10 her iki projede de 0/24 çıktı. Yerel p95 sorgu embedding ağ süresini dışarıda bırakır. Tam model paketleri GPU için 452.374.528, SKY için 381.530.112 bayt büyüklüğündedir. Retrieval sürecinin tepe çalışma belleği GPU için 69.955.584, SKY için 68.894.720 bayttı. Her iki adayda beş MCP aracı yeniden çalıştı. [Model koşumu, kaynak özetleri ve ölçümler](../dogrulama/urun/revizyon-model-2026-12-12.json)

| Kapı | Sonuç | Doğrulanan ve açık kalan kapsam |
|---|---|---|
| A01 | Gerçek akış geçti | Normal API ve Edge, ayrı uzman, sentez, doğrulama ve embedding adımlarını çalıştırdı. Tam GPU ve SKY projeleri aday bilgi paketi üretti. |
| A02 | Kısmi | Gerçek GPU ve SKY paketleri üretildi. GPU 11g ve 12c fiziksel kolon akışı, PL/SQL bağımlılıkları ve statik join/kolon dönüşümü adayları yerel kaynakta sınandı. Çapraz katman zincirleri, fiziksel ODI→Oracle sunucu eşlemesi ve SKY ODI kanıtı açık. |
| A03 | Tam gerçek koşum geçti | GPU ve SKY modelleri yalnız Yönetim bağlantısı üzerinden çalıştı. Sağlayıcı iki koşumda da token bildirdi ve her çağrının maliyeti tanımlı fiyatla hesaplandı. |
| A04 | Kısmi | 5.200 sentetik vektörde sıralama, ACL ve sabit sayfalama test edildi. İki gerçek paket de 4.882 sınırını aştı ve doğal dil ölçümü tamamlandı. Alan uzmanının etiketlediği Recall@10 ölçümü açık. |
| A05 | Kısmi | Her gerçek aday paketinde beş MCP HTTP aracı çalıştı. Ayrı runtime embedding origin denetimi test edildi. Bağımsız Query kıyaslaması izinli kanıt kimliği kontrolünde GPU’da 9/12 ve SKY’da 6/8 sonuç verdi. SKY’ın ODI lineage ve hesaplama vakaları için yeterli kanıt bulunamadı. Alan uzmanı yanıt doğrulaması açık. |
| A06 | Kısmi | Dosya yenileme, ad değişikliği, kaynak kaldırma, sabit snapshot geçmişi ve değişiklik başına tek otomatik iş test edildi. Değişmeyen 13 vektör grubu aynı proje ve model sürümünde ücretli çağrı olmadan yeniden kullanıldı. Kurum Bitbucket dal değişimi ve açıklama sonuçlarının işler arası yeniden kullanımı açık. |
| A07 | Yerel kontroller geçti | Lease ve kesinti testleri, devam ve iptal, bütçe sınırı, güvenli yeniden deneme, model aşamaları ve kullanım defteri. Gerçek worker kesintisinde tam proje model işi çalıştırılmadı. |
| A08 | Yerel kontroller geçti | Dört ana ekran, tek proje seçici, yetkili proje ekleme/düzenleme, kaynak yönetimi, canlı derleme, model kullanımı, kaynak kanıtı ve 320–1920 piksel Edge kontrolü geçti. Paket farkı, geçmiş süre/maliyet ve yön/derinlik filtreleri eklendi. Kurum tarayıcı matrisi açık. |
| A09 | Kısmi | Yetki ve kaynak izolasyonu, hash, paket bütünlüğü, TLS/origin sınırları ve mevcut yerel negatif kontroller geçti. Kurum güvenlik matrisinin kapsamı açık. |
| A10 | Kısmi | Ayrı Python ortamları, pip check, TypeScript/Vite, Edge ve yerel imzalı sentetik yayın kapısı geçti. Sabit sürümleri doğrulanan Yönetim ortamının CycloneDX kaydı üretilip paket bütünlüğüne bağlandı. Docker, kurum CI, SSO ve kurum yayın makbuzu doğrulanmadı. |
| A11 | Kısmi | Tam projelerde 12 çağrı sınırını aşan kontrollü Yönetim kullanımı ve ölçüm doğrulandı. Query profili bağımsız ölçümde kaldı. Base64 grup boyutu ve byte üst sınırı ayrı uygulanır. Kurum Bitbucket profili açık. |
| A12 | Yerel kontroller geçti | Paket verisinden mimari bağlantılar, dağılım, kapsam ve filtreli keşif çıktı. Python/FastAPI fixture’ı ve ayrıştırıcısı olmayan Go örneği çalıştı. Model tokenı, vektör grup ilerlemesi, paket farkı ve ilişkiler yetkili kayıtları kullanır. Gerçek proje grafiklerinin görsel ölçek değerlendirmesi açık. |

Gerçek proje pilotunu yerel checkout’lar ve izole runtime ile tekrarlayın.

```powershell
./.cortex-management/Scripts/python -m tests.revision_pilot $ProjectRoot $OdiExport --runtime-python ./.cortex-runtime/Scripts/python.exe --output dogrulama/urun/revizyon-pilot-2026-12-12.json
```

Kaynak yoklaması `CORTEX_SOURCE_POLL_SECONDS` ile worker sürecinde açılır. `0` kapalıdır. Etkin aralık 15–86.400 saniyedir. Otomatik derleme seçili olduğu sırada yerel dosya revizyonu veya izinli Git dalının işaret ettiği commit değiştiğinde proje için idempotent iş açılır. `DELETE /api/v1/sources/{source_id}` kaynak tanımını devreden çıkarır. Önceki snapshot kayıtları kanıt amaçlı tutulur.

Runtime semantik erişimi için ayrı `CORTEX_RUNTIME_EMBEDDING_*` bağlantısı kullanılır. `CORTEX_RUNTIME_EMBEDDING_ENABLED=1` ile açılır. `BASE_URL`, `ALLOWED_ORIGIN`, `API_KEY` ve `FINGERPRINT` kurulumda sağlanır. `FINGERPRINT` etkin paketteki embedding model revizyonuyla ve aynı gerçek dağıtımla eşleşmelidir. Kurum CA gerekiyorsa `CORTEX_RUNTIME_EMBEDDING_CA_FILE` kullanılır. Bağlantı yokken exact, FTS ve graf erişimi çalışır.

Tam model pilotu için Yönetim worker bütçesini ve `CORTEX_BUILD_EMBEDDING_ENCODING=base64` ayarını verip aynı komuta `--models` ekleyin. İzinli model ataması `CORTEX_BUILD_DISCOVERY_MODEL`, `CORTEX_BUILD_SPECIALIST_MODEL`, `CORTEX_BUILD_SYNTHESIS_MODEL` ve `CORTEX_BUILD_VERIFICATION_MODEL` ile yapılır. Ek completion alias’ları için `CORTEX_MODEL_PROFILE_PATH` kurulumun doğrulanmış JSON profilini işaret eder. Her alias `enabled`, `input_limit`, `input_nano_usd`, `output_nano_usd`, `cache_nano_usd` alanlarını taşır. Sentez ve doğrulama farklı alias’lar kullanır. Test edilen Base64 biçimi aynı vektör uzayında daha büyük güvenli gruplar sağlamıştır.

PDF ayrıştırıcısı metin katmanını sayfa konumuyla kaydeder. Görüntü tabanlı dosyalarda metin bulunamazsa bu durum kaynağa yazılır. Kütüphane yalnız Yönetim bağımlılıklarında bulunur. [pypdf okuma sınırları](https://pypdf.readthedocs.io/en/stable/user/security.html)

## GPU ODI ve PL/SQL devam kabulü

| GPU export profili | Fiziksel veri deposu | Fiziksel okuma | Fiziksel yazma | Fiziksel kolon ilişki kanıtı |
|---|---:|---:|---:|---:|
| 11g | 165 | 275 | 131 | 1.503 |
| 12c | 38 | 22 | 21 | 200 |

Fiziksel veri deposu kimliği modelin mantıksal şemasını, verilen bağlamı ve o bağlamdaki fiziksel şema kaydını kullanır. 11g kolonları aynı dataset içindeki kaynak alias ve kolon kimliğiyle çözülür. 12c’de connector yönü, mapping sahipliği, native attribute ve fiziksel dağıtım tanımı birlikte denetlenir. Belirsiz ifadeler ve eksik bağlam bağları kapsam açığı olarak kalır. Kayıtlar yerel export topolojisini kanıtlar. Fiziksel Oracle sunucusu ile ayrı DDL arşivinin aynı kurulum olduğu, kurum metadatası olmadan çıkarılmaz. [Gerçek GPU koşumu](../dogrulama/urun/gpu-odi-lineage-2026-12-12.json), [Oracle ODI topoloji belgeleri](https://docs.oracle.com/middleware/122126/odi/develop/GUID-41F2F7CB-E092-48E0-BFA2-C811B3C8538E.htm)

Sabit GPU DDL revizyonundaki 3.700 dosyayla yapılan koşumda 47 paket ve birebir başlık eşleşen 431 alt program için bildirim–gövde bağı doğrulandı. 977 PL/SQL bağımlılık kanıtı dışa aktarılmış `depends_on` ve `used_by` kayıtlarıyla karşılaştırıldı. Statik SQL için 302 okunan, 508 yazılan ve 277 filtre kolonu kanıtı aday durumunda kaydedildi. PL/SQL profiline giren dosyaların 52'si ayrıştırıldı, 60'ı kısmi kaldı ve 37'si desteklenmeyen biçim içerdi. Paket bütünlüğü ve kaynak yetkisi testleri geçti. [GPU PL/SQL koşumu](../dogrulama/urun/gpu-plsql-2026-12-12.json), [Oracle PL/SQL paketleri](https://docs.oracle.com/en/database/oracle/oracle-database/21/lnpls/plsql-packages.html)

İlk koşumda iç içe rutin, paket başlangıç bloğu, `SELECT INTO`, açık kolonlu `INSERT … SELECT`, `MERGE` ve hatalı kapanan paket senaryoları kontrollü testlerle sınandı. Gerçek GPU paketinde join ve kolon dönüşümü kanıtı sonraki koşumda elde edildi.

Normal Yönetim API → worker → aday paket yolunda GPU ve SKY için 24'er tam ad araması ve beşer izole MCP aracı geçti. Bu koşum yerel salt okunur snapshot'ları kullandı. [Yapısal regresyon](../dogrulama/urun/revizyon-yapisal-devam-2026-12-12.json)

### GPU statik join ve kolon dönüşümleri

GPU DDL revizyonu `da9b8ac0` üzerinde 237 SQL ifadesinden 610 kanıtla 198 join kolonu ilişkisi ve 13 SQL ifadesinden 58 kanıtla 34 kolon dönüşümü ilişkisi üretildi. Join kanıtlarının 49'u `JOIN … ON`, 22'si `MERGE … ON`, 539'u farklı tablo alias'larını eşitleyen `WHERE` koşullarına aittir. Dönüşüm kanıtlarının 42'si `INSERT … SELECT`, 8'i `UPDATE … SET`, 8'i `MERGE` içindeki açık insert ve update dallarından gelir. [GPU join ve dönüşüm koşumu](../dogrulama/urun/gpu-plsql-lineage-2026-12-12.json)

Doğrulama her ilişkinin kaynak SQL aralığını, tablo ve kolon kimliğini, join koşulunu veya hedef kolonun değer ifadesini kontrol etti. Yetkili katalog dönüşümü ve kanıtını döndürdü. Kaynak yetkisi eksik çağrıda ikisi de görünmedi. Alt sorgu ve CTE alias bağları kontrollü testlerle sınandı. Açık PL/SQL birim şeması derleme bağlamı için kullanıldığından çalışma zamanı bağları pakette `CANDIDATE` statüsünde kaldı. [Oracle ad çözümleme kuralları](https://docs.oracle.com/en/database/oracle/oracle-database/19/lnpls/plsql-name-resolution.html)

| A02 kapsam açığı | Kanıt için gereken |
|---|---|
| Oracle SQL kapsamı | Belirsiz alias, özyinelemeli CTE, konumsal insert, bazı DML kaynak şekilleri ve ayrıştırılamayan DDL için ek yerel kaynak örneği ve ayrıştırıcı desteği. Dinamik SQL ve DB link hedefleri için ayrıca çalışma bağlamı gerekir. |
| Frontend → API → servis → DB | Dinamik URL ve Spring imza/route boşluklarının yerel kaynakta çözülmesi, servis ve DB halkalarının bağımsız kanıtlanması. |
| ODI → Oracle fiziksel nesnesi | Eksik export bağlamı veya ifade metadata'sı tamamlandığında yerel kontrol tekrarlanabilir. Aynı fiziksel Oracle kurulumunu kanıtlamak için kurum eşlemesi gerekir. |
| SKY ODI | SKY'a ait Smart Export girdisi gerekir. |

Yönetim worker'ı ile oluşturulan v8 yapısal adaylar GPU ve SKY'da 24'er exact sorgu ve beşer MCP aracını tekrar geçti. [A02 yapısal regresyonu](../dogrulama/urun/revizyon-yapisal-a02-2026-12-12.json)

## Yeniden çalıştırma

GPU ODI yapısal kabulünü tekrarlamak için `$OdiExport` değişkenini yetkili yerel 11g export yoluna ayarlayın. Betik ham kayıtlarla geçici paketi karşılaştırır ve toplu sonuçları yazdırır.

```powershell
$OdiHash = (Get-Content -Raw dogrulama/urun/gpu-odi-kabul.json | ConvertFrom-Json).input_sha256
./.cortex-management/Scripts/python -m dogrulama.gpu_odi_kabul $OdiExport --sha256 $OdiHash
```

İki ODI sürümünün fiziksel lineage kontrolü için `$Odi11g` ve `$Odi12c` değişkenlerini yerel export yollarına ayarlayın. GPU PL/SQL kontrolü için `$GpuDb` yetkili yerel checkout'u, `$GpuDbRevision` koşum kaydındaki Git revizyonunu gösterir.

```powershell
./.cortex-management/Scripts/python -m dogrulama.gpu_odi_lineage $Odi11g $Odi12c
./.cortex-management/Scripts/python -m dogrulama.gpu_plsql_kabul $GpuDb --revision $GpuDbRevision --output gpu-plsql-kabul.json
```

Proje kökünde Python ortamlarını ayrı kur. Yönetim ve runtime sürümleri Windows x64 için doğrulandı.

```powershell
python -m venv .cortex-management
python -m venv .cortex-runtime
./.cortex-management/Scripts/python -m pip install -r apps/management/requirements.txt
./.cortex-runtime/Scripts/python -m pip install -r apps/runtime/requirements.txt
./.cortex-management/Scripts/python -m pip check
./.cortex-runtime/Scripts/python -m pip check
$env:CORTEX_PILOT_RUNTIME_PYTHON = (Resolve-Path .cortex-runtime/Scripts/python.exe).Path
./.cortex-management/Scripts/python -m unittest discover -v
./.cortex-runtime/Scripts/python -m unittest tests.test_t01 tests.test_t10 -v
./.cortex-management/Scripts/python -m tests.local_benchmark
npm --prefix ui ci
npm --prefix ui run build
npm --prefix ui test
```

Playwright yerel Edge'i kullanır. Edge'i bulamazsa Playwright Chromium kurulumu gerekir. Browser testi sentetik DDL ve geçici yönetim DB'siyle `127.0.0.1:8765` üzerinde API'yi açar. Vite tek ana bundle için boyut uyarısı verdi. Ürün testi yönetim profilinde 46 geçti ve 3 runtime testi ayrıldı. Runtime profilinde 10 geçti. Edge 2 testi geçti.

## Yönetim ve worker girişleri

Yönetim API, güvenilir SSO katmanından gelen imzalı JWT'yi doğrular. Kurulum `CORTEX_MANAGEMENT_ISSUER`, `CORTEX_MANAGEMENT_AUDIENCE`, `CORTEX_MANAGEMENT_PUBLIC_KEY_FILE` ve tarayıcı origin'i farklıysa `CORTEX_MANAGEMENT_ORIGIN` verir. Yetkiler seçili proje scope'u ve işlem scope'undan gelir. Kurum SSO katmanı oturumu aynı origin üzerinde HttpOnly cookie olarak sağlayabilir. Yönetim API yetkili istemciden Bearer token da alır. UI kullanıcı tokenını kendisi saklamaz.

```powershell
npm --prefix ui run build
./.cortex-management/Scripts/python -m apps.management init local/management.sqlite
./.cortex-management/Scripts/python -m apps.management serve local/management.sqlite --workspace local/workspace
./.cortex-management/Scripts/python -m apps.management worker local/management.sqlite --workspace local/workspace
```

API ve worker ayrı süreçlerde aynı yerel diski kullanır. `--once` bir worker adımı çalıştırır. Karantina erişimini işletim sistemi dizin izinleriyle yönetim ve worker kimliklerine sınırla. Kanıt paketine temizlenmiş türevler girer. Ham arşiv karantinada kalır. Yönetim veri yedeğini SQLite backup API ile veya servis durdurulduktan sonra al.

Sır yükleyici süreç ortamını ve yalnız kurulumun `%LOCALAPPDATA%/cortex/.env` dosyasını kullanır. LiteLLM bağlantı kontrolünün sabit sentetik denemesi `python -m apps.management.smoke both` komutudur. Kullanıcının izin verdiği aktarımda yönetim ve query anahtarları OpenCode ile eşleşen HTTPS gateway adresinde ayrı ayrı sınandı. İki profil DeepSeek, Qwen ve 1.024 boyutlu Embedding-IT kontrollerini geçti. İzinli origin eklenerek repo dışındaki dosya oluşturuldu. Cortex yükleyicisinin yeni dosyadan ayarları çözebildiği doğrulandı.

## Runtime ve yayın kanıtı

Model sürümüyle yenilendiği doğrulanan dağıtım kimliğinin SHA-256 özetini worker için `CORTEX_BUILD_EMBEDDING_DEPLOYMENT_SHA256`, hybrid runtime için `CORTEX_RUNTIME_EMBEDDING_FINGERPRINT` olarak kullan. Yeni iş bu özeti model politikasına kaydeder. Yönetim ve sorgu profilleri kendi anahtarlarını kullanır ve her embedding yanıtında aynı dağıtım özetini denetler. Kimlik uyumsuzsa derleme vektörü kaydetmez. Runtime `auto` kipinde sözcüksel aramaya iner, açık `hybrid` isteğinde `DEPENDENCY_UNAVAILABLE` döndürür. Dağıtım değiştiğinde yeni özetle aday indeksini üret.

GPU ve SKY için ayrı dağıtım kökü, audience ve beklenen uygulama release kimliği kullan. Runtime `CORTEX_EXPECTED_RELEASE`, `CORTEX_ENVIRONMENT`, `CORTEX_RECEIPT_PUBLIC_KEY_FILE`, `CORTEX_JWT_PUBLIC_KEY_FILE`, `CORTEX_JWT_ISSUER` ve `CORTEX_JWT_AUDIENCE` ayarlarını doğrular. Gerekirse tam Host ve Origin allowlist değerleri `CORTEX_ALLOWED_HOSTS` ve `CORTEX_ALLOWED_ORIGINS` ile verilir. Aktif pointer, güvenilir makbuz ve paket eşleşmesi yoksa servis bağlanmadan durur.

```powershell
./.cortex-runtime/Scripts/python -m apps.runtime --project gpu --package local/runtime-gpu --serve
```

Yayın, ayrı `package:approve` ve `package:publish` yetkilerine bağlıdır. Yönetim kurulumunun `CORTEX_DEPLOYMENT_SETTINGS_FILE` referansı hedef ortamı, güvenilir Ed25519 makbuz açık anahtarı dosyasını ve GPU/SKY hedef dizini ve beklenen release eşlemelerini tanımlar. Makbuz servisi `deployment-receipts/<kimlik>.json` altında aday manifest SHA-256'sı, proje, ortam, uygulama yayın kimliği ve tam kaynak anahtarı → bileşen/revizyon/içerik SHA-256 kümesini imzalar. Tarayıcı yalnız makbuz kimliği iletir. Anlamsal hash/kanıt/scope, proje ve mevcut pointer kontrolleri doğrulanmadan etkin dosya değişmez.

Yayın hata verdiğinde mevcut pointer, uygulama release'i ve makbuz eşleşmesini doğrula. Atomik pointer yazımı kesildiyse aynı aday ve aynı makbuzla tekrar deneme, aynı mühürlü release'i kullanabilir. Kilidin bir süreç çökmesi sonrası kalması durumunda süreç yokluğu ve pointer kararlılığı işletimde doğrulanır. Dağıtık ve çok kopyalı runtime geçişi pilotun kapsamı dışındadır.

## Tedarik zinciri

Pip Audit ve npm audit koşumunda taranan sabit sürümler için bilinen açık bildirilmedi. [Yönetim SBOM](../dogrulama/urun/management.cdx.json), [runtime SBOM](../dogrulama/urun/runtime.cdx.json), [UI SBOM](../dogrulama/urun/ui.cdx.json), [npm audit](../dogrulama/urun/ui-audit.json).

Runtime Dockerfile'ı Python 3.13.17 slim tabanını çok mimarili OCI özetiyle sabitler. İmaj runtime kodunu, ortak salt okuma kodunu ve iki JSON sözleşmesini kopyalar. GitLab CI tanımı yönetim/runtime testleri ve UI derlemesini içerir. [Docker resmi taban imajı](https://hub.docker.com/_/python)

Cortex GitHub Actions runtime iş akışı, `main` üzerindeki runtime, ortak paket veya ilgili sözleşme ve test değişikliklerinde çalışır. Actions üzerinden elle de başlatılabilir. İş akışı sürüm ağacından imajı derler. Sentetik test girdileriyle ağsız, salt okunur container içinde `pip check`, 17 sözleşme ve MCP testi, paket açma ve yanlış proje reddini sınar. `7eca0fca` koşumu geçti. Kurum hedef CI yürütmesi `NOT_RUN`. [İş akışı](../.github/workflows/runtime-container.yml) · [İlk doğrulanmış koşum](https://github.com/mehmet-karacan/cortex/actions/runs/50061412929)

## SKY entegrasyonu ve gerçek DDL pilotu

Yetkili kurum kaynağıyla eşleşen yerel `sky-db` checkout'undan `9891bd89` commit'i sabitlendi. Commit içindeki 3.558 yapısal aday dosya incelendi. Windows yol eşlemesinde çakışan 13 grubun 26 dosyası farklı içerik taşıdığı için pilot girdisine alınmadı. Kalan 3.532 dosya yönetim API'sinden yüklenip worker ile derlendi. Aday paket bütünlük, FTS, kanıt ve kapsam kontrollerinden geçti.

İlk derlemede aynı 24 exact aramanın 8'i doğru sonucu ve kaynak kanıtını verdi. İkinci derlemede 24'ü de geçti. Oracle parser, `ENABLE` son eki, geçici tablo başlığı ve `SUPPLEMENTAL LOG GROUP` içeren dışa aktarımlarda yapısal tablo ve kolon bilgilerini koruyor. Constraint durumu ve tamamlayıcı log bilgisi kapsam sınırında kalıyor. Parser kümesi ve cache sürümü güncellendi.

Son pakette 1.571 tablo, 34.086 kolon ve 35.657 kanıt var. Yönetim API'si yanlış proje kapsamını, yanlış audience değerini, süresi geçmiş tokenı ve kimliksiz isteği reddetti. Paket GPU runtime profiliyle açılmadı. SKY backend ve frontend eksikliği ile `sky-db` kısmi kapsamı nedeniyle onay isteği reddedildi. SKY ODI kaynağı sağlanmadı. Bu örnekleme uzman etiketli doğal dil kabul korpusu kapsamına girmez.

İlk pilotta Bitbucket yapılandırmasındaki HTTPS origin onaylı kaynak kataloğuyla eşleşti. Cortex bağlantı denemesi sunucunun sertifika zinciri doğrulamasında durdu (`verify_code=20`). Kurum SSO issuer, audience ve açık anahtar ayarları bulunamadı. JWT kontrolleri yerel test ihraççısından alınan anahtarla çalıştırıldı. [İlk SKY pilot veri kaydı](../dogrulama/urun/sky-pilot.json).

Sonraki koşumda Windows Git, sistem sertifika deposuyla Bitbucket `master` dallarını doğruladı. Backend ile UI yerel checkout'ları tamamlandı. `sky-db` için güncel `origin/master` revizyonu pakete girdi ve mevcut çalışma dosyaları korundu. Aday 56 doğrulanmış Spring endpoint kaydı ve 249 doğrulanmış frontend bileşeni içeriyor. Web çağrısının backend'e bağlanması, parser kapsam açıkları ve SKY ODI kaynağı işletim kabulünde açık. Cortex sunucu bağlantı profili ayrı doğrulama gerektiriyor. [SKY master pilot veri kaydı](../dogrulama/urun/sky-master-pilot.json).

## GPU entegrasyonu ve SKY ile kapsam testi

GPU adayında `gpu-db` revizyonu `da9b8ac0`, GPU ve Partner backend/UI kaynakları için ortak `gpu-fusion` revizyonu `d799938a` kullanıldı. `SmartExport_for_11g.xml` içerik SHA-256'sıyla sabitlendi. Test yönetim kaydında Partner backend ve UI GPU bileşeni olarak tanımlandı. Arşivler seçili Git revizyonlarından üretildi. Pakette arşiv SHA-256'ları, koşum kaydında bunlara karşılık gelen Git revizyonları yer alıyor.

GPU paketi 153 ODI interface dahil 46.604 varlık ve 58.781 kanıt içeriyor. Yerel JWT kontrolleri iki yönde karşı proje erişimini reddetti. Salt okunur katalog testinde seçili GPU mapping'i SKY paketinde, seçili SKY tablosu GPU paketinde bulunmadı. GPU adayı, parser kapsam açıkları nedeniyle onay kapısını geçmedi. `SmartExport_for_12c.xml` ayrı mapping sınıfları taşıyor ve 11g sürüm kontrolünde reddedildi. 12c için ayrıca bir derleyici adaptörü gerekiyor. [GPU pilot veri kaydı](../dogrulama/urun/gpu-pilot.json).
