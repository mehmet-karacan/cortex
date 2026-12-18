# Cortex ortak çalışma alanı ve çok dilli arayüz

**CORTEX-UI-002 · 18.12.2026 · TAMAMLANDI**

Görev girdileri kullanıcının `AKTIF_GOREV_CORTEX_UI_V2.md` dosyası ve `Cortex_UI_Codex_Gorev_Paketi_v0.2.0.zip` arşividir. Güncel Cortex main revizyonu `a4415ad` olarak doğrulandı. UI V1 dalındaki doğrulanmış üç commit bu revizyonu temel alan ayrı `codex/cortex-ui-v2` worktree'sine taşındı. [V1 UI kanıtı](AKTIF_GOREV_CORTEX_UI.md) ve [SKY onarım kaydı](AKTIF_GOREV.md) korunuyor.

## Uygulama

| Aşama | Durum | Gerçekleştirilen değişiklik |
| --- | --- | --- |
| Ön kontrol | PASS | Güncel main ve önceki UI dalı karşılaştırıldı. Başlangıç derlemesi ile 14 tarayıcı testi geçti. |
| Paket | PASS | Sağlanan 0.2.0 kaynak ve örnekleri tek npm workspace lockfile'ına yükseltildi. |
| Global shell ve giriş | PASS | JWT gerektirmeyen yerel giriş eylemi, dört modüllü başlatıcı, aynı modül kayıt listesinden kompakt navigasyon, tek üst çubuk ve kontrollü komut merkezi. |
| Genel Bakış | PASS | Gerçek katalog özeti, GraphCanvas ve kaynak kapsamı ortak mavi tasarımda sunuluyor. Nesne Ara komutu mevcut katalog sorgusuna ve drawer'a yönlendiriyor. |
| Kaynaklar | PASS | Mevcut tarama eylemleri, kaynak ekleme, filtre, DataGrid, modal ve audit alanları gerçek işlevleriyle çalışıyor. |
| Taramalar | PASS | Geçmiş, SSE ve Model Kullanımı mevcut iş bağlamından çalışıyor. |
| Ayarlar | PASS | LiteLLM ve uzman ajan formları, yetki, maskeleme ve mevcut işlemler korunuyor. |
| İki dil | PASS | Türkçe varsayılan, İngilizce ikinci dil. Ortak sözlük ve ürün mesaj anahtarları, Semantic alan/durum eşlikleri, AntD locale, sayı/tarih ve erişilebilir adlarla senkronize. |
| Görsel ve işlevsel doğrulama | PASS | Gerçek Cortex frontend'i kontrollü worker/API fixture'ları ile test edildi. Normal yerel giriş ayrıca ayrı boş yönetim veritabanında açıldı. |
| Git | PASS | Kütüphane ve uygulama commit'leri Cortex origin'inde ayrı özellik dalına normal push ile aktarıldı. |

Görsel otorite sitesine web erişimi sağlanamadı. Görev paketindeki React demo, yerel Vite ile açılarak giriş, başlatıcı ve Genel Bakış örnekleri incelendi. Ürün gerçek API ve mevcut grafik davranışını kullanır. Demo metrikleri, kimlik ve kaynak adları üretim UI'sına taşınmadı.

## Doğrulama

| Kontrol | Sonuç | Kanıt |
| --- | --- | --- |
| `npm --prefix ui ci --offline --no-audit --no-fund` | PASS | Temiz kurulum, 99 paket ve tek lockfile. |
| `npm --prefix ui run typecheck --workspace @cortex/ui` | PASS | Kütüphane TypeScript kontrolü. |
| `npm --prefix ui run build` | PASS | Workspace derlemesi, Cortex TypeScript ve Vite üretim çıktısı. |
| `npm --prefix ui run test --workspace @cortex/ui` | PASS | 18/18 React/AntD SSR, tema, giriş, başlatıcı ve mesaj kontrolleri. |
| `npm --prefix ui run demo:build --workspace @cortex/ui` | PASS | Örnek tüketici derlemesi ve yerel tarayıcı açılışı. |
| `npm --prefix ui run pack:check --workspace @cortex/ui` | PASS | 0.2.0 paket içeriği ve yaklaşık 27,4 kB arşiv. |
| `npm --prefix ui test` | PASS | 16 başarılı, 8 varsayılan koşumda atlanan, 0 hata. V2 giriş/komut/dil ve sözlük testleri dahil. |
| `CORTEX_UI_ANALYSIS_FIXTURE=1` | PASS | Kısmi analiz, bağımsız inceleme, model kullanımı ve dar ekran. |
| `CORTEX_UI_SPECIALIST_FIXTURE=1` | PASS | Uzman profili düzenleme ve kontrollü worker atamaları. |
| `CORTEX_UI_ORACLE_FIXTURE=1` | PASS | Oracle profil/metadata formu, paket ve DDL kanıtı; canlı oracle kullanılmadı. |
| `python -m unittest tests.test_t13 tests.test_daily_scan tests.test_t06` | PASS | 34 yönetim, worker ve ODI onarım testi. |
| `python -m unittest tests.test_standalone_runtime` | PASS | 3 bağımsız runtime testi, SQLite bütünlüğü ve sağlıklı dosya koruması. |
| Normal yerel `init` ve `serve` | PASS | Ayrı boş SQLite, JWT gerektirmeyen proje API'si, iki başlangıç projesi, giriş ve Ctrl+K. |

