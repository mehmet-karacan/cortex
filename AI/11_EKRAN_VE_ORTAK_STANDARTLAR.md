# Ekran Tasarımı Ve Ortak Standartlar

## Cortex çalışma alanı ve mavi tasarım sistemi (V2)

Cortex yönetim uygulaması `ui/packages/cortex-ui` içindeki `@cortex/ui` 0.2.0 workspace'ini kullanır. Yerel girişten sonra Ana Sayfa başlatıcısı dört modülü ve yetkili projeleri sunar. İç ekranlarda aynı modüller kompakt navigasyonda, tek proje seçicisi ve komut merkezi üst çubukta yer alır. Başlatıcı ve iç ekranların navigasyonu aynı modül kaydından gelir. Giriş ekranı yerel oturumun sunumudur; mevcut sunucu yetkileri uygulanır.

Etkin marka profili `cortex`, token kaynağı `src/tokens.mjs`. Türkçe varsayılan, İngilizce isteğe bağlıdır. Ortak sözlük kütüphanede, ürün sözlüğü `ui/src/i18n/messages.ts` içinde kararlı anahtarlarla yönetilir. Semantic, DataGrid ve GraphCanvas mevcut ürün davranışlarını sürdürür. Kurulum ve derleme depo kökünden `npm --prefix ui ci` ve `npm --prefix ui run build` komutlarıyla yapılır. [V2 görev kaydı](AKTIF_GOREV_CORTEX_UI_V2.md) · [Önceki UI görevi](AKTIF_GOREV_CORTEX_UI.md).

## 18.12.2026 yerel kullanım kararı

Menüde Genel Bakış, Kaynaklar, Taramalar ve Ayarlar bulunur. Arama, ilişkiler ve kanıtlar Genel Bakış'ın sağ panelinde açılır. Taramalar'da Tarama Geçmişi ve Model Kullanımı, Ayarlar'da LiteLLM ve Uzman Ajanlar sekmeleri yer alır. Aşağıdaki önceki ekran tasarımları tarihsel kayıttır. Semantic eşlik, audit alanları ve ortak bileşen standartları geçerlidir. [Aktif görev](AKTIF_GOREV.md)

## Aşama 03B ekran davranışı

Bilgi Hazırlığı yapısal ayrıştırma, AI kapsamı, inceleme kapsamı ve embedding için ayrı pay ve payda gösterir. Paket kapsamı yetkiyle hesaplanır. Uygulanmayan ve paydası bilinmeyen adımlar ayrı etiketlenir. Mimari harita mevcut seçimi koruyarak geniş pencerede açılır. Seçilen kenardan Bilgi Keşfi'ne geçildiğinde başlangıç nesnesi, görünür ilişki ve kaynak kanıtı aynı paket bağlamında açılır.

Derleme akışı kalıcı aşama geçişlerini, sonuç görünümü seçilen işin paket dağılımını gösterir. Model kullanımı ayrı sekmededir. Bilgi Keşfi nesne ve ilişki kanıtlarını kendi bağlamlarında açar. Kanıt penceresinde aynı anda bir kod parçası gösterilir. Listelenen ilişki sayıları gösterilen alt kümeyi ifade eder.

## Aşama 03 ekran sözleşmesi

Ana menü sırası Genel Bakış, Kaynaklar, Derlemeler, Bilgi Keşfi ve Ayarlar. Model Kullanımı ve Bilgi Paketleri Derlemeler içinden açılır. Tek proje seçici üst çubuktadır. Proje oluşturma ve düzenleme aksiyonları sunucunun proje yönetim yetkisi verdiği kullanıcıya gösterilir. Seçim değiştiğinde proje kapsamındaki ekranlar ve derleme bağlantıları yeniden kurulur. Önceki ekran planı tarihsel tasarım kaydıdır.

Genel Bakış, yetkili paket kapsamını dört kartla, proje ilişkilerini yönlü grafikle ve teknolojileri dosya birimli halka grafikle gösterir. Kaynakların güncellik gözlemleri paket tarihinden ayrı sunulur. Derlemelerde SSE, ekrandaki durum ve geçmiş kaydını aynı iş kimliğine bağlar. Son durum başarı kaydıyla kesinleşir. Olaylar ve geçmiş bütçe kayıtları açılır teşhis alanlarında kalır. Bilgi Keşfi arama sonuçlarını seçili nesnenin grafiği ve yetkili kanıtlarıyla yan yana gösterir. Açık ve koyu temada aynı semantic ikon, etiket ve durum rolleri kullanılır.

## 1. Tasarımın Durumu

Cortex yönetim arayüzü, proje kaynaklarını tanımlama, bilgi derleme işini izleme, model kullanımını inceleme ve doğrulanmış bilgi paketini onaylama işlerini aynı ekran düzeninde toplar. Bu belge uygulanacak tasarımı tanımlar. Yanındaki `ekran-taslagi.html`, ekranların bilgi sırasını ve etkileşimlerini gösteren bağımsız bir prototiptir. React uygulaması, üretim API’si, kalıcı iş yürütücüsü veya gerçek bilgi paketi olarak sunulmaz.

Yönetim arayüzünde GPU ve SKY ayrı projelerdir. Partner, GPU alt bileşenidir. Çalışma hizmetinin proje kapsamı sabittir; hizmet yalnız o projenin etkin `current/manifest.json` ve `current/knowledge.sqlite` çiftini kullanır. Yönetim ekranındaki proje seçicisi, tek bir çalışma hizmetini projeler arasında dolaştırmaz. Canlı iş verisi sorgulama, veritabanına bağlanma ve SQL çalıştırma arayüz kapsamına alınmaz.

Kaynaklardan doğrulanmış kurallar aşağıda **mevcut kural**, Cortex için tamamlanan kararlar **ürün kararı**, henüz gerçek uygulamada yapılmayan ölçümler **kabul hedefi** olarak ayrılmıştır. Kaynak ürünlerin geçmiş test sonuçları bu taslağın sonucu değildir.

## 2. Kullanılan Gerçek Kaynaklar

