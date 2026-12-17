# Son Kararlar Ve Yerel Başlangıç

## 18.12.2026 yerel kullanım kararı

18.12.2026 tarihli sadeleştirme ve SKY kabul kapsamı geçerlidir. Aşağıdaki eski ürün kapsamı kararları tarihsel kayıttır. [Aktif görev](AKTIF_GOREV.md)

## Aşama 03 kararı

Aşama 02C kullanıcı kararıyla durduruldu. Aşama 03 yalnız [aktif görevdeki](AKTIF_GOREV.md) kurumsal arayüz ve konfigürasyon kapsamını yürütür. Proje kaynak kontrolü yeni analiz işi açmaz. Program, gerçek LiteLLM model kataloğu ve rol atamalarını yeni işte sabitler. Önceki işlerin politika ve kullanım kayıtları korunur. Ajan talimatlarının her kaydı yeni sürüm oluşturur. Kaydedilen metin, görev yetkisi ve kanıt sözleşmesini değiştiremez. Yeni aşama kullanıcı talimatıyla başlar.


2026-12-12. Kullanıcı kararları; eski ürün adı ve çelişen önerilerin yerine geçer. Tasarım ve hazırlık teslimidir; çalışan ürün değildir.

- Ürün Cortex, yerel repo `cortex`; GPU/SKY MCP ayrı, `cortex-gpu` ve `cortex-sky`. Partner GPU alt bileşeni. Repo yolu kullanıcıya göre çözülür; `C:\innova\projeler\cortex` yalnız örnektir.
- Uzak Cortex repo/Jira beklenmez. Yerel geliştirme ve T01–T16 onaylı. Commit, merge, push, PROD dağıtımı yapılmaz. Ayrı açık onay ve gerçek Jira anahtarı olmadan kurum Git standardı adına sahte kayıt üretilmez.
- İki LiteLLM key alias: `cortex-management`, `cortex-query`. Kullanıcı oluşturduğunu belirtti; gerçek bağlantı doğrulanmadı. `LITELLM_API_KEY` ve `LITELLM_QUERY_API_KEY`. Gateway `LITELLM_BASE_URL`. İzinli HTTPS origin yapılandırması kurum tarafından doğrulanır; örnek ayarlar gerçek endpoint içermez. GLM blocked; diğer üç alias yetki ve smoke ile açılır. Bütçesiz geniş model çağrısı yapılmaz.
- `%LOCALAPPDATA%/cortex/.env` repo dışında; ajan gerçek dosyayı okumaz. Uygulama kontrollü loader ile değişkenleri okur. `BITBUCKET_BASE_URL`, `BITBUCKET_USERNAME`, `BITBUCKET_PASSWORD`, `BITBUCKET_TOKEN`. Sadece kullanıcı adı hazır; uzak tarama kimliği eksik. Yerel clone/import/fixture ile devam. Cortex remote'unun açılması diğer kaynak okuma yetkisini kendiliğinden sağlamaz.
- Güncel `gpu-ai-skills` ortak yönergeleri, Git, yazım, `innova-kurumsal-web`, gerekirse `enterprise-work-context` kullanılır. İncelenen arşiv `fba6790f230`. Kurulu güncel sürümle uyumu kontrol et. Ortak skill'leri kopyalama veya değiştirme; ürünün bağımsız çalışması korunur.
- Runtime güncel salt okunur paket dışında iş verisi, Git, SQL yürütme, genel shell, LLM completion erişimi almaz. Query key yönetim benchmark/istemci tarafında kalır. SQL çıktısı taslaktır. Güvenlik kapıları zorunlu.

## Ortak İkon–Metin–Renk

AKIŞ kaynakları `frontend/src/core/ui/RecordFieldIcon.tsx`, `frontend/src/core/theme/icons.css` (referans arşiv `bb4b214540a`); alan ikon eşlemesi, nesne ağacı badge stilinden ayrı semantik bağlamdır. Mevcut alanların aynı anlamları korunur. Metin normal tema renginde; tek merkezi semantic key → icon, label, theme token. İkon ve renk ekran bazında seçilmez.

