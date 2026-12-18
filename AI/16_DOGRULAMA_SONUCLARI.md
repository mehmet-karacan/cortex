# Doğrulama Sonuçları

## 18.12.2026 yerel SKY doğrulaması

### Gerçek model taramasının başlatılması

Cortex kökündeki kullanıcı tarafından belirtilen yapılandırma, yerel yönetim ve worker süreçlerine bellekte yüklendi. LiteLLM model kataloğu 5 model listeledi. Yönetim ve sorgu profilleri, dağıtım kimliği eşleşen 1.024 boyutlu Embedding-IT yanıtları döndürdü. Varsayılan uzman rolleri korundu. SKY Git DDL snapshot'ı veritabanı kaynağı olarak sınıflandırıldı ve dört kaynaklı günlük tarama normal yönetim API'sinde HTTP 202 ile başlatıldı. Önceki yapısal SQLite, başarılı sonuç doğrulanana kadar MCP dosyası olarak kullanılmaya devam eder.

Önceki 148.118 nesneli yapısal katalog 23.208 uzman grubuna ayrılıyordu. Günlük akış, doğrudan ayrıştırılmış bildirimleri katalogda tutarak aynı girdide 99.377 nesneyi model çağrısı gerektirmeyen yapısal kayıt olarak hesapladı. Karşılaştırılabilir plan 13.261 gruba indi. Açık uzman profilinde seçilmiş nesneler, Oracle rutinleri, ODI dönüşüm ve koşul kanıtları uzman planına alınmaya devam eder. DDL snapshot'ının dışa aktarma açıklamaları metin ve vektör indeksinden çıkarılmaz.

İlk gerçek iş model çağrısı başlamadan iptal edildi. Ağ geçidi 32 sentetik girdiyi Base64 biçiminde 1.024 boyutla döndürdü. Yeni iş altı paralel uzman ve Base64 embedding ayarlarıyla normal API üzerinden başlatıldı. Plan, artımlı iş, model kataloğu ve günlük tarama regresyonlarında 21 test geçti.

Gerçek plan 153.996 nesneden 120.525 yapısal kaydı model çağrısı dışında tuttu ve 10.157 uzman grubu hazırladı. Keşif bir gerçek çağrıyla tamamlandı. Qwen'in doğrulanmış katalog kaydında girdi sınırı bildirilmediği için genel sınır devreye girdi ve uzman istekleri geçide ulaşmadan yerelde reddedildi. Yerelde tanımlı sınır, yalnız aynı bilinen takma ad için katalog değeri eksik olduğunda kullanılacak şekilde düzeltildi. Geçit, 10.412 bayt tahminli sentetik Qwen isteğine geçerli metin döndürdü. Model, katalog ve uzman yürütme regresyonlarında 30 test geçti. Aynı SKY işi başarılı keşif checkpoint'i ve dört kaynaklı snapshot korunarak devam ettirildi.

Worker'ın kontrollü devrinden önce 64 uzman çağrısı çıktı doğrulamasından geçti. İzole biçim, çıktı sınırı ve akıl yürütme hataları günlük taramada açık birim olarak kaydedilebilir. Yetki, güvenlik, bağlantı ve bütün incelemelerin kaybı başarısızlık olarak kalır. Testte geçerli uzman iddiası bağımsız incelemeden geçerken hatalı birimin nedeni tarama kaydında korundu. Artımlı tarama regresyonunda 18 değişen uzman grubu işlendi.

ODI'de iki doğrulanmış kolon bağının yalın eşitliği yapısal kanıtıyla katalogda kalır. Yeni taramalar bu eşitlik için ayrı uzman işi açmaz. İlk resume denemesinde yeni plan ile kayıtlı planın kimliği uyuşmadı ve iş `MODEL_CHECKPOINT_MISMATCH` ile durdu. Yeni sınıflandırma tarama başlangıcında sürümlendi. Mevcut SKY işi özgün planını, dört kaynaklı snapshot'ı ve başarılı çağrı kayıtlarını koruyor.

Yönetim regresyonunda 259 test geçti, ayrı ortam gerektiren 11 test atlandı. İzole runtime'da 20 test ve yönetimden ayrı MCP sürecine yapılan 2 uçtan uca test geçti. Edge ana koşumunda 14 senaryo, kontrollü Oracle, uzman profili ve analiz koşumlarında birer senaryo geçti. TypeScript ve Vite derlemesi ile iki Python ortamının `pip check` denetimi başarılı. Vite mevcut giriş parçası boyutu uyarısını verdi.

SKY devam koşusu özgün planı kabul etti ve gerçek uzman çağrılarına döndü. Geçersiz kanıt referansına sahip bir uzman sonucu reddedildi. Günlük akış bu birimi açık bırakır. Geçerli komşu birimler kanıt kontrolleri ve bağımsız inceleme ile işlenir. Dar kurtarma çağrıları birincil grup bittikten sonra mevcut eşzamanlı çağrı sınırı içinde yürütülür. 70 odaklı yönetim ve analiz testi geçti.

18 Aralık 09:01 kontrolünde 4.194 başarılı uzman çağrısı ve bir başarılı keşif çağrısı kaydedildi. Yedi model yanıtı güvenli çıktı sözleşmesinde reddedildi. Üç model çağrısının sonucu belirsiz kaldı. Reddedilen yanıtlar ve belirsiz sonuçlar bilgi paketine alınmaz. İlgili açık iş biriminin nedeni ve çağrı kaydı korunur. Geçit kesintisi, erişim ve checkpoint bütünlüğü hataları taramayı başarısız bırakır. Tekil hataların yanında bağımsız incelemeden geçmiş geçerli iddialar içeren günlük tarama ve hiçbir geçerli uzman yanıtı üretmeyen tarama ayrı regresyonlarla sınandı. Sentezin aynı seviyesindeki bağımsız gruplar mevcut paralellik sınırı içinde işlenir. 71 odaklı test geçti.

Yönetim ortamında son tam regresyonun 271 testinden 260'ı geçti ve ayrı ortam gerektiren 11 test atlandı. İzole MCP runtime'da 20 test geçti. Önceki gerçek SKY yapısal dosyası aynı SHA-256 değeriyle çalışmaya devam etti. Gerçek MCP istemcisinde beş araç, Oracle tablosu ve ODI eşlemesi için nesne, ilişki ve kanıt sorguları geçti. Yeni dosyanın embedding kabulü sürmekte olan taramanın sonucuna bağlıdır.

09:16 kontrolünde özgün planın 10.157 birincil grubundan 4.210'u sonuçlanmıştı. Bazı yavaş uzman istekleri diğer worker'ların hazır işleri almasını geciktiriyordu. Günlük tarama, uzman grubunun ilk isteğini ve gerekiyorsa dar kurtarmasını aynı worker'da yürütür. Hazır gruplar sınırlı bir kuyrukta tutulur. Mevcut eşzamanlı çağrı sınırı, kaynak sırası ve checkpoint kimliği korunur. Kontrollü regresyonda birinci istek beklerken üçüncü istek başlayabildi ve iki çağrılık eşzamanlılık sınırı aşılmadı. Analiz ve artımlı tarama dahil 78 odaklı test geçti.

Yeni worker aynı işin 4.272 sonuçlanmış birincil grubunu koruyarak gerçek analize döndü. 09:34 ile 09:37 arasındaki ardışık ölçümlerde altı model çağrısı eşzamanlı çalıştı. 09:37 ölçümünde 4.386 birincil grup sonuçlanmış, 4.428 başarılı uzman çağrısı kaydedilmişti. Son ürün değişiklikleriyle 272 yönetim testinden 261'i geçti ve ayrı runtime ortamına ait 11 test atlandı.

11:00'de gerçek LiteLLM geçidine art arda yapılan istekler taşıma hatası verdi ve iş `MODEL_GATEWAY_UNAVAILABLE` ile durdu. 6.327 başarılı uzman çağrısı, 2.613 başarısız çağrı ve 7 sonucu belirsiz çağrı kayıtlıydı. Önceki sağlıklı MCP SQLite dosyası kullanımda kaldı. 11:06'da yönetim profiliyle yapılan gerçek model listelemesinde 5 model döndü ve sentetik Qwen tamamlama isteği başarılı HTTP yanıtı verdi. Aynı işin normal devam API'si HTTP 202 döndürdü. Belirsiz çağrılar sonuç olarak yeniden kullanılmaz.

11:13'te ikinci duruşta 6.339 başarılı uzman çağrısı saklandı ve sonucu belirsiz çağrı sayısı 10 oldu. Son yedi taşıma hatası 60.005 ile 60.089 ms arasında oluştu. Eşzamanlı diğer isteklerde geçerli yanıtlar kaydedilmişti. Tamamlama okuma sınırı 180 saniyeye, yanıt denetim sınırı 210 saniyeye çıkarıldı. Embedding okuma sınırı 20 saniye olarak korundu. Bekleyen istek sırasında başka bir çağrının doğrulanmış yanıtı varsa tekil zaman aşımı genel geçit kesintisi sayılmaz. Süren geçit kesintisinde yeni çağrılar durur. Belirsiz çağrılar tekrarlanmaz. 51 odaklı model, günlük tarama ve yürütme testi geçti. Gerçek LiteLLM kataloğu ve Qwen isteği yeniden başarılı yanıt verdi.

Güncellenen worker özgün işin analizine devam etti. 11:36 ölçümünde 6.544 birincil grup sonuçlanmış ve 6.526 başarılı uzman çağrısı kaydedilmişti. Sonucu belirsiz çağrıların toplamı 10 olarak kaldı. Son tam yönetim regresyonundaki 273 testten 262'si geçti ve ayrı runtime ortamına ait 11 test atlandı.

12:49'da bağlantı tekrar kesildi. 8.069 birincil grup sonuçlanmıştı ve 7.959 başarılı uzman çağrısı kalıcı kayıttaydı. 26 çağrının sonucu belirsiz kaldı. 13:21 kontrolünde geçide DNS çözümlemesi başarısızdı. Wi-Fi internet bağlantısı çalışırken GlobalProtect bağlantısı kesilmişti. Normal yeniden bağlantı işlemi cihazda kullanıcı kimlik doğrulaması gerektiren ekrana ulaştı. İş `MODEL_GATEWAY_UNAVAILABLE` ile başarısız durumda ve yeni SQLite oluşmadı. Süreç bağlantı geri geldiğinde aynı işin devam API'sinden yeniden başlatılabilir. Eski SKY SQLite SHA-256 değeri değişmedi. Gerçek MCP istemcisinde beş araç ile Oracle tablosu ve ODI eşlemesinin metin araması, nesne, ilişki ve kanıt sorguları tekrar geçti.

13:50'de kullanıcı VPN'i yeniden bağladı ve kalıcı takip süreci özgün işi devam API'siyle başlattı. Kullanıcının tek geçiş kararına göre günlük akışta bir tamamlama isteğinin hatalı çıktısı için yeni model isteği açılmaz. Önceden tamamlanmış dar kapsamlı sonuçlar checkpoint'ten okunur. Sentez bir kez yürütülür ve uzman iddiaları bağımsız incelemede değerlendirilir. Odaklı 62 test geçti. Kontrollü günlük taramada her tamamlama görevinin bir denemesi ve tek sentez isteği olduğu doğrulandı.

### Gerçek model ve MCP kabulü

Dört gerçek kaynaklı SKY taraması `SUCCEEDED` durumuna geçti. Doğrulanmış çağrı sayıları keşif 1, uzman 9.084, sentez 1.085, bağımsız inceleme 2.571 ve embedding 5.602. 9.225 uzman birimi açık olarak kaydedildi. Reddedilen yanıt sayısı 7.224. Sonucu belirsiz kalan çağrı sayısı 44. Güvenlik denetiminde reddedilen model yanıtı sayısı 9. 15:31'de kullanıcının tek geçiş kararına geçilirken ilk istekler korunarak önceki işleyişin altı açık ikinci veya üçüncü denemesi durduruldu. Bu denemeler sonucu belirsiz olarak kaydedildi. Sonraki tek geçiş düzenlemesinde açık altı sentez isteğinin sonucu belirsiz olarak kaydedildi. Mevcut yapısal kanıtla eşleşen ilişkilere yeni model incelemesi uygulanmadı. Çapraz kapsam sentezine geçişte açık 6 sentez isteğinin sonucu belirsiz kaldı ve tekrar çağrılmadı. SQLite 172.146 nesne, 305.119 ilişki, 510.322 kanıt ve 173.056 vektör içeriyor. Dosya 1.939.005.440 bayt. SHA-256 `66feaa8b95dc6484f2c81a84ba237d9b900ea88a721dd5ed2c3d68f6197e314c`. Dosya tarama geçmişinden indirildi ve doğrulama sonrasında `local/daily-sky/mcp/sky.sqlite` yoluna atomik olarak yerleştirildi. Çalışan MCP, yeni dosyayı yeniden başlatma olmadan açtı. Beş araç ve Oracle tablo ile ODI eşlemesi için hibrit arama, nesne, yönlü ilişki ve kaynak kanıtı kontrolleri geçti.

### Yapısal tanı koşumu

SKY kaynakları backend `1ab7f2304a90869bea4c28cdaec6756f98a9b8c8`, frontend `3b47d079f686168b194302aa3595440b5fa8ac72`, DDL `b045b6486ec6e0379bfbf411f9086364654b951d` ve kullanıcının verdiği ODI 11g XML'dir. Git kaynakları izlenen dosyalarla yerel snapshot olarak alındı. Bitbucket uzak bağlantısı bu koşumda kullanılmadı. Yönetim yüklemesi 731.371.487 baytlık XML'i HTTP 202 ile aldı. SHA-256 `ddc2e22b6442f908f4e50f65920d21720617a0ebd301cc066a6c1a4a9e436550`.

Yapısal tanı koşumu `SUCCEEDED` durumuna geçti. 4 kaynak, 11.107 dosya, 148.118 nesne, 289.287 ilişki, 486.060 kanıt ve 149.028 metin parçası üretildi. SQLite 1.001.684.992 bayt, SHA-256 `94c555d622df5ce533f37b77e5f3ca4f8f14fa4adeacdd09052f3047439aeb39`. Gerçek model çağrısı ve vektör sayısı 0. Model profili yönetimde `MISSING_ADDRESS`, normal tarama isteği `BUILD_MODEL_POLICY_REQUIRED` verdi. Bu dosya yapısal tanı çıktısıdır.

İzole runtime'da Streamable HTTP ve MCP Python istemcisi beş aracı listeledi. ODI eşlemesi ile Oracle tablosu için arama ilk beşte, doğrudan nesne, giden ilişkiler ve kaynak kanıtı başarılı döndü. Otomatik arama `lexical`, açık hibrit istek `DEPENDENCY_UNAVAILABLE` döndü. Gerçek uzman analizi, inceleme ve bağlamsal vektör kabulü açıktır.

Dosya değişimi aynı MCP oturumunda gözlendi. Önceki üç kaynaklı gerçek SKY kataloğunun uyumluluk kopyası yerine koyulduğunda seçilen ODI eşlemesi bulunamadı. Dört kaynaklı dosya geri koyulduğunda eşleme tekrar sorgulanabildi. Her iki geçiş de süreç yeniden başlatılmadan gerçekleşti. Nihai yerel tanı dosyası `local/daily-sky/mcp/sky.sqlite`.

Kontrollü günlük tarama testleri ilk seçili tarama, çoklu kaynak, değişmeyen kaynağı koruma, silinen kaynağı çıkarma, kesinti sonrası devam, değişikliksiz taramada sıfır yeni çağrı, bağımsız dosya ve geçersiz kaynak reddini sınadı. Son yönetim koşumunda 265 testin 254'ü geçti. 11 runtime testi yönetim ortamında beklendiği gibi atlandı. Ayrı runtime koşumunda 20 test geçti.

Edge ana koşumunda 14 senaryo geçti. Uzman profili, analiz teşhisi ve isteğe bağlı Oracle metadata senaryoları ayrı kontrollü koşumlarda birer kez geçti. Gerçek yapısal SKY kataloğuyla dört ekran, dört kayıtlı kaynak, mimari ve arama paneli, model bağlantısı engeli, açık/koyu tema ve 320 pikselde sayfa genişliği doğrulandı. 289.287 ilişkinin tamamını kapsayan Genel Bakış özeti, ilişki uçlarının görünür bileşenlerini bir kez hesaplayarak yerel HTTP kontrolünde 2,13 saniyede döndü.

