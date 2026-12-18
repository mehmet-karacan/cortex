# Cortex mavi tasarım entegrasyonu

**CORTEX-UI-001 · 18.12.2026 · TAMAMLANDI**

Görev girdileri kullanıcının `AKTIF_GOREV_CORTEX_UI.md` ve `Cortex_UI_Codex_Gorev_Paketi.zip` dosyalarıdır. Başlangıç revizyonu `810e2aa`, çalışma dalı `codex/cortex-ui-blue`. UI çalışması ayrı worktree'de gerçekleştirildi. [SKY semantik onarım kaydı](AKTIF_GOREV.md) korunuyor.

## Uygulama

| Aşama | Durum | Gerçekleştirilen değişiklik |
| --- | --- | --- |
| 0. Başlangıç ve izolasyon | PASS | Başlangıç derlemesi ve tarayıcı testleri alındı. İzole dal açıldı. |
| 1. Kütüphane | PASS | Sağlanan `@cortex/ui` 0.1.0 kaynağı, örnek, test ve derleme betikleri npm workspace'e eklendi. Tek lockfile ile React ve AntD sürümleri ortak kullanılıyor. |
| 2. İskelet ve tema | PASS | UIProvider, AppShell, Navigation, PageHeader kullanılıyor. Ürün profili cortex, tek proje seçici, dört menü, skip link ve portal temaları doğrulandı. |
| 3. Genel Bakış | PASS | Gerçek katalog ölçümleri, SQLite durumu, GraphCanvas, dağılımlar ve paket kaynak kapsamı ortak kart ve panellerle sunuluyor. |
| 4. Kaynaklar | PASS | Ortak filtre, özet kartları ve DataGrid yüzeyi kullanılıyor. Mevcut seçim, kaynak diyaloğu, tarama ve kayıt eylemleri korunuyor. |
| 5. Taramalar ve Model Kullanımı | PASS | Ortak metrikler, paneller ve filtre. Tarama akışı, SSE, geçmiş sonuç ve rol/model ölçümleri mevcut ürün bağlamından geliyor. |
| 6. Ayarlar | PASS | LiteLLM ve uzman ajan ayarları ortak yüzey ve tema ile çalışıyor. Yetki, form ve maskeleme kontrolleri mevcut. |
| 7. Regresyon | PASS | Aşağıdaki güvenli derleme, tarayıcı, yönetim/worker ve bağımsız runtime kontrolleri tamamlandı. |
| 8. Teslim | PASS | Kütüphane ve ürün commit'leri Cortex origin'inde özellik dalına normal push ile aktarıldı. |

Görsel konsepte web erişimi sağlanamadı. Görev arşivinde teslim edilen mavi örnek `npm run demo` ile çalıştırıldı ve tarayıcıda incelendi. Görevdeki renk değerleri, mevcut onaylı logo ve Open Sans dosyaları uygulamanın kaynaklarına bağlandı.

## Doğrulama

| Kontrol | Sonuç | Kanıt |
| --- | --- | --- |
| `npm --prefix ui ci --offline --no-audit --no-fund` | PASS | Güncellenen tek lockfile, 99 bağımlılık kurulumu. |
| `npm --prefix ui run build` | PASS | Workspace kütüphane derlemesi ve gerçek Cortex TypeScript/Vite derlemesi. |
| `npm --prefix ui run test --workspace @cortex/ui` | PASS | 10/10 birim ve React/AntD render testi. |
| `npm --prefix ui run demo:build --workspace @cortex/ui` | PASS | Örnek tüketici derlemesi. |
| `npm --prefix ui run pack:check --workspace @cortex/ui` | PASS | Yerel paket içeriği ve yaklaşık 13,4 kB arşiv boyutu. |
| `npm --prefix ui test` | PASS | 14 geçti, 8 varsayılan koşumda atlandı, 0 hata. |
| `CORTEX_UI_ANALYSIS_FIXTURE=1`, analiz planı testi | PASS | Kısmi analiz, bağımsız inceleme, model kullanımının iki görünümü ve 320 px reflow. |
| `CORTEX_UI_SPECIALIST_FIXTURE=1`, uzman profili testi | PASS | Uzman ayarı ve sabit atamaların kontrollü worker'da kullanımı. |
| `CORTEX_UI_ORACLE_FIXTURE=1`, Oracle metadata testi | PASS | Metadata bağlantı formu, paket ve DDL kanıtı, iki tema. |
| `python -m unittest tests.test_t13 tests.test_daily_scan` | PASS | 17 yönetim ve worker testi. |
| `python -m unittest tests.test_standalone_runtime` | PASS | 3 bağımsız runtime testi, sağlıklı SQLite koruması. |
| Normal yerel `init` ve `serve` | PASS | Ayrı boş yönetim veritabanında JWT gerektirmeyen loopback, iki başlangıç projesi, mavi frontend. |

