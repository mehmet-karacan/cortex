# Cortex UI — Ortak Komponent Kütüphanesi

**Sürüm:** 0.1.0 · **Paket:** `@cortex/ui` (özel npm workspace)

Cortex tasarım prototipinden çıkarılmış React 19 + Ant Design 6 çekirdeği. Mevcut Apple esintili sakin yüzeyleri, yuvarlak kartları, ölçülü saydam navigasyonu ve tipografiyi standartlaştırır; Apple'a ait özel yazı tipi, logo veya kaynak varlık kullanmaz. Uygulamaya özgü API, veri, model ve yönlendirme kodu pakete girmez.

## Kurulum ve deneme

Paket arşiviyle bir Vite/React uygulamasında yerel kullanım:

```bash
npm install ./cortex-ui-0.1.0.tgz
```

React 19, React DOM 19 ve Ant Design 6 peer dependency olarak tüketici tarafından sağlanır. Bunların kütüphane içine kopyalanması gerekmez. Cortex, React 19.3.1 ve Ant Design 6.7.3 ile aynı çalışma alanında kütüphaneyi tüketir.

```tsx
import { App as AntApp } from 'antd';
import trTR from 'antd/locale/tr_TR';
import {
  UIProvider, PageHeader, MetricGrid, MetricCard, PanelGrid, Surface,
} from '@cortex/ui';
import '@cortex/ui/styles.css';

export function Example() {
  return (
    <UIProvider appearance="light" brand="cortex" locale={trTR}>
      <AntApp>
        <PageHeader title="Genel Bakış" description="Temsili örnek" />
        <MetricGrid>
          <MetricCard label="PL/SQL Paketleri" value={1284} tone="info" />
          <MetricCard label="Metotlar" value={0} tone="teal" />
          <MetricCard label="İndekslenen Nesneler" value={null} />
        </MetricGrid>
        <PanelGrid wideFirst>
          <Surface title="Bilgi İlişkileri">Mevcut grafik</Surface>
          <Surface title="Model Kullanımı">Mevcut veriler</Surface>
        </PanelGrid>
      </AntApp>
    </UIProvider>
  );
}
```

Cortex depo kökünden tek lockfile kullanarak kurulum ve doğrulama:

```bash
npm --prefix ui ci
npm --prefix ui run build
npm --prefix ui run test --workspace @cortex/ui
npm --prefix ui run demo --workspace @cortex/ui
npm --prefix ui run demo:build --workspace @cortex/ui
npm --prefix ui run pack:check --workspace @cortex/ui
```

Kök `dev`, `build` ve `test` akışları kütüphaneyi önce derler. `dist` çalışma çıktısıdır.

Demo tarayıcıda yerel çalışır; veri ve grafikler temsili, API bağlantısı yoktur. `npm test` kütüphane derlemesini, gerçek React/AntD sunucu tarafı renderını ve token kontrollerini çalıştırır. `npm pack` öncesinde `npm run build` çalıştırılır.

## Tema Yapısı

| Profil | Açık tema vurgu | Koyu tema vurgu |
|---|---|---|
| corporate (varsayılan; mevcut İnnova profilini korur) | #B91727 | #FA737E |
| cortex (onaylanan görsel prototipin mavi profili) | #346CF1 | #719CFF |

`appearance` ve `brand` uygulama tarafından kontrol edilir. `UIProvider` AntD `ConfigProvider` ile aynı değerleri kullanır ve kendi CSS kapsamını oluşturur. Uygulamanın mevcut AntD App ve Türkçe locale bağlamı korunur. Belge kökünde tema kullanan portal içerikleri için mevcut tema effect'ine `document.documentElement.dataset.cuiAppearance` ve `dataset.cuiBrand` değerleri de eklenmelidir. Global uygulama teması veya tarayıcı saklama işlemi kütüphane tarafından kendiliğinden değiştirilmez. Font dosyaları pakete eklenmez; tüketici mevcut onaylı Open Sans dosyalarını yükler.

`src/tokens.mjs` tek kaynak; CSS değişkenleri `scripts/build.mjs` ile üretilir. Ürün seviyesinde eski `--color-*` ve `--ink` gibi CSS değişkenleri `--cui-*` tokenlarına köprülenir. Aynı anlam için ayrı renk sözlüğü oluşturulmaz. Durumun anlamı renk değil metin/ikon ile de belirtilir. Prototipten uyarlanan renk tonları, 6. sürüm AntD kontrol tokenları ve mevcut kurumsal semantic eşlik entegrasyon sırasında birlikte gözden geçirilmelidir.

## Komponentler

| Export | Rol |
|---|---|
| UIProvider / createAntTheme | Kontrollü görünüm, marka profili, AntD teması |
| AppShell | Ana iskelet, navigasyon slotu, üst araç çubuğu, klavye atlama bağlantısı |
| Navigation | Verilen rotalara göre erişilebilir navigasyon |
| PageHeader | Sayfa başlığı, kısa açıklama, eylem alanı |
| Surface | Başlıklı kart/panel, eylem alanı |
| MetricGrid / MetricCard | Sayısal özet, gerçek sıfır ve bilinmeyen değer ayrımı |
| PanelGrid | İki kolon veya oranlı yerleşim, mobilde tek kolon |
| StatusLabel | Uygulama tarafından sağlanan semantik ikon, tema rengi metni |
| FilterSection | Kontrollü aç/kapa, form davranışı tüketicide kalır |
| AsyncState | Yükleniyor, hata/yeniden dene, boş liste, boş arama, hazır |

Cortex'te mevcut DataGrid, Semantic, GraphCanvas, kaynak diyalogları, SSE/job-progress ve katalog paneli ortak yüzey, tema ve yerleşimle bütünleştirilir. Ürün katmanı SemanticMetric ile mevcut alan ve durum haritasından kartların ikonunu, etiketini ve renk rolünü alır. Kütüphane AntD Form, Table, Modal, Drawer, Select gibi kontrollerin ikinci bir uygulamasını içermez. İlk sürümde her ekran için yeni navigasyon ya da yeni backend talepleri oluşturmaz.

## Yayınlama

İlk aşamada npm registry'ye yayınlanmaz (`private: true`). Kaynak arşivini `ui/packages/cortex-ui` altında npm workspaces ile kullanmak veya test tüketimi için tgz kullanmak mümkündür. İkinci ürün doğrulamasından sonra lisans, paket scope'u, sahibi ve kurumsal registry yetkileri kararlaştırılarak bağımsız depo/paket yayın akışı belirlenir.

## Sınırlar

Kütüphane Cortex yönetim uygulamasının dört ana ekranında tüketilir. Dört ekran, veri kapsamı ve işlevlerin kontrolü [UI görev kaydında](../../../AI/AKTIF_GOREV_CORTEX_UI.md) belirtilir. Tam WCAG uygunluğu ve canlı SKY/GPU kabulü ayrıca ölçüm gerektirir.
