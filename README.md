# Cortex

Cortex, GPU ve SKY kaynaklarından kanıtlı bilgi paketleri derler. Yönetim aday paketleri inceler. GPU ve SKY MCP süreçleri kendi etkin paketlerini sunar. Partner GPU bileşenidir. İlk teslimde GPU ODI 11g ve 12c zorunlu, SKY ODI kapsam dışıdır. [Aktif görev](AI/AKTIF_GOREV.md) · [Aşama 08 kabul raporu](AI/16_DOGRULAMA_SONUCLARI.md#aşama-08--nihai-teknik-kabul)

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
./.cortex-management/Scripts/python -m unittest discover -s tests -p 'test_*.py' -q
./.cortex-runtime/Scripts/python -m unittest tests.test_t01 tests.test_t10 -v
```

Sentetik paket yerel test içindir. T01–T16 sonuçları [ürün doğrulama kaydında](AI/16_DOGRULAMA_SONUCLARI.md#ürün-geliştirme-koşumları) izlenir.

## Tarihsel hazırlık paketi

Hazırlık paketi, ürün geliştirmesinden önceki tasarım ve doğrulama kayıtlarını içerir. Tarihsel taslak ve PoC ölçümleri kendi hazırlık bağlamında korunur.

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

Hazırlık paketinde 31 sözleşme/SQLite PoC, 6 sayaç ve 20 ekran durumu kontrolü geçti. Yedi taslak ekranın HTML yapısı ayrıca incelendi. Ürünün güncel Edge ve güvenlik sonuçları Aşama 08 raporundadır. [Aşama 08 kabul raporu](AI/16_DOGRULAMA_SONUCLARI.md#aşama-08--nihai-teknik-kabul)

## Klasörler

- `AI/`: Türkçe karar, tasarım, kaynak incelemesi ve görev belgeleri.
- `sozlesmeler/`: SQLite DDL, manifest/MCP/management API şemaları, güvenlik matrisi ve sırsız ayar örnekleri.
- `dogrulama/`: Tekrar çalıştırılabilir hazırlık kontrolleri, sonuçlar, benchmark girdileri ve kurum smoke betiği.
- `varliklar/`: Taslakta kullanılan kaynak logo/font bildirimi ve font lisansı.
- `AGENTS.md`: İhtiyaca göre okuma ve uygulanacak çalışma sınırları.

HTML taslağı dış ağ istemeden çalışır ve sentetik örnekler kullanır. Butonlar tasarım davranışını gösterir; gerçek Git taraması, model çağrısı veya yayın yapmaz. Kaldırılmış ekran yalnız yönetim paket farkında görünür; katalogda tarihsel arama seçeneği yoktur.

## Yönetim ve MCP kurulumu

[Yerel kimlik ve ayar referanslarını](AI/18_ISLETIM_VE_KABUL.md#yönetim-ve-worker-girişleri) hazırladıktan sonra API ve worker'ı aynı çalışma alanıyla ayrı süreçlerde başlatın.

```powershell
npm --prefix ui ci
npm --prefix ui run build
./.cortex-management/Scripts/python -m apps.management init local/management.sqlite
./.cortex-management/Scripts/python -m apps.management serve local/management.sqlite --workspace local/workspace
./.cortex-management/Scripts/python -m apps.management worker local/management.sqlite --workspace local/workspace
```

Derlemeler ekranında yapısal, yalnız embedding veya uzman analizi kipini seçin. Yeni iş, geçerli model, rol, efor ve talimat ayarlarını sabitler. Yönetim erişimi `LITELLM_API_KEY` üzerinden çözülür. Güvenilir embedding dağıtım özetini `CORTEX_BUILD_EMBEDDING_DEPLOYMENT_SHA256` ile verin. Uyumlu gateway yanıtı için `CORTEX_BUILD_EMBEDDING_ENCODING=base64` seçilebilir. Sorgu embedding'i ayrı runtime profili kullanır. [Runtime ve yayın kanıtı](AI/18_ISLETIM_VE_KABUL.md#runtime-ve-yayın-kanıtı)

Git DDL ve doğrulanmış DEV metadata için ayrı GPU derleme kapsamları oluşturun. Etkinleştirme kaynak kapsamı, paket bütünlüğü ve imzalı makbuz kontrollerine bağlıdır. Ayrı GPU ve SKY süreçlerinin komutları ve istemci ayarları [Aşama 08 yerel kullanım kaydında](AI/18_ISLETIM_VE_KABUL.md#aşama-08--yerel-kullanım) bulunur.