| Kanıt | Sağlanan Arşiv | Arşiv İçindeki Kaynak | Bu Tasarıma Etkisi |
| --- | --- | --- | --- |
| UI-K1 | `sky-data-integrator-master@bb4b214540a.zip` | `docs/UI_REFERANS_EKRANI_STANDARTLARI.md` | Sayfa sırası, ortak filtre yüzeyi, kart/liste/tablo alan eşitliği, ikon ve renk rolleri, dört ayrı audit alanı, yalnız Görüntüle ile açılan merkezi modal, yükleniyor/boş/hata davranışı |
| UI-K2 | Aynı arşiv | `frontend/src/core/ui/DataGrid.tsx` | Gerçek bileşen React ve TypeScript kullanır; `antd` Table/Grid, `lucide-react` Eye, ortak RecordCard/ViewToggle/RecordFieldIcon/audit bileşenlerine bağlıdır |
| UI-K3 | Aynı arşiv | `frontend/src/core/ui/FilterSection.tsx` | Açılıp kapanan ortak filtre alanı, genişliğe göre ilk durum, `aria-expanded` ve `aria-controls` ilişkisi |
| UI-K4 | `gpu-schema-compare-master@745b6d5f883(1).zip` | `docs/ARAYUZ_STANDARTLARI.md` | Ana metin 16 px, kontrol 14 px ve yardımcı metin 13 px ürün tercihleri; hedef ile ölçülen uygunluğun ayrılması; görünür odak, klavye ve taşma hedefleri |
| UI-K5 | `katalog-mcp-kaynak.zip` | `katalog-mcp/src/web/styles.css` | Open Sans, beyaz/açık gri yüzeyler, dar sol menü, İnnova kırmızı vurgusu ve semantik durum renkleri |
| UI-K6 | Aynı arşiv | `katalog-mcp/src/web/index.html` ve `katalog-mcp/src/web/branding/` | Sağlanan logo, yerel SVG ikon sprite’ı, Open Sans Latin/Latin Extended fontları ve OFL lisans metni |
| UI-K7 | `gpu-ai-skills-master@b5a0ea48757(1).zip` | `docs/COMMON_AGENT_INSTRUCTIONS.md` | Ortak yazım kaynağına yönlendirme; mevcut proje kurallarının korunması; istemci kapasitesi ile ortak yönergenin ayrılması |
| UI-K8 | Aynı arşiv | `docs/DOCUMENT_WRITING_STANDARD.md` | Sade ve mesleki Türkçe, kanıt ile iddia bağı, gerçekleşmiş sonuç ve tasarımın ayrılması, bilinmeyeni sıfır/başarı saymama |

Tam arşiv üye adları, açılmış göreli yollar ve kaynak dosyalarının SHA-256 değerleri `../dogrulama/ekran-kaynak-kanitlari.json` dosyasında kayıtlıdır. Arşivdeki dosya adı/kimliği ile kaynağın içeriği birlikte kullanılır; yalnız daha yeni görünen bir dosya adına göre öncelik verilmez.

`gpu-ai-skills` içinde bulunan `references/ortak-yazim-ve-kanit.md` dosyaları, `docs/DOCUMENT_WRITING_STANDARD.md` kaynağından üretilen kopyalardır. Bu hazırlık paketi, ortak skill deposunu değiştirmez veya bağımsız bir skill kopyası üretmez. Proje için gerekli kurallar bu belge ve diğer AI belgelerinde uygulanabilir kararlar halinde yazılır.

UI-K4, Türk Telekom’un zorunlu iç standart listesinin kaynak depoda sağlanmadığını açıkça belirtir. Bu nedenle bu çalışma, sağlanan uygulama ailesinin ortak ekran sözleşmesine dayanır. Resmî Türk Telekom, WCAG veya TM Forum sertifikasyonu iddia etmez.

## 3. Ortak Bileşen Ve Görsel Sistem

### 3.0 Birincil Görsel Kabul Kriteri: İkon, Metin Ve Renk

Kullanıcının son açıklamasına göre asıl ortak tasarım hedefi, her anlamın ikon, metin ve renk açısından ekranlar boyunca aynı şekilde temsil edilmesidir. Sorgula/Enter, filtre ve sıralama normal işlevlerdir; tasarımın ayırt edici kabul kriteri değildir. Var olan işlevleri kaldırmadan görsel tutarlılığa öncelik verilir.

AKIŞ referansındaki global semantic nesne sistemi aynen temel alınır:

| Anlam | İkon ailesi | Ortak renk rolü |
|---|---|---|
| Tablo / ana kayıt | Table2 | info / mavi |
| Kolon | Columns3, Type | teal / turkuaz |
| Kısıt | KeyRound, ShieldCheck | warning / amber |
| İndeks | ListTree | violet / mor |
| İlişki | Share2 | pink / pembe |
| Sequence | ListOrdered | success / yeşil |
| Açıklama | FileText | secondary / soft gri-mavi |
| Bilgi / ölçüm | Hash, Ruler, RefreshCw | info / mavi |
| Doğrulandı / başarılı | Check, BadgeCheck | success / yeşil |
| Uyarı | CircleAlert, ShieldCheck | warning / amber |
| Silme / tehlike | Trash2, ShieldAlert | danger / kırmızı |
| Görüntüle | Eye | info / mavi |
| Düzenle | Pencil | info veya warning; aynı aksiyon için sabit seçim |
| Bilinmeyen / pasif | X veya nötr ikon | neutral / gri |
| Oluşturan | UserPlus | success / yeşil |
| Oluşturulma Zamanı | CalendarPlus | info / mavi |
| Güncelleyen | UserRoundPen | violet / mor veya referanstaki nötr rol |
| Güncellenme Zamanı | Clock3 | warning / amber |

Ortak global tokenlar (`--color-info`, `--color-teal`, `--color-warning`, `--color-violet`, `--color-pink`, `--color-success`, `--color-danger`, secondary/neutral) ve merkezi semantic ikon haritası kullanılır. Sayfa özelinde yeni hex, aynı anlama farklı ikon veya metin, ya da ikinci bir tema sistemi oluşturulmaz. Yeni ürün nesneleri (proje, model, kaynak, derleme, paket vb.) ortak haritada bir kez tanımlanır. Kolon başlıkları dahil tüm kullanıcı alanları ortak `RecordFieldIcon`/semantic label bileşeninden beslenir; aynı alanın ikon, metin ve renk rolü kart/liste/tablo/detayda değişmez. Renk büyük yüzeye değil, anlamlı küçük vurguya uygulanır. Açık ve koyu temada rol sabit, yalnız kontrast tonu değişebilir. Simgeler metni ikame etmez, yinelenmez. Ortak harita ve token kullanımı dört ana ekran ve ilgili ayrıntılarda gerçek tarayıcıda doğrulanır; HTML taslak yerleşim referansı olarak korunur.

### 3.1 Uygulama Bileşenleri

**Ürün kararı:** Yönetim uygulaması React ve TypeScript ile, AKIŞ ortak tablo sözleşmesini temel alan Ant Design bileşenleri ve `lucide-react` ikonlarıyla hazırlanacaktır. UI-K2’deki `DataGrid` gerçek uygulama dayanağıdır. `gpu-schema-compare` tarafındaki farklı React/shadcn/TanStack çizgisiyle aynı ekranda ikinci bir tablo sistemi oluşturulmaz.

UI-K2 tek başına taşınabilir bir dosya değildir. Ortak kayıt yüzeyi; `RecordCard`, `ViewToggle`, `RecordFieldIcon`, `useRecordAudit`, `recordAuditPresentation`, `ExportMenu`, tema stilleri ve i18n bağımlılıklarıyla birlikte değerlendirilmelidir. Uygulama sırasında lisans ve bağımlılıklar korunarak küçük bir ortak arayüz çekirdeği ayrılacaktır. Hazırlık aşamasında kaynak depodan üretim kodu taşınmadı.