Dil değişiminde proje, açık ekran ve filtre bağlamı tarayıcı testiyle doğrulandı. Komut merkezi iki dilde arama, Enter, yukarı/aşağı, Escape, katalog arama terimini mevcut API'ye aktarma ve Model Kullanımı/Uzman Ajanlar yönlendirmelerini kapsar. Ürün ve ortak mesaj kaynakları eş anahtar ve interpolation parametrelerine sahip; eksik anahtar fallback'i sınandı. Kaynak adları, model adları, teknik ID'ler ve sağlayıcı tanıları mevcut biçimlerinde kalır.

İlk V2 görsel koşumunda sanal seçenek listesinin dil seçicisi ve komut merkezinin açılma/kapanma zamanlaması hedefli testle ortaya çıktı. İki seçenekli dil kontrolü, klavye kapanışı ve dar navigasyon düzeni düzeltildi. Temiz kurulum sonrası standart koşum 16/16, V2 hedefli koşum 2/2 geçti. Koşumda Türkçe 320/1440/1920 CSS px açık/koyu dört ekran, İngilizce 320/1440 CSS px dört ekran ve başlatıcı/giriş görüntülendi. Kanıtlar worktree'de `local/ui-v2-evidence/` altındadır ve Git dışında saklanır.

### Derleme

| Vite üretim çıktısı | V1 başlangıç | V2 son |
| --- | ---: | ---: |
| JS | 1.154,69 kB | 1.294,36 kB |
| JS gzip | 365,26 kB | 398,14 kB |
| CSS | 32,96 kB | 40,69 kB |
| CSS gzip | 7,02 kB | 8,29 kB |

V2 artışı çalışma alanı bileşenlerini ve TR/EN ürün kaynaklarını içerir. React/React DOM/AntD ortak sürümleri ve mevcut büyük chunk uyarısı geçerlidir; ikinci komponent framework eklenmedi.

## Git ve sınırlar

- Başlangıç `a4415ad`; V1 commit'lerinin ayrı dalda karşılıkları `166192e`, `07e8671`, `151676a`.
- `5c0bc7b` CORTEX-UI-002 Ortak UI Kutuphanesi 0.2.0 Surumune Yukseltildi.
- `ec7db2f` CORTEX-UI-002 Calisma Alani Komut Merkezi ve Iki Dilli Ekranlar Entegre Edildi.
- Özellik dalı `origin/codex/cortex-ui-v2` normal push PASS.
- Başlangıç revizyonuna göre backend, worker, runtime, API ve SQLite sözleşme dosyalarında değişiklik bulunmadı. Ana çalışma kopyası `a4415ad` ve önceden mevcut `.idea/` dosyaları ile korundu.
- NOT_RUN: beş gerçek kaynak/ODI/geçit/model koşumu. Varsayılan testte atlanan üç kontrollü senaryo ayrı çalıştırıldı ve geçti. Canlı kaynak taraması, gerçek Oracle erişimi, ücretli model çağrısı ve PROD yayını kapsam dışı.
- Yerel önizleme `http://127.0.0.1:8786` adresinde ayrı ve boş bir yönetim veritabanıyla açıldı. Worker başlatılmadı. Ekip birleştirmesi için doğrulanan özellik dalı hazırdır.
