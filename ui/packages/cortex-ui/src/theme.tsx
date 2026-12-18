import { ConfigProvider, theme } from 'antd';
import type { ConfigProviderProps, ThemeConfig } from 'antd';
import trTR from 'antd/locale/tr_TR.js';
import enUS from 'antd/locale/en_US.js';
import { LanguageProvider } from './i18n.js';
import type { Language } from './messages.js';
import { useMemo, type ReactNode } from 'react';
import { resolveTokens, type Appearance, type Brand } from './tokens.mjs';

export function createAntTheme(appearance:Appearance='light',brand:Brand='corporate'):ThemeConfig {
  const t=resolveTokens(appearance,brand);
  return {
    algorithm: appearance==='dark' ? theme.darkAlgorithm : theme.defaultAlgorithm,
    token: {
      colorPrimary:t.primary, colorTextLightSolid:t.onPrimary,
      colorInfo:t.info,colorSuccess:t.success,colorWarning:t.warning,colorError:t.danger,
      colorText:t.ink,colorTextSecondary:t.muted,colorTextDescription:t.muted,colorTextPlaceholder:t.muted,colorBorder:t.line,
      colorBgContainer:t.surface,colorBgElevated:t.surface,colorBgLayout:t.bg,
      fontFamily:t.font,fontSize:t.fontControl,borderRadius:t.radiusControl,controlHeight:t.controlHeight,
      boxShadowSecondary:t.shadow,
    },
    components:{
      Button:{primaryColor:t.onPrimary},
      Table:{headerBg:t.subtle,headerColor:t.ink,rowHoverBg:t.subtle,borderColor:t.line},
      Card:{borderRadiusLG:t.radiusCard},
      Modal:{borderRadiusLG:t.radiusCard},
    },
  };
}

// AntD's CommonJS locale entrypoints may arrive as an ESM default wrapper.
function antLocale(value:unknown):NonNullable<ConfigProviderProps['locale']>{
  return ((value as {default?:unknown})?.default??value) as NonNullable<ConfigProviderProps['locale']>;
}
export interface UIProviderProps {
  appearance:Appearance;
  brand?:Brand;
  locale?:ConfigProviderProps['locale'];
  language?:Language;
  children:ReactNode;
}
/** Controlled: the application owns appearance, brand and persistence. Retains the AntD App context at its existing location. */
export function UIProvider({appearance,brand='corporate',locale,language='tr',children}:UIProviderProps){
  const config=useMemo(()=>createAntTheme(appearance,brand),[appearance,brand]);
  return <ConfigProvider theme={config} locale={locale??antLocale(language==='tr'?trTR:enUS)}>
    <LanguageProvider language={language}><div className="cui-root" lang={language} data-cui-appearance={appearance} data-cui-brand={brand}>{children}</div></LanguageProvider>
  </ConfigProvider>;
}