| Ortak Bileşen | Sorumluluk |
| --- | --- |
| `PageHeader` | Üst bağlam, tek başlık, anlamlı ikon, kısa açıklama, birincil eylem |
| `FilterSection` ve `QueryFilter` | Açılıp kapanan filtre alanı, yazılan/uygulanan filtre ayrımı, Enter ile sorgu |
| `SummaryStrip` | Kapsamı belirtilen sayaçlar; bilinmeyen değerlerin korunması |
| `DataGrid` ve `ViewToggle` | Tek kolon sözleşmesinden tablo/liste/kart sunumu |
| `RecordAuditFields` | Gerçek kayıttan gelen dört audit alanı |
| `RecordActionButton` | Görüntüle ve Düzenle anlamlarının ayrı tutulması |
| `RecordDetailDialog` ve `Dialog` | Merkezi detay penceresi, odak yönetimi, Escape ile kapatma |
| `AsyncState` | Yükleniyor, hata, boş liste ve boş arama sonucu |
| Ortak durum etiketi ve sayı sunumu | Metin + ikon + renk; `null`, sıfır ve eksik tahmin ayrımı |

Son satırdaki sayı/durum sunumu, Cortex’ın ürün kararıdır. Ortak çekirdekte tanımlanır; her ekran kendi para, token veya boş değer kuralını üretmez.

### 3.2 Görsel Kararlar

Mevcut kaynakların farklı ürün fontları vardır. UI-K5 ve UI-K6’da kullanılan **Open Sans ve sağlanan İnnova logosu**, bu ürünün görsel referansı olarak seçilmiştir. Logo yeniden çizilmez, rengi veya oranı değiştirilmez. Koyu temada aynı logo beyaz bir zemin üzerinde korunur.

| Öğe | Karar | Dayanak |
| --- | --- | --- |
| Ana zemin | Açık gri `#F6F7F9` | UI-K5 |
| İçerik yüzeyi | Beyaz; ince gri sınır | UI-K5 |
| Marka vurgusu | İnnova kırmızısı `#ED3340` | UI-K5 |
| Birincil düğme | Koyu kırmızı `#A51D2B`; okunabilir açık yazı | UI-K5 |
| Bilgi | Mavi `#195683` ailesi | UI-K5; UI-K1 semantik rolü |
| Kaynak/bağlantı | Koyu turkuaz `#205C5A` ailesi | UI-K5 |
| Doğrulanmış/başarılı | Yeşil | UI-K1 ve UI-K5 |
| Uyarı/onay bekliyor | Amber | UI-K1 ve UI-K5 |
| Hata/tehlike | Kırmızı | UI-K1 ve UI-K5 |
| Bilinmeyen/pasif | Nötr gri | UI-K1 |
| Sol menü | 224 px; kompakt ve açık yüzey | UI-K5 düzeninin ürün uyarlaması |
| Yazı boyutu | Ana metin 16 px; kontroller ve tablo 14 px; yardımcı metin en az 13 px | UI-K4 |
| Köşe/boşluk | 6–9 px köşe; 8/12/16/24 px çevresinde ortak boşluk ölçeği | Ürün kararı |

Büyük alanlar durum rengine boyanmaz. Renk küçük ikon, etiket, sınır veya kart üst çizgisinde kullanılır. Aynı nesnenin renk ailesi sayfa, tablo, kart ve modal arasında korunur. Renk tek başına anlam taşımaz.

Kaynaklarda daha küçük yazı kullanan yerler bulunması, yeni üründe okunabilirliği düşürme gerekçesi değildir. UI-K4’teki 16/14/13 px tercihleri bu ürün için esas alınır; bu değerlerin WCAG tarafından bütün yazılar için zorunlu kılındığı söylenmez.

### 3.3 İkonlar

| Anlam | Üretim İçin İkon Karşılığı | Kullanım |
| --- | --- | --- |
| Genel bakış | `LayoutDashboard` | Sayfa ve menü |
| Proje/kaynak | `FolderGit2`, `Folder` | Kaynak kimliği |
| Dal/commit | `GitBranch`, `GitCommitHorizontal` | Sürüm bağlamı |
| Derleme/akış | `Workflow` | İş ve aşama |
| Model/embedding | `Network` | Model kullanım alanı |
| Bilgi paketi | `Package` | Paket ve current |
| Bilgi/kanıt | `FileText`, `BookOpenText` | Kaynak kanıtı |
| Arama/filtre | `Search`, `ListFilter` | Sorgu |
| Görüntüle/düzenle | `Eye`, `Pencil` | Ayrı eylemler |
| Doğrulandı/uyarı/hata | `CheckCircle2`, `CircleAlert`, `CircleX` | Metinle birlikte durum |
| Kullanıcı/zaman | `User`, `Calendar` | Audit alanları |

Bu eşleştirme Cortex için hazırlanmıştır. İkonlar tek paket ve ortak harita üzerinden çağrılır. Emoji, karışık ikon aileleri ve anlam taşımayan süs ikonları kullanılmaz. Metnin yanındaki SVG `aria-hidden` olur; yalnız ikon taşıyan eylemin erişilebilir adı bulunur.

Bağımsız HTML, UI-K6’nın SVG sprite’ını kullanır. Eksik altı simge aynı 24×24 çizgi sisteminde eklendi. Bu ekler resmî Lucide varlığı gibi etiketlenmez. Prototipteki sprite, üretim için seçilen `lucide-react` bağımlılığının kurulmuş olduğu anlamına gelmez.

## 4. Ortak Dil Ve Yazım

UI-K8’e göre açıklama, kullanıcının yapacağı işe hizmet eder. Başlıklar “bu bölümde gösterilecekler” gibi dolgu metni yerine gerçek işlemi adlandırır. Kaynak incelemesi, uygulama kararı, test sonucu ve canlı gözlem birbirinin yerine yazılmaz.

