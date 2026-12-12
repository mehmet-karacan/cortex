# Cortex yerel pilot ve işletim kaydı

## Sonuç

T01–T16 için yerel çalışma ve doğrulama tamamlandı. Yönetim uygulaması ile MCP ayrı Python ortamlarında çalıştı. Uçtan uca pilot, yetkili DDL yüklemesi, asenkron snapshot, worker, paket onayı, sentetik imzalı makbuzla yerel etkinleştirme ve beş MCP aracından kanıt okumayı doğruladı. Pilot geçici bir dizinde çalıştı. Kurum erişimi ve uzman kalite ölçümü açık kapılar olarak kaydedildi.

Koşum Windows x64, Python 3.13.17, SQLite 3.50.4, Node 24.22.3 ve yerel Microsoft Edge ile çalıştırıldı. Ürün koşumları, hazırlık sırasında çalıştırılan kontrollerden ayrıdır. [Görev bazında doğrulama](16_DOGRULAMA_SONUCLARI.md#ürün-geliştirme-koşumları).

## G01–G13 kabul kaydı

| Kapı | Sonuç | Kanıt ve sınır |
|---|---|---|
| G01 | Yerel PASS | Manifest, DB şeması, hash, FK, FTS, scope ve evidence denetimleri `test_t01`, `test_t08`, `test_t12`, `test_t14` ile çalıştı. |
| G02 | Yerel PASS | `test_t15` tam derleme eşliğini ve silinen nesnenin kanıt, kenar, chunk, FTS, dense vektör ve cache'ten çıkmasını gösterdi. |
| G03 | Yerel PASS | GPU/SKY ayrımı, HTTP kimliği/issuer/audience/süre ve proje scope'u, ACL-before-limit, cursor bağlama ve güvenli şema reddi. |
| G04 | Yerel kısmi | Parametreli SQL, literal FTS, ZIP yolu/bağ/limit, DTD, şema ve yetki negatifleri geçti. [Güvenlik kabul matrisinin](../sozlesmeler/guvenlik-kabul.csv) tüm senaryoları koşulmadı. |
| G05 | Yerel kısmi | GPU/SKY DDL ve bağımlılık örnekleri, Java/TS fixture'ları, gerçek GPU ODI. GPU ODI hash'i `d98cdf5c…`, güvenli yapısal çıktı 2.915.457 byte. 7.597 varlık ve 12.183 yapısal başvuru üretildi. 35 referans ve expression lineage kapsamda çözümsüz kaldı. SKY ODI, tam zorunlu repo korpusu ve kurum proxy/binding doğrulaması açık. |
| G06 | Sentetik PASS | 24/24 exact Top1 ve 24/24 açılabilir kanıt. Yerel SQLite p95 exact 0,587 ms, tek adım grafik 0,255 ms. Ölçüm HTTP ve model süresini kapsamıyor. [Koşum verisi](../dogrulama/urun/retrieval.json). |
| G07 | NOT_RUN | Kurum uzman etiketli Recall@10/MRR korpusu ve gerçek embedding parmak izi/ölçüsü doğrulanmadı. Sentetik dense karşılaştırma T12'de geçti. |
| G08 | NOT_RUN | Aday açıklama şeması, izinli kanıt ve scope kontrolü mock ile geçti. Gerçek DeepSeek/Qwen açıklama doğruluğu ve alan uzmanı incelemesi açık. |
| G09 | Yerel PASS | Fixture maliyet formülü, eksik kullanımın NULL kalması, timeout sonrası OUTCOME_UNKNOWN, retry bağlantısı ve bütçe bitince ağ çağrısı olmaması. Gerçek fatura uzlaştırması açık. |
| G10 | Yerel PASS | Lease expiry, stale-worker fencing, checkpoint, idempotent enqueue, iptal, devam ve Last-Event-ID. Snapshot edinimi HTTP isteği dışında worker'da yürüdü. |
| G11 | Yerel PASS | Edge'de yedi ekran, açık/koyu tema, dört audit alanı, tablo/liste/kart, modal Escape, klavye ile filtre ve 320 px taşma kontrolü. Tam erişilebilirlik sertifikasyonu ve kurum tarayıcı matrisi açık. |
| G12 | LiteLLM PASS / diğerleri açık | OpenCode ile eşleşen HTTPS gateway'de yönetim ve query smoke 6/6 PASS. Bitbucket token ile kurum SSO issuer, audience ve yetki doğrulaması bekleniyor. |
| G13 | Yerel PASS / kurum NOT_RUN | İmzalı sentetik release eşleşmesi, yanlış proje, eksik kaynak, yanlış release, pointer hatası ve aynı içeriği güvenle tekrar deneme. Kurum release makbuzu, gerçek runtime receipt ve PROD doğrulaması açık. |

## Yeniden çalıştırma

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

GPU ve SKY için ayrı dağıtım kökü, audience ve beklenen uygulama release kimliği kullan. Runtime `CORTEX_EXPECTED_RELEASE`, `CORTEX_ENVIRONMENT`, `CORTEX_RECEIPT_PUBLIC_KEY_FILE`, `CORTEX_JWT_PUBLIC_KEY_FILE`, `CORTEX_JWT_ISSUER` ve `CORTEX_JWT_AUDIENCE` ayarlarını doğrular. Gerekirse tam Host ve Origin allowlist değerleri `CORTEX_ALLOWED_HOSTS` ve `CORTEX_ALLOWED_ORIGINS` ile verilir. Aktif pointer, güvenilir makbuz ve paket eşleşmesi yoksa servis bağlanmadan durur.

```powershell
./.cortex-runtime/Scripts/python -m apps.runtime --project gpu --package local/runtime-gpu --serve
```

Yayın, ayrı `package:approve` ve `package:publish` yetkilerine bağlıdır. Yönetim kurulumunun `CORTEX_DEPLOYMENT_SETTINGS_FILE` referansı hedef ortamı, güvenilir Ed25519 makbuz açık anahtarı dosyasını ve GPU/SKY hedef dizini ve beklenen release eşlemelerini tanımlar. Makbuz servisi `deployment-receipts/<kimlik>.json` altında aday manifest SHA-256'sı, proje, ortam, uygulama yayın kimliği ve tam kaynak anahtarı → bileşen/revizyon/içerik SHA-256 kümesini imzalar. Tarayıcı yalnız makbuz kimliği iletir. Anlamsal hash/kanıt/scope, proje ve mevcut pointer kontrolleri doğrulanmadan etkin dosya değişmez.

Yayın hata verdiğinde mevcut pointer, uygulama release'i ve makbuz eşleşmesini doğrula. Atomik pointer yazımı kesildiyse aynı aday ve aynı makbuzla tekrar deneme, aynı mühürlü release'i kullanabilir. Kilidin bir süreç çökmesi sonrası kalması durumunda süreç yokluğu ve pointer kararlılığı işletimde doğrulanır. Dağıtık ve çok kopyalı runtime geçişi pilotun kapsamı dışındadır.

## Tedarik zinciri

Pip Audit ve npm audit koşumunda taranan sabit sürümler için bilinen açık bildirilmedi. [Yönetim SBOM](../dogrulama/urun/management.cdx.json), [runtime SBOM](../dogrulama/urun/runtime.cdx.json), [UI SBOM](../dogrulama/urun/ui.cdx.json), [npm audit](../dogrulama/urun/ui-audit.json).

Runtime Dockerfile'ı yalnız runtime kodunu, ortak salt okuma kodunu ve iki JSON sözleşmesini kopyalar. GitLab CI tanımı yönetim/runtime testleri ve UI derlemesini içerir. Yerel ortamda Docker/Podman ve kurum CI runner'ı bulunmadığından container ve pipeline çalıştırma kontrolleri NOT_RUN kaldı.
