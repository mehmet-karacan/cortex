# Cortex UI 0.2.0 — Ortak Komponent Kütüphanesi

Cortex mavi tasarım sisteminden çıkarılmış React 19 / Ant Design 6 ortak çekirdeği. Önceki 0.1.0 kart, yüzey, grid, tema ve async bileşenleri korunmuştur. Bu sürüm ortak giriş, çalışma alanı, kompakt navigasyon ve komut merkezi ile iki dilli temel sözlüğü ekler.

## Kurulum

```bash
npm install ./cortex-ui-0.2.0.tgz
```

React, React DOM, AntD tüketici peer dependency'leridir. Mevcut Cortex sürümüyle geliştirilmiştir. Registry'ye yayınlanmaz; paket private. Cortex depo kökünde tek lockfile kullanılır:

```powershell
npm --prefix ui ci
npm --prefix ui run build
npm --prefix ui run test --workspace @cortex/ui
npm --prefix ui run demo --workspace @cortex/ui
npm --prefix ui run demo:build --workspace @cortex/ui
npm --prefix ui run pack:check --workspace @cortex/ui
```

Uygulamanın dev, build ve test akışları kütüphaneyi hazırlar.

## Dil, tema ve metinler

```tsx
import { App as AntApp } from 'antd';
import { UIProvider, LoginScreen, useUIStrings } from '@cortex/ui';
import '@cortex/ui/styles.css';

function Entry({enter}:{enter:()=>void}) {
  const {t}=useUIStrings();
  return <LoginScreen mode="local" brand="Cortex"
    description={t('auth.local')} onEnter={enter}/>;
}

export function App({enter}:{enter:()=>void}) {
  return <UIProvider appearance="light" brand="cortex" language="tr">
    <AntApp><Entry enter={enter}/></AntApp>
  </UIProvider>;
}
```

`messages.ts` ortak TR/EN kaynaklarının tek otoritesidir. `MessageKey` kararlı anahtarları tanımlar. `translate(language,key,params)`, `formatNumber(language,value)`, `normalizeSearch()` pure fonksiyonları, `useUIStrings()` React hook'u kullanılabilir. AntD locale ortak seçili dil ile eşleşir; mevcut locale override gerektiğinde tüketici tarafından verilmelidir. Uygulama kendi ürün metin resource'larını aynı dil ile seçer; teknik domain ID, enum, kullanıcı/veri adı, sorgu ya da ham hata kodu çevrilmez. Uygulama document lang ve root theme dataset'leri ile portal uyumunu yönetir. `LanguageSwitcher` yalnız kontrollü değer/callback alır; persistence uygulama sorumluluğudur.

## Yeni bileşenler

| Export | Açıklama |
|---|---|
| LoginScreen | mode=local giriş/karşılama veya mode=credentials form; kontrollü onEnter/onSubmit, busy/error; art ve toolbar slotları. Kimlik sağlayıcısı değildir, token/şifre saklamaz. |
| WorkspaceShell | Launcherde rail ve project picker gizlenir; tek üst çubuk, arama, profil, dil/tema, bildirim slotları; mainRef, skip link. |
| WorkspaceLauncher | Uygulamanın modül registry'si ve yetkili proje listesi; son ziyaret edilen modülü tekrar kart açmadan işaretler. |
| NavigationRail | Aynı registry'den kompakt navigasyon; aria-current; mobilde alt dock. |
| CommandCenter | Controlled open state, locale-aware arama, keyboard nav/Enter/Escape; izinli eylemleri uygulama sağlar. Kendi API/network'i yoktur. |
| ProfileMenu | Gerçek uygulama kullanıcı adı ve action callback; sadece doğrulanmış kimlik varsa kullan. |
| LanguageSwitcher | TR/EN kontrollü seçim. |
| LanguageProvider / useUIStrings | Ortak metin ve locale bağlamı. |

0.1.0 export'ları AppShell, Navigation, PageHeader, Surface, MetricGrid/MetricCard, PanelGrid, StatusLabel, FilterSection, AsyncState, createAntTheme, resolveTokens korunur. Yeni Cortex akışında iki shell birden kullanılmaz. Ortak komponentlerde varsayılan etiketler dil sözlüğünden gelir. Ürün özel metinleri label/description prop'ları ile uygulamanın kendi i18n kaynağından beslenir.

## Cortex entegrasyon kuralları

- Mevcut Cortex JWT gerektirmeyen loopback yerel yönetimidir; `LoginScreen mode="local"` kullanır; giriş eylemi yerel çalışma alanını açar. Gerçek credential form gelecekte uygun auth sağlayıcıya bağlanan başka tüketici için sunulur.
- `brand="cortex"` varsayılan Cortex tercihi; diğer tüketiciler corporate profilini kullanabilir.
- Gerçek proje yetkisi, Semantic ikon/renk/alan anlamı, DataGrid, GraphCanvas, rotalar, API, SSE, SQLite ve MCP aynı ürün katmanında kalır. Ortak pakete API veya ürün verisi taşınmaz.
- Uygulamanın `ui/src/i18n/messages.ts` ürün sözlüğü, alan/durum/iş ve ekran çevirilerini aynı seçili dilden alır. Kütüphane ortak metinleri içerir.
- Site prototipi ayrıca statik görsel örnektir ve ortak sözlük modülünü kullanır; React paketinin tam gerçek Cortex entegrasyonu değildir.
- Ayrıntılı görev dosyasında güncel repo bulguları, ekran sözleşmeleri ve işlevsel regresyon kontrolleri yer alır.

## Doğrulama

18/18 Node testi (React/AntD SSR, tema, i18n parity, locale formatlama, dil bağlamı, local/credential form, tekil shell/launcher, eski komponentler), TypeScript, ESM/CSS build, Vite demo build, npm pack kontrolü başarılı. Gerçek Cortex entegrasyonu, tarayıcı koşumları ve kontrollü işlev testleri [V2 görev kaydında](../../../AI/AKTIF_GOREV_CORTEX_UI_V2.md) belgelenir.
