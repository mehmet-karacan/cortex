# Dosya Haritası

## İhtiyaca Göre Okuma

Model başlangıçta bu haritayı ve `AKTIF_GOREV.md` dosyasını okur. Görev için gereken satırdaki belgeleri açar. Bu düzen ortak bilgiyi çoğaltmadan erişimi standartlaştırır; modelin her çağrıda bütün belge arşivini yüklemesini gerektirmez.

| İhtiyaç | Belge / Sözleşme |
|---|---|
| Ürünün amacı ve kapsamı | 01_URUN_VE_KABUL.md |
| Alınmış kararlar | 02_KARAR_KAYDI.md |
| Bileşenler ve runtime sınırı | 03_MIMARI.md |
| Repo, component, dal, yerel dizin ve sır referansları | 04_KAYNAK_VE_YAPILANDIRMA.md |
| Parser, ODI, kanıt, enrichment ve artımlı hesaplama | 05_DERLEYICI_TASARIMI.md |
| SQLite/FTS/vector ve kimlik | 06_SQLITE_VE_ARAMA.md; ../sozlesmeler/*.sql |
| Paket doğrulama ve güncel PROD yayını | 07_PAKET_VE_YAYIN.md; manifest şeması |
| Model seçimi, token/maliyet, worker ve ilerleme | 08_MODEL_VE_GOREV_YONETIMI.md |
| MCP araçları | 09_MCP_SOZLESMESI.md; mcp-araclari.json |
| Güvenlik ve template farkı | 10_GUVENLIK_TASARIMI.md; guvenlik-kabul.csv |
| Ortak ekran/tablo standardı | 11_EKRAN_VE_ORTAK_STANDARTLAR.md; ../ekran-taslagi.html |
| Deneyler, hedefler, kurum testleri | 12_DOGRULAMA_PLANI.md; ../dogrulama/ |
| Ürün geliştirme sırası | 13_GELISTIRME_PLANI.md; AKTIF_GOREV.md |
| Gerçek kaynak incelemesinin sonucu | 14_KAYNAK_INCELEMESI.md |
| Komite görüşmesi | 15_KOMITE_KARAR_NOTU.md |
| Gerçekte çalışan kontrol ve sınırları | 16_DOGRULAMA_SONUCLARI.md |
| Yerel pilot, G01–G13, SBOM ve işletim | 18_ISLETIM_VE_KABUL.md |
| Yönetim API | ../sozlesmeler/yonetim-api.openapi.json |

## Yetkili Kaynağı Seçme

Kullanıcı kararı ürün kapsamını; ilgili sözleşme dosyası alan adlarını; koşum raporu test sonucunu; kaynak revizyon/hash'i ise incelenen kaynak sürümünü belirler. Eski araştırma önerisi son kullanıcı kararını geçersiz kılmaz. Tasarım hedefi uygulanmış kod veya canlı gözlem diye sunulmaz.

Eski 12 araştırma dosyası bu pakete yeniden kopyalanmadı. Gerekli genel yaklaşım son kapsamla birleştirildi; yeni karar ve somut sözleşmeler burada. Orijinal repo/export arşivleri de yeniden dağıtılmaz. İncelenen girdilerin ad ve hash'leri `../dogrulama/girdi-kimlikleri.json` içindedir.

Son kullanıcı kararları, yerel gizli yapılandırma ve ortak skill referansı: [17_SON_KARARLAR.md](17_SON_KARARLAR.md).
