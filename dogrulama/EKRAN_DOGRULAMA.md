# Ekran Taslağı Doğrulaması

## Doğrulanan Kapsam

`ekran-taslagi.html` için JavaScript sözdizimi kontrolü, 20 durum/HTML üretim kontrolü ve yedi normal ekranın HTML yapı kontrolü yapıldı. Bu kayıt, gerçek tarayıcı ekranı veya üretim uygulaması kabulü değildir.

| Kontrol Grubu | Sonuç |
| --- | --- |
| Node.js `--check` | PASS |
| İki proje ve yedi ekranın üretilmesi | PASS |
| Tablo/liste/kart kayıt eşitliği | PASS |
| Yükleniyor/boş/hata durumunda kayıt uydurulmaması | PASS |
| Yazılan ve uygulanan filtrenin ayrılması | PASS |
| Kolon/durum filtresinin sayfalama öncesi uygulanması | PASS |
| Sayfa sınırı ve sayısal sıralama | PASS |
| Null token ile gerçek sıfırın ayrılması | PASS |
| Deneme geçmişi ve kısmi maliyet alt toplamı | PASS |
| Kaldırılan eski ekranın iki proje ve üç katalog görünümünde hiçbir sorguda dönmemesi | PASS |
| Geçmiş/sürüm seçiminin ve eski kayıt açma yolunun bulunmaması; kaldırılma bilgisinin yalnız paket fark özetinde kalması | PASS |
| Dal paketinde current eylemi sunulmaması | PASS |
| Onay ile örnek etkinleştirmenin ayrılması | PASS |
| Kaynak/model/paket ayrıntılarının oluşturulması | PASS |
| Secret referansı ve sentetik kaynak URL’leri | PASS |
| Harici ağ, script ve font çağrısı bulunmaması | PASS |
| Font lisansı, logo ve odak stilinin bulunması | PASS |
| Yedi ekranın tek h1, benzersiz id, form etiketi ve tablo hücre sayısı | PASS |

Detaylı makineli sonuçlar `ekran-durum-kontrolu.json` ve `ekran-html-semantik-kontrolu.json` dosyalarındadır. Node.js çalışması kontrollü bir belge nesnesi vekiliyle HTML üretimini değerlendirdi. lxml çalışması bu çıktıların etiket yapısını ayrıştırdı. Native DOM, tarayıcı olay modeli, CSS yerleşimi, doğal `dialog` odak kilidi veya ekran okuyucu davranışı ölçülmedi.

Durum/HTML üretim kontrolleri paket kökünde `node dogrulama/ekran_dogrula.cjs` komutuyla yeniden çalıştırılabilir. Betik harici paket, ağ veya kaynak depo betiği kullanmaz; kendi JSON sonuç dosyasını yeniler. Bu betiğin geçmesi aşağıdaki NOT_RUN alanlarını değiştirmez.

## Yapılamayan Görsel Kontrol

Yerel Playwright başlatıcısı `/usr/bin/chromium` dosyasını buldu, ancak başlatıcının beklediği Chromium ikilisi yoktu. Playwright’ın kendi beklediği Chromium, Firefox ve WebKit ikilileri de bulunamadı. Bağlı Browser eklentisi kaynak tarayıcı bağlamı olmadığını bildirdi. Bulut tarayıcısında yerel `file:` URL’si URL güvenlik politikası tarafından reddedildi; bu ret farklı protokolle aşılmaya çalışılmadı.

Bu nedenle şu kontroller **NOT_RUN** durumundadır:

- Gerçek tarayıcıda açılış ve konsol hatası kontrolü.
- 1440/1024/390/320 px yerleşim ve sayfa taşması.
- Açık/koyu tema ve tablo/liste/kart görsel matrisi.
- Yüzde 200 büyütme ve kontrast ölçümü.
- Klavye ile gerçek gezinme, Escape ve odak geri dönüşü.
- Ekran okuyucu, canlı durum ve dialog davranışı.
- Ekran görüntüsü ve piksel incelemesi.

Dosyada bu davranışlar için tasarım ve semantik işaretler bulunur; uygulanmış işaret, geçmiş bir uygulamanın başarılı testi veya sözdizimi doğruluğu gerçek görsel kabulün yerine geçmez. Bu teslim için ekran görüntüsü oluşturulmadı.

## İlk Gerçek Tarayıcı Kabulü

Uygun yerel tarayıcı ortamında HTML dosyası açıldığında, AI/11 belgesinin “Etkileşimli Taslağın Kullanımı” tablosundaki senaryolar izlenmelidir. Görsel ölçümler ve ekran görüntüleri bu kayda yeni gözlem olarak eklenebilir. React üretim derlemesi, gerçek API, kalıcı derleme yürütücüsü ve çalışma hizmeti testleri sonraki uygulama adımında ayrı kaydedilmelidir.