| Kullanılacak Terim | Anlam |
| --- | --- |
| Proje | GPU veya SKY yönetim sınırı |
| Alt bileşen | Partner gibi aynı proje kapsamındaki ürün parçası |
| Kaynak | Belirli depodan/sürümden alınan kod veya tanım kümesi |
| Kaynak görüntüsü | Dalın belirli commit kimliğine sabitlenmiş hali |
| Derleme işi | Kaynaktan doğrulanabilir bilgi paketi üreten kalıcı iş |
| Aşama | Derleme işindeki belirli işlem bölümü |
| Çağrı denemesi | Başarılı/başarısız/retry dahil tek sağlayıcı çağrısı |
| Bilgi nesnesi | Ekran, API, kod simgesi, veri tanımı veya kanıtlı ilişki |
| Bilgi paketi | Birlikte doğrulanan manifest ve bilgi veritabanı |
| Etkin paket | Çalışma hizmetinin `current` altında kullandığı paket |
| Aday paket | Doğrulama/onay/etkinleştirme sürecindeki paket |
| Dal önizlemesi | Belirli dalı inceleme amacıyla üretilen ayrı paket |
| Kaynakla doğrulandı | Belirli kaynak aralığı ve sürümle desteklenen bilgi |
| Çıkarım | Kaynağa dayanan fakat kesin davranış sayılmayan yorum |
| Bildirilmedi | Kaynak/sağlayıcı ilgili değeri vermedi |
| Hesaplanamadı | Maliyet hesabı için gerekli kullanım veya tarife eksik |

UI ve AI klasörünün anlatımı Türkçedir. `AGENTS.md`, `AKTIF_GOREV.md`, `manifest.json`, `knowledge.sqlite`, `input_tokens`, `token_ref` gibi dosya, alan ve teknik kimlikler değişmez. Kod, JSON, URL, SQL ve hash değerlerinin sözdizimi yerelleştirilmez.

Kurumsal skill adları da korunur: `jira-kayit`, `confluence-teknik-calisma`, `teknik-tasarim-dokumani`, `tt-gereksinim-tanimlama-dokumani`, `tt-operasyona-devir-dokumani`, `tt-test-durum-dokumani`, `tt-test-kapanis-raporu`, `artifact-template-innova-kurumsal-sunum`. Bu depoda **TDD, Test Durum Dokümanı** anlamındadır; Teknik Tasarım Dokümanı ayrı adıyla anılır. Ekran taslağı bu skill’lerin belgelerini üretmez.

Bilginin yokluğu “başarılı”, “etkisiz”, “kesinti yok” veya `0` olarak sunulmaz. Sayısal sıfır yalnız gerçekten bildirilen sıfırdır. Boş listede “Henüz Kayıt Yok”, filtre sonucunda “Eşleşen Kayıt Bulunamadı”, alınamayan veride “Kayıtlar Alınamadı” kullanılır. Hata mesajı kısa neden, etki ve yapılabilir bir sonraki eylemi belirtir; token, parola, bağlantı dizesi veya ham sağlayıcı yanıtını açığa çıkarmaz.

## 5. Ekran Haritası Ve Proje Bağlamı

| Ekran | Kullanıcının Tamamladığı İş | Ana Eylem | Görünür Sınır |
| --- | --- | --- | --- |
| Genel Bakış | Paket kapsamını ve mimari ilişkileri anlama | Bileşenden Bilgi Keşfine geçme | Aday/etkin durumu, yetkili sayılar ve doğrulama durumu |
| Kaynaklar | Kaynak tanımını ve dal politikasını yönetme | Kaynak ekle veya düzenle | Kaynak türü, dal ve son güncelleme |
| Derlemeler | Canlı akışı, model kullanımını ve paketleri inceleme | Derle, akışı izle veya paketi aç | Model ve paket görünümleri bu ekranın sekmeleridir |
| Bilgi Keşfi | Nesne, ilişkileri ve kaynak kanıtını inceleme | Filtrele ve nesneyi aç | Yalnız güncel aday veya etkin paket |

Ayarlar üst bardan açılır. Küresel proje seçici tek proje bağlamını belirler. Aşağıdaki eski prototip alt bölümleri tarihsel ekran referansıdır ve dört ekranın uygulama navigasyonunu belirlemez.

Proje seçici yönetim kabuğunda görünür kalır. Seçim değiştiğinde kaynak, iş, paket, çağrı kaydı, filtre ve seçili detay aynı proje sınırıyla yenilenir. Önceki projeden geç gelen yanıt yeni görünümü değiştiremez. Ürün API’sinde de aynı proje denetimi bulunmalıdır; yalnız arayüzde gizleme erişim kontrolü sayılmaz.

Çalışma hizmetinin uç noktası, bir proje manifestine bağlıdır. GPU paketine bağlı çalışma hizmeti SKY kaydını sorgulayamaz. Genel bakıştaki paket kartı, hangi projenin hangi paketinin etkin olduğunu açıkça gösterir. Bir sağlayıcı erişim hatasından current paketinin başarısız olduğu sonucu çıkarılmaz.

## 6. Ortak Sayfa Ve Tablo Sözleşmesi

### 6.1 Sayfa Sırası

Katalog/kayıt ekranlarında UI-K1’in sırası korunur:

1. `PageHeader`: proje bağlamı, ikon + başlık, tek cümle açıklama, ana eylem.
2. `FilterSection`: aynı yüzeyde gruplanmış arama ve filtreler.
3. `SummaryStrip`: kapsamı belli sayaçlar.
4. Adlandırılmış `DataGrid`: koleksiyon başlığı, görünüm seçimi, kayıtlar ve sayfalama.
5. Yalnız Görüntüle eylemiyle açılan `RecordDetailDialog`.

Kayıt listesi bulunmayan genel bakış veya ayarlar bölümünde gereksiz boş filtre/kayıt yüzeyi oluşturulmaz. Derleme ekranındaki seçili iş ilerlemesi, genel kayıt yüzeyinden ayrı ve aynı bileşenlerle gösterilir.

### 6.2 Kolon Ve Kayıt Düzeni

**Mevcut kural:** Kimlik solda; ardından açıklama, ana içerik, sayaç/durum, teknik bağlı bilgi, audit ve en sağda eylem yer alır. Kart/liste/tablo aynı alan sırasını ve bilgiyi korur. Satırın gövdesine tıklama detay açmaz. Seçim eylemi ile görüntüleme eylemi birbirine karışmaz.

| Alan Türü | Sunum |
| --- | --- |
| Ad/kimlik | Sola hizalı; gerektiğinde kontrollü satır kırılması |
| Açıklama | Sola hizalı; en fazla birkaç satır özet, tam metin ayrıntıda |
| Sayı/token/süre | Sağa hizalı; tabular numerals; birimi kolon başlığında |
| Maliyet | Sağa hizalı; para birimi ve tahmin niteliği açık |
| Teknik kimlik/commit/dosya | Monospace; özgün değer korunur |
| Durum | Ortak metin + semantik ikon + renk |
| Aksiyon | En sağda; Görüntüle, Düzenle ve tehlikeli eylemler ayrı |

Her kolon başlığında anlamlı ikon ve metin bulunur. Başlık ve veri hücresi aynı hizada olur. Tablo kendi yüzeyinde yatay kaydırılır; tüm sayfa taşmaz. Kaydırılabilir bölgenin adı ve klavye odağı vardır. Prototipte sabit kolon başlığı vardır. Çok geniş tablolarda kimlik/eylem sabitlemesi, uygulamada dar ekran ölçümüyle birlikte değerlendirilecek bir kabul hedefidir.

