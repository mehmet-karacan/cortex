# Mimari

## 18.12.2026 yerel kullanım kararı

Güncel runtime, yapılandırılmış tek proje dosyasını doğrular ve dosya değişimini yerel olarak izler. Yönetim ve worker ayrı bağımlılıklar kullanır. [Aktif görev](AKTIF_GOREV.md)

## İki Çalıştırma Profili

Tek repo iki bağımsız çalıştırma profili üretir. Yönetim profili kaynak edinir ve paket derler. Runtime profili yalnız doğrulanmış paketi okur. Bağımlılıkların tek klasörde bulunması, runtime container'ına hepsinin kurulacağı anlamına gelmez. Runtime bağımlılık kilidi ve image'ı ayrı üretilir.

Yönetim UI için React + TypeScript, Ant Design ve lucide-react seçildi. Kaynak AKIŞ uygulamasındaki ortak DataGrid sözleşmesi temel alınır; farklı örnek projelerin UI kütüphaneleri karıştırılmaz. Ortak bileşen bağımlılıkları birlikte ayrıştırılır, tek dosya kopyalanarak tamamlandığı varsayılmaz.

```mermaid
flowchart TD
  A["Git Ve Dışa Aktarımlar"] --> B["Yönetim API Ve Kalıcı İşler"]
  B --> C["Ayrıştırma Ve Kanıt Doğrulama"]
  C --> D["Sınırlı Model Ve Embedding"]
  D --> E["Paket Kapıları"]
  C --> E
  E --> F["Onaylı Proje Paketi"]
  F --> G["GPU MCP"]
  F --> H["SKY MCP"]
  I["Yetkili MCP İstemcisi"] --> G
  I --> H
```

Şema aynı derleyici ürününü gösterir. GPU ve SKY için ayrı paket üretilir; bir paket iki runtime'a ortak proje verisi olarak açılmaz. Her runtime kendi project_id değerini sabit yapılandırmadan doğrular.

## Bileşenler

| Bileşen | Sorumluluk | Kalıcı Veri |
|---|---|---|
| Yönetim web arayüzü | Proje/kaynak/model profili, iş durumu, paket incelemesi | Tarayıcıda token/secret kalıcı saklanmaz |
| Yönetim API | Yetki, giriş doğrulama, işi kuyruğa alma, kayıtları gösterme | management.sqlite |
| Derleyici worker | Sabit snapshot üzerinde parser, ilişkiler, sınırlı model çağrıları | Checkpoint, temiz cache ve aday paket |
| Paket doğrulayıcı | Şema/hash/FK/kanıt/kapsam/secret/güncellik kapıları | Güvenli doğrulama raporu |
| Yayın adaptörü | Onaylı paketin ortamına aktarımı ve etkinleştirme kanıtı | Deployment receipt |
| MCP runtime | Exact arama, FTS, ilişki ve kanıt okuma | Salt okunur knowledge.sqlite |
| Kimlik/gateway | Kurumsal token doğrulama veya doğrulanmış kimlik aktarımı | Kurum altyapısının sorumluluğu |

Yönetim API ağır işi HTTP isteği boyunca yürütmez. `POST /jobs` işi kaydeder ve 202 döner. Tek worker kuyruktan işi lease/fencing kontrolüyle alır. Tarayıcı olay akışını izler; ekran kapansa da iş kaybolmaz. SQLite bir ağ paylaşımında değil, aynı host'un yerel diskinde tutulur. WAL'ın çoklu host ağ dosya sistemleri için uygun olmaması resmi SQLite belgesinde açıklanır. [S1]

## Runtime Bağımlılık Sınırı

Runtime'da Python, doğrulanmış MCP SDK/FastMCP, ASGI sunucu, auth/config/logger, SQLite ve isteğe bağlı küçük vektör matematiği modülü bulunur. HTTP embedding modu açık ise kısıtlı HTTP istemcisi gerekir. Oracle/PostgreSQL sürücüsü, Git credential'ı, parser toolchain'i, React yönetim bundle'ı, derleyici worker veya LLM completion istemcisi runtime'a alınmaz.