| Alan | Lucide | Açık | Koyu |
|---|---|---|---|
| Tablo | Table2 | #2563eb | #6a9bff |
| Kolon | Columns3 | #0891b2 | #22d3ee |
| Kısıt | KeyRound | #d97706 | #fbbf24 |
| İndeks | ListTree | #7c3aed | #a78bfa |
| İlişki | Share2 | #db2777 | #f472b6 |
| Sequence | ListOrdered | #059669 | #34d399 |
| Veritabanı | Database | #0891b2 | #22d3ee |
| Mantıksal Şema | GitBranch | #7c3aed | #a78bfa |
| Bağlantı | Cable | #2563eb | #6a9bff |
| Sunucu | Server | #2563eb | #6a9bff |
| Tetikleyici | Zap | #d97706 | #fbbf24 |
| Oluşturan | UserPlus | #059669 | #34d399 |
| Oluşturulma Zamanı | CalendarPlus | #2563eb | #6a9bff |
| Güncelleyen | UserRoundPen | #7c3aed | #a78bfa |
| Güncellenme Zamanı | Clock3 | #d97706 | #fbbf24 |
| Açıklama | FileText | ink-soft | ink-soft |
| Silinen | Trash2 | #dc4446 | #f87171 |

Yeni Cortex alanları merkezi haritaya eklenir, ortak anlam yeniden tanımlanmaz. Skill'deki genel web kuralları, ikon rengi/metin/kontrast, tablo hizası, bildirim ve responsive kuralları geçerlidir. Taslak yerleşimi korunur. Bu tablo ortak skill'e yapılmış bir değişiklik değildir; Cortex ürün kabul referansıdır.

## Geliştirme Kabulü

Tüm uygulanabilir yerel işleri tamamla, engelli dış koşulu ilgili testle sınırla. Gerçek model/Bitbucket/PROD testleri koşulmadan PASS yazma. Doğrulama betikleri ürün kodu değildir. Önceki PoC ile yeni ürün testleri ayrıdır.

Cortex ODI ürün ve yayın kapsamı yalnız 11g. ODI 12c kapsam dışı. GPU ODI kabul girdisi 11g Smart Export dosyasıdır. GPU ve SKY aynı ODI kaynak, kapsam ve kanıt standardını kullanır. SKY export'u daha fazla proje bilgisi içerebilir. GPU örneğiyle ODI kabulü ilerler. SKY'ya özgü içerik doğrulaması için SKY export'u gerekir. Kullanıcı, sonraki kapsam çalışmalarından önce gerçek GPU akışını ve embedding'in hangi aşamada devreye girdiğini ekranda görmek istedi.

Kullanıcı tarama başlatıldığı anda derleme adımlarını aynı ekrandan izlemek istiyor. Yönetim kayıtlarında şimdilik tablo görünümü kullanılır. Model Kullanımı, seçili işin kaydedilmiş model denemelerini ve boş kaydın nedenini gösterir.

Proje seçimi yalnız üst çubukta yapılır. Kaynaklar ve derleme işleri seçili projeye bağlıdır. Kaynak eklerken kullanıcı türü ve dosyayı veya Bitbucket bağlantısı ile depoyu seçer. Cortex kaynak anahtarını ve bileşeni oluşturur. Kayıtlar dosya ve depo adlarıyla gösterilir.

## Git Kaynak Dalları

Cortex kaynak derlemelerinde referans dal depo bazında master’dır. GPU backend, frontend, Partner ve DB kaynakları ilgili depolardan alınır. Ayrı dosya girdisi olarak ODI 11g Smart Export XML içerik özetiyle sabitlenir. Derleme ve karantina karşılaştırmaları, doğrulanmış origin/master commit’ine sabitlenir. Uzak erişim yoksa yerel origin/master kaydı, tazeliği doğrulanmamış yerel kanıt olarak kullanılır. Karantinada kalan dosyanın master karşılığı aynı güvenlik filtresinden geçer. Master’da bulunmayan dosya, temizlenmiş dosya olarak sayılmaz. Uygulamanın etkin sürümüyle eşleşen yayın makbuzu ayrıca doğrulanır.

## GPU Kovan Tam Yayın Kapsamı

Kullanıcı tam yayın kapsamıyla ilerlemeyi seçti. Backend, frontend, Partner backend, Partner UI, DB ve ODI 11g zorunludur. Git DDL için master referansı ve DEV metadata için ayrı ortam kanıtı geçerlidir. Yayıma hazır olma durumu zorunlu kaynak kapsamı, karantina, dağıtım ve yayın doğrulamasından gelen sonuçlara dayanır.

GPU bilgi paketi için kullanıcı mevcut uygulama kodunun, Oracle DDL girdisinin ve ODI 11g Smart Export'unun kullanılmasını istedi. Kaynaklar gpu-fusion master, gpu-db master ve sabitlenen 11g XML'dir. YAML, proxy ve ingress yapılandırmaları kaynak kapsamı dışındadır. Önceki teslim listesi ek dosya talebi olarak kullanılmaz. Koddan çözülemeyen bağlar kapsam bulgusu olarak kaydedilir.