### 6.3 Filtreleme, Sıralama Ve Sayfalama

UI-K1’de sorgu yazıldıkça uygulanmaz; Sorgula veya Enter gerekir. Temizle, hem yazılan hem uygulanmış filtreleri temizler. Etiket kontrolün üstündedir. Dar ekranda alanlar tek kolona iner.

**Ürün kararı:** Genel arama, durum filtresi ve açılabilir kolon filtreleri tek sorgu sözleşmesine bağlanır. Kolon filtresinin uygulanması da Sorgula/Uygula/Enter ile yapılır. Aktif filtre görünürdür. Filtre veya sıralama değiştiğinde sayfa ilk sayfaya döner. Proje değişikliği eski seçim/yanıtı geçersiz kılar.

**Ürün kararı:** Gerçek uygulamada filtreleme ve sıralama sunucuda, sayfalama öncesinde uygulanır. Sıralama aynı değerlerde sabit kayıt kimliğiyle kararlı hale gelir. `null` sayılar sıfır kabul edilmez ve bilinen sayıların ardından sıralanır. Kolonlar tiplerine göre sıralanır; sayılar metin olarak karşılaştırılmaz.

Üretim için başlangıç sayfa boyutu 25, seçimler 25/50/100 ve sunucuda üst sınır 100 önerilir. Büyük veri kümeleri için toplam sayı hesaplanamıyorsa “Toplam Bildirilmedi” ve devam işareti kullanılmalıdır; istemcinin elindeki satır sayısı toplam gibi gösterilmez. Prototip, az sayıda sentetik kaydı göstermek için 5/10/25 seçeneklerini kullanır.

UI-K2’de mevcut Ant Design Table çağrısı `pagination={false}` ile kurulmuştur. Dolayısıyla bu belgedeki kolon filtreleri, sayfalama ve yoğunluk seçimi **kaynakta zaten uygulanmış ortak özellikler diye sunulmaz**. Bunlar Cortex için tamamlanan ürün kararlarıdır. UI-K1’in ortak kayıt yapısı içinde uygulanacaktır.

Normal/kompakt yoğunluk yalnız hücre boşluklarını değiştirir; yazı boyutu ve dokunma hedefleri okunamaz hale getirilmez. Görünüm ve yoğunluk tercihi sır içermez. Sunucunun gerçek kayıt/sayı değerlerini değiştirmez.

### 6.4 Audit Alanları

| Görünür Sıra | Türkçe Etiket | Yönetim Veri Alanı |
| --- | --- | --- |
| 1 | Oluşturan | `created_by` |
| 2 | Oluşturulma Zamanı | `created_at` |
| 3 | Güncelleyen | `updated_by` |
| 4 | Güncellenme Zamanı | `updated_at` |

Bu dört alan tek serbest metne veya tek “Kayıt Bilgileri” kolonuna birleştirilmez. Yönetim kayıtlarında ilgili audit verisinden alınır. UUID4 yönetim kimliği görünür adın yerine zorla geçirilmez; ayrıntıda erişilebilir olur.

Türetilmiş bilgi nesnesine sahte kullanıcı/tarih eklenmez. Değiştirilemez çağrı denemesi ve kanıt kayıtlarında anlamlı olay zamanı, çağrı/iş kimliği ve kaynak sürümü gösterilir; olmayan `updated_by` bilgisi uydurulmaz. Bilgi nesnelerinin deterministik SHA-256 kimliği ve FTS iç satır kimliği kullanıcı adı gibi sunulmaz. Bu ayrım UI-K1’in sahte audit üretmeme kuralıyla uyumludur.

## 7. Ekranların Ayrıntılı Tasarımı

### 7.1 Projeler Ve Kaynaklar

Kaynak formu; proje, kaynak adı/türü, bileşen, Git adresi, dal seçme politikası ve kimlik bilgisi referansını içerir. Varsayılan dal seçeneği Git sunucusunun bildirdiği dala dayanır. `main` veya `master` ürün genelinde sabit varsayılmaz. Örnekte görünen `main`, açıkça etiketlenmiş sentetik değerdir.

Kaynağın istenen dalı ile derlemede çözülmüş dal/commit birbirinden ayrılır. İş başlatılırken seçilen kaynak görüntüsü sabitlenir. Depo sonradan değişirse çalışan iş başka commit’e sessizce geçmez. Kaynak ayrıntısı, repo kimliği, kaynak türü, dal politikası, çözülmüş commit, çözümleme zamanı ve maskeli durum bilgisini gösterir.

Form, token/parola değerini geri göstermez. `token_ref` veya aynı işlevdeki yönetilen secret kimliği kullanılır. Depo URL’sinde kullanıcı/parola veya token query parametresi kabul edilmez. Kaynak bağlantı kontrolü ileride uygulandığında kayıtlı iş/denetim olayına bağlanacaktır. Prototip adresleri `example.invalid`, referansları `secret://demo/...` biçimindedir; bağlantı denemesi yapılmaz.

Partner kaydı GPU altında bileşen alanıyla gösterilir. SKY seçildiğinde GPU kaynakları kaybolur ve SKY’nın kendi kayıtları gelir. Oracle için Kaynak Ekle ekranı canlı metadata, DDL Snapshot deposu ve dosya/arşiv edinimini sunar. Canlı metadata için proje profili, bağlantı testi, izinli şemalar ve isteğe bağlı nesne kapsamı gösterilir. Satır verisi gösterilmez. Bağlantı ayrıntıları yetkili profil dialog'unda kalır. ODI kaynağı XML dışa aktarımını temsil eder.

### 7.2 Derleme İşleri

İş listesi en az iş kimliği, kısa amaç, kaynak kapsamı, dal/commit referansı, geçerli aşama, durum, iş birimleri, süre ve son kayıt zamanını gösterir. Ayrıntıda son olaylar, checkpoint, deneme kimliği, hata kodu ve yeniden denemenin kapsamı bulunur.

| Aşama | Kısa Kullanıcı Mesajı | İlerleme Ölçütü |
| --- | --- | --- |
| Kaynak Görüntüsü | Dal ve commit kimliği kaydediliyor. | Çözümlenen kaynak / toplam kaynak |
| Envanter Ve Ayrıştırma | Dosya ve nesne sınırları belirleniyor. | İşlenen dosya / bilinen dosya |
| İlişki Haritası | Kod, ekran ve veri tanımları ilişkilendiriliyor. | İşlenen ilişki birimi; toplam yoksa belirsiz |
| Model Özeti | Kaynağa bağlı bilgi özeti hazırlanıyor. | Tamamlanan görev / planlanan görev |
| Embedding Ve İndeks | Arama indeksleri hazırlanıyor. | İndekslenen parça / planlanan parça |
| Kalite Ve Bütünlük | Kaynak imzaları ve kapsam denetleniyor. | Tamamlanan kontrol / toplam kontrol |
| Paketleme | Manifest ve bilgi dosyası eşleniyor. | Belirli adım; gerekirse belirsiz ilerleme |
| Onaya Hazırlık | Aday paket incelemeye hazırlanıyor. | Kapı sonuçları ve aday kaydı |