Model tarafında açıklama üretimini MCP istemcisinin modeli yapar. MCP kanıt döndürür. İsteğe bağlı query embedding bir gerekçe üretimi değildir; aynı sabit embedding modelinin sayısal vektörünü alır. Bu izin yoksa exact/FTS/graph erişimi devam eder. Varsayılan kurulum ağsız arama modunda başlatılabilir.

## Kaynak Ağacı İçin Uygulama Hedefi

```text
AGENTS.md
AI/                         Türkçe karar ve görev belgeleri
apps/management/            API, worker ve yönetim entrypoint'i
apps/runtime/               MCP entrypoint'i ve auth sınırı
ui/                         React + TypeScript yönetim ekranı
packages/contracts/         Paylaşılan sürümlü şemalar
packages/knowledge/         Salt okuma, sorgu ve paket doğrulama
packages/compiler/          Kaynak adaptörleri ve derleme adımları
tests/                      Güvenlik, sözleşme ve kabul testleri
```

Bu ağaç geliştirme hedefidir. Mevcut hazırlık paketinde çalışan ürün klasörleri varmış gibi kabul edilmez. Ortak veri tipleri tek kaynaktan kullanılır; yönetim ve runtime için iki farklı manifest şeması yazılmaz.

## Ölçek Sınırı

İlk sürüm tek host, tek worker ve proje başına tek paket kabul eder. Yönetim SQLite'ı kısa transaction'lar ve indekslerle kullanılır. Model çağrısı sırasında DB transaction'ı açık tutulmaz. Aynı proje snapshot'ı yeniden istenirse idempotency anahtarı işi birleştirir. Proje sayısını artırmak için V1'i dağıtık sisteme dönüştürmek gerekmez; ayrı kurulumlar sürdürülebilir.

Knowledge paketinde exact lookup ve FTS varsayılan omurgadır. Vektörler SQLite BLOB'da taşınır; eklenti yüklemeyen bloklu NumPy cosine araması küçük pilot için seçilmiştir. Model kartındaki 1.024 boyut temel alınırsa 50.000 float32 vektörün ham matrisi yaklaşık 195,3 MiB tutar; indeks, metin ve çalışma belleği buna dahil değildir. Bu bir kapasite hesabıdır, kurum sunucusu performans sonucu değildir. Boyut iç servisin yanıtından doğrulanır. [S2]

V1 hedef bütçesi olarak paket dosyası 2 GiB, sorgu süresi ve süreç belleği test planında sınırlandırılır. Eşik aşılırsa sessiz kırpma yapılmaz. Önce kaynak dışlama, chunk sayısı, önbellek ve arama ölçümü gözden geçirilir. Ayrı vektör motoruna geçiş ancak ölçülmüş gereksinimle yeni mimari karardır.

## Hata Davranışı

Kaynak çekme veya parser hatası kaynak kapsamına yazılır. Zorunlu kaynak hatası paketi engeller. Model hatası kanıtlı yapısal veriyi yok etmez; politika izin veriyorsa LLM açıklaması eksik paket üretilebilir. Üretim güncelliği veya yetki kapısı asla model fallback'iyle aşılmaz.

Paket doğrulayıcı yeni adayı reddettiğinde etkin dizine dokunmaz. Runtime açılışta project/schema/policy/deployment marker doğrular. Aktif paketi açıkken dosya üzerine yazılmaz. Yayın geçişinin ayrıntısı `07_PAKET_VE_YAYIN.md` içindedir.

## Kaynaklar

- [S1: SQLite WAL](https://www.sqlite.org/wal.html), aynı host ve yan dosya davranışı.
- [S2: BAAI BGE-M3 Model Kartı](https://huggingface.co/BAAI/bge-m3), temel modelin 1.024 boyut / 8.192 uzunluk bildirimi; iç servis ayarı için doğrulama değildir.
- İç kaynak: `katalog-mcp-kaynak.zip`, `src/main.py`, `src/workspace.py`, `src/storage.py`; `MCP Server Oluşturma Template 1.zip`, Python template. Ayrıntılı fark listesi `10_GUVENLIK_TASARIMI.md`.