Başlangıç Playwright koşumu 13 PASS, 1 FAIL ve 8 atlanan test verdi. Artımlı güncelleme testi, paralel dosyaların aynı değişebilir fixture projesinde başka iş oluşturması nedeniyle farklı önceki iş kimliği alıyordu. Fixture koşumu tek worker ile sıralandı. Son kabulde kaynak satırı eşleştirmesi tam hücre adına bağlandı; yeni eklenen benzer isimli kaynaklarla çakışma giderildi. Koyu tema rengi ve bölge seçicileri güncel tasarımla eşleştirildi. Mevcut işlevsel kontroller korundu.

### Derleme boyutu

| Vite üretim çıktısı | Başlangıç | Son |
| --- | ---: | ---: |
| JS | 1.150,55 kB | 1.154,69 kB |
| JS gzip | 363,64 kB | 365,26 kB |
| CSS | 24,30 kB | 32,96 kB |
| CSS gzip | 5,63 kB | 7,02 kB |

JS artışı yaklaşık %0,36. Her iki derlemede de mevcut 500 kB chunk uyarısı görüldü. React, React DOM ve AntD aynı kurulu sürümleri paylaşıyor.

### Görsel ve işlevsel kanıt

Edge ile dört ekran 320, 1440 ve 1920 CSS pikselde açık/koyu temada görüntülendi ve 24 ekran kanıtı alındı. Ek regresyonda 390 ve 768 px de sınandı. Kaynak seçme, filtre, kayda erişim, modal ve Escape, proje seçici, katalog geçişi, tarama ilerlemesi, model kullanımı ve form kontrolleri başarılı. Kanıtlar yerel `local/ui-preview-20261218/evidence/` dizininde saklandı. Yerel önizleme `http://127.0.0.1:8770` adresinde ayrı, boş yönetim veritabanıyla başlatıldı; worker başlatılmadı.

## Git ve sınırlar

- `c58f8f6` CORTEX-UI-001 Ortak Cortex UI Kutuphanesi Workspace Olarak Eklendi
- `c7d81d9` CORTEX-UI-001 Dort Yonetim Ekrani Mavi Tasarim Sistemine Gecirildi
- Normal push PASS. Hedef `origin/codex/cortex-ui-blue`.
- Başlangıç revizyonuna göre backend, worker, runtime, API ve SQLite sözleşme dosyalarında değişiklik yok. Ana çalışma kopyasının HEAD'i `810e2aa` ve önceden mevcut `.idea/` dosyaları korunuyor.
- NOT_RUN: canlı SKY/GPU kaynakları, gerçek ODI, gerçek klasör girdisi, canlı LiteLLM geçidi ve ücretli model koşumu. Varsayılan tarayıcı koşumunda atlanan üç kontrollü senaryo ayrı ayrı PASS. Gerçek veriye ve maliyetli çağrılara ilişkin beş senaryo kapsam dışı.

UI değişiklikleri ekip birleştirmesine hazırdır. Sağlıklı SQLite arşivi ve önceki hedefli SKY onarımı mevcut ana çalışma kopyasında duruyor.