Bir aşamanın yüzde değeri tüm derlemenin yüzdesi gibi gösterilmez. Aşamaların süreleri eşit varsayılmaz. Toplam iş birimi bilinmiyorsa belirsiz ilerleme ve son olay gösterilir; uydurma tahmini bitiş süresi verilmez. Kısa mesaj, işin teknik günlüğünün yerine geçmez.

Gerçek uygulamada iş durumu, kalıcı iş ve olay kayıtlarından okunacaktır. Sekme kapansa bile iş yürütücüsü/lease/checkpoint kuralları işlemeye devam eder. Ekran tekrar açıldığında son kayıt okunur. Polling veya olay akışındaki kesinti, işin başarısız olduğu anlamına gelmez. Son güncelleme zamanı ve gerekirse “Durum Güncellenemedi” etiketi gösterilir. Prototipte otomatik süre sayacı veya sahte canlı akış yoktur; ilerleme yalnız “Örneği İlerlet” ile değişir ve sayfa yenilenince sıfırlanır.

### 7.3 Model Kullanımı

Her sağlayıcı çağrısı **deneme düzeyinde** kaydedilir. Başarısızlık ve tekrar deneme önceki satırın üzerine yazılmaz. Sağlayıcı, model, iş/aşama, mantıksal istek kimliği, deneme kimliği, deneme sırası, başlangıç/bitiş veya süre, durum ve hata sınıfı görünür olur.

| Ölçüm | UI Davranışı |
| --- | --- |
| Girdi tokenı | Sağlayıcının normalleştirilmiş toplamı; `null` ise Bildirilmedi |
| Çıktı tokenı | Sağlayıcının normalleştirilmiş toplamı; `null` ise Bildirilmedi |
| Önbellek tokenı | Ayrı kolon; girdiye dahil olup olmadığı adaptör bilgisiyle açıklanır |
| Reasoning tokenı | Ayrı kolon; çıktıya dahil olup olmadığı adaptör bilgisiyle açıklanır |
| Toplam token | Alanların anlamı doğrulanmışsa hesaplanır; alt kümeler tekrar eklenmez |
| Süre | Açık birim; zaman aşımı da kendi denemesinde kalır |
| Maliyet | Kullanım ve fiyat görüntüsü tam ise tahmin; eksikse Hesaplanamadı |
| Tahmin kaynağı | Sağlayıcı/model, para birimi, tarife tarihi/sürümü, hesap yöntemi |
| Fatura sonucu | Varsa ayrı gerçek alan; tahmin otomatik fatura diye adlandırılmaz |

Prototipteki normalizasyon örneğinde önbellek girdinin, reasoning çıktının alt kümesidir. Bu bir evrensel sağlayıcı varsayımı değildir. Gerçek sağlayıcı adaptörü alanların kaynak anlamını ve içerme ilişkisini koruyacaktır. Ham yanıt denetim için saklanacaksa sır/kişisel veri ayıklama politikası uygulanmalı; UI ham yanıtı varsayılan olarak açmamalıdır.

Örnek hesapta milyon token başına girdi `2,00`, önbellek girdi `0,50`, çıktı `8,00 USD` kullanılır. Bunlar gerçek model fiyatları değildir. Girdi `12.400`, önbellek `8.000`, çıktı `3.200` olduğunda örnek tahmin:

`(12.400 − 8.000) × 2 / 1.000.000 + 8.000 × 0,50 / 1.000.000 + 3.200 × 8 / 1.000.000 = 0,0384 USD`

Reasoning `1.000`, bu sağlayıcı örneğinde çıktının alt kümesi olduğu için yeniden eklenmez. Başarısız çağrı kullanım bildirmişse bilinen kullanım/maliyeti korunur. Oran sınırı veya zaman aşımında kullanım bildirilmemesi ücretsiz olduğu anlamına gelmez. Özet, “Bilinen Maliyet + N Eksik Deneme” şeklindedir; eksik satırlar sıfırlanarak tam toplam sunulmaz.

Prototipte 7 çağrı denemesi vardır. Bilinen sentetik maliyet alt toplamı `0,1152 USD`, maliyeti hesaplanamayan deneme sayısı 2’dir. Bu sayılar ürün ölçümü değil, ekran kabul örneğidir.

### 7.4 Bilgi Paketleri

Paket tablosunda kimlik, kaynak görüntüsü, proje, dal kapsamı, nesne sayısı, bütünlük/kalite sonucu, onay durumu ve current ilişkisi ayrıdır. Varsayılan daldan üretilen aday, dal önizlemesi ve kullanımda olan paket aynı durum etiketi altında birleştirilmez.

Onay penceresi paket kimliğini, proje sınırını, kaynak commit’lerini ve kapı sonuçlarını birlikte gösterir. Onay, paketi kendiliğinden current yapmaz. Etkinleştirme penceresinde önceki paket, yeni paket ve proje yeniden gösterilir. Gerçek uygulamada onay ve etkinleştirme kaydı aynı doğrulanmış paket kimliğine bağlanmalıdır; incelemeden sonra değişen paket yeniden onay ister.

Dal önizlemesinde current etkinleştirme eylemi bulunmaz. Doğrulaması başarısız pakette onay/etkinleştirme kapalıdır ve nedeni görünürdür. Etkinleştirme, manifest ve bilgi dosyası birbirine uygunken atomik yapılır. İşlem yarıda kalırsa önceki geçerli current korunur. Geri dönüş de paket kimliği, gerekçe ve audit kaydıyla yapılan ayrı işlem olacaktır.

Prototipte bu süreç iki açık “Örnek” eylemiyle gösterilir. Gerçek paket yazılmaz, kopyalanmaz veya dağıtılmaz. Tek değişiklik sayfa belleğindeki etkin paket işaretidir.

### 7.5 Bilgi Kataloğu

Katalog, yalnız seçili projenin etkin current paketindeki nesne adı/türü, kısa açıklama, kaynak kanıtı ve kanıt durumunu gösterir. Geçmişi dahil etme, sürüm seçme veya kaldırılmış nesneyi açma seçeneği bulunmaz. Kaldırılan nesneler hiçbir arama, kart/liste/tablo görünümü veya ayrıntı çağrısında dönmez. Çıkarım veya inceleme bekleyen bilgi “Kaynakla Doğrulandı” etiketiyle sunulmaz.

Eski ekran senaryosu, güncellik davranışını somutlaştırır:

1. Önceki kaynak durumunda `Eski Başvuru Ekranı` adlı sentetik ekran vardır.
2. Etkin paketin kaynak görüntüsünde ekran kaldırılmıştır; katalog verisine alınmaz.
3. Ekranın adıyla yapılan arama bütün katalog görünümlerinde boş sonuç verir.
4. Yalnız yönetim tarafındaki paket ayrıntısının “Bu Pakette Kaldırılanlar” fark özeti ekran adını gösterebilir. Bu özet, bilgi nesnesini açan veya sorgulayan bir eylem sunmaz.
5. Çalışma hizmeti yalnız current bilgisini sorgular; historical retrieval arayüzü veya eski nesneye erişim yolu bulunmaz.

Embedding servisi erişilemiyorsa kullanılabilir kesin eşleşme ve FTS5 araması sürer. Sorgu embedding’i üretilemiyorsa anlamsal aramanın kullanılamadığı açıkça belirtilir. Prototipteki arama yerel JavaScript örnek kayıt filtresidir; gerçek SQLite/FTS5 veya embedding yürütmesi değildir. Kaynak yolu ve satır aralıkları da sentetik olarak etiketlenmiştir.

### 7.6 Ayarlar

Proje sınırı, dal politikası, etkin paket referansı, model profili, secret referansı ve tarife görüntüsü ayrı alanlardır. Görünüm/dil/yoğunluk tercihi, erişim veya yayın yetkisi gibi sunulmaz. Salt okunur çalışma hizmetinin ayar ekranına veritabanı bağlantı formu eklenmez.

Gerçek yapılandırma güncellemesi uygulandığında önce sürüm ve etki açıkça gösterilmelidir. Hangi ayarın yeni derlemeye, hangisinin sorguya etki ettiği belirtilir. Paket embedding modeli ile sorgu embedding modeli/boyutu uyumsuzsa sessizce farklı vektör alanı kullanılmaz. Bu teknik kontrolün sonucu kullanıcıya anlaşılır bir durum ve uygulanabilir eylemle yansıtılır.

## 8. Erişilebilirlik Ve Durum Davranışı

**Kabul hedefi:** Tüm menü ve eylemler klavyeyle kullanılabilir. Menü bağlantısı seçimi `aria-current="page"`, görünüm/tema düğmesi `aria-pressed`, açılır filtre `aria-expanded` ile ifade edilir. Sayfa dili `tr`, form alanları gerçek `label`, tablolar `th scope="col"`, sıralanan başlıklar `aria-sort` kullanır.

Detay penceresi merkezi `dialog` olarak açılır. Başlık ilişkilendirilir, arka yüzey etkileşime kapanır, Escape kapatır ve odak tetikleyiciye döner. Pencere içeriği uzun olduğunda kendi içinde kayar. Dar ekranda güvenli kenar boşluğu korunur. Bu davranışların gerçek tarayıcı ve yardımcı teknoloji doğrulaması henüz yapılmamıştır.

Durum bildirimleri `role="status"` ile kısa tutulur. Kritik hatanın metni tek başına anlaşılırdır. İlerleme anonsu her küçük iş biriminde ekran okuyucuyu doldurmaz; anlamlı aşama/olay değişiminde güncellenir. Gereksiz hareket kullanılmaz; azaltılmış hareket tercihi desteklenir.

Yükleniyor durumunda sahte kayıt veya uydurma sayaç gösterilmez. Hata durumunda tekrar deneme vardır. Boş listede ilk adım, filtre sonucunda filtre temizleme sunulur. Önceki doğrulanmış bilgi tutulacaksa son veri zamanı ve güncellenemedi durumu açık olmalıdır; eski veri yeni gözlem gibi gösterilmez.

Geniş, orta ve 390/320 px dar görünüm; yüzde 200 büyütme; açık/koyu tema; tablo/liste/kart; uzun Türkçe metin; uzun kimlik; klavye sırası; modal odağı ve kontrast gerçek tarayıcı kabul matrisidir. Taslakta gerekli CSS ve semantik işaretler vardır. Tam WCAG uygunluğu veya bu matrisin geçtiği iddia edilmez.

## 9. Etkileşimli Taslağın Kullanımı

`../ekran-taslagi.html` tek başına açılabilir. Logo, ikon, stil, JavaScript ve Open Sans fontları dosyaya gömülüdür. Ağ isteği, kimlik doğrulama, bağlantı testi, veritabanı işlemi, uzak model çağrısı veya gerçek paket yayını yapmaz. Durumlar tarayıcı belleğindedir ve sayfa yenilenince ilk örneğe döner.

| Denenecek İşlem | Beklenen Örnek Davranış |
| --- | --- |
| GPU/SKY seçimini değiştir | Proje kaynakları ve paket kimlikleri ayrılır; Partner yalnız GPU’da görünür |
| Kaynaklarda Partner yaz; henüz Sorgula’ya basma | Yazılan filtre sonuçları değiştirmez |
| Sorgula veya Enter kullan | Filtre uygulanır; Temizle ile tüm kaynaklar geri gelir |
| Tablo/Liste/Kart seç | Aynı kayıtlar ve alanlar farklı yerleşimde görünür |
| Kolonlar düğmesi | Kolon filtreleri açılır; Uygula ile kayıt kümesi filtrelenir |
| Başlıkla sırala; sayfa boyutu/sonraki sayfa seç | Sıralama ve sayfalama örnek kayıtlar üzerinde değişir |
| Model Kullanımı aç | 7 deneme, bilinmeyen tokenlar ve kısmi maliyet toplamı görünür |
| Model çağrısını Görüntüle | Sağlayıcı/model, tokenlar, fiyat görüntüsü ve örnek hesap açıklaması açılır |
| Dal paketini Görüntüle | Current etkinleştirme eylemi gösterilmez |
| Adaya Örnek Onay Ver | Onay değişir; current aynı kalır |
| Ayrı Örnek Etkinleştirme akışını tamamla | Yalnız örnek current işareti değişir |
| Bilgi Kataloğunda Eski Başvuru Ekranı adını ara | Tablo/liste/kart görünümlerinin tümünde boş sonuç; geçmiş/sürüm seçeneği yok |
| Etkin paketin ayrıntısını görüntüle | Eski ekran adı yalnız “Bu Pakette Kaldırılanlar” fark özetinde yer alır; katalog kaydını açma eylemi yok |
| Durum Örneği seçicisini değiştir | Normal/yükleniyor/boş/hata yüzeyleri gösterilir |
| Koyu Tema | Aynı semantik renk ve alan düzeni koyu yüzeyle sunulur |

HTML içindeki “Kalıcı iş kaydı”, “FTS5”, “current” gibi ifadeler tasarlanan ürün davranışını anlatır. Bunların prototipte gerçek sunucu uygulaması veya kalıcılık testi yapıldığı anlamına gelmediği ilgili ekranlarda belirtilir.

## 10. Yapılan Doğrulama Ve Sınırlar

