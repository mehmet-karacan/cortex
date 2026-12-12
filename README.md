# Cortex

## Yerel geliştirme

Yönetim ve MCP runtime için Python 3.13 ortamları ayrıdır. Yönetim arayüzü, worker, runtime ve tekrar çalıştırılabilir pilot komutları [işletim ve kabul kaydında](AI/18_ISLETIM_VE_KABUL.md) bulunur. Aşağıdaki komutlar, yalnız yerel şema ve sentetik paket denemesini çalıştırır.

```powershell
python -m venv .cortex-management
./.cortex-management/Scripts/python -m pip install -r apps/management/requirements.txt
./.cortex-management/Scripts/python -m apps.management init local/management.sqlite
./.cortex-management/Scripts/python -m tests.fixture_package local/test-package
python -m venv .cortex-runtime
./.cortex-runtime/Scripts/python -m pip install -r apps/runtime/requirements.txt
./.cortex-runtime/Scripts/python -m apps.runtime --project gpu --package local/test-package
./.cortex-management/Scripts/python -m unittest discover -v
./.cortex-runtime/Scripts/python -m unittest tests.test_t01 tests.test_t10 -v
```

Sentetik paket yerel test içindir. T01–T16 sonuçları [ürün doğrulama kaydında](AI/16_DOGRULAMA_SONUCLARI.md#ürün-geliştirme-koşumları) izlenir.

## Hazırlık paketi

**13. aşamadaki ürün geliştirmesi için tasarım, sözleşme, ekran taslağı ve görev devri hazır.** Bu teslim çalışan kurumsal MCP uygulaması veya PROD yayını değildir. Burada çalıştırılabilen yerel kontroller yapıldı; kurum erişimi ve ürün uygulaması gerektiren kapılar açıkça NOT_RUN olarak kaydedildi.

## İlk Açılacak Dosyalar

| İhtiyaç | Dosya |
|---|---|
| Taslağı kullanarak ekranları görmek | [ekran-taslagi.html](ekran-taslagi.html) |
| Ne yapılacağını anlamak | [Ürün Ve Kabul](AI/01_URUN_VE_KABUL.md) |
| Alınan kararları görmek | [Karar Kaydı](AI/02_KARAR_KAYDI.md) |
| Gerçekte neyin kontrol edildiğini görmek | [Doğrulama Sonuçları](AI/16_DOGRULAMA_SONUCLARI.md) |
| Codex'i başlatmak | [Aktif Görev](AI/AKTIF_GOREV.md) ve [Geliştirme Planı](AI/13_GELISTIRME_PLANI.md) |
| Tüm belgelere ihtiyaca göre gitmek | [Dosya Haritası](AI/00_DOSYA_HARITASI.md) |
| Komiteye yaklaşımı açıklamak | [Komite Karar Notu](AI/15_KOMITE_KARAR_NOTU.md) |

## Sabitlenen Yapı

Yönetim uygulaması kaynakları alır, SQLite'ta işleri ve model kullanımını izler, küçük kanıt parçalarıyla derleme yapar ve tam bilgi paketi üretir. MCP runtime yalnız `manifest.json` + `knowledge.sqlite` paketini okur. Exact/FTS/graph bilgi erişimi model çağrısı olmadan çalışabilir; vektör araması ve bounded enrichment kontrollü eklenir.

GPU ve SKY ayrı kurulumlardır. Partner GPU'nun bileşenidir. Runtime yalnız dağıtılmış uygulama sürümüyle eşleşen tek etkin paketi kullanır. Git geçmişi aktif katalogdan aranmaz. Varsayılan dal değişiklik tespitini başlatabilir; son commit otomatik PROD bilgisi sayılmaz.

Canlı iş DB'sine bağlanılmaz, SQL/INSERT çalıştırılmaz. Modelin oluşturacağı SQL ve sentetik test verisi taslak olarak kalır. Sırlar yerel ortam/secret kaynağında, YAML yalnız ayar ve referanslarda tutulur. Bu teslimde gerçek parola, token veya iç model endpointi yoktur.

## Tamamlanan Hazırlık Başlıkları

| Önceki Aşama | Teslim |
|---|---|
| 1–4 kapsam, araştırma, mimari, ortak tasarım | Son kullanıcı kararları ve gerçek ortak standartlarla birleştirildi |
| 5 derleyici | Parser/ODI, kanıt, model enrichment, cache/silme ve kapsam tasarımı |
| 6 SQLite | Yönetim ve knowledge DDL; exact/FTS/vector politikası |
| 7 bilgi paketi | JSON Schema, sentetik örnek, dağıtım/güncellik kapısı |
| 8 MCP sözleşmesi | Beş aracın strict input/output şeması |
| 9 güvenlik | Template incelemesi, tehditler, kontrol ve 40 kabul senaryosu |
| 10 yönetim ekranları | Ortak DataGrid tasarımı, yedi etkileşimli ekran, OpenAPI |
| 11 PoC/değerlendirme | Yerel PoC sonuçları, 24 sentetik vaka+kanıt korpusu, 6 ODI tohumu, kurum smoke betiği; gerçek kurum deneyleri NOT_RUN |
| 12 teknik doküman ve görevler | Karar/izlenebilirlik/komite notu, T01–T16 uygulama planı, aktif görev |

Yerel kontroller: **31 sözleşme/SQLite PoC**, **6 sayaç kontrolü**, **20 ekran durum kontrolü** başarılı. Yedi ekranın HTML yapısı ayrıca kontrol edildi. Bunlar üç farklı hazırlık kontrol grubudur; ürünün 57 güvenlik testini geçtiği gibi yorumlanmamalıdır. Gerçek tarayıcı görsel kontrolü ve kurum ağı deneyleri yapılmadı.

## Klasörler

- `AI/`: Türkçe karar, tasarım, kaynak incelemesi ve görev belgeleri.
- `sozlesmeler/`: SQLite DDL, manifest/MCP/management API şemaları, güvenlik matrisi ve sırsız ayar örnekleri.
- `dogrulama/`: Tekrar çalıştırılabilir hazırlık kontrolleri, sonuçlar, benchmark girdileri ve kurum smoke betiği.
- `varliklar/`: Taslakta kullanılan kaynak logo/font bildirimi ve font lisansı.
- `AGENTS.md`: İhtiyaca göre okuma ve uygulanacak çalışma sınırları.

HTML taslağı dış ağ istemeden çalışır ve sentetik örnekler kullanır. Butonlar tasarım davranışını gösterir; gerçek Git taraması, model çağrısı veya yayın yapmaz. Kaldırılmış ekran yalnız yönetim paket farkında görünür; katalogda tarihsel arama seçeneği yoktur.

## Codex'e Verilecek Mesaj

> Cortex hazırlık paketini repo köküne al. AGENTS.md, AI/AKTIF_GOREV.md ve AI/00_DOSYA_HARITASI.md dosyalarından başla. AI/13_GELISTIRME_PLANI.md içindeki T01–T16 görevlerinin tamamını bağımlılık sırasıyla, her görev sonunda testleri ve checkpointi kaydedip aktif görevi güncelleyerek tekrar onay istemeden uygula. İlgili belgeleri ihtiyaç oldukça oku. GPU/SKY ayrı, Partner GPU altında; runtime yalnız güncel paketi salt okunur okur ve uygulama DB’sine bağlanmaz. Ortak semantic ikon–metin–renk haritasını ve DataGrid/audit standardını koru. Yerel secret kaynağında tanımlanmış cortex-management LiteLLM anahtarıyla yetkili, bütçeli testleri gerçekleştir. Dış entegrasyon engellerini BLOCKED/NOT_RUN olarak kaydet, bağımsız işleri sürdür. Güvenlik kapılarını atlama; PROD yayını ve dış sistem değişikliği yapma. Plan sonunda gerçek sonuçları ve kalan engelleri raporla.

Tekrar erişim veya ürün yaklaşımı kararı bekleyen bir hazırlık işi bırakılmadı. Kurum kimlik/ağ/model/dağıtım bilgileri geliştirmedeki ilgili entegrasyon görevlerinde doğrulanacak; mevcut sırlar bu belgeye taşınmayacak.

## Yerel Başlangıç (Son Karar)

`AI/17_SON_KARARLAR.md` yerel kurulumun kararlarını içerir. Gerçek `.env` repo dışında kalır. Kaynakları yükledikten sonra **Derlemeler → Derle** ile kuyruğu başlatın. Model destekli derleme için worker sürecine `CORTEX_BUILD_MODEL_MAX_NANO_USD`, `CORTEX_BUILD_MODEL_MAX_ATTEMPTS` ve `CORTEX_BUILD_MODEL_REVISION` verin. Son değişken, Yönetim geçidindeki model dağıtımını tanımlayan sabit bir etikettir. Dağıtım değiştiğinde etiketi değiştirin. Yönetim bağlantısı her normal model adımında `LITELLM_API_KEY` ile kullanılır. Bağımsız istemci testleri varsa ayrı sorgu anahtarı kullanabilir.

Üç worker değişkeni verilmezse derleme yapısal ayrıştırma ve metin indeksi üretir. Model bütçesi kısmen tanımlandığında veya bir model adımı bütçeyi aştığında iş hata durumuna geçer. Derlemeler sayfasındaki canlı olaylar ve Model Kullanımı sekmesi ölçülen değerleri gösterir.