Yönetim ve runtime bağımlılıklarında `pip check` geçti. TypeScript ve Vite derlemesi geçti. Vite büyük giriş parçası uyarısı verdi. Son ürün revizyonu `c12fe84` için [Linux runtime container iş akışı](https://github.com/mehmet-karacan/cortex/actions/runs/50172101652) geçti.

## Aşama 08 · Nihai teknik kabul

**TLCSKY-11585 · 17.12.2026 · AÇIK**

Bu kayıtta güncel sonuçlar yer alır. Aralık ayındaki önceki ölçümler kendi kaynak, paket ve uygulama sürümleriyle aşağıda korunur. İlk teslim için GPU Git, GPU DEV karma ve SKY Git ayrı kapsamlar olarak ele alındı. Güncel GPU ODI kapsamında yalnız 11g zorunlu. ODI 12c kapsam dışı. Önceki 12c koşumları tarihsel kanıttır. SKY ODI `OUT_OF_SCOPE` olarak kaydedildi. 02C açık uçlu kalibrasyonu `PAUSED_BY_USER` kaldı.

| Kapı | Sonuç | Kanıt ve açık koşul |
|---|---|---|
| F01 | BLOCKED | v16 üç kaynak kapsamında 373 yapısal kapsam bulgusunu çözdü. GPU Git ve GPU DEV adaylarında altışar, SKY Git adayında üç zorunlu kaynak engeli kaldı. Depo ve dağıtım kayıtları dondurulmuş kaynak kapsamının eksiklerini tamamlamadı. |
| F02 | BLOCKED | Üç v16 adayında 180.411/180.411 embedding vektörü, manifest özeti ve sıfır vektörsüz parça yeniden doğrulandı. GPU-03 dahil tarihsel ve hedefli kanıtlar vaka bazında 29/29. Üç geniş adayın tam uzman, sentez ve bağımsız inceleme kabulü açık. |
| F03 | PASS | Son v16 paketleriyle üç ardışık 12/12 olumlu, 4/4 olumsuz ve 0 kritik hata. 05'te üç ayrı DEV vakası dahil 24/24 ilk beş, 24/24 kaynak kanıtı, 8/8 exact ilk sıra ve 4/4 olumsuz. Son v16 tekrarında paket sabitleme, yetki ve kontrollü fallback geçti. Gerçek Codex/OpenCode ve üretken yanıtların v15 kanıtı korunuyor. |
| F04 | BLOCKED | GPU ve SKY yerel imzalı pilotlarında normal onay, etkinleştirme ve geri dönüş geçti. Üç geniş adayın yayın kontrolü `PACKAGE_COVERAGE_BLOCKED` verdi. Mevcut dağıtım kayıtlarında geniş adaylara bağlı güvenilir non-PROD makbuzu ve güvenlik kararı doğrulanamadı. |
| F05 | BLOCKED | Mevcut yerel regresyon, Edge, TLS ve işletim kanıtlarına Linux runtime container derlemesi ve GitHub Actions koşumu eklendi. Container içinde 17/17 test ve iki CLI kapsam kontrolü geçti. F01, F02 ve F04 açık. Kurum hedef CI ortamında güvenlik kabul koşumu `NOT_RUN`. |

### Eksik kanıtlar

- **F01** · Karantinadaki GPU, Partner ve SKY dosyalarının sabit revizyona bağlı temiz karşılıkları veya dosya düzeyinde onaylı dışlama kayıtları.
- **F01** · GPU Git, GPU DEV ve SKY Git için çözülemeyen DB nesnesi, kolon, dinamik SQL, paket gövdesi ve çapraz şema bağlarının kaynak sürümüne bağlı dayanağı.
- **F01** · GPU ODI 11g’deki 35 açık referansı kapsayan, sabit revizyonlarla eşleşen tamamlayıcı Smart Export kanıtı.
- **F01** · Açık GPU, Partner ve SKY frontend yollarını sabit uygulama revizyonlarının gerçek proxy ve servis hedeflerine bağlayan sürümlü eşleme.
- **F02** · Üç geniş adayda tam uzman, sentez ve bağımsız incelemenin kaynak ve aday özetleriyle bağlı koşum kanıtı.
- **F02** · GPU ODI odak koşumunda yalnız tanımı görülen değişkenin kullanım noktasını veya hedef bağını gösteren aynı revizyona ait kaynak kanıtı.
- **F04 ve F05** · Geniş aday için uygulama yayın kimliğini, tam kaynak revizyon ve özet kümesini ve aday SHA-256’sını bağlayan güvenilir imzalı non-PROD makbuzu, güvenlik kararı ve kurum hedef CI ortamının yürütme kaydı.
- **Ayrı SKY ODI 11g pilotu** · Boş join ve kaynak tablo anahtarları, eşleme hedef kolonları ve açık senaryo başarı geçişini doğrulayan Smart Export kayıtları. Hedef tablo uyuşmazlıkları ve açık ifade/fiziksel bağların bir bölümü için tam kaynak dayanağı ayrıca doğrulanmalıdır.

### Depo, dağıtım ve CI eşleştirmesi

Confluence GPU ortam envanterinin `372965383` numaralı sayfası, sürüm 7, 17 Aralık tarihli Jenkins `#8` dağıtımını ve SHA-256 denetimini belgeliyor. Jenkins kaydındaki `b8-3de569209bb6` uygulama sürümü ile v16'nın sabit GPU kaynak commit'i `d799938a` farklı. Dağıtılan commit yerel GPU nesne deposunda bulunamadı. Kaynak deponun salt okunur uzak ref sorgusu kimlik doğrulama gerektirdi. Yereldeki Nginx taslağında adayların GPU ve Partner çağrılarıyla eşleşen açık uygulama öneki çıkmadı. SKY’de sabit yolu sorgu parametresinden ayırabilen 100 çağrı, sabit backend envanterinde yöntem ve yol eşleşmesi vermedi. Jira `TLCSKY-11585` kaydında ek, bağlı çalışma ve sürüm kaydı bulunmadı.

GPU DB `eb4397fc` revizyonunda 146 SQL dosyası eklenmiş, 141'i değişmiş ve 21'i silinmiş. 67 paket gövdesi eklenmiş veya değişmiş. v16 DEV adayında bildirimi bulunan ve gövdesi görünmeyen 24 paketin birine daha yeni Git revizyonunda ad düzeyinde karşılık bulundu. Bu gövdenin sabit DEV snapshot ile içerik eşliği doğrulanamadı. SKY DB `b045b648` revizyonunda üç SQL dosyası değişmiş. Üç adayın dondurulmuş kaynak revizyonları korundu. Dört yerel yayın kaydı kopyası `local-test` kapsamındaydı ve hiçbiri üç geniş adayın özetine eşleşmedi. Yeni model çağrısı 0. Repo dışı kayıtlar `nihai-yerel-kayit-eslestirme.local.json` ve `nihai-web-hedef-eslestirme.py`.

Üç geniş adayın yönetim işindeki uzman planı özeti dosyasıyla eşleşti. GPU Git'te 10.476, GPU DEV karmada 11.546, SKY Git'te 8.348 birim planlanmış. Toplam 18.385 plan grubu üç işte de yapısal kipte kayıtlı. Bu adayların yönetim kayıtlarında aynı snapshot üzerinde tamamlanmış geniş model işi bulunamadı. Dar vakaların doğrulanmış sonuçları kendi kaynak kanıtlarıyla geçerli. Geniş anlamsal kabul için zorunlu kaynak kapsamı ve bu plana bağlı uzman, sentez ve bağımsız inceleme çıktıları açık. Repo dışı kayıt `nihai-uzman-plan-esligi.local.json`.

Runtime imajı `7eca0fca` commit'inden Ubuntu 24.04 üzerinde oluşturuldu. İmaj kimliği `sha256:1a3d92bf0afdb338c53347a7a127b9844fa065eaafdbe9c19ae7d39843c54a04`. Ağsız ve salt okunur container içinde `pip check`, 17/17 sözleşme ve MCP testi, doğru projenin paketi kabul etmesi ve diğer projenin paketi reddetmesi doğrulandı. Koşum sadece depodaki sentetik test paketiyle çalıştı. Ayrı yerel yönetim ve runtime ortamlarıyla `tests.test_t16` 2/2 geçti. [GitHub Actions koşumu 50061412929](https://github.com/mehmet-karacan/cortex/actions/runs/50061412929)

### F02 · Dondurulmuş kaynaklarla uzman koşumu

GPU Git, GPU DEV karma ve SKY Git işleri ayrı yerel çalışma dizinlerinde normal yönetim API'sinden `reuse_validated_cache` ile açıldı. Worker üç işte de v16’nın snapshot kimliğini, kaynak anahtarlarını, revizyonlarını ve SHA-256 özetlerini doğruladı. GPU DEV yeniden ediniminde kayıtlı metadata snapshot'ı kullanıldı. Onaylı uzman ve embedding profilleri erişilebilirdi. Üç v16 manifestinin kayıtlı özetleri eşleşti.

Üç işte önceki ayrıştırma kayıtları, kaynak snapshot'ları, vektör dizinleri ve başarılı yerel model checkpoint'leri aday çalışma dizininde hazırlandı. Uzman checkpoint'i yalnız aynı model profili, talimat, kaynak kanıtı ve erişim kapsamı için worker’ın tekrar kullanım denetiminden geçerse kullanılır. İş ve koşum kayıtları repo dışında `08-f02-20261217` dizinindedir.

Gerçek uzman çağrılarında bazı çok birimli ODI ve Oracle grupları `ANALYSIS_REASONING_EXHAUSTED`, `ANALYSIS_OUTPUT_INCOMPLETE` veya `ANALYSIS_OUTPUT_SHAPE` ile açık kaldı. Mevcut SQL ifade takibi ODI gruplarında kullanılabilir SQL kanıtı bulamadı. Bu durumdaki grup, aynı uzman profiliyle en fazla iki küçük kanıt penceresinde yeniden denenir. Pencereler yalnız kendi birimlerinin kanıtlarını ve bu birimlere bağlı hedef kanıtlarını taşır. Bağımsız inceleme sözleşmesi uygulanır ve sonuç alınamayan birim açık kalır. Uzman sözleşmesi, worker ve entegrasyon regresyonları 50/50 geçti.

Üç geniş iş, açık model çağrısı sayısı sıfırken güncel worker'a devredildi. GPU Git'te 50, GPU DEV karmada 60 ve SKY Git'te 47 başarılı uzman checkpoint'i ile beş keşif checkpoint'i aynı iş kimlikleriyle korundu. Devam denetiminde önceden başarılı olmuş görevlere yinelenen model isteği sayısı 0. Yönetim regresyonunun 236 koşumunda 226 başarı ve ayrı runtime'a ait 10 atlama kaydedildi.

GPU Git'in önceki `ANALYSIS_REASONING_EXHAUSTED` sonucunu kullanan dört birimli gerçek ODI grubunda iki dar uzman isteği dokuz iddia üretti. Dört başarılı sentez isteğinden sonra üç sentez düğümü tamamlandı, iki düğüm açık kaldı. Bağımsız inceleme 30/30 iddiaya karar verdi. 27 destek, bir çelişki ve iki yetersiz kanıt kaydedildi. Bir eşleme birimi tamamlandı. Hedef bağı, kaynak kanıtı ve model çıktı biçimi nedeniyle üç birim açık kaldı. Odak adayına 15 `CANDIDATE` kayıt eklendi. Yeni `VERIFIED` kayıt sayısı 0.

Odak adayında 64.479 mevcut vektör bire bir aynı baytlarla korundu. Bir embedding isteği 15 yeni vektör üretti. Toplam kapsam 64.494/64.494 ve önceki nesne, kanıt ve ilişki kaybı 0. Model defterinde 20 deneme ve 0,072100535 USD hesaplanan maliyet var. Odak adayının normal yayın kapsamı `PACKAGE_COVERAGE_BLOCKED`. Repo dışı kanıt `08-f02-20261217/gpu-odi-kurtarma/kurtarma-sonucu.local.json` ve `reuse-verified.local.json`.

İlk ODI odak adayında açık kalan iki eşlemenin kaynak ve hedef bağları yapısal katalogda doğrulandı. Ayrı birim koşumları bu eşlemeleri aynı snapshot ile yeniden inceledi. İlk koşumda 12/12 bağımsız inceleme, dokuz destekli aday iddia ve iki çıktı biçimi sorunu kaydedildi. İkinci koşumda kısa iddia ve kanıt sınırları açık belirtildi. 11/11 bağımsız incelemede dokuz iddia desteklendi. Bunların dördü ayrıştırıcı dayanağı olan `VERIFIED` ilişki, beşi `CANDIDATE` olarak pakete girdi. Bir birim çıktı biçimi, diğeri desteklenmeyen iddia nedeniyle açık kaldı. ODI değişkeninde tanım kanıtı var ve kullanım veya hedef bağı doğrulanamadı.

İkinci odak adayında 64.479 vektör bire bir aynı baytlarla korundu. Dokuz yeni vektörle 64.488/64.488 kapsam ve sıfır nesne, kanıt veya ilişki kaybı doğrulandı. Aday manifest SHA-256 özeti `e78fee1d77fcbc6dd5242e9345781624319765321044c75241841de63b0b3475`. Repo dışı kanıt `08-f02-20261217/gpu-odi-sinirli/sonuc.local.json` ve `reuse-verified.local.json`. Geniş kabul için üç ayrı pipeline işi ve terminal kanıt denetimi sürüyor. [Eksik kanıtlar](#eksik-kanıtlar)

İş defterinden ayrı yürütülen denetim, iki gerçek odak adayında manifest ve uzman planı özetlerini, sentez düğümlerinin girdilerini, inceleme kararlarının kaynak kanıtını ve pakete yazılan kayıtların erişim kapsamını eşleştirdi. İlk adayda 30/30 inceleme, üç tamamlanmış sentez düğümü ve iki açık sentez düğümü doğrulandı. İkinci adayda 11/11 inceleme ve ayrıştırıcı dayanağı bulunan dört `VERIFIED` ilişki doğrulandı. Üç geniş aday için bu denetim, terminal aday çıktısı oluştuğunda rapor kaydından önce çalışır. Repo dışı denetim kaydı her adayın `bagimsiz-f02-denetimi.local.json` dosyasında tutulur.

17 Aralık 20:36:44–20:37:25 TSİ aralığında üç işin model taşıması eşzamanlı kesildi. GPU Git'te 661, GPU DEV karmada 674, SKY Git'te 638 çağrı `MODEL_TRANSPORT_UNKNOWN` ile sonuçlandı. 1.973 denemenin son durumu `OUTCOME_UNKNOWN`. Bunlar iş defterindeki teknik çağrı kayıtlarıdır. Yeni worker ilk belirsiz taşıma sonucundan sonra kısa bekleme uygular. Başarılı yanıt alınmadan ikinci belirsiz taşıma sonucu oluşursa yeni çağrıları `MODEL_GATEWAY_UNAVAILABLE` ile durdurur. Başarılı checkpoint'ler ve önceki belirsiz çağrılar korunur. Güvenli devam, henüz model isteği gönderilmemiş görevleri kapsar.

Üç iş, açık model çağrısı sayısı sıfırken bağlantı korumasını içeren worker'a devredildi. GPU Git'te 1.469, GPU DEV karmada 1.568 ve SKY Git'te 1.460 başarılı uzman checkpoint'i aynen bulundu. Devir denetiminde başarılı checkpoint için yinelenen çağrı sayısı 0. 1.973 belirsiz deneme model defterinde korundu. İlk kaynak snapshot kimlikleri ve iş kimlikleri eşleşti. Taşıma kesintisi, aynı isteğin yinelenmesinin engellenmesi ve sağlıklı yanıttan sonra güvenli ilerleme regresyonları geçti. Repo dışı kanıt `08-f02-20261217/model-tasima-kesintisi.local.json` ve `model-tasima-guvenli-devam.local.json`.

### SKY ODI 11g · Yerel dosya incelemesi

`SmartExport_SKY_for_11g.xml` 731.371.487 bayt. SHA-256 `ddc2e22b6442f908f4e50f65920d21720617a0ebd301cc066a6c1a4a9e436550`. Başlık 11g profiliyle eşleşti. DTD ve dış varlıklar kapalı akışlı kontrolde 6.810.987 XML düğümü ve 542.631 nesne okundu. Ayrıştırıcının desteklediği sınıflarda 261.439 benzersiz yerel anahtar bulundu. Tekrarlı anahtar sayısı 0.

Denetlenen 318.069 sıfır dışı referans tek bir hedefle eşleşti. Senaryo görevlerindeki 2.236 sıfır değerli adım anahtarının da yerel hedefi bulundu. `SnpJoin` tablo hedefinde 34, `SnpJoinCol` kolon hedefinde 37 ve `SnpSourceTab` tablo anahtarında 31 boş alan kaydedildi. Ham XML, normal yönetim yüklemesinde HTTP 413 `IMPORT_RESOURCE_LIMIT` verdi. Yönetim isteği sınırı 129 MiB, içe aktarma toplamı 128 MiB ve ODI dosyası sınırı 64 MiB. Ham dosyanın içe aktarma makbuzu oluşmadı.

Desteklenen alanların yerel akışında `odi-11g-v4` 84.471 nesne ve 310.320 ilişki üretti. Üç açık kapsam sınıfında 654 yapısal başvuru, 5.396 ifade ve 3.254 fiziksel lineage kaydı var. Yapısal toplamı 515 eşleme hedef kolonu, 36 eşleme hedef tablo uyuşmazlığı, 37 join kolonu, 34 join tablosu, 31 kaynak veri deposu ve bir senaryo başarı geçişi oluşturdu. Tam dosyanın güvenli yapısal normalleştirmesi 46.250.923 bayt. ODI regresyonu 13/13 geçti. Bu inceleme için model çağrısı yok. Geniş F02 işlerinin kaynak snapshot'ları korundu.

Repo dışı kanıt `08-sky-odi-20261217/sky-11g-inceleme.local.json`, `sky-11g-sifir-ve-bos-anahtarlar.local.json`, `sky-11g-normal-yukleme.local.json` ve `sky-11g-kaynak-eksigi.local.json` dosyalarındadır.

Normalleştirilmiş 46.250.923 baytlık dosya, ayrı SKY projesinin yönetim API'sinde HTTP 202 aldı ve normal worker ile yapısal paket oluşturdu. Girdi SHA-256 `8d32babe81463929301e9c4a823af96455525b0fcac26863773898efe4e3428f`. Paket manifesti SHA-256 `318f8b820d6fc8600ec6e2b795ca452a26f5e32d58a88770247bdd34bdc06978`. Paket 84.471 nesne, 226.879 tekil ilişki, 386.962 kanıt ve 310.320 ilişki–kanıt çifti içeriyor. Akışlı ayrıştırma ile normal worker nesne ve ilişki–kanıt sayıları eşleşti.

İzole runtime CLI paketi SKY profiliyle açtı ve GPU profiliyle reddetti. Manifest, SQLite, kaynak kapsamı ve FTS bütünlüğü geçti. Yayın kapsamı kapısı üç açık ODI bulgu sınıfıyla `PACKAGE_COVERAGE_BLOCKED` döndürdü. Model çağrısı 0. Paket ve giriş belgesi repo dışındaki `08-sky-odi-20261217/sky-odi-only` pilot kanıt alanında kayıtlıdır. F02'nin SKY Git kapsamına normalleştirilmiş ODI girdisi eklenmedi.

### GPU-03 uzman kurtarması

GPU-03'ün dondurulmuş kaynak satırı ve hedefi yapısal pakette tek `reads` kanıtına bağlandı. Önceki uzman çağrısı `ANALYSIS_OUTPUT_INCOMPLETE` ile kesilmişti. Bu hata derin akıl yürütme kesintisinde kullanılan dar SQL takibine girmiyordu. Yeni işler kesik çıktı aldığında en fazla iki kaynak penceresinde yalnız mevcut okuma, yazma veya çağırma bağlarını yeniden inceler. İstenen bağ ve SQL penceresinin kanıtı eşleştiğinde sonuç bağımsız doğrulamaya gider. Kesik yanıtın içeriği aktarılmaz. Eski işler kayıtlı devam davranışıyla yürür.

Gerçek hedefli worker iki sabit dosyayı ve 12 planlı uzman paketinden ilgili olanı kullandı. Geçmiş işten 53 doğrulanabilir checkpoint adayı yüklendi. GPU-03 aynı kaynak ve hedef özetleriyle bağımsız doğrulamada `PASS` oldu. İlk uzman isteğinin çıktısında beklenen ilişki vardı. Sonraki iki dar isteğin biri aynı ilişkiyi taşıdı. Kesik yanıtın dar yola aktarılması regresyonda ayrıca üretildi. Toplam 14 gerçek çağrıda 35.116 giriş, 22.265 çıktı tokenı ve 0,067720705 USD hesaplanan maliyet kaydedildi. Hedefli adayın manifestinde `ANALYSIS_INCOMPLETE` kaldı. Repo dışı kanıt `02c-gpu03-kurtarma.local.json`.

### Oracle v16 yayın kapsamı

Oracle ayrıştırıcısı `COUNT(*)` için tablo okumasını ve hesaplama kanıtını korur. Nitelemesiz, tırnaksız `ROWNUM` fiziksel kolon bağı üretmez. Açık kolon başvuruları ve gerçek wildcard izdüşümleri mevcut kapsam denetiminden geçer. Eski Oracle ayrıştırma önbelleği geçersizleşir. Ayrıştırıcı, önbellek ve artımlı doğrulama grubu 64/64 geçti. [Oracle COUNT](https://docs.oracle.com/en/database/oracle/oracle-database/19/sqlrf/COUNT.html) · [Oracle ROWNUM](https://docs.oracle.com/en/database/oracle/oracle-database/19/sqlrf/ROWNUM-Pseudocolumn.html)

GPU DEV v16 karma adayında mevcut onaylı snapshot yeniden kullanıldı. Açık yapısal kayıt sayısı 12.416'dan 12.360'a indi. Nesne, ilişki ve kanıt kaybı 0. Uygun 63.126 vektörün tamamı v15 adayından geldi. Yeni model isteği 0. Altı zorunlu kaynak yayın engeli kaldı. Repo dışı ölçümler `oracle-vektor-v16.local.json` ve `v16-oracle-yayin-kapsami.local.json`.

Üç tarihsel Oracle DEV vakası v16 doğrulanmış karma adayında üç tekrarın her birinde ilk sırada ve beklenen kaynak kanıtıyla geçti. Önceki doğrulanmış üç sorgu vektörü yeniden kullanıldı. Yeni sorgu embedding isteği 0. Repo dışı kanıt `stage05-oracle-hibrit-v16.local.json`.

| Değişmez kaynak kapsamı | v15 açık yapısal DB kaydı | v16 açık yapısal DB kaydı | Çözülen | Tam v16 vektörü |
|---|---:|---:|---:|---:|
| GPU Git | 9.071 | 9.035 | 36 | 64.479 / 64.479 |
| SKY Git | 21.531 | 21.250 | 281 | 52.806 / 52.806 |
| GPU DEV karma | 12.416 | 12.360 | 56 | 63.126 / 63.126 |

Toplam 373 açık DB kaydı çözüldü. Üç adayda v15 ile aynı kaynak snapshot ve kaynak özetleri doğrulandı. Önceki nesne, ilişki ve kanıt kimliklerinin tamamı bulundu. 180.411 uygun vektör mevcut önbellekten üretildi. Yeni model çağrısı 0. GPU ve SKY web'de dinamik adresler ile kaynak revizyonuna bağlı yönlendirme ispatı açık kaldı. Karantina karşılaştırmasında kaynak özetleri denetlendi. GPU UI ve Partner UI dosyalarında, izinli ilkel TypeScript alan tipi bildirimiyle tek başına açıklanabilen bir karantina dosyası bulunamadı. Ham değerler rapora alınmadı.

v16 yönetim regresyonu 234 koşumdan 224 başarı ve izole runtime bağımlılığına ait 10 atlama verdi. `CORTEX_PILOT_RUNTIME_PYTHON` ile ayrı runtime yayını da bu grupta çalıştı. İzole runtime 17/17, TypeScript/Vite ve Edge 14/14 genel, 2/2 uzman ve 1/1 Oracle fixture koşumu geçti. Yönetim ve runtime `pip check` temiz, UI `npm audit` toplam bulgu sayısı 0. Windows test makinesinde Docker/Podman ve kayıtlı WSL dağıtımı bulunmadı. Linux container doğrulaması daha sonra Cortex GitHub Actions üzerinde geçti.

İlk v16 geniş GPU tekrarlarında `HYBRID_SCAN_LIMIT` görüldü. Yerel ölçüm, v15 ve v16'nın 64.479 vektöründe aynı puan kümesini verdi. Beş saniyelik CPU sınırı ayrı izleniyor. Yerel vektör taramasının toplam süresi yedi saniye, genel katalog sorgu sınırı sekiz saniye. Vektör ve bileşen adet sınırları korunuyor. Yeni regresyon altı saniyelik toplam süre ile üç saniyelik CPU süresini kabul ediyor. CPU veya toplam süre sınırı aşıldığında kontrollü sonuç döndürüyor. Vektör testleri 5/5 ve izole runtime 17/17 geçti. Repo dışı ölçüm `v16-vektor-tarama-tani.local.json`.

Bu devamın doğrulanmış adımları `TLCSKY-11585` önekiyle Cortex `origin/main` hedefine normal push ile gönderildi. Kapanış commit'i yerel ve uzak uç eşliğiyle `git-teslim-f01-f05-devam.local.json` dosyasında doğrulandı.

GPU ve SKY için önceki dar gerçek kaynak kapsamı, yerel imzalı yayın pilotunda yeniden kullanıldı. Normal yönetim API'si v16 adayını onayladı ve etkinleştirdi. Runtime iki ayrı kökten geçerli paketi okudu. Aynı API ile eski geçerli pakete dönüldü. İki projede de kaynak kapsamı eşleşti. Bu çalışma `local-test` ortamına ait ve kanıtı `v16-imzali-yerel-yayin.local.json` dosyasında.

### v16 · Üç ardışık gerçek hibrit koşumu

| Tekrar | 08 olumlu / olumsuz | Kritik hata | 05 ilk beş / kanıt | 05 exact ilk sıra / olumsuz | 05 p95 |
|---|---:|---:|---:|---:|---:|
| 1 | 12/12 · 4/4 | 0 | 24/24 · 24/24 | 8/8 · 4/4 | 2.420,66 ms |
| 2 | 12/12 · 4/4 | 0 | 24/24 · 24/24 | 8/8 · 4/4 | 2.412,79 ms |
| 3 | 12/12 · 4/4 | 0 | 24/24 · 24/24 | 8/8 · 4/4 | 2.539,45 ms |

Her tekrarda GPU ve SKY 6/6 olumlu ve 2/2 olumsuz vaka verdi. GPU DEV karma adayındaki üç tarihsel ilişki ilk sırada ve kanıtıyla bulundu. Git/ODI'de 37, DEV'de üç doğrulanmış sorgu vektörü yeniden kullanıldı. Beklenmeyen fallback ve yeni embedding isteği 0. Git, DEV ve onay raporlarını bağlayan repo dışı kanıt `mcp-hibrit-nihai-birlesik-v16.local.json`.

### v15 · Üç ardışık gerçek hibrit koşumu

| Tekrar | GPU olumlu | SKY olumlu | 08 olumsuz | Kritik hata | 05 ilk beş | 05 kanıt | 05 exact ilk sıra | 05 olumsuz | 05 p95 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 6/6 | 6/6 | 4/4 | 0 | 24/24 | 24/24 | 8/8 | 4/4 | 2.114,49 ms |
| 2 | 6/6 | 6/6 | 4/4 | 0 | 24/24 | 24/24 | 8/8 | 4/4 | 2.132,67 ms |
| 3 | 6/6 | 6/6 | 4/4 | 0 | 24/24 | 24/24 | 8/8 | 4/4 | 1.817,70 ms |

Son birleşim, iki Git/ODI adayında 21 vakayı ve ayrı GPU DEV adayında üç tarihsel Oracle vakasını aynı dondurulmuş 05 korpusuna bağlar. Kabuldeki geniş adaylar salt okunur yerel Streamable HTTP üzerinden sınandı. Beklenen üç 08 ilişkisi `CANDIDATE` derecesini korudu. Son Git koşumlarında 37 doğrulanmış sorgu vektörü yeniden kullanıldı ve beklenmeyen fallback görülmedi. Kontrollü kesintide `auto` sözcüksel exact aramaya geçti, açık hibrit `DEPENDENCY_UNAVAILABLE` döndürdü. Önceki eşzamanlı denemede geniş tarama sınırına takılan hata ayrı kaydedildi. Üç son tekrar tamamlanınca aynı pakette ek kabul koşumu yapılmadı.

Repo dışı `mcp-hibrit-nihai-birlesik.local.json`, Git koşumlarının `34705d149285d2d88bb281a7db62cbcbbda52ce536b5bb7a233a7c189bb4fcea`, DEV koşumlarının `9a58399b247937227b7640a6ffbd605adeffea8b79a0744088a7b0f39ff6f565` ve istemci kontrolünün `689b64fe36d6946bdcea6d45b6dfe2ae5b5ded630ad07d1c32041c2f4cc449c0` özetlerini sabitler.

### Yerel doğrulama ve işletim

| Kontrol | Sonuç |
|---|---|
| Yönetim Python | 232 testten 222 geçti. İzole runtime gerektiren 10 test yönetim profilinde atlandı ve runtime profilinde çalıştı. |
| Runtime Python | 17/17. Ayrı yönetim onay/yayın testinde izole runtime MCP çağrısı da geçti. |
| UI ve bağımlılıklar | TypeScript/Vite derlemesi ve 14 birleşik Edge senaryosu geçti. Üç Oracle/uzman fixture senaryosu da geçti. Gerçek v15 adayları 320, 1.440 ve 1.920 piksel, açık/koyu tema ve klavyeyle incelendi. Gerçek v15 embedding çağrı kayıtları arayüzde GPU 16 ve SKY 59 olarak görüldü. Vite ana bundle boyutu uyarısı verdi. |
| MCP istemcileri | Codex, ayrı yerel aktif GPU/SKY dilimlerinde ve ayrı salt okunur geniş GPU/SKY v15 aday süreçlerinde beş aracı çağırdı. Son adaylarda hibrit ilk sıra, kanıt ve paket sabitleme geçti. OpenCode 2.5.1 pilot ve geniş aday bağlantılarında `connected` verdi. |
| TLS ve yetki | Yerel TLS 1.3, zorunlu test CA, yanlış proje/Origin 403, eksik kimlik 401, yanlış Host 421. Sorgu embedding taşıması güvenilmeyen sertifikayı reddetti. |
| Normal yayın ve geri dönüş | Yerel imzalı pilot ve sentetik yayın çatışması, geri dönüş, paket bütünlüğü ve pointer öncesi/sonrası süreç kesintisi geçti. Geniş GPU/SKY paketleri normal onayda `PACKAGE_COVERAGE_BLOCKED`. |
| Yayın ve CI kanıtı | GitHub Actions runtime container koşumu geçti. Geniş adayların güvenilir non-PROD makbuzu ve güvenlik kararı doğrulanamadı. Kurum hedef CI yürütmesi `NOT_RUN`. |

Yönetim kurulumu, izole runtime, yerel Edge ve imzalı yayın komutları işletim kaydındadır. Repo dışı doğrulama kökü `%LOCALAPPDATA%/cortex/kanit/08-final-20261217`. Önceki dondurma dökümleri yan dizinlerde korunur. [İşletim ve tekrar komutları](18_ISLETIM_VE_KABUL.md#yeniden-çalıştırma) · [Güvenlik kontrolleri](#17-aralık--veri-çıkışı-ve-yerel-yayın-dayanıklılığı)

### Zorunlu kaynak kapsamı

| Zorunlu kaynak | v13 | v15 | Açık bulgunun türü ve çözüm girdisi |
|---|---:|---:|---|
| GPU backend | 32 | 32 | 32 karantina girdisi. Kaynak sahibi temiz karşılık ya da güvenlik sahibinden dosya düzeyinde izinli dışlama sağlar. |
| GPU Git DDL | 12.828 | 9.071 | Desteklenen ek DDL biçimleri, constraint/log ve Oracle metadata ayrıştırıldı. DB kaynak ekibi dinamik SQL, çapraz şema, kolon ve ifade bağlarının sürümlü dayanağını sağlar. |
| GPU frontend | 34 | 34 | 19 karantina girdisi ve çözülemeyen çağrılar. UI ve dağıtım sahipleri temiz girdi ile aynı sürümün yol eşlemesini sağlar. |
| GPU Partner UI | 25 | 25 | 22 karantina girdisi ve çözülemeyen hedefler. Partner kaynak ve dağıtım sahipleri temiz girdi ile aynı sürümün backend eşlemesini sağlar. |
| GPU ODI 11g | 4 | 4 | Sayaç bulgu sınıfını gösterir. 35 açık yapısal referans için eksiksiz hedef anahtarları, ifade, dosya ve context kanıtı gerekir. |
| GPU ODI 12c | 3 | 3 | Sayaç bulgu sınıfını gösterir. Sekiz açık yapısal referans için eksiksiz hedef anahtarları, ifade, dosya ve context kanıtı gerekir. |
| SKY backend | 8 | 8 | Sekiz karantina girdisi. Kaynak sahibi temiz karşılık ya da güvenlik sahibinden dosya düzeyinde izinli dışlama sağlar. |
| SKY Git DDL | 27.802 | 21.531 | DB kaynak ekibi çözülemeyen dinamik hedef, çapraz şema, ifade ve kolon bağlantılarının sürümlü dayanağını sağlar. |
| SKY frontend | 772 | 772 | Bir karantina girdisi. Sabit 590 çağrıda Next.js rewrite kaynak öneki eşleşmesi 0. SKY dağıtım sahibi geçerli proxy/uygulama sürümü eşlemesini ve kaynak sahibi temiz karşılığı sağlar. |

Normal paket onayında altı GPU ve üç SKY zorunlu kaynak engeli sürdü. GPU Git DDL v14'te 9.042 idi. v15'te açıkça muhasebeleştirilen indeks ifadeleri ve bağlarıyla 29 kayıt arttı. SKY v14'te 21.544 idi. v15'te 13 kayıt daha çözüldü. GPU ODI sahibi seçili iki revizyona uygun tamamlayıcı Smart Export sağlayabilir. Yerelde karşılaştırılan ikinci 11g exportu eksik anahtarları tamamlamadı. Ham arşiv, açık çağrı/şema listeleri ve karantina içeriği repo dışında tutulur. [Ayrıştırma, kanıt ve kaynak kontrolleri](#17-aralık--oracle-git-ddl-ve-yeniden-kullanım)

GPU DEV karma adayında zorunlu Git DDL yerine onaylı DEV snapshot kullanıldı. DEV metadata envanterinde 2.753 nesne keşfedildi, seçilen 2.568 nesnenin tamamı edinilmişti ve 185 kapsam dışı nesne kaydedildi. Kaynak raporu bir onaylı dışlama içerir. Yapısal kaynak satırında 12.416 çözülmemiş kayıt, temsilci neden olarak `ORACLE_PACKAGE_BODY_NOT_VISIBLE` ile raporlanır. Satır, nedenin bütün kayıtlara tek tek atandığını göstermez. DEV kaynak ve izin sahibi görünmeyen paket gövdeleri ile dinamik veya çapraz şema bağlarının sürümlü dayanağını sağlar.

### Güncel Git adayları ve gerçek model muhasebesi

| Kapsam | v15 uygun parça / vektör | Gerçek yeni embedding isteği | Girdi tokenı | Hesaplanan USD |
|---|---:|---:|---:|---:|
| GPU Git ve GPU ODI 11g/12c | 64.479 / 64.479 | 16 | 48.319 | 0,000483190 |
| SKY Git | 52.806 / 52.806 | 59 | 173.883 | 0,001738830 |

Dağıtım kimliği yönetim ve sorgu profillerinde doğrulandı. Her iki adayda SQLite bütünlüğü, FTS, 1.024 boyut, L2 normu, manifest, kaynak hash'i ve görünürlük denetlendi. Tam artımlı iş iki projede de değişikliksiz koşumda önceki adayı korudu. Yeni paket ve model çağrısı 0. Önceki v14 geçişinin 242 yeni isteği ve 590.347 girdi tokenı ayrı muhasebeleştirildi. Kurum geçidi bu embedding istekleri için cache tokenı bildirmedi. [Artımlı iş ve plan ölçümleri](#17-aralık--tam-git-indeksi-ve-model-planı)

Nihai set için bağımsız gerçek sorgu modelinde ilk 16 üretken yanıtın 14'ü geçti. İki odağın her biri sonraki özel doğrulamada geçti. GPU ODI hedefinde katalog etiketi sabitlendi. SKY namespace vakasında yapılandırılmış sonuç doğru kanonik hedefi ve kanıtı verdi. Toplam 19 çağrı, 5.972 giriş ve 5.027 çıktı tokenı ölçüldü. Cache tokenı bildirilmedi. [Üretken yanıt ölçümü](#17-aralık--üç-git-hibrit-koşumu-ve-üretken-yanıt)

### Runtime tedarik zinciri

Runtime Dockerfile'ı kullanılan Python 3.13.17 slim tabanını OCI özetine sabitler. Docker Official Image registry yanıtının ham SHA-256 özeti başlıkla bire bir uyuştu. Çok mimarili manifestte Linux amd64 ve arm64 bulundu. Yönetim, runtime ve UI için ayrı CycloneDX SBOM üretildi. Aynı yerel bağımlılık setlerinde pip-audit ve npm audit bilinen açık bildirmedi. SEC-35 için runtime container derleme ve çalıştırması Cortex GitHub Actions koşumunda geçti. Kurum hedef CI yürütmesi `NOT_RUN`. Repo dışı kayıtlar `runtime-oci-taban.local.json`, `management.cdx.json`, `runtime.cdx.json` ve `ui.cdx.json`. [Docker resmi taban imajı](https://hub.docker.com/_/python) · [Runtime container koşumu](https://github.com/mehmet-karacan/cortex/actions/runs/50061412929)

### Gerçek GPU DEV indeksi ve hedefli uzman doğrulaması

Onaylı GPU DEV metadata snapshot, GPU kod ve iki GPU ODI XML girdisi normal yönetim API ve worker akışında birlikte kullanıldı. v14 ara adayı 63.126/63.126 uygun parçada tam embedding indeksine ulaştı. 2.139 başarılı gerçek embedding isteği 6.425.329 giriş tokenı ve 0,064253290 USD hesaplanan maliyet kaydetti. Cache tokenı bildirilmedi. v15 karma adayının 63.126 parçasının tamamı aynı 1.024 boyutlu ve L2 normal vektörlerle doğrulandı. Yeni model isteği 0. v15 manifest SHA-256 özeti `43ea7f373d072c3dea16e4e5bdd370f8641180d94629c60f737be5cb8e731c97`. Normal onay iki sürümde de altı zorunlu kaynağın kapsam engelinde durdu. Dondurulmuş 05'in üç Oracle vakası v15 adayındaki DEV ortamı, kaynak özeti ve eşdeğer kaynak konumuna bağlandı. Repo dışı doğrulamalar `oracle-vektor-v14.local.json`, `oracle-vektor-v15.local.json` ve `stage05-oracle-esdegerlik-v15.local.json`.

| 05 DEV hibrit tekrarı | İlk sıra | Kaynak kanıtı | En uzun arama |
|---|---:|---:|---:|
| 1 | 3/3 | 3/3 | 2.523,24 ms |
| 2 | 3/3 | 3/3 | 2.779,42 ms |
| 3 | 3/3 | 3/3 | 2.887,12 ms |

DEV kaynaklı üç vaka değişmez beklenenler ve eşdeğer kanıtla gerçek sorgu profilinde geçti. Üç yeni çağrıda 59 giriş tokenı ölçüldü. Sonraki tekrarlar aynı dağıtımın doğrulanan sorgu vektörlerini kullandı. Kanıt `stage05-oracle-hibrit-v15.local.json`.

Eşzamanlı yönetim işi sırasında geniş tarama üç saniyelik sürede kesildi. Vektör sayısı ve bileşen sınırları korundu, kendi tarama süresi beş saniye ile sınırlandı. MCP katalog aramasının sekiz saniyelik SQLite sorgu sınırı ve iki saniyelik embedding taşıma zaman aşımı aynı kaldı. 05 DEV koşumunda üç tekrar bu yapılandırmayla geçti.

| Dondurulmuş 02C vakası | Sonuç | İstek | Girdi / çıktı tokenı | Hesaplanan USD |
|---|---|---:|---:|---:|
| SKY-JAVA-01 | PASS | 12 | 21.944 / 11.108 | 0,034938400 |
| GPU-NAMESPACE-01 | PASS | 24 | 39.761 / 26.617 | 0,071476415 |

İki koşumda gerçek Qwen uzman ve doğrulayıcı, DeepSeek keşif ve sentez, Embedding-IT parça vektörü kullandı. GPU namespace vakasında yeni sabit Qwen biçimiyle üç uzman çağrısının üçü de geçti. Beş DeepSeek sentez ve bir Qwen inceleme reddi maliyete dahil edildi. Aynı vakada kaynak hash'leri ve yanlış namespace kontrolü ayrı doğrulandı. Açık uçlu 02C kalibrasyonu kapalı kaldı. Repo dışı raporlar `02c-odak-sonuc.local.json` ve `02c-odak-bicim-sonuc.local.json`.

On açık GPU vakasının birleşik gerçek uzman koşumunda `GPU-04`–`GPU-11` geçti. `GPU-03` ve `GPU-NAMESPACE-01` için beklenen uzman iddiası bu birleşik koşumda bulunamadı. Namespace vakasının ayrı olumlu koşumu yukarıdaki tabloda görünür. Birleşik işte 379 deneme ölçüldü. 116 olumsuz deneme de muhasebeye dahil. Toplam 1.160.235 giriş ve 714.034 çıktı tokenı, 2,260456640 USD hesaplanan maliyet görüldü. Cache tokenı bildirilmedi. Modelin eksik veya reddedilen iddiaları kapsama sayılmadı.

| Birleşik GPU işi · rol ve model | Başarılı / reddedilen istek | Girdi / çıktı tokenı | Ölçülen toplam çağrı süresi | Hesaplanan USD |
|---|---:|---:|---:|---:|
| Keşif · DeepSeek-V4.1-Flash-IT | 1 / 0 | 411 / 576 | 3.973 ms | 0,000814500 |
| Uzman · Qwen3.8-27B-IT | 92 / 44 | 478.358 / 388.142 | 1.221.512 ms | 1,406542350 |
| Sentez · DeepSeek-V4.1-Flash-IT | 26 / 69 | 338.509 / 201.722 | 1.519.064 ms | 0,343619100 |
| Doğrulama · Qwen3.8-27B-IT | 123 / 3 | 296.168 / 123.594 | 389.204 ms | 0,509012800 |
| Vektör · Embedding-IT | 21 / 0 | 46.789 / 0 | 4.572 ms | 0,000467890 |

Birleşik GPU işi, ayrı GPU namespace işi ve SKY Java işi aday üretimini tamamladı. Üç adayın manifesti de `ANALYSIS_INCOMPLETE` sınırlamasını korudu. Vaka düzeyindeki gerçek model başarısı ve paket düzeyindeki tam uzman kapsamı ayrı kabul ölçütleri olarak kaydedildi.

Son açık `GPU-03` vakası aynı dondurulmuş hash'lere sahip iki dosyayla, yeni Qwen biçimi ve normal yönetim/worker üzerinden yeniden yürütüldü. İş aday üretti. Resmî vaka sonucu `FAIL_NO_MATCH`. Beklenen kaynak satırı ve hedef için yapısal `reads` bağı `CANDIDATE` olarak doğrulandı. Vakanın ilgili uzman birimi `ANALYSIS_OUTPUT_INCOMPLETE` ile açık kaldı ve bağımsız destekli beklenen model iddiası oluşmadı. 87 çağrının 29'u reddedildi. 273.020 giriş ve 203.223 çıktı tokenı, 802.262 ms toplam çağrı süresi ve 0,663827455 USD hesaplanan maliyet kaydedildi. Cache tokenı bildirilmedi. Önceki başarılı ve yeni hedefli sonuçların vaka bazında birleşimi GPU 13/14, SKY 15/15 ve toplam 28/29 kanıt verir. Tek sürümde birleşik panel kabulü beklemede. Repo dışı kanıtlar `02c-odak-gpu03-sonuc.local.json` ve `02c-gpu03-son-tani.local.json`.

Codex ve OpenCode, GPU Git manifesti `f9498818e8587413a68aa59f3126332559ce29d2388f42870570befab7c85dcd` ve SKY Git manifesti `edd79f940cda2913414a2cd130bef1bf3e9593e3d928577a659a095729bdcf37` ile doğrulandı. İki ayrı salt okunur yerel aday sürecinde Codex, beş aracı başarılı çağırdı ve gerçek hibrit aramada exact ilk sırayı doğruladı. OpenCode iki aday bağlantısını hem sunucu durumunda hem CLI listesinde gördü. İstemci temizlik adımında Windows geçici dizininin silinmesi engellendi. Test süreçleri sonlandı. Kanıt `mcp-son-aday-gercek-istemci.local.json`.

Doğrulanan her adım `TLCSKY-11585` önekiyle Cortex `origin/main` hedefine normal push ile iletildi. F03 kabulü `4eae6b0` ile gönderildi. Son kabul kaydı gönderiminden sonra yerel ve uzak commit eşliği `git-teslim.local.json` ile kaydedildi. Kullanıcının ana çalışma ağacındaki aktif görev düzenlemesi ve IDE dizini korundu.

## 17 Aralık · Veri çıkışı ve yerel yayın dayanıklılığı

| Kontrol | Doğrulanmış yerel sonuç |
|---|---|
| SEC-04 ve SEC-31 | Rol kapsamı eklenmiş istek ve sözleşme dışı araç adları reddedildi. Paket açma sayısı 0. |
| SEC-26 | Yetkili MCP çağrısının JWT'si yakalanan embedding isteğinin başlıklarında ve gövdesinde görülmedi. İstekte ayrı sentetik model hizmeti kimliği kullanıldı. |
| SEC-27 ve CTRL-02 | Kişisel veri biçimli sentetik sorgu için model isteği 0. Otomatik kip yerel aramaya geçti. Açık hibrit isteği `DEPENDENCY_UNAVAILABLE` döndürdü. Meşru teknik sorgu hibrit taşımasına geçti. |
| SEC-28 | Yeniden hesaplanmış manifest/paket özetlerine rağmen şema dışı SQLite görünümü normal yayın kapısında reddedildi. Önceki paket etkin kaldı. |
| SEC-14, Windows | Ayrı sentetik yayın süreci pointer değişiminden hemen önce ve hemen sonra durduruldu. Yeniden açılış önce eski, sonra yeni tam paketi gördü. SQLite bütünlük ve manifest özeti eşliği iki durumda da geçti. Sonlandığı doğrulanan sürecin bıraktığı yayın kilidi kaldırılınca normal yayın yeniden çalıştı. |
| SEC-01, SEC-02, SEC-03 | Eksik, yanlış audience ve süresi geçmiş kimliklerde MCP 401. Paket açma sayısı 0. |
| SEC-06 ve SEC-09 | Gizli ve bulunmayan kanıt aynı hata biçimini verdi. Geniş yetkili öznenin sayfa işareti dar yetkili özneye kabul edilmedi. |
| SEC-15 ve SEC-16 | Değişken sorgu girdisi sözcüksel sözleşmede literal kaldı. Otomatik arama yetki dışı sonucu döndürmedi. 33 tokenlı fixture kaynak sınırına takıldı. |
| CTRL-01 ve CTRL-04 | Doğru yetki görünür kanıtı döndürdü. UTF-8 alıntı 100 karaktere kırpıldığında kaynak ve dönen alıntı özetleri ayrı doğrulandı. Yanıt sözleşmesi ve byte sınırı geçti. |
| SEC-12, SEC-29, SEC-33 ve SEC-34 | Başka adaydan gelen SQLite, imzasız makbuz ve başka anahtarla imzalanan makbuz normal yayın girişinde reddedildi. Güncel pointer değişmedi. Etkin paketin SQLite bütünlüğü geçti. |
| SEC-08, SEC-10, SEC-24 ve SEC-29 | Dar yetki, gizli ara düğüm üzerinden görünür hedefe erişemedi. Normal artımlı fixture'da eski nesne ve türevleri, FTS ve vektör kümesinden kalktı. Arşiv üye/toplam byte ve XML derinlik sınırları geçti. Doğru dosya özetiyle sunulan bozuk FK'lı SQLite da reddedildi. |

Ayrı runtime sözleşme ve MCP regresyonu 17/17, yönetim yayın regresyonu 5/5. Yönetim genel regresyonu 232 koşumdan 222 başarı ve runtime ortamında ayrıca geçirilen 10 atlama kaydetti. Sentetik normal yönetim onay ve yayın regresyonu, ayrı runtime sürecinde MCP çağrısıyla ayrıca geçti. Repo dışı doğrulamalar `yerel-yayin-surec-kesintisi.local.json`, `yerel-izolasyon.local.json`, `yerel-yayin-butunlugu.local.json`, `yerel-artimli-guvenlik.local.json` ve `yerel-graf-kapsami.local.json` dosyalarında. Yerel TLS, yönetim ve tedarik zinciri kanıtları ayrı kayıtlarda tutulur.

## 17 Aralık · Oracle Git DDL ve yeniden kullanım

Aşama 08 devamı doğrulanan `dd5326c` tabanından yürütülüyor. v14 yapısal derlemesi normal API ve worker ile v13'ün kaynak snapshot'larını kullandı. Her iki aday için kaynak envanteri, içerik hash'i, görünürlük politikaları, manifest, SQLite ve FTS doğrulandı. GPU'da önceki 61.627, SKY'da önceki 47.648 nesnenin kimlikleri ile bütün önceki ilişki ve kanıt kimlikleri eşleşti. Çapraz uygulama ilişkilerinde doğrulanmamış bir yol `VERIFIED` durumuna yükselmedi.

| Zorunlu kaynak | v13 açık kayıt | v14 açık kayıt |
|---|---:|---:|
| GPU backend | 32 | 32 |
| GPU Git DB | 12.828 | 9.042 |
| GPU frontend | 34 | 34 |
| GPU Partner UI | 25 | 25 |
| GPU ODI 11g | 4 | 4 |
| GPU ODI 12c | 3 | 3 |
| SKY backend | 8 | 8 |
| SKY Git DB | 27.802 | 21.544 |
| SKY frontend | 772 | 772 |

Oracle view başlığı ve indeks hedefi için kaynak konumu korunur. Kolon dönüşümünde yalnız ayrıştırılmış ve bağlanabilen girişlerden görünüm kolonuna yönlü kanıt üretilir. Export envanter ve durum JSON'ları, yorum ve GRANT kayıtları teknik dosya envanterinde izlenir. Bu teknik kayıtlar etkin iş yetkisi üretmez. Belirsiz kolon, dinamik SQL, sınırları aşılan DDL ve çözülmeyen referanslar açık kalır. Normal yayın kapsamı GPU için 6, SKY için 3 zorunlu engelle `PACKAGE_COVERAGE_BLOCKED` döndürdü. SKY ODI `OUT_OF_SCOPE`.

| v14 yapısal aday | Uygun parça | v13 ile aynı vektör girdisini taşıyan parça | v13'e göre yeni eşsiz girdi | Süre |
|---|---:|---:|---:|---:|
| GPU Git | 64.027 | 61.498 | 2.529 | 100,237 sn |
| SKY Git | 51.246 | 46.879 | 4.367 | 93,774 sn |

Yapısal koşumda model isteği 0. Sabit derleme girdilerinde derleyici değiştiğinde yeni iş oluştuğu, uyumlu doğrulanmış vektörlerin çağrısız kopyalandığı ve yeni dağıtımda gerçek isteğe karşılık gelen test taşımasının çağrıldığı ürün akışı regresyonuyla doğrulandı. Vektör uyumu ön işleme, boyut, model kimliği, görünürlük ve birebir girdi üzerinden denetlenir. Ölçüm ve kaynak koruma kanıtları repo dışında `08-final-20261217/yayin-engelleri-v14-yapisal.local.json` ve `yayin-engelleri-v14-fark.local.json` dosyalarındadır.

## 17 Aralık · Oracle kısıt ve ek log kanıtları

v15, Oracle export DDL'lerinde açık kısıt durumunu, supplemental log grubu ve üyelerini, basit indeks kolonlarını kaynak konumuyla kaydetti. Eksik log kolonu ve ifade tabanlı indeks için açıklık kaydı korunur. Aynı sabit girdilerin normal yapısal işinde GPU DB v14/v15 açık kayıtları 9.042/9.071, SKY DB kayıtları 21.544/21.531. Yeni kısıt ve indeks bağlarının çözülemeyenleri kapsama yansır. GPU'da önceki 63.939 ve SKY'da 51.172 nesne ile bütün önceki ilişki ve kanıt kimlikleri korundu. GPU ve SKY kaynak engelleri sırasıyla 6 ve 3. v15 uygun parça sayısı GPU Git 64.479 ve SKY Git 52.806. Yapısal koşumun model isteği 0. [Aday ve fark kanıtı](#17-aralık--oracle-git-ddl-ve-yeniden-kullanım)

Sabit SKY frontend Git revizyonunda bir Next.js yönlendirme kuralı bulundu. Ayrıştırılan 590 sabit çağrının hiçbiri kuralın kaynak önekine girmedi. Bu kuraldan seçili backend'e bağ çıkarılmadı. GPU ODI 11g için karşılaştırılan ikinci yerel export, seçili export ile farklı SHA-256 ve kayıt kümesine sahip. İki exportta da 35 açık yapısal referans var. Aynı yerel XML anahtarında boş olan bir hedef kimliği ikinci exportta doldurulmadı. Seçili 11g ve 12c kapsamları korunur. Karşılaştırmalar repo dışında `sky-yonlendirme-v15.local.json` ve `odi-tamamlayici-fark.local.json` dosyalarında bulunur.

Yönetim regresyonunda 225 koşumdan 218'i başarılı. Runtime bağımlılığına ait 7 atlanan test ayrı ortamda 14/14'ün içinde geçti. TypeScript/Vite ve iki gerçek adayın 320, 1.440 ve 1.920 pikselde açık/koyu tema kontrolleri geçti. Edge 60 görüntüde yatay sayfa taşması görmedi ve tema klavyeyle değiştirildi. Codex iki ayrı etkin yerel pilotta beş aracı çağırdı. OpenCode 2.5.1 her iki bağlantıyı hem sunucu API'sinde hem CLI sonucunda `connected` gösterdi. Yerel TLS 1.3 pilotunda test CA'sı ve yetki retleri doğrulandı. Bu iki istemci ve TLS kanıtı geniş adayların yayın onayı yerine geçmez.

## 17 Aralık · Tam Git indeksi ve model planı

Normal yönetim API ve worker ile v15 Git adayları önceki doğrulanmış tam indeksi yeniden kullandı. SQLite, FTS, kaynak hash'i, görünürlük, manifest ve normalize 1.024 boyutlu vektörler bağımsız denetlendi. Değişikliksiz artımlı iş iki projede de aynı adayla sonuçlandı. Yeni paket ve model çağrısı 0. Geniş iki aday için normal onay `PACKAGE_COVERAGE_BLOCKED` döndürdü.

| v15 Git adayı | Uygun parça / vektör | v14'ten yeniden kullanılan parça | Yeni eşsiz girdi | Ölçülen istek | Girdi tokenı | Hesaplanan USD |
|---|---:|---:|---:|---:|---:|---:|
| GPU | 64.479 / 64.479 | 63.970 | 509 | 16 | 48.319 | 0,000483190 |
| SKY | 52.806 / 52.806 | 50.925 | 1.881 | 59 | 173.883 | 0,001738830 |

GPU v15, 1.024 boyutta önceki 63.476 vektör tarama kapasitesini aştı. Tarama bileşen bütçesi 100 milyonla ve azami satır sınırı 100 binle sınırlı. Üç saniyelik işlem sınırı, kapsam filtresi, exact önceliği ve bağımlılık davranışı korunur. İlk tam GPU/SKY hibrit tekrarı 12/12 olumlu ve 4/4 olumsuz verdi. 05'in GPU/SKY Git ile eşleşen ODI vakalarında exact 8/8, ilk beş 21/21, kaynak kanıtı 21/21 ve olumsuzlar 4/4. Üç DEV vakası bu ilk koşumda çalıştırılmadı. Aynı dağıtım ve sabit girdiyle 35 önceki sorgu vektörü doğrulanarak kullanıldı, iki taze sorgu isteği geçti.

Yeni uzman planı, Oracle nesnelerini dosya klasörü yerine aynı kaynak, şema, görünürlük ve uzman atamasıyla bir araya getirir. Kanıtlı basit indeks, sequence ve ek log grubu tanımları katalogda kalır. Belirli nesne türüne açıkça atanmış uzman, o türü analiz etmeye devam eder. Önceki iş planları kendi kayıtlı politikalarıyla sürer.

| Gerçek v15 kapsamı | Önceki uzman paketi | Yeni uzman paketi | Yalnız yapısal muhasebeye geçen nesne |
|---|---:|---:|---:|
| GPU Git | 7.799 | 6.214 | 1.008 |
| SKY Git | 7.176 | 4.635 | 1.985 |

Bu ölçüm gerçek aday planlarına aittir. Model çağrısı 0. Tam anlamsal sonuç için ayrı gerçek uzman, sentez ve inceleme koşumu gerekir. Yönetim testlerinde 227 koşumdan 220'si geçti, 7 ayrı runtime testi izole ortamda karşılandı. Edge birleşik koşumu 14/14. Gerçek v15 yönetim görünümü GPU 16 ve SKY 59 ölçülen çağrıyı gösterdi. 320 piksel koyu temada yatay sayfa taşması gözlenmedi. Kanıt dosyaları `git-vektor-v15.local.json`, `artimli-degisikliksiz-v15.local.json`, `oracle-model-gruplama.local.json`, `mcp-hibrit-kabul-v15.local.json` ve `edge-vektor-v15/kontrol.local.json`.

## 17 Aralık · Üç Git hibrit koşumu ve üretken yanıt

| Tekrar | GPU olumlu | SKY olumlu | Olumsuz | Kritik hata | 05 ilk beş / kanıt | Exact ilk sıra | 05 p95 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | 6/6 | 6/6 | 4/4 | 0 | 21/21 · 21/21 | 8/8 | 1.145,41 ms |
| 2 | 6/6 | 6/6 | 4/4 | 0 | 21/21 · 21/21 | 8/8 | 992,28 ms |
| 3 | 6/6 | 6/6 | 4/4 | 0 | 21/21 · 21/21 | 8/8 | 1.041,68 ms |

İki ayrı aday servisi aynı doğrulanmış GPU/SKY Git v15 paketlerini ve kurumsal embedding dağıtımını kullandı. Üç Oracle ilişkisi `CANDIDATE` derecesini korudu. Beş araç, yanlış proje reddi, kanıt yetkisi reddi, paket sabitleme ve sorgu geçidi zaman aşımı ölçüldü. 05'in dört negatif vakası üç koşumda geçti. Ayrı DEV paketindeki üç tarihsel vaka yukarıdaki 21'e dahil edilmez.

Bağımsız sorgu profiliyle ilk üretken yanıtlarda 14/16 eşleşti. GPU ODI yazma hedefinin katalog etiketi açıkça verildiğinde hedef vakası geçti. SKY yanlış namespace vakasında yapılandırılmış cevap, yanlış adı reddetti ve doğru kanonik aday hedefi kaynak kanıtıyla verdi. Aynı paketler ve beklenenler üzerinde ilk koşum ve odak tekrarları 19 gerçek çağrı, 5.972 giriş tokenı ve 5.027 çıktı tokenı üretti. Cache tokenı bildirilmedi. Bu ölçüm, geniş uzman paketi yerine geçmez.

Qwen biçim değişikliği, yeni işlerde uzman isteğinin JSON alanlarını ve geçerli iddia türlerini sabitler. Yerel denetimler kanıt ve kapsam bağlarını yine denetler. İzinli yönetim geçidinde sentetik şema denemesi 56 giriş ve 151 çıktı tokenıyla `stop` ve beklenen nesne verdi. Gerçek GPU 02C işindeki biçim ve muhasebe kanıtı ayrı izlenir. Repo dışı raporlar `mcp-hibrit-kabul-v15-egress-oncesi.local.json`, `uretken-yanit-kabulu.local.json`, `uretken-yanit-odak-kabulu.local.json`, `uretken-sky13-kabul.local.json` ve `qwen-iddia-semasi.local.json`.

## Aşama 08 · Yayın engellerinin kaynak doğrulaması

14.12.2026 tarihinde `6244423` üzerinden devam edildi. Yönetim API ve worker, aynı sabit GPU Git ve SKY Git snapshot'larından `cortex-structural-v13` adayları oluşturdu. SQLite, FTS, kapsam, manifest ve kaynak hash kontrolleri geçti. Önceki 61.394 GPU ve 46.759 SKY nesnesinin kimlikleri ile önceki ilişki ve kanıt kayıtları korundu. İki adayda da normal onay kapsamı kontrolü `PACKAGE_COVERAGE_BLOCKED` döndürdü.

GPU'da 26 değişken parametreli Java yöntemi ve 202 Spring rotası, SKY'da 23 yöntem ve 282 Spring rotası eklendi. Backend açık bulgu sayısı GPU'da 260'tan 32'ye, SKY'da 313'ten 8'e indi. Toplam 533 ayrıştırma bulgusu giderildi. GPU arayüzlerinde 5, SKY arayüzünde 584 yeni aday HTTP çağrısı bulundu. SKY çağrılarının 582'sinde yol önekinin tanımlandığı ayrı kaynak dosyası kanıtlandı. Seçili backend kaynaklarında birebir yöntem ve yol eşleşmesi bulunmadığından bu çağrılardan uçtan uca ilişki çıkarılmadı.

| Proje ve zorunlu kaynak | Açık bulgu önce → sonra | Yayın engeli için gereken |
|---|---:|---|
| GPU backend | 260 → 32 | Kalan 32 dosya güvenlik filtresine takıldı. Kaynak sahibinden temiz girdiler ya da izinli dışlama kararı gerekiyor. |
| GPU DB | 12.828 → 12.828 | DDL söz dizimi, nesne ve kolon bağı, constraint durumu ve export yönetim JSON'ları için ayrıştırıcı kapsamı açık. Dinamik SQL hedefleri için çalışma zamanı veya kaynak kanıtı gerekiyor. |
| GPU frontend | 34 → 34 | Güvenlik filtresine takılan kaynakların temiz karşılığı, dinamik yolların ve eşleşmeyen hedeflerin sürüme bağlı yönlendirme kanıtı gerekiyor. |
| GPU Partner UI | 25 → 25 | Güvenlik filtresi, dinamik çağrı ve arayüzün hedef backend eşlemesi açık. Temiz kaynak ve dağıtım eşlemesi gerekiyor. |
| GPU ODI 11g | 4 → 4 | 35 açık yapısal referansın arasında XML'de hedef tablo veya kolon anahtarı boş olan kayıtlar var. Hedefleri ve ilgili fiziksel bağlamı içeren temiz Smart Export gerekli. İfade ve dosya kaynağı kapsamı da açık. |
| GPU ODI 12c | 3 → 3 | Sekiz yapısal referansta hedef tablo veya kolon anahtarı eksik. Tam Smart Export ile ifade ve dosya kaynağı kanıtı gerekiyor. |
| SKY backend | 313 → 8 | Kalan sekiz dosya güvenlik filtresine takıldı. Kaynak sahibinden temiz girdiler ya da izinli dışlama kararı gerekiyor. |
| SKY DB | 27.802 → 27.802 | Desteklenmeyen DDL, constraint ve supplemental log ayrıntıları, export yönetim JSON'ları ve kolon bağı kapsamı açık. Dinamik SQL için çalışma zamanı veya kaynak kanıtı gerekiyor. |
| SKY frontend | 772 → 772 | Statik yol çıkarımı arttı. Yolların backend projesi ve dağıtım hedefi doğrulanamadığından çözülmeyen çağrı ve hedefler açık. Gerçek proxy/uygulama sürümü eşlemesi ile filtreye takılan girdinin temiz karşılığı gerekiyor. |

Yayın engeli sayacı zorunlu kaynağı sayar. Kaynağın bazı bulguları giderilse bile diğer bulguları açıkken sayaç değişmez. Tam kurum kabulü için ayrıca güvenilir non-PROD makbuzu ve kurum güvenlik kararı gerekir. SKY ODI, bu tarihsel koşumda açık bir girdi olarak izlenmişti. 17 Aralık kullanıcı kararıyla ilk teslimin kapsamı dışına alındı.

Yönetim regresyonunda 221 koşumdan 214'ü başarılı ve 7'si koşul dışı. Ayrı runtime regresyonu 14/14. Dondurulmuş 12 olumlu ve 4 olumsuz aday vakası yerel sözcüksel MCP koşumunda kaynak kanıtlarıyla yeniden doğrulandı. Üç Oracle ilişkisi `CANDIDATE` derecesini korudu. v12 tam vektör paketleri korunuyor. v13 için aynı girişle yeniden kullanılabilecek GPU 61.473 ve SKY 46.932 parça ile yeni GPU 241 ve SKY 495 eşsiz vektör girdisi ölçüldü. Bu koşumun model isteği 0. v13 tam vektör ve hibrit koşumu açık.

GPU manifest özeti `667912abd7a8cd767055425c3d6301937114ff317a5502d2a4573ce0dc3528a5`. SKY manifest özeti `675329dca8306bcf3409ef68ece21690494e81b3f047fd971a5955904aa91ea2`. Repo dışı kayıtlar `yayin-engelleri-v12-olcum.local.json`, `yayin-engelleri-v13-son-yapisal.local.json`, `yayin-engelleri-v13-son-fark.local.json` ve `yayin-engelleri-v13-son-mcp.local.json`.

## Aşama 08 · Model revizyonu ve 12/4 devam kontrolü

13.12.2026 tarihinde `4848119` üzerinden devam edildi. Kullanıcı model sürümü değiştiğinde LiteLLM dağıtım kimliğinin yenilendiğini teyit etti. Yönetim ve sorgu profillerinin `/model/info` yanıtları aynı `model_info.id` değerini verdi. İki gerçek embedding çağrısının her biri `x-litellm-model-id` başlığında aynı değeri döndürdü. Yönetim bir çağrıda 32 ve sorgu bir çağrıda bir geçerli 1.024 boyutlu Base64 embedding üretti. İki istekte toplam 330 giriş tokenı ölçüldü. Yanıt kimliği eksik veya değişmişken yönetim ve runtime vektör kabul etmiyor. Testler yönetimde 217 koşumda 210 başarılı ve 7 koşul dışı, ayrı runtime'da 14/14. Repo dışı bağlantı kanıtı `onayli-dagitim-smoke.local.json`.

14.12.2026 tarihinde normal yönetim API ve worker ile iki ayrı gerçek adayın tam indeksi doğrulandı. GPU için sabit Git DDL, uygulama ve ODI adayına, SKY için sabit Git DDL ve uygulama adayına bağlı snapshot kullanıldı. GPU'nun ayrı Oracle DEV karma snapshot'ı önceki yapısal kanıtı olarak korundu.

| Aday | Uygun parça / vektör | Eşsiz girdi | Başarılı çağrı | Giriş tokenı | Yayın engeli |
|---|---:|---:|---:|---:|---:|
| GPU Git | 61.482 / 61.482 | 61.473 | 2.023 | 5.403.734 | 6 |
| SKY Git | 46.833 / 46.833 | 46.802 | 1.534 | 3.985.860 | 3 |

İlk GPU denemesinde 59 grup kaydedildi. Gateway 60. istekte `429` döndürdü. Normal devam API'si işi aynı ayarlar ve checkpoint'lerle yeniden kuyruğa aldı. Devam koşumunda istekler tek worker'da en az 1,12 saniye arayla işlendi. GPU 9 ve SKY 31 aynı kapsamlı özdeş girdiyi yeniden kullandı. Başarılı hiçbir grup ikinci kez çağrılmadı. Toplam 3.558 indeks isteğinin 3.557'si başarılıydı. İndeks kullanımına göre yerel fiyat hesabı 0,093895940 USD. Sağlayıcı faturası uzlaştırılmadı.

Her iki adayda 1.024 boyut, L2 normu, dağıtım kimliği, tam kapsam, SQLite ve FTS denetimi geçti. Kaynak, görünürlük, nesne, ilişki, kanıt ve arama girdileri önceki yapısal adaylarla satır düzeyinde eşleşti. Bağımsız yayın kapsamı denetimi iki adayı mevcut yapısal engelleri nedeniyle `PACKAGE_COVERAGE_BLOCKED` ile reddetti.

GPU manifest özeti `214d44816d37972441a1647a880d27a9752bad2d05552725b87417ff45f341d6`. SKY manifest özeti `861125f629c97d8af0d02579c48959e0e3a19ed0adcb549fb5160ea35df7970b`.

| MCP kontrolü | Sonuç |
|---|---|
| Dondurulmuş 12 olumlu ve 4 olumsuz vaka | Her üç ardışık koşumda 12/12 olumlu ve 4/4 olumsuz. İki ayrı yerel aday servisinde beş araç ve gerçek hibrit arama kullanıldı. Kanıt kimliği, kaynak konumu ve özet denetlendi. Üç Oracle referansı `CANDIDATE` derecesiyle kaldı. Yanlış proje ve kaynak kanıtı yetkisi reddedildi. |
| 05 gerçek hibrit arama | Güncel adaylara uygulanabilir 21/21 ilk beş, exact 8/8, önceki kanıt 21/21 ve olumsuzlar 4/4. Üç ODI vakası aynı XML özeti, yerel XML anahtarı, ilişki yönü, erişim kapsamı ve kanıt özetiyle eşlendi. Üç ayrı tarihsel Oracle DEV vakasının konum ve içerikleri seçili GPU Git adayında eşleşmedi. Bu üç vaka gerçek hibritte `NOT_RUN`; 23/24 tam eşik doğrulanmadı. |
| Sorgu modeli kesintisi | İki gerçek aday üzerinde kontrollü zaman aşımında `auto` doğru sözcüksel sonuca indi ve açık `hybrid` isteği `DEPENDENCY_UNAVAILABLE` döndürdü. |

37 farklı sorgu metni gerçek sorgu profili ile birer kez vektörlendi ve toplam 488 giriş tokenı ölçüldü. Tekrarlar aynı sabit dağıtımın doğrulanmış sorgu vektörlerini kullandı. Yerel HTTP arama p95 değerleri sırasıyla 1.004,34, 933,15 ve 931,00 ms. Bu kabul, aday MCP'nin döndürdüğü sonuçları ve kaynak dayanağını kapsar. Geniş paket etkinleştirmesi ve ayrı üretken yanıt puanlaması bu koşumda yapılmadı.

Repo dışı kanıtlar `sabit-vektor-kabul.local.json`, `sabit-vektor-bagimsiz-dogrula.local.json`, `stage05-odi-esdegerlik.local.json` ve `mcp-hibrit-kabul-12-4.local.json`. Son MCP raporunun SHA-256 özeti `39fce75e56100cb8d41e0ab1273f9c46d56795de7960b68139dd0c5ea0d42f1d`.

### Önceki devam kontrolü

13.12.2026 tarihinde `9fe494708edb6528eb24513ed38f353694b04dfe` üzerinden devam edildi. Dondurulmuş 12 olumlu ve 4 olumsuz vakanın SHA-256 değeri değişmedi.

| Kontrol | Durum | Kanıt |
|---|---|---|
| LiteLLM sabit model revizyonu | BLOCKED | Yönetim ve sorgu profilleri, `/model/info` ve `/model_group/info` üzerinden `Embedding-IT` kaydını döndürdü. İki profilde gateway dağıtım kimliği eşleşti. Alt model revizyon alanı ve değişmez checkpoint özeti bulunamadı. Confluence araması eşleşme döndürmedi. Jira sorgusu zaman aşımına uğradı. Dört metadata isteği yapıldı. Model çağrısı 0. |
| Gerçek GPU/SKY tam vektör | BLOCKED | GPU Git ve SKY v12 adayları sırasıyla 61.482 ve 46.833 uygun parça içeriyor. Eşsiz girdiler GPU 61.473 ve SKY 46.802. Sabit revizyonla eşleşen, yeniden kullanılabilir gerçek vektör kanıtı yok. Toplu embedding çağrısı 0. |
| Gerçek yapısal aday MCP | Yerel PASS | Dondurulmuş vakalar ayrı yerel Streamable HTTP servislerinde yayımlanmamış gerçek adaylar üzerinde çalıştırıldı. Üç bağımsız koşumda 12 olumlu ve 4 olumsuz vaka kaynak iziyle eşleşti. Kaynak ve hedef konumları, Git veya XML özetleri, proje kapsamı ve paket sürümü denetlendi. Üç Oracle bağında araç `CANDIDATE` derecesi döndürdü. Beklenen tam ad ve her iki sabit kaynak kanıtı doğrulandı. Yanlış proje ve kaynak kanıtı yetkisi reddedildi. |
| 05 arama regresyonu | PASS | Exact 8/8, önceki kaynak ve ilişki kanıtları 24/24, FTS+graph ilk beş 23/24 ve dört olumsuz 4/4. Kontrollü yerel vektör ilk beş 24/24. p95 134,464 ms. |
| Gerçek hybrid ve etkin geniş paket 12/4 | BLOCKED | Sabit alt model revizyonu ve tam gerçek vektör indeksleri bekleniyor. Geniş adayların yayın engelleri sürüyor. |

LiteLLM dağıtım kimliği yönlendirme kaydını tanımlar. Gateway yöneticisinden bu kaydı değişmez model checkpoint’ine bağlayan sürüm kaydı bekleniyor. [LiteLLM dağıtım ve model grupları](https://docs.litellm.ai/docs/router/learn/deployments_and_model_groups)

Derleyici `cortex-structural-v12`, Oracle AST üzerinden açık tamsayı karşılaştırmalarını ve basit agregaları satır konumuyla sunar. Java’da tamsayı karşılaştırmasına bağlı sabit boolean dönüşü veya istisna, kaynak konumuyla açıklanır. Ham ifade ve istisna iletisi kopyalanmaz. Önceki Java koşul kanıtı ve Oracle ilişki derecesi korunur. Her iki gerçek aday normal API ve worker ile yapısal modda yeniden üretildi. GPU Git manifest özeti `6e2a8066adedbe074e994409b1ad93d07a5d0c990dc423886cecec9059354e3a` ve süre 72,084 saniye. SKY manifest özeti `3e2e55b5f3745ffa21b24e7cc809536eb9ce5b70158c57fa87de28a1c2078375` ve süre 60,180 saniye.

Yönetim `python -m unittest discover` 214 koşumda 208 başarılı ve 6 koşul dışı. Ayrı runtime regresyonu 13/13. Repo dışı kanıtlar `sabit-model-gozlem.local.json`, `gercek-yapisal-v12.local.json`, `mcp-aday-uc-kosum.json` ve `regresyon-05-v12.json` dosyalarında kaydedildi.


## Aşama 08 · Nihai MCP ve yerel kullanım

TLCSKY-11585'in tarihsel başlangıç koşumu, `873c5dc2905a0f492cce877c3b57d681ec8bb1db` tabanından yürütüldü. Oracle snapshot ve artımlı analiz değişiklikleri `0f413c67b1e538049e5df721aeafa7b0b59124f8` üzerinden `origin/main`'e gönderildi. Aşağıdaki kapı sonuçları o koşuma aittir. [17 Aralık nihai teknik kabul](#aşama-08--nihai-teknik-kabul)

Dondurulmuş 12 olumlu ve 4 olumsuz vakanın SHA-256 değeri `b5063c612c7f182464f581872b01836944db2201a0bd88d91d5dbc1c9fca9300`. 05'in 24 olumlu ve 4 olumsuz vakalık giriş özeti `1feda75de86268aa82206908cf0bcf039ad17b9481248f31b1e03d7781d73814`. Kayıtlar proje, kaynak hash'i, kanıt konumu, yön veya koşul, izin bağlamı ve kabul eşiğini içerir. Beklenenler sabit Git nesneleri, bağımsız kaynak incelemesi ve GPU ODI XML'in yerel anahtar kontrolüyle ilişkilendirildi.

| Kapı | Sonuç | Gözlem ve açık koşul |
|---|---|---|
| F01 | BLOCKED | GPU Oracle DEV snapshot'ı, uygulama kodu ve gerçek ODI XML ile normal API/worker akışında yapısal modda yeniden kullanıldı. Bu karma kaynak akışındaki embedding-only ve uzman analizi kontrollü fixture ile geçti. Seçili GPU Git ve SKY Git adaylarında gerçek embedding-only koşumu tamamlandı. Oracle DEV karma adayının gerçek model koşumu ve SKY ODI girdisi açık. |
| F02 | BLOCKED | Seçili GPU Git ve SKY Git adaylarının gerçek indeksleri 61.482/61.482 ve 46.833/46.833 tam. Artımlı uzman adayı temiz referansla eşleşti. Değişikliksiz uzman işinde önceki paket kullanıldı, yeni paket ve çağrı 0. Tam anlamsal kapsam açık. |
| F03 | BLOCKED | Geniş yerel adaylarda gerçek hibrit ve 12/4 kaynak kanıtı üç ardışık koşumda geçti. Önceki gerçek Codex istemcisi, ayrı etkin yerel yapısal pilotlarda aynı beş aracı çağırdı. 05'in uygun 21 vakası gerçek hibritte ilk beşte ve kanıtıyla geçti. Üç ayrı tarihsel Oracle vakasında gerçek hibrit `NOT_RUN`. Geniş etkin paket ve tam 23/24 eşiğinin kabulü açık. |
| F04 | BLOCKED | Ayrı GPU ve SKY yapısal kesitleri, yerel test imzası ve normal aktivasyon kapısıyla pilot edildi. Kapsam engelli geniş adaylar aday kaldı. Kurumun izinli non-PROD sürüm makbuzu ve kurum güvenlik kararı mevcut koşumda doğrulanmadı. |
| F05 | BLOCKED | Yönetim ve ayrı runtime testleri, Vite/TypeScript, Edge ve bağımlılık kontrolleri kaydedildi. Tam kabul üçlemesi için F02–F04 bekleniyor. |

### Gerçek paket ve model muhasebesi

| Kapsam | Aday manifest SHA-256 | Kaynak | Nesne | İlişki | Kanıt | Uygun parça | Eşsiz embedding girdisi | Yapısal engel |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| GPU Git DDL, uygulama ve ODI | `d22d899587b0a5a660830fd50b244c2701adf5ab0ac66d7b851feecf0d9a5c` | 7 | 61.394 | 82.299 | 116.167 | 61.482 | 61.473 | 6 |
| GPU Oracle DEV, uygulama ve ODI | `5b32f8218275c7daabd6a8491d6daac8530f41a3c340c6cca2b9c37fa2df12439` | 7 | 62.733 | 88.562 | 160.460 | 62.893 | 62.880 | 6 |
| SKY Git DDL ve uygulama | `0dfd1c24179452300b0411b7f1f164a4685c0a2397e6af29c814949ac8652e9c` | 3 | 46.759 | 61.880 | 80.740 | 46.833 | 46.802 | 3 |

GPU Git koşumu 95,016 saniye, GPU Oracle karma koşumu 105,926 saniye ölçüldü. SKY adayı ve sayaçları yönetim kayıtlarından yeniden doğrulandı. İlk katalog denetimindeki alan hatası nedeniyle SKY için güvenilir duvar süresi çıkarılmadı. Oracle karma tekrarında ilk edinim zamanı pakette korundu. Üç yapısal işte model isteği 0. 04A.1'deki 751 kısmi DDL, 04B'deki 274 açık ODI kaydı ve onaylı tek Oracle gövde dışlaması açıklanan kapsam sınırlarıdır. SKY ODI export'u ve ayrı belge kapsamı için yeni girdi yok. SKY ODI `NOT_RUN`. GPU ODI 11g ve 12c hash'leri, seçilen 5 checkout revizyonu, aday kaynak hash'leri ve ayrıştırma sayaçları yerel kanıtta bulunur.

LiteLLM `Embedding-IT`, yönetim ve sorguda aynı gateway dağıtım kimliğini bildirdi. Yönetim 5 sentetik metni tek çağrıda 1.024 boyutla döndürdü, 36 giriş tokenı ve 337,2 ms ölçüldü. Sorguda 1 girdi, 8 token ve 192,5 ms ölçüldü. Alt model revizyonu ve sağlayıcı fatura tutarı bildirilmedi. Sabit revizyonla uyumlu yeniden kullanılabilir vektör kanıtı mevcut adaylarda yok. Ölçülen batch 5 ile GPU karma adayında 12.576 ve SKY adayında 9.361 yeni çağrı planlanır. GPU Git DDL alternatifi tek başına 12.295 çağrı gerektirir. Bu sayılar ölçülen batch üzerinden plan tahminidir. Toplu iş ve canlı completion başlatılmadı.

### Protokol, aday araması ve arayüz

İki küçük gerçek DDL kesiti normal yönetim API/worker ile derlendi, ayrı test imzasıyla normal kapıdan etkinleştirildi ve ayrı runtime CLI süreçlerinde çağrıldı. Üç yeni HTTP oturum çiftinde beş araç, exact bulma, ilişki yönü, kanıt, yanlış proje/paket ve kaynak kapsamı reddi tekrarlandı. Süre proje başına 90–125 ms. Model çağrısı 0. Yerel test makbuzuyla üç ardışık protokol koşumu, yayıma uygun küçük DDL kesitlerini kapsar. Codex CLI 0.177.4 app-server, aynı iki yerel runtime'ı kendi yapılandırmasından açtı. Her projede beş aracı listeledi ve beş gerçek çağrı zinciri yürüttü. Model çağrısı 0. OpenCode 2.5.1 ise iki yapılandırılmış sunucuyu listelemedi.

05 regresyonunda yeni GPU ve SKY yapısal adayları ile sabit gerçek Oracle ve ODI alt korpusları kullanıldı. Exact 8/8, FTS+graph Recall@5 23/24, dört negatif 4/4 ve p95 142,619 ms. Bir GPU sınıfına eklenen parser kanıtı, eski iki kanıtın kimliğini veya içeriğini değiştirmedi. Kontrollü deterministik vektör ile ilk beş 24/24. 08'in aday tanısında GPU ODI yazım bağı ve SKY HTTP işlemi kaynakla eşleşti. Kalan 10 olumlu vakada beklenen koşul, hesap veya kaynak bağı statik adaydan kanıtlanamadı. Nihai cevaplar puanlanmadı. İki şema ayrımı negatifi geçti. İki dinamik vakada kapsam uyarısı görüldü. Uyarı cevabın doğruluğu yerine sayılmadı.

Yönetim `python -m unittest discover` 211 koşum, 205 başarılı ve 6 koşul dışı. Ayrı runtime `python -m unittest tests.test_t01 tests.test_t10` 13/13. Oracle, artımlı derleme ve yarışan yayın/geri dönüş son regresyonu 30/30. TypeScript ve Vite derlemesi geçti. Edge'de standart yönetim 13/13, sürüm akışı 1/1 ve Oracle/analiz fixture 3/3 ayrı test sunucularında geçti. İki gerçek projede beş ekran, 1440/1920/320 genişlik ve açık/koyu tema için 60 görüntü, klavye ile tema değiştirme ve yatay sayfa kaydırması denetlendi. Yönetim ve runtime `pip check`, sabit Python bağımlılıklarında `pip-audit` ve UI için `npm audit` çalıştı. Taranan sürümler için araçlar bilinen açık bildirmedi. Yönetim, runtime ve UI CycloneDX kayıtları yerel kanıta yazıldı. Container, kurum CI, güvenlik komitesi ve gerçek sürüm makbuzu `NOT_RUN`.

### K01–K22 ve G01–G13 izlenebilirliği

| Kimlik | Durum | Güncel dayanak |
|---|---|---|
| K01, K02, K03, K04 | Yerel PASS | Beş araç, iki bağımsız süreç, yabancı paket reddi ve current-only testleri. Partner bileşenleri GPU adayında yer aldı. |
| K05, K06, K07, K08 | Yerel PASS | İmzalı yerel makbuz, paket hash/SQLite/FTS doğrulaması ve runtime import denetimi. Yeni canlı Oracle edinimi veya iş verisi erişimi yapılmadı. |
| K09 | Yerel PASS / kurum NOT_RUN | Ayrı FastMCP HTTP kimlik, Host, Origin ve araç şema testleri. Kurum taşıma/kimlik altyapısı sınanmadı. |
| K10, K11, K12, K13, K14 | Yerel PASS | Edge, hash'e sabitlenmiş checkout, tekrar eden iş, lease/ilerleme ve model çağrı muhasebesi testleri. Gerçek fatura uzlaştırması açık. |
| K15 | Yerel PASS | Kullanıcı teyidi, iki profilin katalog ve gerçek yanıt kimliği eşleşmesi ve her yanıtta dağıtım özeti denetimi. |
| K16 | KISMİ | DDL ve ODI yapı/kanıt sayaçları, 05 kaynak kanıtı. 751 kısmi DDL ve 274 ODI açık kayıt korunuyor. |
| K17, K18 | Yerel PASS / kurum NOT_RUN | Yetki ve kapsam, SQLite/FTS, ZIP/XML/path, geçit, kaynak girişi ve sır sızıntısı negatifleri. Kurum ağ ve işletim politikası doğrulaması açık. |
| K19, K20 | Yerel PASS | Türkçe kabul kaydı, normal girişlerin kullanım ve duruş koşulları. |
| K21 | NOT_RUN | Kurum güvenlik komitesi kararı görülmedi. |
| K22 | Yerel PASS | Query kesintisi fixture, açık hybrid isteğinde bağımlılık hatası ve iki süreçte modelden bağımsız arama. |
| G01, G02, G03 | Yerel PASS | Hash/FK/FTS, artımlı eşdeğerlik ve silme, proje/rol/kanıt/cursor izolasyonu. |
| G04 | KISMİ | Yerel güvenlik negatifleri geçti. [Güvenlik vakalarının](../sozlesmeler/guvenlik-kabul.csv) bütününün tek aynı koşumda çalıştığı kanıtlanmadı. |
| G05 | KISMİ | Gerçek kaynak envanteri ve yapısal adaylar işlendi. Kaynak kapsamı ve çıkarım boşlukları var. |
| G06 | Yerel PASS | 05 exact 8/8, 24/24 beklenen kanıt korundu. |
| G07 | KISMİ | FTS+graph 23/24, kontrollü vektör 24/24. Seçili iki adayda tam gerçek indeks ve uygulanabilir 21/21 vaka gerçek hibrit. Üç ayrı tarihsel Oracle vakası, tam eşik ve kurum kullanımı açık. |
| G08 | KISMİ | 08'in 12 olumlu ve 4 olumsuz kaynak kanıtı gerçek aday MCP'de üç kez geçti. Geniş etkin paket ve ayrı üretken yanıt değerlendirmesi açık. 02C `PAUSED_BY_USER`. |
| G09, G10, G11 | Yerel PASS | Kullanım/eksik sayaç, lease/fencing ve Edge kontrolleri. Kurum fatura ve tarayıcı matrisi açık. |
| G12 | KISMİ | Yetkili LiteLLM smoke ve sabit gerçek yerel kaynaklar. Yeni Bitbucket canlı smoke ve kurum ağ denetimi `NOT_RUN`. LDAP/SSO kapsam dışı. |
| G13 | Yerel PASS / kurum NOT_RUN | Ayrı test imzası, önceki paket koruması, yanlış paket ve eksik kanıt retleri. Kurum makbuzu ve PROD kapsam dışı. |

Aşama 08'in repo dışı kanıt dizini `%LOCALAPPDATA%/cortex/kanit/08-final-20261213`. Dondurulmuş set, gerçek kaynak revizyonları, aday paketleri, ayrı runtime pilotu, ekran görüntüleri, benchmark ve bağımlılık sonuçları orada korunur. Ortak standart kaynak kopyası yerel kurulumdan okundu. Kurulum bir Git çalışma ağacı olarak sunulmadığından ortak skill commit'i bağımsız doğrulanamadı.

## Aşama 04A.1 · Tam şema kabulü

TLCSKY-11585, 13.12.2026. Ürün tabanı a6ed5c0 ve bağlı çalışma ağacındaki 04A.1 kod/sözleşme farkı. Canlı edinim farkının SHA-256 değeri eddc7deff01394442a3b0e73e94afb166792f67f19b58b13581e4a06073c1690. İlk yerel ayrıştırma turunun kod ve sözleşme farkı 9fe4269ea08e00c0a57814946f13341a68c3333b0a4871223ee20210ef8d2173. Bu inceleme sonunda kod ve sözleşme farkının SHA-256 değeri 5fe32d5899118299a0e1af0cf41ef61805ba12b1cd86b9f37b499f642c109ead.

| Kapı | Durum | Kanıt |
| --- | --- | --- |
| S01 | PASS | İki şemada 1.502 seçili tanım ve bir destek dışı nesne. Worker 1.502 DDL isteğiyle 1.500 tablo, paket spec ve body üretti. Ayrı 25 CLOB vakası eski 2 MB tek dosya ve 48 MiB toplam sınırını aştı. Snapshot üzerinden tablolardaki son kolon ve kanıt doğrulandı. |
| S02 | PASS | Üç ayrı küçük koşumun her birinde dört test geçti. Sayfa sınırı, bağlantı hatası, worker kesintisi ve aynı işte devam, eski lease reddi, iptal ve nesne zaman aşımında önceki tam adayın korunması kapsandı. Mevcut vaka, metadata değişimini ve DDL çağrısı açmayan kaynak kontrolünü ayrıca doğruladı. |
| S03 | PASS | Canlı GPU DEV'de onaylı kapsamdaki 2.568 tanımın tamamı normal yönetim işi üzerinden edinildi. Altı uzak Oracle başvurusu içeren tek gövde, kaydedilen kullanıcı kararıyla kapsam dışı ve pakette bulunmuyor. Katalogdan 12 örneğin tablo, kolon, DDL kanıtı ve ilişkileri doğrulandı. Model çağrısı sıfır. |
| S04 | PASS | Yönetim ortamında 183 test, 178 PASS ve runtime'a ayrılan 5 vaka. Son fiziksel Oracle nitelik düzeltmesi ayrıca 27 Oracle ayrıştırıcı testiyle doğrulandı. İzole runtime'da beş test ve beş MCP araç sözleşmesi geçti. GPU da9b8ac06ebe ve SKY 9891bd89 sabit DDL örnekleri geçti. TS/Vite PASS ve Edge 14/14. 320, 1.440 ve 1.920 piksel açık/koyu Oracle diyalog kanıtları incelendi. Yönetim ve runtime pip check geçti. |

Yönetimde python -m unittest discover -s tests -q, runtime'da python -m unittest -q tests.test_t10 çalıştırıldı. Küçük senaryolar tests.test_oracle_metadata modülünde seçili dört vaka için python -m unittest ile üç bağımsız yönetim sürecinde geçti. UI dizininde npm run build ve CORTEX_UI_ORACLE_FIXTURE=1 ile npx playwright test oracle-metadata.spec.ts management.spec.ts revision-acceptance.spec.ts --workers=1 çalıştırıldı. Yalnız mevcut Vite paket boyutu uyarısı kaldı.

GPU DEV koşum kanıtı %LOCALAPPDATA%/cortex/kanit/04a1-gpu-dev-20261213 altında. Edge kanıtı %LOCALAPPDATA%/cortex/kanit/04a1-edge-regresyon altında. Gerçek Oracle koşumunda kullanılan Thin sürücüsü 26.0.0. Ayrı yönetim/Edge regresyonu uygulamanın sabit 26.2.0 sürümüyle koştu. İlk canlı deneme 235,347 saniyede 110 bağlantı oturumu, 11 envanter sayfası ve 1.145 DDL isteği kaydetti. Bir nesnenin üç zaman aşımı işi durdurdu. Aynı işin devam koşumu 493,648 saniyede 152 oturum, 22 envanter sayfası ve 1.452 DDL isteğiyle aday paketi üretti. Sağlam nesne kayıtları yeniden kullanıldı. Oracle canlı ediniminde ve yerel replay'de gerçek model çağrısı sıfır. Snapshot 3.751.576 bayt, canlı aday 138.869.220 bayt. Ayrıştırma sürerken örneklenen en yüksek çalışma kümesi 138.186.752 bayt. Tek SCN kanıtı yok.

Canlı adayda 1.234 DDL ayrıştırıldı, 880 DDL kısmi ve 455 DDL desteklenmeyen durumda kaldı. Aday 28.185 nesne, 26.232 ilişki ve 27.329 DDL kanıtı taşıdı. GPU DDL da9b8ac06ebe referansındaki 12 örnek canlı envanterde vardı. İlk adayda dört tablo aynı kolon kümesi, DDL kanıtı ve graph ile yönetim API'sinden doğrulandı. Paket kapsamı Genel Bakış ile eşleşti. Kaynak okuma yetkisi çıkarılmış kullanıcıya edinim toplamı gösterilmedi.

Oracle FORCE/EDITIONABLE view, DECLARE içeren trigger, STORAGE ve USING INDEX/COMPUTE STATISTICS içeren tablo tanımları için ayrıştırıcı düzeltildi. Aynı değişmez canlı snapshot'ı yerel derleyicide 32,057 saniyede tekrar işlemek 32.443 nesne, 35.102 ilişki ve 30.085 DDL kanıtı üretti. Desteklenmeyen tablo sayısı 253'ten 49'a düştü. On iki örneğin tablo ve kolon kümeleri son adayda eşleşti. Kalan 49 tabloda kısıt, sözdizimi ve fiziksel bölümleme/LOB boşlukları açık. Beş nesne Oracle sözlüğünde invalid göründü. Korunan 35 DDL ve ayrıştırıcı boşlukları nedeniyle S03 kapanmadı. Yerel tekrar koşumu Oracle sorgusu açmadı ve yayımlanmadı.

Sonuç dosyaları sonuc.json, katalog-orneklem.json, parser-replay-storage.json ve parser-replay-orneklem.json. Canlı aday workspace-live/packages altında. Son yerel ayrıştırma adayı parser-replay-storage altında. Hassas içerikler ve kaynak kapsamı ayrıntıları repo dışındaki kanıt alanında kaldı. 04A.1 için commit ve push tamamlanma kapısına bağlı. 04B ve sonraki aşamalar bekliyor.

### S03 hedefli inceleme ve yerel yeniden derleme

Önceki adayın 35 dışlanan nesnesi onaylı GPU DEV Oracle profilinden yeniden incelendi. Eski regex 32 tanımda yalnız yorumda, iki tanımda yorum ve literal içinde, bir tanımda yalnız literal içinde eşleşti. Statik bağımlılık sözlüğünde bu nesneler için uzak başvuru görünmedi. Üç paket gövdesinin çok satırlı literallerinde SQL sözdizimi işaretleri vardı. Eşleşmeler e-posta biçiminde değildi. Dinamik başvuru kesin olarak dışlanamadığı için üç gövde koruma filtresinde kaldı. [Oracle sözcük birimleri](https://docs.oracle.com/en/database/oracle/oracle-database/19/lnpls/lexical-units.html)

Yalnız normal Oracle yorumları içinde eşleşen yorum içeriği satır konumunu koruyan boşluklarla maskelendi ve sonuç yeniden güvenlik taramasından geçti. Güvenlik anahtar sözcükleri ve sır imzaları ham girdide kontrol edildi. Literal, optimizer hint ve belirsiz sözcük sınırı örnekleri ret regresyonunda kapsandı. Aynı 35 nesne normal Oracle nesne edinim işlevinden geçirildiğinde 32 temizlenmiş tanım ve üç dışlama gözlendi. Her kayıtta kimlik ve metadata işareti edinimden önce ve sonra kontrol edildi. Bu işaretler tek SCN veya ham içerik eşliği kanıtı değildir.

Ayrıştırıcı, aralık bölümleme ve LOB depolaması içeren tablolarda mantıksal kolonları, silme eylemli yabancı anahtarlarda başvurulan tabloyu, Oracle identity ve sanal kolonlarda tanımlanan kolonları koruyor. Aynı tablo için gelen ek indeks ve anahtar DDL'inin etkisi açık kapsam olarak kaydediliyor. Fiziksel yerleşim, kimlik ayarları ve ek DDL boşlukları kanıtta görünür. [Oracle CREATE TABLE](https://docs.oracle.com/en/database/oracle/oracle-database/19/sqlrf/CREATE-TABLE.html) · [Oracle kısıt sözdizimi](https://docs.oracle.com/en/database/oracle/oracle-database/19/sqlrf/constraint.html)

İlk snapshot ve 32 temizlenmiş tanımla yapılan yerel yeniden derlemede önceki 49 tablonun tamamı yapısal olarak ayrıştırıldı. GPU DDL referansındaki 12 tablonun kolon kümeleri tekrar eşleşti. 1.817 DDL ayrıştırıldı, 749 kısmi kaldı ve korunan üç paket gövdesinin içeriği pakete girmedi. Aday 33.759 nesne, 44.625 ilişki ve 30.535 DDL kanıtı taşıdı. Önceki yerel adaydan hiçbir nesne kaybolmadı. Canlı işlemler 35 sınıflandırma, üç literal kontrolü ve 35 hedefli yeniden edinimle sınırlı kaldı. Yerel derleme 38,94 saniye sürdü ve Oracle çağrısı açmadı. Her iki doğrulamada gerçek model çağrısı sıfır.

Yönetim regresyonunda 190 testin 185'i geçti ve izole runtime'a ait beş test ayrı koşumda geçti. Oracle ayrıştırıcı, filtre negatifleri ve normal worker'da güvenli snapshot yazımı için son hedefli koşum 35/35 geçti. Üç filtre ve worker güvenlik vakası üç bağımsız ardışık süreçte 3/3 geçti. Gerçek şema kabulü için son aday hâlâ PARTIAL. Commit, push ve 04B geçişi S03'ün kapanmasına bağlı.

Takip kanıtları %LOCALAPPDATA%/cortex/kanit/04a1-gpu-dev-20261213 altında s03-filtre-inceleme.json, s03-literal-inceleme.json, s03-hedefli-edinim.json ve s03-kapsam-tekrar.json dosyalarında. Son yerel paket s03-kapsam-tekrar dizininde. Ölçümler ham Oracle tanımlarını, kişisel verileri ve iç bağlantı değerlerini içermez.

### S03 optimizasyon ipuçları ve son gövde

İki paket gövdesinin SQL literallerindeki bütün eşleşmeler optimizer hint içindeki Oracle sorgu bloğu niteleyicilerine aitti. Bilinen sorgu bloğu biçimi doğrulandıktan sonra bu hint yorumu satır ve sütun konumu korunarak maskelendi. Uzak yönlendirme hint'leri, bilinmeyen niteleyiciler ve SQL metninde kalan herhangi bir @ işareti bu maskeye alınmaz. Yeniden edinilen iki gövdenin literal davranışı güvenli pakette kısmi olarak işaretlendi. [Oracle sorgu bloğu söz dizimi](https://docs.oracle.com/en/database/oracle/oracle-database/19/sqlrf/Comments.html)

Son gövde, dinamik SQL metninin FROM ifadelerinde altı adet şema ve nesne nitelemeli veritabanı bağlantısı başvurusu içeriyor. Bu bulgu ham adlar veya erişim değerleri saklanmadan yalnızca sözdizimiyle doğrulandı. Hedefli Oracle koşumu iki güvenli gövdeyi edindi ve bir gövdeyi mevcut güvenlik kuralıyla dışarıda bıraktı. Gerçek model çağrısı sıfır. [Oracle uzak nesne söz dizimi](https://docs.oracle.com/en/database/oracle/oracle-database/19/sqlrf/Syntax-for-Schema-Objects-and-Parts-in-SQL-Statements.html)

Son yerel aday 2.569 seçili tanımın 2.568'ini içeriyor. Bunların 1.817'si ayrıştırıldı ve 751'i kısmi ayrıştırıldı. Paket gövdesi düzeyindeki tek içerik dışlaması nedeniyle S03 açık. Önceden ayrıştırılamayan 49 tablonun tamamı yerel adayda temsil edildi ve sabit 12 tablonun kolon kümeleri eşleşti. Son derleme 37,554 saniye sürdü. Önceki yerel adaydan nesne kaybı yok. Son yerel derleme s03-kapsam-son adlı çalışma kanıtıdır. Hedefli kayıtlar %LOCALAPPDATA%/cortex/kanit/04a1-gpu-dev-20261213 altındaki s03-optimizer-kapsam.json ve s03-uc-govde-edinim.json dosyalarındadır. Oracle ayrıştırma ve edinim paketi 49/49 geçti. Son sorgu bloğu düzeltmesinin üç güvenlik vakası üç bağımsız süreçte 3/3 geçti. İzole MCP testleri 5/5 geçti. Son kod ve sözleşme farkının SHA-256 değeri ac7fb031f1a97fc7be9d0aad5e4df6251ca385bbbdeafc1ab0538f237c38216a.

### S03 onaylı kapsam kabulü

Kullanıcının açık kararı, altı uzak Oracle başvurusu içeren tek paket gövdesini bu kabul kapsamının dışında bıraktı. Karar repo dışındaki s03-kapsam-karari.json kaydında, önceki sözlük envanterinin kimliği ve ilgili nesnenin sürüm özetiyle bağlıdır. Güvenlik filtresi çalışmaya devam ediyor. Gövdeye DDL isteği açılmadı ve adayda gövde dosyası bulunmadı.

Güncel Oracle koşumu normal yönetim API'sinden başlatıldı ve worker üzerinden tamamlandı. 2.753 nesne görüldü. 174 destek dışı tür, 10 dahili nesne ve bir kullanıcı onaylı gövde dışlaması, toplam 185 kapsam dışı kayıt olarak muhasebeleştirildi. Kapsamdaki 2.568 tanımın tamamı edinildi. İlk 600 işlenmiş kaydın 598'i kalıcı olarak tutuldu. İki yorum sınırı vakası düzeltilerek aynı iş lease değişiminden sonra sürdürüldü. Devam koşumu 1969 DDL isteği, 22 sözlük sayfası ve 189 bağlantı oturumu kaydetti. Devam, ayrıştırma ve örnek doğrulama 613,33 saniye sürdü.

Paket doğrulanmış 33.862 nesne, 46.305 ilişki ve 30.535 DDL kanıtı taşıyor. İncelenen 12 tablonun kolon kümeleri GPU DDL da9b8ac06ebe referansıyla eşleşti. Genel Bakış edinim toplamını yansıttı. 1.817 DDL tam, 751 DDL kısmi ayrıştırıldı, desteklenmeyen DDL sayısı sıfır. Ayrıştırma ve lineage sınırlamaları adayın yayın kapsam kayıtlarında duruyor. S03, onaylı metadata edinimi için geçti.

Son yönetim regresyonunda 196 testin 191'i geçti. İzole runtime'a ait beş test kendi ortamında geçti. Onaylı dışlama ve yorum güvenliği vakaları üç bağımsız süreçte 3/3, Edge Oracle akışı 1/1 ve TS/Vite geçti. Gerçek model çağrısı sıfır. Ürün kodu ve sözleşme farkının SHA-256 değeri e884fa96f9f03d0a2586e0ec5c1d317eb3e7c01b6fca9517aa82dc85a833e8ef. Kanıt ve aday %LOCALAPPDATA%/cortex/kanit/04a1-gpu-dev-20261213 altında s03-onayli-kapsam-kabul.json ve workspace-s03-kabul dizininde.

## Aşama 06 · Artımlı güncelleme kabulü

13.12.2026 · TLCSKY-11585 · Taban 628c6f7. Önceki güvenli aday iş talebi sırasında sabitlenir. Kaynak alımı normal yönetim işinde yapılır ve tamamlanan kaynaklar lease değişiminden sonra hash ile doğrulanıp kullanılır. Tam içerik ve iş politikası aynıysa yeni paket, parser veya model işi oluşmaz. Kısmi kaynak alımı silme kanıtı sayılmaz.

| Kapı | Durum | Kanıt |
| --- | --- | --- |
| I01 | PASS | Dosya ve kaynak revizyonu farkı, benzersiz içerikle rename, belge bölüm hash'i, Oracle metadata içerik kontrolü ve ODI native kimlik farkı. GPU denemesinde 23.331 ODI kaydı sabit, bir mapping güncellendi. Erişim hatasında önceki kaynak, silinen kayıt olarak sayılmadı. |
| I02 | PASS | GPU Oracle ve ODI artımlı aday ile aynı snapshot'ın temiz tam derlemesi 14.764 nesne, 25.718 ilişki, 41.201 kaynak kanıtı, 14.767 FTS parçası ve erişim kayıtlarında eşleşti. Bir nesne eklendi, beş nesne güncellendi ve grafikte 25 nesne etkilendi. Kontrollü uzman fixture'ında etkilenen birimler işlendi, eşleşen eski inceleme kullanıldı ve birim iddiaları temiz referansla eşleşti. Kontrollü vektör fixture'ında aynı dört vektör iki yeni girdiyle üretildi. |
| I03 | PASS | Gerçek yerel GPU Oracle snapshot kesiti ve GPU ODI XML, normal yönetim işinde işlendi. İki dosya yeniden ayrıştırıldı ve iki geçerli ayrıştırma kullanıldı. Gerçek SKY kesitinin no-op işi 0,168 saniye, sıfır çağrı ve sıfır yeni aday. Değişen SKY işinde beş vektörün üçü yeniden kullanıldı. Eksik kaynak, kesinti, lease recovery ve iptalde önceki tam aday korundu. |
| I04 | PASS | Yönetim regresyonunda 209 kayıt, 204 PASS ve ayrı çalıştırılan beş runtime testi. TS/Vite ve Edge 3/3. Dokuz küçük kabul testi üç bağımsız süreçte 9/9. Gerçek artımlı SKY adayında beş MCP aracı yerel vektör replay'iyle geçti. İzole etkinleştirme fixture'ında mevcut yayın kapısı ve etkin paket davranışı korundu. |

GPU gerçek kesitinin artımlı koşumu 19,331 saniye, temiz tam koşumu 16,847 saniye sürdü. Ayrıştırma işi yarıya indi. Bu ölçümde toplam süre kazancı görülmedi. SKY değişiklik koşumu 0,665 saniye sürdü. Tek küçük Embedding-IT isteği 228 ms, 180 ölçülen girdi tokenı ve hesaplanan 1.800 nanoUSD kaydetti. İki yeni vektör üretildi. Canlı Oracle ve Bitbucket kaynakları değiştirilmedi. Aktif paket iş tarafından değiştirilmedi.

Geniş etki, değişen model, talimat veya derleyici, eksik kaynak ve kanıt belirsizliği güvenli yapısal adayla sonuçlanır. Kapsamı açık proje sentezi, artımlı birim kabulüyle tamamlanmış sayılmaz. Tam anlamsal kalite, tam gerçek vektör indeksi, kurum güvenliği ve yayın kabulü 08'in sonraki değerlendirme kapsamıdır. Kanıtlar %LOCALAPPDATA%/cortex/kanit/06-incremental-20261213 altında. Yerel GPU ve SKY sonuçları i03-real-gpu-worker.json ve i03-real-sky-worker.json dosyalarında.

## Aşama 05 · Bağlamsal arama kabulü

13.12.2026 · TLCSKY-11585 · Taban 1f490cb. Dondurulmuş dört yerel GPU/SKY, Oracle ve GPU ODI paketiyle 24 pozitif, dört negatif sorgu. [Araştırma, eşikler ve korpus parmak izi](06_SQLITE_VE_ARAMA.md#aşama-05--bağlamsal-arama)

| Ölçüm | Başlangıç exact/FTS | Bağlamsal FTS ve graph | Kontrollü eski hybrid | Kontrollü yeni hybrid |
| --- | ---: | ---: | ---: | ---: |
| Exact ilk sonuç | 8/8 | 8/8 | 8/8 | 8/8 |
| Recall@5 | 0,3333 | 0,9583 | 0,7500 | 1,0000 |
| MRR@10 | 0,3333 | 0,9010 | 0,7622 | 0,9792 |
| Doğal dil veya ilişki sorgusunda ilk beş | 0 | 15 | 10 | 16 |
| Yerel p95 ms | 24,281 | 127,583 | 66,625 | 201,741 |

Bağlamsal FTS ve graph ölçümü vektörsüz gerçek katalogda çalıştı. Hybrid sıralama kıyasında aynı sabit gerçek katalog soruları ve sabit boyutlu kontrollü vektör fixture'ı kullanıldı. Kanıt eşliği 24/24. Kritik negatif sonuç sıfır. GPU, SKY, Oracle ve ODI korpuslarında parça sayısı sırasıyla 60.659 → 60.707, 46.611 → 46.685, 33.862 → 33.972 ve 14.745 → 14.748. Arama kıyaslarında gerçek model çağrısı sıfır.

| Kapı | Durum | Kanıt |
| --- | --- | --- |
| E01 | PASS | Altı ilk kaynak incelendi. 24 pozitif ve dört negatif sorgu ürün değişikliğinden önce sabitlendi. UTF-8 kaynak aralığı, aynı izin kapsamındaki doğrulanmış bağ, kanıt konumu ve sıralı parça kimliği korundu. Uzun kanıt eksiksiz birleştirildi. |
| E02 | PASS | Normal yönetim ve worker akışında birer gerçek GPU ve SKY DDL kesiti. Her projede dört bağlamsal parça bir batch çağrısında 1.024 boyutlu vektör üretti. Aynı girdinin yeni işi sıfır model çağrısı. Uyumsuz profil, önceki checkpoint, yeniden başlatma ve iptal yönetim/runtime regresyonunda doğrulandı. |
| E03 | PASS | Sabit gerçek katalogda exact ve doğru kanıtlar korundu. FTS ve graph başlangıca göre 15 yeni doğru ilk beş sonucu verdi. Kontrollü hybrid kıyasının doğal dil ve ilişki kümesinde altı yeni doğru ilk beş sonucu oluştu. Model ve vektör profili uyumsuzluğu mevcut güvenli fallback'i kullandı. |
| E04 | PASS | Yönetim regresyonunda 201 kayıt, 196 PASS ve ayrı çalıştırılan beş runtime testi. Son hedefli worker, yayın ve kaynak kapsamı regresyonu 41/41. İki gerçek GPU/SKY adayında beş MCP aracı saklı vektör replay'iyle geçti. Eski ve yeni paket şemaları, Edge 3/3 ve TS/Vite doğrulandı. Küçük kabul üç bağımsız süreçte 5/5. |

Gerçek model kullanımı GPU 306 ms ve 241 girdi tokenı, SKY 250 ms ve 277 girdi tokenı. İki gerçek çağrı, sekiz vektör, toplam 518 ölçülen girdi tokenı ve hesaplanan 5.180 nanoUSD. Embedding-IT alt model revizyonu açıklanmadı. İş politikası, alias, ön işleme sürümü ve boyut eşliği kullanıldı. Tam GPU/SKY vektörlemesi ve kurum yayın kabulü açık. Adayların etkinleştirme kapısı kapalı. Kanıtlar %LOCALAPPDATA%/cortex/kanit/05-contextual-20261213 altında.

## Aşama 04B · ODI Smart Export ve lineage kabulü

13.12.2026 · TLCSKY-11585 · Taban aff6205. Başlangıç ve son ölçüm aynı GPU 11g Smart Export dosyasına aittir. SHA-256 b760c6f6d04bc2b1c5b51cecb2161180d116f6a2dc7ded2781e6113767c8f95e. GPU 12c Smart Export SHA-256 a29eee08d76d248748a6b4736f620d43cbdf8eeafdbc4d7cf241d2a3a6eaf5c7. İki girdi de yerel ve onaylı. SKY ODI dosyası sağlanmadığından SKY ODI ayrı kapsam kaydında NOT_RUN.

| GPU 11g ölçümü | Başlangıç | Son |
| --- | ---: | ---: |
| Nesne kimliği | 14.447 | 14.745 |
| Ayrıştırıcı ilişki ve kaynak konumu çifti | 25.615 | 26.960 |
| Eksik join hedefi | 35 | 35 |
| Doğrulanmamış ifade bağı | 391 | 227 |
| Doğrulanmamış fiziksel bağ | 666 | 12 |
| Toplam açık kayıt | 1.092 | 274 |

818 açık kayıt giderildi. Önceki nesne ve ilişki-kanıt kümelerinde kayıp sıfır. İlişki ve kaynak konumu çiftleri aynı ilişkinin farklı kanıtlarını ayrı sayar. 1.092 başlangıç kaydı kaynak kimliğinin özetiyle tek tek muhasebeleştirildi. Açık 35 join hedefinin 17'si tablo, 18'i kolon kimliği içermiyor. 227 açık ifade bağında 119 güvenlik işareti, 80 desteklenmeyen AST biçimi, 23 çözülemeyen kolon veya scope, iki eksik dataset bağı, iki tamamlanmamış eksi işleci ve bir boyut sınırı bulundu. Fiziksel 12 açık, 11 bağlam uyuşmazlığı ve bir FILE topology bağından oluşur. 11g adayında 13 FILE veri deposunun kaynak yolu yalnız simgesel, dosya içeriği okunmadı. Kaynak ayrıştırma kapsamı iki profilde de PARTIAL.

| Kapı | Durum | Kanıt |
| --- | --- | --- |
| D01 | PASS | Sabit 11g hash'i, 1.092 kayıt için önce/sonra muhasebesi ve 11g/12c güvenli XML importu. Önceki nesne ve kaynak konumu çiftlerinin tamamı korundu. |
| D02 | PASS | 11g mapping için ayrı hedef ve ara şema eşlemesi. Topology ile doğrulanmış FILE bağı, güvenli Oracle kolon/alias ve DISTINCT ayrıştırması, ODI değişkeninin değersiz yer tutucusu. Eksik, çelişkili, uzak ve çapraz kapsam adayları doğrulanmış ilişki üretmedi. |
| D03 | PASS | GPU 11g ve 12c normal yönetim yükleme, snapshot, worker ve aday zincirinden geçti. 11g için 290 fiziksel okuma, 153 fiziksel yazma, 26 ara şema ilişkisi ve 3.076 dönüşüm ilişkisi. Ham XML bağlarının denetiminde 2.136 fiziksel kolon kanıtı eşleşti. 12c için 300 fiziksel kolon kanıtı eşleşti. Yönetim, Edge ve MCP aynı seçili 11g XML kanıtını döndürdü. Yetkisiz proje ve kaynak okuma reddedildi. Gerçek model çağrısı sıfır. |
| D04 | PASS | Yönetim regresyonunda 201 testin 196'sı geçti ve runtime'a ayrılan beş test izole ortamda 5/5 geçti. 13 küçük ODI vakası üç bağımsız süreçte 13/13. TS/Vite ve gerçek GPU Edge 1/1. Oracle ve yönetim Edge kontrolleri 13/13. Aşama 03 sabit Edge kontrolü, ortak koşumda başka testin değiştirdiği kaynak listesinden etkilendi ve taze fixture deposunda 1/1 geçti. |

Kanıt dizini %LOCALAPPDATA%/cortex/kanit/04b-odi-20261213. Başlangıç ve kayıt denetimi d01-baseline.json ve d01-acik-kayit-denetimi.json dosyalarında. Son normal akış, bağımsız XML kontrolü, MCP ve Edge kanıtları d03-tam-akis.json, d03-native-lineage.json, d03-mcp-wire.json ve d03-edge-mcp-proof.json dosyalarında. XML dosyaları ve gerçek paketler yerel kanıt alanında kaldı. [Oracle ODI 11g interface](https://docs.oracle.com/cd/E29505_01/integrate.1111/e12643/interfaces.htm) · [Oracle ODI 12c mapping](https://docs.oracle.com/middleware/12212/odi/develop/mappings.htm) · [Oracle ODI export ve import](https://docs.oracle.com/en/middleware/fusion-middleware/data-integrator/12.2.1.4/odidg/exporting-and-importing.html)

## Aşama 04A · Oracle metadata kabulü

Ürün revizyonu `788d2d50a2aba32ab8cd133675ef8a0576c5055d`. Başlangıç `daa556a1d5c889bbda53dbe2a2e6ec35c034dc14`. 13.12.2026 ilk yerel doğrulaması ve aynı günkü canlı tekrar aşağıda kayıtlıdır.

| Kapı | Durum | Kanıt |
| --- | --- | --- |
| O01 | PASS | Kurumsal `SKYRSM/gpu-db-ddl-sync` kodu `d5c46d6eff90` revizyonunda incelendi. Yönetim migration 6 öncesi DDL dosya kaydı yükseltme sonrasında okunabildi. Referans dosyaları, izin matrisi ve uyarlama kararı kaydedildi. |
| O02 | PASS | Kontrollü sürücü senaryolarında sabit sorgu ve bind kontrolleri, TCPS/TLS seçenekleri, onaysız DNS ve PROD hedefi, DSN ve proje kapsamı reddi, özel parola yazımı ve rotasyonu, zaman aşımı, yetki reddi, iptal ve yeniden başlatma geçti. Edge'de kullanıcı profil oluşturdu, bağlantıyı test etti ve şema seçti. |
| O03 | PASS | Altı fixture nesnesi ve iki tekrarlı derlemede aynı snapshot kimliği ve içerik hash'i. Ayrı spec/body dosyaları, quoted identifier, PK/FK, indeks ve synonym kanıtı, görünür bağımlılık, CLOB sınırı ve kısmi edinimde önceki tam adayın korunması geçti. Eşzamanlı envanter değişikliği işi başarısız bıraktı. Çakışan canlı kapsam reddedildi. Canlı ve dosya snapshot ilişkileri iki kanıt bileşeninde kaldı ve kapsam uyarısı görüldü. |
| O04 | BLOCKED (ilk koşum) | Manuel kontrol ve zamanlayıcı fixture'da ilk tarama, şüpheli değişiklik, belirsiz sonuç, erişim reddi ve yeniden başlatma geçişlerini gösterdi. Hafif kontrol DDL ve model çağrısı açmadı. Yönetim yükleyicisinde `PI_ORACLE_TARGETS_FILE` tanımlı değildi. Onaylı non-PROD hedef/servis, dar şema kapsamı, metadata izni ve güvenli sır sağlama olmadan gerçek erişim, TCPS ve aday paket doğrulaması NOT_RUN. |
| O05 | PASS | Yönetim paketi 166 PASS ve izole runtime için ayrılmış 5 atlama, ayrı runtime 12/12 PASS. Yerel imzalı dağıtım pilotunda beş MCP aracı doğrulandı. TypeScript/Vite PASS. Edge 159 ile 13 yönetim ve 2 kontrollü analiz regresyonu PASS. Oracle profilinden DDL kanıtına kadar 1440, 1920 ve 320 px açık/koyu tema ve klavye kontrolü üç bağımsız turda PASS. |

GPU `da9b8ac06ebe` ve SKY `9891bd89ea2e` sabit yerel Git revizyonlarının her birinden bir tablo, bir paket spec, bir paket body ve bir bağımlılık JSON kaydı okundu. GPU tablo nesne sayısı 22/24, spec 10/10 ve body 6/6. SKY karşılıkları 6/6, 4/4 ve 4/4. Canlı edinim ayrıştırma yolundaki ek nesneler kanıtlı kısıtlardır. Sözlükte 4 GPU ve 3 SKY bağımlılığı kaynak JSON konumuyla okundu. Kaynakların Oracle ortamı bilinmiyor. Kurum DDL içeriği, şema adı veya bağlantı değeri kanıt kaydına taşınmadı.

| Koşum | Tekrar komutu ve sonuç |
| --- | --- |
| Oracle fixture | Yönetim ortamında `python -m unittest tests.test_oracle_metadata -q`. Üç turda 5/5. Son sabit koşum süreleri 3,46 / 3,70 / 2,70 sn. |
| Gerçek DDL snapshot | Yönetim ortamında `python -m tests.oracle_snapshot_pilot <yerel-depo> <revizyon> <şema-klasörü>`. Her turda GPU ve SKY PASS. |
| Yönetim ve MCP pilotu | `CORTEX_PILOT_RUNTIME_PYTHON` izole runtime Python yoluna ayarlanarak `python -m unittest discover -s tests -p "test_*.py" -q`. 51,13 sn. `tests.test_t16` yerel yayın ve MCP kabulünü yürüttü. |
| Runtime | Ayrı runtime ortamında `python -m unittest tests.test_t01 tests.test_t10 -q`. 12/12, 2,83 sn. Runtime ortamında Oracle sürücüsü bulunmadığı doğrulandı. |
| Edge | UI dizininde `npm run build` ve `npx playwright test management.spec.ts revision-acceptance.spec.ts --workers=1` ile 13/13, 52,8 sn. `CORTEX_UI_ANALYSIS_FIXTURE=1` ve `CORTEX_UI_SPECIALIST_FIXTURE=1` ile `analysis.spec.ts` 2/2, 16,5 sn. `CORTEX_UI_ORACLE_FIXTURE=1` ile `npx playwright test oracle-metadata.spec.ts --workers=1` üç ayrı servis başlangıcında 8,8 / 10,4 / 10,0 sn. |

Oracle yapısal derleme ve yoklamalarında model çağrı kaydı sıfır. Edge analiz regresyonu taklit taşıma kullandı. Gerçek LLM çağrısı sıfır. Ekran kanıtı repo dışında `%LOCALAPPDATA%/cortex/kanit/04a-oracle-tur-1`, `04a-oracle-tur-2`, `04a-oracle-tur-3` ve `04a-Edge-regression-son` dizinlerinde. Yerel Oracle fixture yönetim DB'si ve aday paketleri geçici dizinde doğrulandı. [Referans ve tasarım kararı](02_KARAR_KAYDI.md#aşama-04a--oracle-metadata-edinim-kararı) · [İşletim ve canlı kabul gereksinimi](18_ISLETIM_VE_KABUL.md#aşama-04a--oracle-metadata-işletimi)

### GPU DEV tekrar kabulü · 13.12.2026

Ürün revizyonu `313858b88b4478f8d717f2775671912de8d0507b`. Ortak `gpu.dev` kaydı ve GPU uygulamasının yerel DEV yapılandırmaları aynı hedefle eşleşti. Oracle Net TCP profili, Cortex yönetim API'sinin bağlantı testinde Oracle `19.3.0.0.0` yanıtı verdi. Güvenli yükleyici yalnız bu profil için gereken değerleri ortak özel ayar dosyasından çözdü. Kayıt, Oracle Net taşımasını ve metadata kabulünü doğrular. Hat şifrelemesi için ayrıca ortam kanıtı gerekir. [Oracle Net Easy Connect söz dizimi](https://docs.oracle.com/en/database/oracle/oracle-database/19/netag/configuring-naming-methods.html)

Bir test şemasında desteklenen nesne görünmedi. Diğer test hesabında kimlik doğrulaması reddedildi. Kullanıcının onayladığı GPU DEV kapsamında, ortak katalogda kayıtlı uygulama hesabının kendi şemasında tek bir mevcut tablo seçildi. API bağlantı testi, manuel kaynak kontrolü, worker ve Bilgi Keşfi gerçek Oracle ile çalıştı. Üç bağımsız turda toplam altı yapısal aday oluşturuldu. Her turdaki iki adayın içerik hash'i ve kaynak snapshot kimliği eşleşti. Tur başına bir tablo, bir kolon, bir ilişki ve seçili tablo için iki DDL kanıtı vardı. Kolon, yerel GPU DDL snapshot revizyonu `da9b8ac06ebe` ile eşleşti. Tanınan fiziksel depolama son ekleri yapısal ayrıştırmada çıkarıldı ve DDL kanıtı satır konumunu korudu.

İlk yoklama `NOT_BUILT`, yönetim yeniden başlatıldıktan sonraki manuel ve planlı yoklamalar `UNKNOWN` döndü. Planlı yoklamada son kontrol zamanı ilerledi ve yeni derleme işi açılmadı. Değişiklik şüphesi ve eşzamanlı envanter değişikliği önceki kontrollü Oracle fixture'ında doğrulanmıştı. Gerçek model çağrısı sıfır. Canlı kabul kapsamı GPU DEV ile sınırlı.

| Kontrol | Sonuç |
| --- | --- |
| O04 gerçek yönetim API'si ve worker | 3/3 PASS, 3,02 / 3,38 / 3,15 sn. Repo dışındaki `%LOCALAPPDATA%/cortex/kanit/04a-gpu-dev` dizininde `run-o04.py` ve `result-1.json`–`result-3.json` bulunur. |
| Yönetim regresyonu | `python -m unittest discover -s tests -p "test_*.py" -q`. 168 PASS ve izole runtime'a ayrılmış 5 atlama, 47,48 sn. |
| İzole runtime | `python -m unittest tests.test_t01 tests.test_t10 -q`. 12/12 PASS, 2,98 sn. |
| TypeScript/Vite ve Oracle Edge | UI dizininde `npm run build` PASS. `CORTEX_UI_ORACLE_FIXTURE=1` ile `npx playwright test oracle-metadata.spec.ts --workers=1` PASS, 9,6 sn. 320, 1440 ve 1920 px açık/koyu tema, klavye ve DDL kanıt akışı tekrar doğrulandı. |

Canlı koşum, Cortex çalışma ağacı Python içe aktarma yolundayken yönetim ortamından `python <kanıt-dizini>/run-o04.py <ortak-skill-kökü> <yerel-gpu-db-kökü> <sonuç-json>` ile tekrarlanır. Git'e yalnız toplu kabul kaydı yazılır. O01–O05 geçti ve Aşama 04A COMPLETED. [İşletim kaydı](18_ISLETIM_VE_KABUL.md#aşama-04a--oracle-metadata-işletimi)

## Aşama 03B · Uzman, derleme ve katalog kabulü

### Son kabul · Kalıcı kurum bağlantısı ve ortak kaynak

13.12.2026 tarihli tekrar koşumunda B04 ve B05 kapandı. B01–B03 önceki 03B kanıtıyla geçerlidir. Ürün revizyonu 2bec8ee değişmedi.

| Kapı | Sonuç | Doğrulama |
|---|---|---|
| B04 | PASS | Proje ve yönetim ayarlarında bulunan adres, beş deponun kurumsal katalog origin’iyle eşleşti. Eksik PI_GIT_ALLOWED_ORIGIN, erişimi kısıtlı Cortex yerel ayarına tek HTTPS origin’i olarak kaydedildi. Normal yönetim servisi yüklendi. GPU'da gpu-fusion ve gpu-db, SKY'da sky-microservis, sky-spring-ui ve sky-db için varsayılan dal ve commit 5/5 doğrulandı. Ayrı servis başlangıcında aynı beş kaynak, proje profili, seçili dal ve 10/15/30/60 dakika ile manuel takvimler korundu. Diğer projeye erişim reddedildi. Edge’de mevcut kayıt düzenlendi, canlı dal önizlemesi ve commit kontrolü geçti. Yeni derleme ve model çağrısı sıfırdı. |
| B05 | PASS | AKIŞ UI referansı, RecordFieldIcon ve ikon teması kurumsal depodan bb4b214540a3 revizyonunda doğrulandı. Ortak ajan/yazım kaynakları ile Git, innova-kurumsal-web ve enterprise-work-context girişleri fba6790f230c revizyonuyla karşılaştırıldı. İki belge başındaki künye satırları dışında içerik eşleşti. Yönetim tekrarında 161 PASS, ayrı çalıştırılan runtime kontrollerine ait 5 atlama kaydedildi. Ayrı runtime 12/12 geçti. Önceki 03B Edge, TypeScript/Vite ve beş MCP aracı kanıtı aynı ürün revizyonuna bağlıdır. |

Canlı koşum ayrı yerel yönetim veritabanında normal serve girişiyle çalıştı. Gerçek Bitbucket erişimi salt okunur depo, dal ve commit metadatasıyla sınırlı kaldı. İzole çalışma alanında validation.json, sources-after-restart.png ve edge-source-live-preview.png tutuldu. Proje .env dosyası ve mevcut kimlik bilgileri korundu.

### İlk koşum · Düzeltilen ortam engeli

13.12.2026 tarihinde 1e3a533 başlangıcından Cortex origin/main hedefiyle çalışıldı. İlk görsel ve katalog düzeltmesi 9bacbc0 revizyonunda yayınlandı. Geliştirme ayrı çalışma ağacında yürütüldü. Bu koşumda gerçek LiteLLM çağrısı sıfırdır. B01 uzman profili, B02 derleme akışı, B03 seçili kenar, B04 yerel restart ve B05 yerel kabul kanıtları 2bec8ee ürün revizyonuna bağlıdır. Cortex origin/main uzak ucu normal push sonrasında 2bec8ee olarak doğrulandı.

| Kapı | Sonuç | Gözlenen davranış ve sınır |
|---|---|---|
| B01 | PASS | tests.test_model_catalog fixture'ında eski model ataması iki kez açılan veritabanında korundu. İki Oracle alt uzmanı yönetim arayüzünden kaydedildi. Worker model, efor ve talimatı işin sabit sürümünden aldı. Çakışma, bilinmeyen teknoloji, yetkisiz yazma, güncel olmayan düzenleme ve eksik model reddedildi. Devre dışı bırakma yeni işi genel uzmana yönlendirdi. Eski iş aynı model/talimatla tamamlandı. Yeni ve eski uzman görev parmak izleri ayrıldı. Arayüzde bir sentetik talimat çağrısı yapıldı. |
| B02 | PASS | Edge normal UI → API → worker → SSE → paket yolunda aşama kanıtı ve ayrı analiz ölçümleri. Yapısal işte AI aşamaları atlandı ve model çağrısı sıfırdı. Kontrollü model işinde kısmi analiz, açık birimler ve başarılı paket birlikte görüldü. Rate-limit ile duran embedding, iptal, resume, eski lease ve Last-Event-ID gerilemeleri geçti. Tarihsel dağılım daha yeni derlemeden sonra da seçilen eski pakete bağlı kaldı. |
| B03 | PASS | Gerçek yerel GPU/SKY paketleri yetkili katalogla karşılaştırıldı. Edge'de gerçek yerel kaynaklardan yapısal paket alınarak mimari ve nesne ilişkisi açıldı. Sabit UI senaryosunda 2×2 hazırlık, harita genişletme, seçili kenara derin bağlantı, tek kod parçalı kanıt penceresi, Escape ile kapatma ve odak dönüşü geçti. Yetkisi dar kullanıcının kaynak/nesne/ilişki özetleri boş döndü. |
| B04 | BLOCKED | İki proje ve iki ayrı profil ile geçici kalıcı store açılışında profil, varsayılan dal ve 15 dakikalık takvim korundu. Bir kaynak hatası diğer projeyi durdurmadı. Yeni iş ve model çağrısı sıfırdı. Normal kurulum yükleyicisi ORIGIN_REQUIRED döndürdü. Bu nedenle mevcut beş kurum deposu için canlı kalıcı depo, dal ve commit akışı çalıştırılamadı. Aşama 03'ün ayrı süreçteki canlı 5/5 sonucu tarihsel kanıttır. |
| B05 | Yerel PASS · Kurumsal referans doğrulaması açık | Yönetim 166 test çalıştırdı, 161 test geçti ve yönetim ortamından ayrılan beş runtime testi atlandı. Ayrı runtime 12/12, iki pip check, TypeScript/Vite ve ayrı süreçte beş MCP aracı geçti. Edge'de yönetim regresyonu 12/12, sabit iki senaryo üç bağımsız koşumda 2/2 ve kontrollü uzman/analiz senaryoları üç bağımsız koşumda 2/2 geçti. 1440 ve 1920 masaüstü ile 320 piksel açık/koyu kanıtları incelendi. Kurulu ortak dosyalar ve Cortex'teki AKIŞ semantik sözleşmesi uygulandı. Yerel ortak kopyanın Git revizyonu ile doğrudan AKIŞ kaynak dosyaları doğrulanamadı. |

| Yerel mevcut aday | Kaynak | Görünür nesne | Görünür ilişki | İş kuralı | Yapısal ayrıştırma |
|---|---:|---:|---:|---:|---:|
| GPU | 6 | 46.604 | 48.991 | 0 | 2.560 / 4.530 dosya |
| SKY | 3 | 42.770 | 39.958 | 0 | 3.500 / 5.287 dosya |

Ölçülen adaylarda AI ve inceleme planına ait iş kaydı bağlı değildi. Embedding bu paketlerde uygulanmış görünmedi. GPU ODI 11g için 35 join, 391 ifade/kolon dönüşümü ve 666 fiziksel ilişki açığı önceki kabuldeki kapsamını korudu. SKY ODI export'u bulunmuyor. 02C kabulü PAUSED_BY_USER durumundadır.

- Yönetim ve runtime için python -m unittest discover -s tests -p test_*.py -q ve ayrı runtime ortamında python -m unittest tests.test_t01 tests.test_t10 -q kullanıldı. CORTEX_PILOT_RUNTIME_PYTHON ile tests.test_t16 ayrı HTTP MCP sürecini açtı. Yerel exact benchmark sentetik 24/24 eşleşme ve 24/24 kanıt kimliği kontrolü verdi.
- B01 için tests.test_model_catalog ve Edge analysis.spec.ts kullanıldı. B02 için tests.test_analysis_integration, tests.test_t13, Edge management.spec.ts ve analysis.spec.ts kullanıldı. B03 için Edge real-data.spec.ts içindeki gerçek GPU/SKY paket toplamları senaryosu ve management.spec.ts kullanıldı. B04 için tests.test_sources_ui içindeki proje profili, restart ve dal akışı ile uygulamanın Bitbucket bağlantı kontrolü kullanıldı.
- 03B regresyonu proje, kaynak, model ve paket yetkilerini, kayıt sürümü ve origin doğrulamasını, kanıt kontrolünü, TLS ve izinli origin kurallarının mevcut testlerini ve iş lease sınırını kapsadı. Kuruma bağlı güvenlik matrisi ve gerçek PROD koşumu bu aşamada yeniden çalıştırılmadı.
- Edge ekran kanıtları yerel çalışma ağacında ui/test-results/03b-verified-*, ui/test-results/03b-verified-model-* ve ui/test-results/03b-real dizinlerinde tutuldu. Bilinen Vite ana paket boyutu uyarısı ile Python test istemcisi deprecation uyarısı sürdü.

## Aşama 03 · Üst proje seçici

b3e1cc9 tabanındaki ilk değişiklik için `cd ui; npm run build` geçti. `npx playwright test management.spec.ts --grep 'sol menü|yetkili proje|proje okuyucusu|taşmaz|Ana İçeriğe' --workers=1` ile Edge'de altı sentetik kontrol geçti. Seçimden sonra eski proje kayıtları görünmedi. Proje okuyucusu yönetim aksiyonlarını görmedi ve oluşturma/düzenleme istekleri 403 döndü. 320, 390, 768, 1440 ve 1920 px genişliklerde sayfa taşması görülmedi. Bu koşumda kurum modelleri kullanılmadı. UI01 ekran görüntüsü ve bütüncül görsel kabul, UI02–UI06 kontrolleri açık.

### Kaynak revizyonu kontrolü

b273d50 tabanında `python -m pytest -q tests/test_sources_ui.py tests/test_t13.py -k "source or poll"` ile yedi kontrol, `npx playwright test management.spec.ts --grep 'beş kaynak|dosya, anahtar|taşmaz' --workers=1` ile dört Edge kontrolü geçti. Fixture kaynaklarında planlı kontrol yeniden başlatmadan sonra aynı takvimi izledi. Bir kaynağın hatası diğer kontrolü durdurmadı. Testte yeni derleme işi ve model çağrısı sıfırdı. Dosya güncellemesi önceki paketi korudu. Ayrı Bitbucket kimlik bilgileri ve canlı kaynak erişimi bu kontrolün kapsamında doğrulanmadı.

### Dinamik LiteLLM kataloğu ve model politikası

1fb1eb3 tabanında `python -m pytest -q tests/test_model_catalog.py tests/test_connection_settings.py tests/test_analysis_integration.py tests/test_t13.py` ile 26 kontrol ve üç alt kontrol geçti. Normal API ve worker, tam alias ve desteklenen eforu kullandı. Kayıp atama ve engelli alias reddedildi. Bilinmeyen fiyatla çağrı yapıldı ve tutar bilinmiyor olarak kaydedildi. Yeni işlerin yapay parasal sınırı ve toplam istek kotası yok. Tarihsel sınırlı politikalar kendi kayıtlarıyla çalıştı. Bağlantı formunun Edge kontrolü ve TS/Vite derlemesi geçti.

Kurum LiteLLM geçidinde `refresh` ve iki `probe` çağrısından oluşan dar senaryo üç bağımsız geçici Cortex yönetim deposunda geçti. Listede üç alias, metadata ile iki metin modeli ve bir embedding modeli vardı. Qwen3.8-27B-IT metin denemeleri 298, 392 ve 366 ms. Embedding-IT 1024 boyut döndürdü ve 131, 147 ve 170 ms sürdü. Toplam altı gerçek küçük çıkarım isteği yapıldı. Bu kontrol bir proje derlemesi veya gerçek veri analizi içermedi.

### Ajan talimatları, çağrı önbelleği ve kaynak profilleri

880bd9d tabanında talimat oluşturma, sürüm karşılaştırma ve eski metni yeni sürüm olarak etkinleştirme Edge'de geçti. Python denemesinde kuyruktaki iş ilk talimatla çalıştı, sonradan kaydedilen talimatı ve başka projenin metnini kullanmadı. Yetkisiz proje erişimi, çakışan güncelleme ve iç bağlantı içeren talimat reddedildi. Sahte onay üreten tek sentetik model cevabı FAIL döndü. Aynı anlık görüntü ve politika ile önbellekten yeniden derleme sıfır model çağrısıyla tamamlandı.

Ayrı Bitbucket profilleri test geçidinde iki proje ve iki yazmaya özel kimlik bilgisiyle doğrulandı. Yetkili depo listesinde iki sayfa, varsayılan dal, commit sabitleme, farklı proje ve izinli olmayan sunucu reddi geçti. Kimlik bilgisi API yanıtına veya yönetim SQLite dosyasına yazılmadı. İlk canlı Bitbucket denemesi MISSING_CREDENTIAL nedeniyle BLOCKED kaldı. DDL, ODI export ve belge akışları yerel kaynaklarla doğrulanabilir. [Bitbucket Data Center depo API'si](https://developer.atlassian.com/server/bitbucket/rest/v1100/api-group-repository/)

### UI04 canlı Bitbucket doğrulaması

13.12.2026 tarihinde b793c22 ürün revizyonunun Cortex Bitbucket istemcisiyle kurum bağlantısı PASS verdi. GPU'da gpu-fusion ve gpu-db, SKY'da sky-microservis, sky-spring-ui ve sky-db depolarında varsayılan dal ve o dalın commit'i salt okunur olarak doğrulandı. Sonuç 5/5 PASS. İlk denemedeki MISSING_CREDENTIAL engeli kapandı.

Kontrol, kullanıcının belirttiği yerel kimlik bilgisi dosyası ve kurumsal depo kaydıyla eşleştirilen güvenilir sunucu adresiyle ayrı bir test sürecinde çalıştı. İstemci bağlantıyı `_check_bitbucket` ile sınadı. Beş depoda varsayılan dalı okuyup ilgili commit'i doğruladı. Güvenilir adres yalnız test sürecine verildi. Normal yönetim servisinin kalıcı yapılandırması bu koşumda sınanmadı.

### UI04 gerçek GPU ODI 11g kabulü

Gerçek ODI kabul girdisi kullanıcı kararıyla GPU `SmartExport_for_11g.xml` dosyasıdır. Girdi 62.795.990 bayt, SHA-256 öneki `b760c6f6d04b`. SKY için gerçek ODI export'u bulunmadığı kaydedildi.

Cortex yönetim API'si dosyayı `odi_export` olarak GPU projesine aldı. Ayrı worker, `odi-11g-v3` ile bir dosyayı ayrıştırdı ve aday paketi üretti. Genel Bakış API'sinde ODI bileşeni 14.447 nesne ve ODI'ye bağlanan 24.633 doğrulanmış ilişki gösterdi. Bilgi Keşfi'nde bir ODI eşlemesinin ilişki grafiğinden XML kanıtı klavyeyle açıldı. GPU ODI kaynağının yapısal kapsam durumu PARTIAL olarak kaydedildi. İzole GPU derlemesinde model çağrısı sıfırdı.

Edge'de `npx playwright test real-data.spec.ts --grep 'GPU ve SKY gerçek paket|GPU gerçek ODI 11g' --workers=1` ile iki senaryo geçti. `CORTEX_UI_REAL_ODI` yalnız GPU girdisine ayarlandı. Test, SKY paketinde ODI kaynağı bulunmadığını doğruladı. `python -m pytest -q tests/test_t06.py tests/test_sources_ui.py` ile 15 test ve beş alt kontrol geçti. Güvenli ODI sayaçları `gpu-odi-11g-olcum.json` test eki olarak yerelde kaydedildi.

#### GPU ODI kapsamının kısmi kalma nedenleri

UI04 girdisinin SHA-256 değeri doğrulandı. `24d479c` revizyonundaki `odi-11g-v3` ayrıştırıcısı aynı dosyada yerelde yeniden çalıştırıldı. Kapsam kanıtındaki `unresolved_count` değeri 3, aşağıdaki üç neden kodunun sayısıdır. [GPU ODI 11g kapsam kanıtı](../dogrulama/urun/gpu-odi-lineage-2026-12-12.json)

**Export'ta eksik alanlar**

- `ODI_REFERENCES_UNRESOLVED` kapsamında 35 join başvurusu açık kaldı. XML'de 17 `SnpJoin` kaydının hedef tablo alanı `ITablePk` ve 18 `SnpJoinCol` kaydının hedef kolon alanı `IColPk` değeri `null`. Örneğin `SnpJoin.138297` ve `SnpJoinCol.138297.1` kayıtlarında hedef tablo ve hedef kolon başvuruları eksik. `SnpJoinCol.43297.1` için join kaydı hedef tabloyu gösteriyor, hedef kolon başvurusu eksik.

**Ayrıştırıcının doğrulayamadığı ilişkiler**

- `ODI_EXPRESSION_LINEAGE_UNRESOLVED` kapsamında 391 koşul veya kolon dönüşümü kaydı açık kaldı. Bunların 51'i `SnpPopClause`, 189'u `SnpPopCol` ve 151'i `SnpPopMapping`. XML'de mevcut 289 ifade, ifade filtresinden geçmedi. 145 ifade Oracle SQL olarak ayrıştırılamadı, 118 ifade filtrede engellenen belirteç veya imza içeriyordu, 25 ifade karakter denetimine ve bir ifade uzunluk sınırına takıldı. Kalan 102 kayıtta 77 ifade biçimi ve 19 şema nitelemeli kolon başvurusu desteklenmedi, dört kaynak kolon eşleşmedi ve iki hedef kolon için tek bir veri kümesi belirlenemedi.
- `ODI_PHYSICAL_LINEAGE_UNRESOLVED` kapsamında 666 fiziksel ilişki açık kaldı. Bunların 19'u `reads_physical`, 22'si `writes_physical` ve 625'i fiziksel `transforms_to`. 396 ilişkide eşleme veya kaynak tablo kaydındaki mantıksal şema modeldeki şemayla uyuşmadı. 270 ilişkinin kaynak ucu `FILE` teknolojisindeydi. Bu ayrıştırıcı sürümünde fiziksel çözümleme Oracle ile sınırlı.

Aynı export'un yapısal kabulünde 153 eşleme, 294 benzersiz mantıksal okuma ve 153 mantıksal yazma ilişkisi doğrulandı. GPU ODI kaynak kapsamı `PARTIAL`, UI04 kabul sonucu `PASS`. [Yapısal kabul kanıtı](../dogrulama/urun/gpu-odi-kabul.json)

### Aşama 03 kabul matrisi

Ürün revizyonu b793c22. Yönetim ve runtime ayrı Python ortamlarında çalıştı. Paket, anahtar, iç kaynak ve ekran görüntüsü Git'e eklenmedi. Tüm gerçek UI kontrolleri Edge'de çalıştı.

| Kapı | Sonuç | Kanıt |
|---|---|---|
| UI01 | PASS | Sabit Edge senaryosu üç bağımsız süreçte geçti. Beş ekran açık/koyu 1440, 1920 ve 320 px boyutlarında taşma ve ham kimlik kontrolünden geçti. Proje seçici klavye ile açılıp kapandı. Yetkisiz proje aksiyonu ve API çağrısı reddedildi. Son sürüm için 36 sentetik ekran görüntüsü, b3e1cc9 başlangıcı için iki ekran görüntüsü yerel kanıt klasöründe. |
| UI02 | PASS | Kurum geçidi Edge'den model listesini verdi. Yönetim anahtarı yazmaya özel kaldı. Üç ardışık gerçek küçük denemede metin ve 1024 boyutlu embedding geçti. Dinamik alias, efor, kayıp/engelli model ve bilinmeyen fiyat, sentetik taşıma ile normal worker isteği üzerinden sınandı. Testte geçmiş işin politikası korundu, yeni iş yapay bütçe olmadan çalıştı. |
| UI03 | PASS | Yetkili proje talimatı oluşturma, geçmiş metni inceleme ve yeni sürüm olarak geri yükleme Edge'de geçti. Worker kuyrukta sabitlenen sürümü kullandı. Yabancı kanıt ve uygunsuz onay reddedildi. Kontrollü sentetik talimat denemesi bir çağrı üretti. |
| UI04 | PASS | Kurum Bitbucket bağlantısı ve beş deponun varsayılan dal ve commit erişimi doğrulandı. Kullanıcının belirlediği gerçek GPU ODI 11g girdisi aday paket ve XML ilişki kanıtı üretti. Kaynak kapsamı PARTIAL. SKY için ODI export'u yok. ODI 11g/12c test girdileri, DDL ve belge yükleme, profil izolasyonu, sayfalama ve revizyon zamanlayıcısı kontrolleri geçti. Canlı Oracle ve ODI repository kapsam dışı. |
| UI05 | PASS · yerel | Normal UI → API → worker → SSE → aday paket → Bilgi Keşfi zinciri geçti. Canlı ve geçmiş durum aynı işe yansıdı. Kısmi paket önceki tam paketi korudu. GPU ve SKY gerçek yerel kaynak paketlerinde sayaçlar ve grafik kanıtı Edge'de API ile eşleşti. Tek dosyalık gerçek GPU kesiti ayrıca kısmi derlendi. Gerçek GPU ODI çıktısı ve kanıtı UI04 koşumunda ayrıca doğrulandı. |
| UI06 | PASS | Yönetimde 160 test ve 68 alt kontrol geçti. Yönetim ortamında atlanan beş runtime testi ayrı runtime koşumunda geçti. Runtime toplamı 12 test. Yerel HTTP pilotu mevcut beş MCP aracını ayrı süreçte çağırdı. TypeScript/Vite, yerel migration, kapsam ve lease sınırları, iptal/tekrar, bilinmeyen sonuç, exact/FTS/graph ve embedding uyumu doğrulandı. |

#### Tekrarlanabilir komutlar

- Yönetim: `python -m pytest -q tests`. İzole runtime Python yolu `CORTEX_PILOT_RUNTIME_PYTHON` ile pilot çağrısına verildi.
- Runtime: `python -m unittest tests.test_t01 tests.test_t10 -v`. Yönetim ve runtime ortamlarında `python -m pip check` geçti.
- UI: `npm run build`, `npx playwright test management.spec.ts --workers=1` (12/12), `npx playwright test analysis.spec.ts --workers=1` (sentetik geçit, 1/1), `npx playwright test revision-acceptance.spec.ts --workers=1` (üç bağımsız PASS).
- Gerçek yerel kaynak: `npx playwright test real-data.spec.ts --grep 'GPU ve SKY gerçek paket|gerçek yerel klasör' --workers=1` (2/2). Yapısal girdiler GPU DB da9b8ac, GPU uygulama d799938a, SKY DB 9891bd8, SKY backend 1ab7f23 ve SKY frontend 3b47d07. İlk yapısal koşum ODI girdisi olmadan çalıştı. Son gerçek ODI koşumunun komutu ve ölçümü yukarıda kaydedildi. Yerel GPU/SKY derlemelerinde harici model çağrısı yapılmadı.
- Kurum LiteLLM: `npx playwright test real-data.spec.ts --grep 'güvenilir LiteLLM' --workers=1` (1/1, salt liste/metadata). Üç bağımsız geçici yönetim deposunda `model_catalog.refresh` ve model başına bir `model_catalog.probe` (Qwen3.8-27B-IT metin, Embedding-IT vektör). Toplam altı çıkarım isteği. Süre ve vektör boyutu kaydedildi. Bu ölçümde token ve tutar toplamı yakalanmadı. Kullanım ölçümünün normal iş davranışı test geçidinde doğrulandı.

#### Kabul durumu

Aşama 03, kullanıcı tarafından belirlenen gerçek GPU ODI kapsamıyla COMPLETED. GPU ODI kaynak kapsamı PARTIAL olarak kayıtlı. Aşama 02C PAUSED_BY_USER.

## Aşama 02C ilk doğrulama — 13.12.2026

- Oracle, kaynak kodu ve önbellek regresyonlarında 33 test geçti. Dinamik SQL kanıtı ve Java import konumu gerçek proje planında görüldü. Önceki uygun nesne ve ilişki–kanıt çiftlerinin tamamı sabit kaynak karşılaştırmasında korundu.
- Yönetim ile ayrı runtime ortamında 135 ve 12 test geçti. 5 yönetim testi atlandı. UI build, 9 genel Edge senaryosu, 1 bütçe ve analiz senaryosu ve 2 gerçek GPU/SKY senaryosu geçti.
- v4 ile önceki beş gerçek vakanın yeniden koşumu iki modelde de reasoning sınırına takıldı. v5 tanı ve odaklı kanıt testleri dahil 21 analiz testi geçti. Canlı kalite durumu [02C kabul kaydında](18_ISLETIM_VE_KABUL.md#aşama-02c-gerçek-model-kalibrasyonu) izlenir.
- v7 doğrulamasında `python -m unittest discover -s tests -q` ile yönetim ortamında 145 test geçti, 5 test atlandı. Ayrı runtime ortamında `python -m unittest tests.test_t01 tests.test_t10 -q` ile 12 test geçti. Dal kanıtı, UTF-8 konum doğrulaması, maskeleme, aynı satırdaki komşu koşul ve Java önbellek regresyonları geçti. UI build ve 10 genel ve kontrollü analiz Edge senaryosu geçti. Gerçek 29 vaka sonuçları işletim kaydında izlenir.
- v8 SQL ifade aralığı, toplama dönüşümü, yinelenen ipucu ve doğrulama regresyonları geçti. Önceki v6 Java işi bütçe devamında aynı planı korudu. Yalnız ertelenen embedding çağrıları eklendi. Edge'de gerçek GPU/SKY paketleri ve gerçek yerel tablo DDL'si için 2 test geçti. Gerçek SKY model adayında API ölçümleri, kısmi analiz, mobil görünüm ve proje izolasyonu ek bir salt okunur Edge kontrolünde doğrulandı.
- v9 Java testleri açık tür importunu tam ad ve kaynak konumuyla bağladı. Aynı adlı farklı hedef, gölgelenen ad, kullanılmayan import ve tekrar eden tam ad kontrolleri geçti. Dondurulmuş GPU kaynağıyla kontrollü worker, bağı doğru kanonik hedefe ve gerçek AST kullanımı kanıtına taşıdı. v6 işi aynı plan kimliğiyle yalnız ertelenen indekslemeyi sürdürdü.
- Windows worker regresyonunda ikinci embedding çağrısı açık `429` döndürdü. SQLite tarama imleci bırakıldı, geçici çalışma dizini temizlendi ve aynı iş devamında önceki başarılı çağrılar korundu. Bir doğrulama penceresi reasoning sınırına takılırken komşu pencerelerin tamamlandığı senaryoda, yeniden başlatma aynı pencereleri ve kanıtları kullandı. Önceki doğrulama çağrıları tekrarlanmadı. Gerçek SKY v8 için aynı işten devam, yalnız kalan 18 embedding çağrısıyla paketi üretti.
- v10 yönetim testlerinde 153 test geçti ve 5 test atlandı. SQL ifade penceresi mevcut kanıt ve hedefle sınırlı kaldı. Java sayısal eşiğinin başka dalın değerine dönmesi reddedildi. Daha dar doğrulama yalnız kesinleşmiş reasoning kesintisinde açıldı. Yedi gerçek SKY vakasının kontrollü ön denemesinde dondurulmuş kaynak ve izinli kanıt eşliği korundu.
- Cortex tarayıcısından başlatılan yedi vakalık canlı SKY odak koşumu tamamlandı. Beş vaka geçti, iki vaka açık. Model rolleri ve kullanım ölçümleri tarama görünümünde izlenebildi.
- v11 ile yönetimde 155 test geçti, 5 test atlandı. Ayrı runtime 12 test geçti. Kontrollü SKY ön denemesinde kesin bir dört iddialı reasoning kesintisi dört tekil doğrulamaya ayrıldı. Aynı SQL aralığındaki iki ayrı kolon karşılaştırması kanıtı korundu. Yanlış eşik ve genel kanıtla hazırlanan sayısal kural reddedildi.
- Cortex arayüzünden başlatılan iki vakalık canlı v11 SKY koşumu, iki gerçek vakayı da dondurulmuş kanıt ve bağımsız kontrolle geçti.
- v12 ile yönetimde 156 test geçti, 5 test atlandı. Karşılaştırma yönü, koşul operandı, hesap işlemi, argümanı ve `DISTINCT` için kaynak eşliği doğrulandı. Üç açık SKY vakasının kontrollü denemesinde kesin kaynak ifadesi kabul edildi. Dört eksik varyant reddedildi.
- Cortex arayüzündeki üç vakalık canlı v12 SKY taramasında iki SQL vakası geçti. Java karşılaştırması kaynakla eşleşti ve ilk kontrol ek dalı otomatik doğrulayamadı. Aday paketin 35 iş kuralı ve 6 analiz ilişkisi ayrı runtime ortamında beş salt okunur MCP aracıyla doğrulandı.
- UI derlemesi ve 10 Edge yönetim senaryosu geçti. Yeni senaryoda işe ait olay aşaması, durum ve birim sayıları yalnız ilgili geçmiş satırına yansıdı. Gerçek GPU ekranında geçmiş satırı ve canlı akış aynı aşamayı gösterdi.

## Aşama 02B koşumları — 12.12.2026

- Yönetim ortamında `python -m unittest discover -q` ile 122 test geçti ve 5 test atlandı. Ayrı runtime ortamında sözleşme, kanıt ve salt okunur MCP testlerinden 12'si geçti.
- Kontrollü normal worker'da paralel uzman çağrıları, 429, iptal ve lease kaybı, sonucu belirsiz çağrının rezervasyonu, yanıta özgü ret kodu ve sınırlı biçim düzeltmesi geçti. Operatörün bütçe artışıyla aynı iş sürdürüldüğünde plan kimliği ve tamamlanan uzman çağrıları korundu.
- UI build ve 12 Edge senaryosu geçti. Gerçek GPU/SKY paket görünümü, gerçek yerel klasör taraması, kısmi paket, proje geçişi, rol bazlı tahmin ve ölçülen kullanım sınandı. Q05 geçti.
- Aynı sabit kaynaklarla GPU/SKY önce–sonra plan eşliği ve gerçek SKY Oracle parse düzeltmesi geçti. Canlı kalite kabulü açık. [Aşama 02B işletim kaydı](18_ISLETIM_VE_KABUL.md#aşama-02b-analiz-kalitesi-ve-ölçek)

## Aşama 02 koşumları — 12.12.2026

- `python -m unittest discover` yönetim ortamında 112 test geçti ve 5 test atlandı. Plan determinismi, kapsam, iddia şeması, gerçek API ve worker entegrasyonu, dış girdiden araç yetkisi alınmaması ve örtüşen uzman çağrıları test edildi.
- Ayrı runtime ortamında `python -m unittest tests.test_t01 tests.test_t10` 12 test geçti. Gerçek GPU adayında ayrı yerel MCP koşumu beş aracı ve aday özetin bağlı kanıtını okudu.
- `npm --prefix ui run build` geçti. Edge'de yönetim regresyonu 9, yapılandırılmış analiz senaryosu 1 ve gerçek proje senaryoları 2 test geçti. GPU/SKY paket görünümü, gerçek yerel klasör ve kısmi tarama doğrulandı.
- Gerçek projede yapısal ölçek ve canlı geçit denemeleri [Aşama 02 işletim kaydında](18_ISLETIM_VE_KABUL.md#aşama-02--çoklu-ajan-ve-tersine-mühendislik). Gerçek kalite kapısı MA05 açık.

## Sonuç

Hazırlık sözleşmeleri, kaynak incelemesi ve taslak etkileşimleri için yapılan yerel kontroller başarılı. Ürün kodu ve kurum entegrasyonları henüz uygulanmadığından bunlar çalışan servis veya PROD uygunluğu kanıtı değildir.

Yerel PoC koşum ortamı Python 3.12.16, SQLite 3.53.1. Koşum zamanı UTC olarak `2026-12-12T01:01:47.373487+00:00` kaydedildi. Bu ortamın sürüm/performansı kurum sunucusu adına bir varsayım oluşturmaz.

| Kontrol Grubu | Gerçek Sonuç | Kanıt | Sınır |
|---|---:|---|---|
| SQLite/sözleşme/current-only/kanıt/kapsam/maliyet PoC | 31 PASS / 0 FAIL | dogrulama/yerel_sonuclar.json | Sentetik yerel prototip; gerçek servis değil |
| Kaynak sayacı davranışı ve ölçüm tohumu tutarlılığı | 6 PASS / 0 FAIL | dogrulama/kaynak-sayaci-sonuclari.json | Sentetik güvenlik fixture'ı + mevcut gerçek sayım raporuna karşı kontrol |
| Ekran JS durum ve HTML üretimi | 20 PASS / 0 FAIL | dogrulama/ekran-durum-kontrolu.json | Node vm; gerçek DOM/render değil |
| Yedi ekranın HTML etiket ve tablo yapısı | 7 ekran kontrol edildi | dogrulama/ekran-html-semantik-kontrolu.json | Tek h1, etiket, id ve hücre sayıları; görsel okunabilirlik ölçümü değil |
| Gömülü logo/font/SVG referansları | PASS | dogrulama/ekran-varlik-kontrolu.json | Kaynak byte eşliği; tasarım onayı değil |
| Manifest ve beş MCP aracının giriş/çıkış şemaları | PASS | PoC L25 | JSON Schema; wire protocol entegrasyonu değil |
| Yönetim OpenAPI bileşenleri ve yerel referanslar | PASS | PoC L31 | 24 operasyon; çalışan HTTP endpoint veya tam OpenAPI araç doğrulaması değil |

## Doğrulanan Teknik Değişmezler

Salt okunur SQLite bağlantısında yazma engellendi. ATTACH ayrı authorizer kontrolüyle reddedildi. Kullanıcı değerinin parametre binding üzerinden SQL'e komut olarak girememesi ve sınırlı literal FTS dönüştürme gösterildi. Bu küçük PoC, ürün uygulamasında bütün query yollarının güvenli olduğu iddiası değildir.

Yeni tam paket fixture'ında eski ekran, ona ait ilişki, metin indeksi ve vektör kaydı bulunmadı. Yanlış project_id ve eski expected_package_id reddedildi. Yerel tek süreçte pointer replace davranışı kontrol edildi; çökme anı, eşzamanlı worker ve Windows dosya kilidi testi yapılmadı.

VERIFIED relation'ın LLM yöntemiyle kendini doğrulaması, kanıtsız verified kayıt ve kanıtsız chunk reddedildi. Kapsam mirası source_file→evidence/entity, entity→chunk ve dayanak evidence→türetilmiş nesne yollarında kontrol edildi. Şema incelemesinde tespit edilen eksik miras yolları test eklenerek düzeltildi.

Model muhasebesinde cache tokenları input'a, reasoning tokenları output'a ikinci kez eklenmedi. İlk deneme başarısız ve kullanım bilinmiyorsa NULL kaydı korundu. Sonraki başarılı deneme öncekinin kaydını silmedi. Sınırlı formül testleri kullanıcı konfigürasyonundaki fiyatla matematik davranışını doğrular; sağlayıcıya gerçek çağrı yapılmadı.

Yönetim connection profile'ı projeye bağlandı. API sözleşmesi Git/import tür ayrımı, aynı proje kaynak aidiyeti, geçerli import handle ve secret_ref izin listesi kurallarını açıklaştırıyor. Bunlar bağımsız tasarım incelemesinde görülen risklere karşı sözleşme düzeltmeleridir; çalışan HTTP auth testinin sonucu değildir.

## Kaynaklardan Öğrenilenler

İnceleme 12 girdi arşivi/dosyası üzerinden yürütüldü. Yedi kaynak kökünün kapsamlı sayacı 24.406 dosya ve 144.632.423 bayt kaydetti. Diğer arşivler ortak UI, skill ve template incelemesi için kullanıldı. Dosyaların tamamının iş semantiğinin elle doğrulandığı iddia edilmiyor.

ODI XML: 62.801.770 bayt; 54 sınıf; 41.442 nesne; 676.786 alan. 295 SourceTab parent bağı veri kümesi üzerinden çözülüyor. Tasarım adımlarında IStep, scenario adımlarında ScenNo/Nno anahtarı kullanılıyor. Bu bulgular gerçek dosya sayımı ve referans tutarlılığı sonucudur. Tam uygulama/kolon lineage'i elde edilmiş değildir.

SKY backend'deki 4.977 JavaScript dosyası derlenmiş Next statikleridir. Aynı frontend kaynak deposuyla tekrar indekslenmemesi tasarıma eklendi. Dinamik SQL ve çalışma zamanı seçimi gibi çözülemeyen alanlar coverage olarak kalır.

İncelenen kaynak kopyasının SHA-256/byte kimliği `dogrulama/girdi-kimlikleri.json` ve `kaynak_envanteri.json` içinde. Dosya adındaki commit ipucu uzaktaki repo veya PROD'da doğrulanmış revizyon değildir.

## Dar Performans Ölçümü

2.000 sentetik FTS satırı üzerinde, bellekte tutulan SQLite'ta 50 tekrar yapıldı. Aynı süreçte ölçülen p50 0.0046 ms, p95 0.0074 ms. Disk, ağ, model, yetki altyapısı ve gerçek korpus bu deneyde yoktur. Bu sayılar ürün SLA'sı veya model kalitesi olarak kullanılmamalıdır.

Vektör biçimi fixture'ı dört boyutlu sentetik vektör kullanır. BGE-M3 1.024 boyutlu gerçek endpoint testi yapılmadı. Boyut/sonluluk ret mekanizması ile gerçek embedding kalitesi ayrı konulardır.

## NOT_RUN Olanlar

- Gerçek Bitbucket token/kullanıcı/parola ve kurum CA bağlantısı.
- Kurum içi LiteLLM erişimi, gerçek embedding boyutu, token sayaçları ve görev kalitesi.
- Çalışan MCP/HTTP araç çağrıları, SSO audience/scope ve proxy davranışı.
- Gerçek ürün üzerinde 35 negatif + 5 normal güvenlik kabul vakası.
- Gerçek LLM ile dolaylı prompt injection ve RAG zehirleme dayanıklılığı.
- Gerçek browser DOM/CSS yerleşimi, mobil görünüm, modal klavye odağı ve kontrast ölçümü.
- Windows/POSIX çok süreç/çökme enjeksiyonlu etkin paket geçişi.
- Uygulama dağıtım receipt'iyle gerçek PROD eşleşmesi, yük testi ve siber güvenlik/komite onayı.

Ekran görsel kontrolünde yerel tarayıcı ikilisi bulunmadı; bağlantılı browser bağlamı yoktu. Bulut tarayıcı yerel file URL'sini güvenlik politikası nedeniyle açmadı. Bu nedenle görsel PASS veya ekran görüntüsü üretilmedi. Ekran dosyası doğrudan kullanıcının tarayıcısında açılabilen etkileşimli taslaktır.

## Tekrar Çalıştırma

Paket kökünde:

```bash
python dogrulama/yerel_dogrulama.py
python dogrulama/kaynak-sayaci-kontrolu.py
node dogrulama/ekran_dogrula.cjs
```

İlk komut Python jsonschema gerektirir. Diğer bağımlılık ve kapsam notları betik başlıklarındadır. Tam gerçek kaynak sayımını yeniden yapmak için orijinal arşivleri tekrar sağlamak gerekir; güvenlik ve gereksiz çoğaltmayı önlemek için bu teslim paketinde orijinal kaynaklar yoktur.

```bash
python dogrulama/kaynak_incele.py --sources-root /yerel/acilmis-kaynaklar --odi-xml /yerel/odi.xml --output /yerel/kaynak-envanteri.json
```

Bu örnek yerel yollar doldurulmadan çalıştırılmaz. Kurum smoke betiği ayrı `--run` bayrağı ve yerel ortam sırları ister; hazırlık kontrollerinin parçası olarak otomatik ağ çağrısı yapmaz.


## Teslim Revizyonu

Son kullanıcı kararıyla UI semantic ikon–metin–renk önceliği, gerçek LiteLLM yönetim anahtarı ve T01–T16 kesintisiz görev protokolü dokümanlara işlendi. Ürün kodu ve sentetik HTML prototipi değiştirilmedi. Önceki yerel PoC sonuçları hazırlık sürümünün sonuçlarıdır; gerçek LiteLLM erişimi, model benchmarkı ve canlı tarayıcı testleri bu revizyonda çalıştırılmadı.


## Cortex Son Paket Kontrolü

İsim, ortak skill, yerel secret ve iki model profili güncellemesinden sonra yerel doğrulama yeniden çalıştırıldı: 31 PASS, 0 FAIL. Node VM ekran durumu kontrolü: 20 PASS, 0 FAIL. Model smoke betiği Python sözdizimi kontrolünden geçti; gerçek çağrı yapılmadı. Önceki kaynak sayaçları bu turda tekrar çalıştırılmadı. Bitbucket token/parola eksik, kurum ağı ve tarayıcı görsel testleri NOT_RUN. Yeni ortak UI standardı üretim kabulüdür, HTML görsel doğrulaması değildir.
## Ürün geliştirme koşumları

Ürün testleri yukarıdaki hazırlık kontrollerinden ayrıdır. T01 yerel koşumu Windows x64, Python 3.13.17 ve SQLite 3.50.4 ile yapıldı. Ortak yönergeler kurulu gpu-ai-skills dizininden okundu. Dizin Git üstverisi içermediği için fba6790f230 ile ilişkisi doğrulanamadı.

| Görev | Yerel sonuç | Kanıt ve kalan sınır |
|---|---|---|
| T01 | PASS | İzole runtime ortamında `python -m unittest tests.test_t01 -v` 7/7, `pip check` başarılı. FastMCP 4.2.9 ve belgeli `http_app` içe aktarıldı. Yanlış proje, bozuk hash, yanlış şema, geçersiz manifest ve runtime yazma reddedildi. Dağıtım ve MCP taşıması T10/T14 kapsamındadır. |
| T02 | PASS yerel / BLOCKED kurum | `python -m unittest tests.test_t02 -v` 4/4. Proje kapsamı, sır referansı, aynı origin, yönlendirme reddi ve commit sabitleme mock ile geçti. Kurum Bitbucket tokenı bekleniyor. REST uçları [Atlassian Bitbucket Data Center belgelerine](https://developer.atlassian.com/server/bitbucket/rest/v1000/api-group-repository/) göre seçildi. |
| T03 | PASS yerel | `python -m unittest tests.test_t01 tests.test_t02 tests.test_t03 -v` 14/14. ZIP traversal, Windows yol ve sembolik bağ, büyük üye, DTD, XML derinliği, üretim çıktısı ve sır alanı dışlama kontrol edildi. Büyük kurum export'u ve kurum karantina dizini izinleri doğrulanmadı. |
| T04 | PASS yerel çekirdek | `python -m unittest tests.test_t04 -v` 3/3. Süresi geçen lease, kesinti, aynı checkpoint'in tekrar kullanımı, eski worker reddi, iptal ve Last-Event-ID olay biçimi doğrulandı. Yönetim HTTP rotası üzerinden uçtan uca akış T13 kapsamındadır. |
| T05 | PASS desteklenen alt küme | `python -m unittest tests.test_t05 -v` 3/3. GPU `bb1047d4` DDL 4 varlık ve 3 ilişki, SKY `e8fe8022` DDL 25 varlık ve 24 ilişki üretti. GPU `97814d90` ve SKY `e62c9b69` bağımlılık export'larından sırasıyla 2 ve 4 açık başvuru okundu. Paket gövdesi ve çalıştırma semantiği için kesin lineage üretilmedi. |
| T06 | PASS GPU yerel export | `python -m unittest tests.test_t06 -v` 3/3. Gerçek `d98cdf5c` GPU export'u 7.597 varlık ve 12.183 yapısal başvuru üretti. Dataset zinciri 295, paket Ok/Ko 1.057/316, senaryo Ok/Ko 824/197 eşleşti. 35 ilişkisel başvuru ile expression lineage kapsam dışı veya çözümsüz kaldı. SKY ODI export'u NOT_RUN. |
| T07 | PASS yerel fixture | `python -m unittest tests.test_t07 -v` 3/3. Spring route ve overload kimliği, TSX bileşeni, dinamik çağrı kapsamı ve generated JS dışlama doğrulandı. Kurum proxy/alias eşlemesi sağlanmadan web çağrısı kesin backend ilişkisi üretmiyor. |
| T08 | PASS yerel | `python -m unittest tests.test_t08 -v` 3/3. Derlenmiş knowledge paketi read-only açıldı. FTS içerikle doğrulandı, kanıtsız kayıt ve daha dar scope reddedildi, eksik kaynak etkinleştirme engeli olarak kaldı. |
| T09 | PASS yerel | `python -m unittest tests.test_t09 -v` 3/3. Exact ve FTS sırası, ACL-before-limit, literal FTS, kapsamlı grafik ve yetkisiz kanıt reddi doğrulandı. Kurum korpusunda gecikme ve FTS istatistiksel yan kanal kapısı açık. |
| T10 | PASS yerel taşıma / NOT_RUN kurum SSO | İzole ortamda `python -m unittest tests.test_t10 -v` 3/3. FastMCP 4.2.9 ile 2025-11-25 initialize, beş tools/list ve structured tools/call, yanlış audience 401, yanlış proje 403, Host/Origin ve yasak parametre reddi geçti. Kurum anahtarı ve issuer eşlemesi sınanmadı. [FastMCP taşıma belgesi](https://gofastmcp.com/docs/deployment/running-server). |
| T11 | PASS mock / NOT_RUN kurum LiteLLM | `python -m unittest tests.test_t11 -v` 4/4. Kullanım ve cache semantiği, çelişki/eksik kullanım, bloke alias ve kanıt kapsamı doğrulandı. `python -m apps.management.smoke both` iki profil için `APPROVED_ORIGIN_MISSING` döndürdü. Kurum uç noktasına çağrı yapılmadı. |
| T12 | PASS sentetik / NOT_RUN kurum | `python -m unittest tests.test_t12 -v` 2/2. Sentetik corpus'ta lexical eşleşmesi olmayan sorgu bir izinli dense sonuç döndürdü, exact eşleşme önceliğini korudu. Yanlış fingerprint, boyut veya sonluluk reddedildi. Kurum boyutu, sabit deployment kimliği ve kalite karşılaştırması NOT_RUN. |
| T13 | PASS yerel API ve tarayıcı | `python -m unittest tests.test_t13 -v` 2/2. Yetkili upload → snapshot → worker → paket ve Last-Event-ID SSE yerel API ile doğrulandı. `npm run build` başarılı. `npm test` Edge 2/2. Yedi ekran, dört audit alanı, üç görünüm, proje geçişi, 320 px, koyu tema, Enter ve modal kontrol edildi. Kod paketi boyutu için Vite uyarı verdi. Kurum oturumu NOT_RUN. [İnnova kurumsal kimlik](https://www.innova.com.tr/kurumsal-kimlik). |
| T14 | PASS yerel / NOT_RUN kurum yayın kaydı | `python -m unittest tests.test_t13 tests.test_t14 -v` 5/5. Ed25519 imzalı sentetik makbuzla iki yerel sürüm, süren isteğin tutarlı paketi, yanlış proje, eksik kaynak, yanlış release, başarısız pointer replace ve doğrulanmış yeniden deneme sınandı. Kurum deploy kanalı, makbuzu ve PROD etkinleştirme NOT_RUN. |
| T15 | PASS yerel | `python -m unittest tests.test_t13 tests.test_t15 -v` 3/3. Değişmeyen dosyada cache hit, kapsam değişikliğinde cache miss ve silinen girdinin cache, entity/kanıt/ilişki, FTS ve vektörden çıkması doğrulandı. Aynı snapshot'ın tam derleme ve cache'li sonucundaki kanıt ve indeks kayıtları eşleşti. |
| T16 | Yerel pilot PASS, açık kapılar kayıtlı | İzole yönetim ortamında 46 PASS, ayrılan 3 MCP testi runtime ortamında geçti. Runtime tekrarlı T01 dahil 10/10. Edge 2/2 ve TypeScript/Vite derlemesi başarılı. DDL → worker → onay → imzalı sentetik yerel release → beş MCP aracı uçtan uca geçti. Sentetik GPU/SKY exact Top1 ve kanıt 24/24. Üç SBOM üretildi. Kurum SSO/Bitbucket/LiteLLM, uzman retrieval/LLM, tam güvenlik matrisi ve gerçek dağıtım kapıları [kabul ve işletim kaydında](18_ISLETIM_VE_KABUL.md) belirtildi. |

### T11 bağlantı takibi

OpenCode ayarlarında tek uygun HTTPS LiteLLM sağlayıcısı bulundu. Adres ve origin yalnız smoke işleminin ortamına aktarıldı. Yönetim anahtarıyla DeepSeek ve Qwen beklenen sentetik JSON yanıtını döndürdü. Embedding-IT 1.024 boyutlu sonlu ve sıfır olmayan vektör döndürdü. Üç denemede de kullanım ölçüldü. Query anahtarı Cortex yükleyicisinde çözülemedi, query çağrısı yapılmadı. Bu koşum sabit embedding deployment kimliğini veya model kalite kabulünü doğrulamaz.

### Repo dışı LiteLLM yapılandırması

Yerel giriş dosyasındaki LiteLLM gateway adresi OpenCode yapılandırmasıyla eşleşti. Yönetim ve query anahtarlarıyla DeepSeek ve Qwen sentetik JSON yanıtı, Embedding-IT ise 1.024 boyutlu sonlu vektör döndürdü. Sonuç 6/6 PASS. İzinli HTTPS origin eklenerek Cortex'in repo dışı dosyası oluşturuldu. Süreç ortamındaki anahtarlar kullanılmadan Cortex yükleyicisiyle dosya geri okuma kontrolü geçti. Bitbucket kimliği giriş dosyasında bulunmadığı için ağ denemesi yapılmadı.

### TLCSKY-11585 SKY gerçek kaynak pilotu

Yerel `sky-db` commit'i `9891bd89` ile 3.532 dosya yönetim API'si, worker ve paket doğrulayıcıdan geçti. İlk koşumda Oracle DDL kaynaklı 16 exact eksik bulundu. Dört regresyon vakası eklendi. Oracle `ENABLE`, geçici tablo ve tamamlayıcı log grubu desteğiyle aynı arşivde exact Top1 ve kaynak kanıtı sonucu 8/24'ten 24/24'e çıktı. Yönetim ortamında 51 test, ayrı runtime ortamında 10 test geçti. Runtime koşumu yönetimde ayrılan üç MCP testini de kapsadı.

13 yol çakışmasına ait 26 dosya, kalan parser kapsam açıkları ve yerelde bulunmayan SKY backend/frontend kaynakları nedeniyle paket onayı reddedildi. SKY ODI sağlanmadı. Bitbucket TLS zinciri doğrulaması geçmedi ve erişim kimliği mevcut değildi. Kurum SSO ve uzman kalite ölçümü NOT_RUN. Yerel pilotun doğrulanmış sonuçları [sky-pilot.json](../dogrulama/urun/sky-pilot.json) dosyasındadır.

### GPU gerçek kaynak pilotu ve proje ayrımı

12 Aralık 2026 tarihli ODI 11g export'u ve yerel `gpu-db` ile `gpu-fusion` arşivleri yönetim API'sinden yüklendi. Worker altı kaynak ve 4.530 dosyadan GPU aday paketi üretti. Paket bütünlüğü, FTS indeksi ve kaynak kanıtları doğrulandı. Altı bileşenin her birinde dört exact örnek ilk sırada doğru varlığı ve kaynak kanıtını döndürdü. Bir ODI mapping örneğinin okuma ve yazma ilişkileri XML kanıtıyla doğrulandı.

GPU ve SKY için yerel imzalı JWT'lerle karşılıklı proje erişimi ve paket açma reddi doğrulandı. Partner bileşenini SKY'a ekleme isteği 403 döndürdü. GPU adayının onay isteği beş zorunlu kaynaktaki kapsam açıkları nedeniyle 422 döndürdü. Gerçek ODI 12c export'u yüklemede 422 döndürdü. İki ODI sürüm regresyonu dahil yönetim ortamında 53, runtime ortamında 10 test geçti. Örnekler katalogdan seçildi. Uzman sorgu seti, LiteLLM içerik koşumu ve kurum SSO bu pilotta NOT_RUN. [GPU koşum kaydı](../dogrulama/urun/gpu-pilot.json).

### SKY `master` kaynaklarının birlikte derlenmesi

Bitbucket `master` revizyonları Windows Git üzerinden sertifika doğrulamasıyla alındı. `sky-microservis` `1ab7f230`, `sky-spring-ui` `3b47d079` ve `sky-db` `b045b648` revizyonlarından 5.287 dosya yönetim API'si, worker ve paket doğrulayıcıdan geçti. Aynı UI dosyasındaki iki ayrı bildirim aynı katalog kimliğini ürettiği için ilk derleme durdu. Çakışan bildirimler satır ve sütunla ayrıldı, mevcut tekil kimlikler korundu ve parser cache sürümü güncellendi.

Yeni adayda 24 exact sorgunun 24'ü ilk sırada doğru kaynağı ve kanıtı döndürdü. Bir Spring route ilişkisinin kaynak kanıtı ve GPU/SKY erişim reddi doğrulandı. Üç kaynaktaki parser kapsam açıkları nedeniyle adayın onay isteği 422 döndürdü. Yönetim ortamında 54 ve runtime ortamında 10 test geçti. SKY ODI sağlanmadı. [SKY master koşum kaydı](../dogrulama/urun/sky-master-pilot.json).

### GPU ODI ve embedding ekran demosu

Yerel ve yalıtılmış yönetim oturumu gerçek GPU 11g export'unu yükledi ve normal worker ile 153 mapping ile 19.770 kaynak kanıtı çıkardı. Örnek mapping'in okuma ve yazma ilişkileri XML kanıtıyla doğrulandı. Aday paketin bütünlük kontrolü geçti. Model çağrısı sayısı sıfır, manifestte embedding kapalıydı. Tarayıcıda kaynak kaydı, tamamlanmış derleme ve etkileşimli eğitim ekranı görüldü.

Sentetik örnek pakette kanıt parçalarından vektör dizini ve hibrit sıralama çalıştırıldı. Bir sorguda metin indeksi sonuç döndürmezken hibrit arama beklenen tabloyu getirdi. İkinci sorguda tam tablo adı, diğer tablonun daha yüksek vektör benzerliğine rağmen ilk sırada kaldı. Bu demo gerçek ODI içeriği için model çağrısı veya semantik kalite kabulü içermiyor.

### Yönetim ekranında tarama akışı

SSE akışı kaynak alma, dosya sayısı, sabit kaynak kopyası, ayrıştırma, metin indeksi, doğrulama ve paket kaydını gösterir. İş ayrıntısından geçmiş olaylar yeniden açılır. Model Kullanımı boş işin nedenini gösterir. Yönetim kayıtlarında tablo ve ayrıntı penceresi kullanılır. Edge testinde tarama düğmesi, gerçek yerel worker, olay paneli ve model çağrısı olmayan iş doğrulandı. Tarayıcıda GPU ODI 11g kaynağıyla başlatılan yeni tarama, panelde sıraya alınmadan aday paket kaydına ve tamamlanmaya kadar izlendi. Edge 3/3, yönetim 54/54 ve runtime 10/10 test geçti.

### Kurum embedding modeliyle ekran denemesi

12 Aralık 2026 tarihinde mevcut yerel LiteLLM ortam ayarlarıyla yönetim ve sorgu profili smoke toplam 6/6 geçti. Model Kullanımı ekranından başlatılan sentetik ODI denemesi üç mapping için geçici vektör paketi üretti. Embedding-IT iki çağrıda 1.024 boyutlu sonuç verdi. Ortak örnek metin, iki profilin deneme için aynı vektör uzayında çalıştığını kontrol etmekte kullanıldı. Yönetim çağrısı 78, sorgu çağrısı 23 girdi tokenı kaydetti. Ekranda ölçülen süreler sırasıyla 212 ve 152 ms idi.

“Ödenen ücret hangi iş akışına kaydedilir?” sorgusunda metin indeksi eşleşme bulmadı. Hibrit arama ilk sırada fatura tahsilatı mapping'ini getirdi ve kosinüs benzerliği 0,53029 ölçüldü. Tarayıcıda gönderilen sentetik metin, normalize vektörün ilk altı değeri ve iki kullanım kaydı görüldü. Kurum kaynağı kalite korpusu ile kalıcı deployment kimliği bu denemenin kapsamı dışındadır. Yönetim 55/55, runtime 10/10 ve Edge 3/3 test geçti.

### Tek proje seçimi ve kaynak ekleme

Üst çubuktaki tek proje seçiminden GPU ve SKY arasında geçiş doğrulandı. Kaynak formundan DDL dosyası teknik kimlik girmeden yüklendi ve kayıt dosya adıyla listelendi. API kontrolünde dosya değişikliğinde mevcut kaynak kimliği korundu. Bitbucket kaydında depo adı ve GPU Partner alt dizininden bileşen üretildi. Bu kontrol Bitbucket erişim bağlantısını açmadı. Yeni yönetim veritabanı kurulumunda GPU ve SKY proje kayıtları oluştu. Yönetim 56/56 ve Edge 4/4 test geçti.

### GPU ODI yapısal kabulü ve kapanış tekrarı

12 Aralık 2026 koşumunda SHA-256 ile sabitlenen GPU 11g export'undaki mapping, tablo, dataset ve kaynak tablo alanları, ürün ayrıştırıcısından bağımsız bir XML okumasıyla karşılaştırma girdisi olarak çıkarıldı. `cortex-structural-v3` ile oluşturulan geçici adayda 153 mapping, 294 benzersiz okuma ve 153 benzersiz yazma ilişkisi eşleşti. 447 ilişki için 448 ayrı XML kanıtı doğrulandı. Okuma/yazma zincirinde çözülemeyen başvuru bulunmadı. Derleyicinin diğer ODI başvuruları ve ifade ilişkileri için bildirdiği kapsam açıkları devam ediyor. Yetkisiz erişim, bilinmeyen mapping ve etkinleştirme sınırları doğrulandı. Gerçek 12c dosyası `ODI_VERSION_UNSUPPORTED` ile reddedildi. [Yapısal koşum verisi](../dogrulama/urun/gpu-odi-kabul.json).

Kurum LiteLLM bağlantısında yönetim ve sorgu profilleriyle 6/6 deneme geçti. Aynı sentetik okuma ve yazma kanıtıyla DeepSeek ve Qwen, beklenen kanıt kimliği ve iki tablo adını içeren `CANDIDATE` açıklamalar verdi. Qwen ilk koşumun bütçesine takıldı ve 384 çıktı tokenıyla, tek çağrıya izin veren ayrı koşumda başarılı oldu. Gerçek iş olgularının uzman değerlendirmesi ve kalıcı model kimliği doğrulaması NOT_RUN.

Yönetim 56/56, ayrı runtime 10/10 ve Edge 4/4 test geçti. Vite derlemesi tamamlandı ve mevcut bundle boyutu uyarısını verdi. Cortex Bitbucket bağlantısı için izinli origin ve salt okunur kimlik bulunamadı. Kurum SSO ve sürüm makbuzu yapılandırmaları yoktu. Kurum güvenlik matrisinin tamamı, container ve kurum CI bu koşumda çalıştırılmadı.

### Yönetim ekranlarında duyarlı yerleşim ve LiteLLM incelemesi

Edge'de yedi yönetim ekranı 320, 390, 768, 1280 ve 1920 CSS piksel genişliğinde tarandı. Sayfa düzeyinde yatay taşma görülmedi. İlk koşumda 320 pikselde satır ayrıntısı düğmesi tablonun yatay kaydırma alanı dışında kaldı. Düğme sabit ilk sütuna alındı ve ayrıntı penceresinin bütün genişliklerde erişilebilirliği sınandı. Dosya ve Bitbucket kaynak formları 320 ve 1920 pikselde açıldı. Kaydetme eylemi görünür kaldı. “Ana İçeriğe Geç” klavye bağlantısı artık açık ekranı değiştirmeden ana içeriğe odaklanıyor. Ayarlar'da bağlantı ve model tablolarının erişilebilir adları ayrıldı.

LiteLLM yönetim profiliyle ayrı masaüstü ve mobil inceleme görevleri çalıştırıldı. DeepSeek geniş tablolardaki satır işlemini, Qwen klavye odağını önceliklendirdi. İlk iki çağrı kısa çıktı bütçesinde geçerli JSON üretemedi. Yapılandırılmış çıktı ve sınırlı ek bütçeyle iki inceleme tamamlandı. Tarayıcı testleri model önerilerinden bağımsız olarak iki hatayı eski davranışta yeniden üretti ve düzeltmeleri doğruladı. Model Kullanımı ekranından başlatılan canlı önizleme üç sentetik ODI mapping için 1.024 boyut döndürdü. Tahsilat mapping'i ilk sırada geldi ve kosinüs benzerliği 0,53031 ölçüldü.

Geniş tablolar, dinamik formlar ve canlı tarama/model durumları daha kapsamlı ekran kontrolü gerektiriyor. Vite ana JavaScript paketini 981,65 kB, gzip boyutunu 315,17 kB olarak bildirdi. Ölçüm CSS genişliği ve masaüstü Edge ile sınırlıydı. Fiziksel mobil cihaz, diğer tarayıcılar, metin büyütme ve gerçek yükleme gecikmesi bu koşumda ölçülmedi.
# Bütünleşik revizyon kontrolü · 12.12.2026

- Bileşen, nesne ve yönlü ilişki toplamları normal derlemenin ürettiği aday paketten okunuyor. Yönetim API kontrollerinde iki nesne, bir ilişki ve tek ayrıştırılan dosya görülüyor. Yetkisiz kapsam ve farklı proje görünür sonuç üretmiyor. Kanıt kontrollü DDL fixture’ına aittir.
- React derlemesi ve altı Edge kontrolü geçti. Dört ana menü, Derlemeler altındaki kullanım sekmesi, aday mimari haritasından filtreli Bilgi Keşfine geçiş, kaynak kanıtı ve GPU→SKY proje değişimi çalıştı. 320, 390, 768, 1280 ve 1920 pikselde yatay sayfa taşması görülmedi. Genel Bakış 1280 piksel açık, 320 piksel koyu ekran görüntüleri incelendi.
- Derleyici kontrolünde, farklı kaynaklardaki statik HTTP çağrısı ve uç nokta eşleşmesi aday kaldı. Çift uç nokta aday bağlantı oluşturmadı. Hedefin kapsamı eksik olduğunda ilişki gösterilmedi. Python/FastAPI, JavaScript, Markdown ve JRXML aynı envanter sözleşmesinde ölçüldü. Go örneğinde ayrıştırıcı bulunmadığı ve kapsamın kısmi olduğu görüldü.
- Normal Yönetim API → worker → model → aday paket koşumunda sentetik bir DDL girdisiyle gerçek LiteLLM geçidinde beş çağrı tamamlandı. DeepSeek ve Qwen uzman, sentez ve bağımsız doğrulama, Embedding-IT vektör işleri yaptı. Sağlayıcı 1.480 girdi ve 1.325 çıktı tokenı bildirdi. Tanımlı fiyatla hesaplanan toplam 0,003766855 USD. Ayrı bir Edge koşumu aynı akışta beş çağrıyı, token grafiğini ve aday paketten Bilgi Keşfine geçişi doğruladı. 62 vektör ve 17 çağrılık daha büyük kontrol mock geçitte geçti. Bu koşumlar gerçek GPU/SKY embedding ölçeğini temsil etmiyor.
- Yerel GPU 11g ve 12c export’ları ayrı aday paketler üretti. 11g’de 153 mapping, 352 procedure ve 69 ifade kaydı çıktı. 12c’de 26 mapping, 45 connector, 109 procedure ve 579 ifade kaydı çıktı. Seçilen ifadelerin sabit değerleri maskelendi. Kapsam açıkları pakette tutuldu. [A01–A12 sonuçları](18_ISLETIM_VE_KABUL.md#bütünleşik-revizyon--12122026)
- Tam GPU ve SKY model koşumları ayrı sırasıyla 52.362 ve 45.520 vektör oluşturdu. Bağımsız Query profili otomatik etiketli hibrit aramada 24/24 ve 23/24 ilk 10 eşleşmesi verdi. İzole Yönetim 66, runtime 12 ve Edge 7 test geçti. İlk ODI ayrıştırıcı denemesinde kütüphane uyarıları yapısal SQL parçalarını çıktı olarak yazdı. Uyarılar kaynak ayrıştırıcısında kapatıldı ve gerçek export kontrolleri yalnız toplu çıktıyla tekrarlandı. [Tam koşum kanıtı](../dogrulama/urun/revizyon-model-2026-12-12.json)

## 17 Aralık · GPU master karantina ve ODI 11g pilotu

Cortex v19 kaynak alımında Java ve JavaScript/TypeScript atamalarını sözdizimi ağacıyla denetler. Yalnız doğrulanabilen çalışma zamanı referansları kabul edildi. Sentetik sabit parola, token, API anahtarı, dolaylı sabit değer, özel anahtar, JDBC ve kimlik bilgili URL örnekleri karantinada kaldı. Eksik sözdizimi ve gizli dosya adları da reddedildi.

Yerel takip edilen `origin/master` revizyonları `gpu-fusion 5aafc0f7` ve `gpu-db eb4397fc` baştan tarandı. Önceki adayla Git dosya hash'leri eşleşti. Dokuz dosya yeniden kabul edildi. Backend'de dört dosyadan 133 katalog varlığı üretildi. Frontend'de üç, Partner UI'da iki dosya ayrıştırıldı ve bu beş dosya bağımsız katalog varlığı üretmedi. Karantinada backend 31, frontend 16 ve Partner UI 20 olmak üzere 67 dosya kaldı. Uzak `master` güncelliği kimlik doğrulaması sağlanamadığı için doğrulanamadı.

GPU adayı `8f364a92-f17b-47c4-8fab-8b8e5ca9010f` için manifest ve SQLite/FTS kontrolleri geçti. ODI 11g içeriği hash ile önceki adayla eşleşti. Paketin tek ODI ayrıştırıcısı `odi-11g-v4` olarak doğrulandı. ODI 12c yükleme, derleme ve yayın kapısında reddedildi. Yerel MCP, karantinadan çıkan backend dosyası, DB ve 11g mapping için kaynak kanıtı döndürdü. SKY yetkisi HTTP 403 aldı. Yönetim paketinde 235 test geçti ve 10 test atlandı. Ayrı runtime ortamında 17 test geçti.

Beş zorunlu kaynak kısmi ve 13.883 açık kayıt var. Yayın denetimi `PACKAGE_COVERAGE_BLOCKED` döndürdü. Adayda vektör indeksi kapalı, model çağrısı sıfır ve Kovan etkinleştirmesi `NOT_RUN`. Dosya ve kontrol sonuçları adayın yanındaki `master-karantina-sonucu.json` içinde.

## 17 Aralık · GPU master beş yayın engeli

Cortex v20, master'da yedi Java ve TypeScript dosyasını çalışma zamanı referansı olarak doğruladı. Karantinada 60 dosya kaldı. Frontend ve Partner UI'da aynı kaynak içindeki Next.js çağrıları rota bildirimiyle aday ilişki olarak kaydedildi. Geçerli JSX metnindeki ayrıştırıcı hatası ve Oracle export'undaki aynı tipin mevcut niteliğini değiştiren bildirim giderildi.

GPU adayı `8fcfb741-457e-4ba8-ad45-5c5e096260c8` için manifest, SQLite/FTS ve yerel MCP kontrolleri geçti. Sabit ODI 11g export'u kullanıldı. Açık kayıt 13.883’ten 13.867’ye düştü. Backend 29, frontend 22, Partner UI 19, DB 13.793 ve ODI 11g 4 açık paket nedeni ile kısmi kaldı. Normal yayın denetimi `PACKAGE_COVERAGE_BLOCKED` sonucunu verdi. Uzak master güncelliği doğrulanamadı.

Yönetimde 238 test geçti, 10 test atlandı. Ayrı runtime ortamında 17 test geçti. GPU-Kovan-Yayin-Kapsami.md dosyası kaynak bazlı sonuç, karar ve kanıt gereksinimlerini listeler.

## 17 Aralık · GPU tam yayın kararı ve ek kaynak kontrolü

Tam yayın için altı kaynak zorunlu kaldı. Güncel master ve onaylı DEV snapshot envanterinde aynı tür ve tam ada sahip 3.908 Oracle nesne kimliği bulundu. DEV verisi ayrı ortam kanıtı olarak kullanıldı. Üç tarihsel ODI 11g anlık görüntüsü aynı ham export'a dayanıyor. Yeniden ayrıştırma, güncel 11g adayındaki eksik referansları tamamlamadı.

Cortex v21, frontend çağrısındaki kodlanmış tek yol parametresini aynı kaynak ve HTTP yöntemiyle eşleşen Next.js rota bildirimiyle aday ilişkiye bağladı. GPU adayı 8544270c-56d6-4bcb-96af-568fe4ff8673 içindeki dinamik frontend açığı bir azaldı. Paket 13.866 açık kayıt ve beş zorunlu kapsam engeli taşıyor. Uzak master erişimi doğrulanamadı. Yayın kapısı PACKAGE_COVERAGE_BLOCKED.

## 17 Aralık · GPU tam yayın kaynak teslimi

Cortex v22, test otomasyonu geçmiş sorgusunun değişmez yerel yolunu ve aynı dosyadaki sorgu oluşturucuyu kaynak kanıtıyla ayrıştırdı. Çağrı aynı bileşendeki GET rota bildirimiyle aday ilişki olarak bağlandı. GPU adayı e2640a33-43f4-47af-8987-3b332606363f için 13.865 açık kayıt ve beş zorunlu yayın engeli kaldı. Yalnız ODI 11g girdisi kullanıldı. Paket ve yerel MCP doğrulaması geçti. Yönetimde 240 test geçti, 10 test atlandı ve ayrı runtime ortamında 17 test geçti.

Kaynak teslim listesi Oracle DDL, ODI 11g Smart Export, etkili GPU/Partner yönlendirme kuralları, karantinadaki kaynak revizyonları ve gerçek dağıtım kaydını tanımlar. Yerel kanıt eklerinde 1.934 DB kimlik ve ilişki ucu, 35 ODI 11g join başvurusu ve 60 karantinadaki master dosyası listelendi. Kovan yayın kapısı kapalı kaldı. Uzak master güncelliği doğrulanamadı.

Son kullanıcı kararıyla teslim listesi uygulama kodu, Oracle DDL ve mevcut ODI 11g XML ile sınırlandı. YAML ve dağıtım ağ yapılandırması bilgi paketi kaynağı kapsamından çıkarıldı. Adayın altı kaynak girdisi bu kararla eşleşiyor.

## 17 Aralık · GPU Oracle ve ODI 11g yeniden doğrulama

Cortex v23, Oracle export içindeki isimsiz anahtar kısıtlarının durumunu aynı kısıt türü ve sıralı kolonlarla eşleştirdi. İşaretli sayısal indeks parametreleri ve NVL/COALESCE ifadelerindeki açık kolon bağları işlendi. Oracle kısıt durumunda 100 → 21, kısıt konumunda 15 → 8 ve indeks ifadesinde 40 → 2 ölçüldü. Ayrıştırılabilen yeni kanıtlarda 30 ilave eksik hedef referansı kayda girdi. DB açık kayıt toplamı 13.793 → 13.699 oldu.

Sabit ODI 11g XML'deki açık ifade sayısı 227 → 225 oldu. COUNT(*) satır sayımı olarak ayrıştırıldı ve kolon ilişkisi üretilmedi. Hedefi eksik 35 referans, 12 fiziksel eşleme ve 13 dosya kaynağı alt kaydı açık kaldı.

GPU adayı 8d98eb8a-b410-43ab-b57b-8eadf07a76b3, aynı altı kaynak girdisiyle 13.771 açık kayıt taşıyor. Paket ve yerel MCP doğrulaması geçti. Yayın kapısı PACKAGE_COVERAGE_BLOCKED sonucunu verdi ve beş zorunlu kaynak kısmi kaldı. Yönetimde 243 test geçti, 10 test atlandı. Ayrı runtime ortamında 17 test geçti. Uzak master güncelliği doğrulanamadı.

## 17 Aralık · 30 Oracle indeks referansının master karşılaştırması

Önceki derlemeyle fark karşılaştırmasında 30 yeni açık indeks referansı belirlendi. Hedeflerin tamamı aynı master revizyonundaki 24 bölümlemeli tablo DDL'inde tam şema, tablo ve kolon adıyla bulundu. Cortex v24, tanınan fiziksel eklerden ayrılan tablo tanımını mevcut yapısal ayrıştırıcıyla yeniden işler. DDL kaynak konumu korunur ve fiziksel düzen açığı ayrıca kaydedilir. Çözülen indeks başvuruları katalogda aday ilişki durumundadır.

GPU adayı 7e8bb4b7-617e-4c7d-9cff-ab616622665e aynı altı girdiyi ve aynı ODI 11g Smart Export'u kullanır. Oracle'da açık referans sayısı 10.801'den 4.557'ye, toplam açık kayıt sayısı 13.771'den 7.514'e düştü. Fiziksel bölümleme ayrıntıları için 36 kaynak açığı kaydedildi. Beş zorunlu kaynak kısmi kaldı ve Kovan yayın denetimi PACKAGE_COVERAGE_BLOCKED sonucunu verdi. Uzak master güncelliği doğrulanamadı. İndeks ve hedef kolon satırları adayın yanındaki oracle-30-referans.csv dosyasında listelenir.

## SKY · Hedefli açık birim ve çapraz kaynak onarımı

18 Aralık tarihli kullanıcı talimatıyla aynı dört kaynak snapshot'ının tamamlanmış paketi kopyalanarak açık birimler işlendi. Yeniden tam tarama yapılmadı. 9.225 açık analiz birimi 4.377'ye indi. 3.704 birim doğrudan kaynak kanıtıyla kapandı; 27.541 doğrulanmış ODI filtre/dönüşüm kaydı oluştu. 2.567 başarılı uzman, 1.293 başarılı bağımsız inceleme ve 1.197 yeni embedding çağrısı kaydedildi. Onarım geçişinde dört çağrının sonucu belirsiz kaldı ve tekrar gönderilmedi.

Paket 209.035 nesne, 340.565 ilişki, 510.478 kanıt ve 209.954 vektör içerir. Çapraz bağlantılarda ODI–DDL 7.157 doğrulanmış bağ, backend–DDL bir doğrulanmış ve 155 aday bağ, frontend–backend 592 aday çağrı bağı oluştu. Gerçek MCP istemcisi üç kaynak çiftinin ilişki durumunu ve iki ayrı kaynak kanıtını doğruladı. Hibrit arama başarılı oldu. MCP `partial` kapsamı 22.924 toplam açık kayıt bildirir; bunun 4.377'si açık analiz birimidir.

Paketin yazılmış SQLite dosyası ve sonuç checkpoint'i worker kesintisi sonrası model tekrarı olmadan eşleştirildi. Dosya 2.271.932.416 bayt olduğundan 4 GiB yerel manifest sınırı uygulandı. Arşiv ve MCP dosyası doğrulandı. Açık birimlerin büyük grupları model çıktı biçimi (1.639), referans reddi (787), bekleyen inceleme (455), güvenlik denetimi (445) ve yetersiz kanıttır (441). Bu sonuç semantik kapsamın kısmi kaldığını gösterir.

## SKY · Kalan açık birimlerin kaynak kanıtıyla tamamlanması

Kullanıcının 4.377 açık birime ilişkin ek talimatı aynı snapshot üzerinde yürütüldü. İlk hedefli koşumda 3.086 birim kaynak veya önceki incelemelerle kapsandı, 572 yeni uzman isteği kullanıldı. Oracle niteleyici normalizasyonu ve doğrulanmış ODI native eşleme kanıtı sonraki kanıt odaklı işte 616 birimi kapattı. Son kaynak bildirimi ve eksik inceleme işi 115 birimi kaynakla kapsadı. Son iki işte yeni uzman çağrısı sıfırdır. Model geçidinin iki embedding hız sınırı hatasından sonra yalnız eksik vektör istekleri tamamlandı.

Sonuç 14.690 tamamlanan ve 224 açık analiz birimidir. Açık birim sayısı 4.377'den 224'e düşerek 4.153 azaldı. 118 hedef belirsizliği, 35 yetersiz kanıt, 23 desteklenmeyen iddia, 12 güvenlik reddi ve 36 diğer model/inceleme açığı doğrulanmış bilgi olarak yayımlanmadı.

Gerçek paket 2.579.423.232 bayt, 237.218 nesne, 366.845 ilişki, 530.990 kanıt ve 241.805 vektör içerir. 7.905 çapraz kaynak ilişkisi korunmuştur. Çalışan MCP dosyayı yeniledi; Java ve SQL doğrulanmış kaynak olguları sözcüksel aramada, üç çapraz kaynak ilişkisi iki tarafın kanıtlarıyla ve Oracle sorgusu hibrit modda doğrulandı. MCP kapsamı `partial`, açık kayıt sayısı 18.771'dir. Paket SHA-256 `011701c612a25e26d7643aa3910e64577deaf86a5551783e4380504b03256f1b`.