| Kontrol | Gerçek Sonuç | Kanıt |
| --- | --- | --- |
| JavaScript sözdizimi | PASS | Node `--check`; ayrılan script sözdizimi geçerli |
| Durum ve HTML üretimi | 20 kontrol PASS | `../dogrulama/ekran-durum-kontrolu.json` |
| Yedi ekranın HTML yapısı | PASS | `../dogrulama/ekran-html-semantik-kontrolu.json` |
| Tek `h1`, tekrar eden id, etiketsiz form alanı, tablo başlık/hücre sayısı | Kontrol edilen normal ekran çıktılarında sorun bulunmadı | Aynı semantik kayıt |
| Harici ağ/script/font bağımlılığı | Kontrolde bulunmadı | Ağ çağrısı/API kalıbı ve gömülü varlık kontrolleri |
| Kaynak/varlık izi | 12 kaynak dosyasının yolu ve SHA-256 kaydedildi | `../dogrulama/ekran-kaynak-kanitlari.json` |
| Gerçek tarayıcı render’ı ve ekran görüntüsü | **NOT_RUN** | Yerel Chromium ikilisi yok; bağlı tarayıcı bağlamı yok; bulut file URL erişimi reddedildi |
| Gerçek DOM etkileşimi, klavye odağı, kontrast ve dar ekran ölçümü | **NOT_RUN** | Render ortamı sağlanamadı |
| React üretim derlemesi, gerçek API/E2E, kalıcı iş ve runtime | **NOT_RUN** | Hazırlık kapsamından sonraki uygulama işi |

20 kontrol, Node sanal çalışma bağlamında prototipin kendi JavaScript durumunu ve ürettiği HTML’i değerlendirdi. Current-only düzeltmesinde kaldırılan ekranın iki proje ve üç katalog görünümünde sonuç vermemesi, eski nesne ayrıntısının açılmaması ve kaldırılma bilgisinin yalnız paket fark özetinde kalması denetlendi. Yedi ekranın HTML’i ayrıca lxml ile ayrıştırıldı. Bu kontroller, gerçek DOM, gerçek tarayıcı yerleşimi veya erişilebilirlik sertifikasyonu değildir. Test ortamı eksikliği başka bir ürünün geçmiş başarılı sonuçlarıyla kapatılmadı. Ekran görüntüsü üretilmiş gibi dosya veya PASS kaydı oluşturulmadı.

Varlık lisansı `../varliklar/OpenSans-OFL.txt`, varlık kullanım açıklaması `../varliklar/KAYNAKLAR.md` içindedir. Fontun tam OFL metni HTML’deki lisans penceresinde de korunur.

## 11. Gereksinim Ve Kabul Eşleştirmesi

| Gereksinim | Tasarım Karşılığı | Uygulamada Kabul Kanıtı |
| --- | --- | --- |
| GPU/SKY ayrımı | Global proje bağlamı ve proje başına sorgu/iş/paket | Projeler arası veri sızmama testi |
| Partner GPU altında | Kaynak bileşeni; bağımsız proje seçeneği yok | Kaynak ve paket kapsamı fixture’ı |
| Varsayılan dal | Git’ten çözümleme; explicit dal önizlemesi ayrı | Varsayılan dal adı değişen depo testi |
| Gizli değer gösterilmemesi | Secret referansı; credential içermeyen URL | API/UI/log secret kontrolü |
| Derleme ilerlemesi | Aşama + iş birimi + son olay zamanı | Sekme kapatma/yeniden açma ve checkpoint testi |
| Her model denemesi | Ayrı attempt satırı; mantıksal isteğe bağ | Retry/429/timeout/başarısız kullanım testi |
| Token anlamı | Girdi/çıktı/cache/reasoning ayrı | Sağlayıcı adaptörleri ve null fixture’ları |
| Maliyet doğruluğu | Fiyat görüntüsü ve bilinen alt toplam | Tam/eksik kullanım, tarife değişimi testi |
| Onay/current ayrımı | İki ayrı eylem ve kayıt | Onayın current’i değiştirmemesi testi |
| Dal paketinin izolasyonu | Dal önizlemesinde current eylemi yok | API tarafında da reddetme testi |
| Eski ekranın kaldırılması | Katalog bütün modlarda current-only; yalnız yönetim paket farkında kaldırılma özeti | Kaldırma/tombstone testi; eski kayda hiçbir sorgu/ayrıntı yolu açılmaması |
| Çevrimdışı arama | Kesin eşleşme ve FTS5 geri dönüşü | Embedding erişimi olmadan retrieval testi |
| Ortak tablo standardı | Tek kolon modeli; üç görünüm; ortak audit | Kart/liste/tablo alan eşitliği testi |
| Ortak ikon/yazı | Global harita, Open Sans, Türkçe terimler | Bileşen ve içerik gözden geçirmesi |
| Erişilebilirlik | Semantik HTML, odak, modal, reflow | Gerçek klavye/yardımcı teknoloji/görsel ölçüm |
| Kanıt dürüstlüğü | PASS/NOT_RUN ayrımı | Test kaydı ile teslim iddiasının eşleşmesi |

Bu tasarım, uygulama adımı için somut ve incelenebilir bir temel sağlar. Üretim koduna geçildiğinde önce ortak çekirdek ve kaynak ekranı kurulmalı; aynı bileşenler derleme, model ve paket ekranlarına taşınmalıdır. Her ekranın kendi tablo, durum, audit ve ikon sistemini yeniden yazması kabul edilmez.

## Güncel Ortak Skill Önceliği

`innova-kurumsal-web/SKILL.md` güncel kurulu ortak kaynaktan okunur; `fba6790f230` referans sürümünde metin normal tema rengi, renk ikon anlamına aittir. Tablo başlığı/hücre aynı hizadadır: metin/kullanıcı sola, kısa sabit kimlik/durum/tarih/saat/aksiyon ortaya, adet/tutar/yüzde/süre sağa. Başarı/bilgi toast 7 saniye, devam eden ilerleme ve hata neden sürdükçe görünür. Açık/koyu tema, ortak çeviri, 320 CSS px duyarlı yerleşim. Ana font Open Sans, yardımcı Poppins; onaylı logo zeminine göre seçilir. Sorgula/Enter normal etkileşimdir, asıl öncelik ikon–metin–renk tutarlılığıdır.

AKIŞ `frontend/src/core/ui/RecordFieldIcon.tsx` ve `frontend/src/core/theme/icons.css` kesin ortak alan eşlemeleri için referanstır; `17_SON_KARARLAR.md` tablosu bu kapsamı sabitler. `neutral` tokenı AKIŞ'ta mor semantik anlam taşır; gri açıklama `ink-soft` ile ayrılır. Ürün taslak HTML yerleşimi korunur; üretim UI bu güncel standardı uygular, prototipin bütün yeni kuralları doğruladığı iddia edilmez.
