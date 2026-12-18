// Single source for CSS custom properties and Ant Design theme values.
export const appearances = Object.freeze({
  light: Object.freeze({
    bg: '#f3f5f9', surface: '#ffffff', subtle: '#f7f8fa', glass: 'rgba(255,255,255,.80)',
    ink: '#182235', muted: '#56647a', line: '#e2e8f0', glassBorder:'#ffffff',
    info:'#2563eb', teal:'#0891b2', warning:'#b45309', violet:'#7c3aed', pink:'#db2777',
    success:'#057a55', danger:'#b91c1c', soft:'#475569',
    focus:'#346cf1', shadow:'0 2px 4px #24365004, 0 8px 24px #28394a08',
    ambient:'radial-gradient(ellipse at 45% -20%, #dfe9fa 0%, transparent 52%)'
  }),
  dark: Object.freeze({
    bg:'#141922', surface:'#1d2530', subtle:'#202a37', glass:'rgba(26,34,46,.88)',
    ink:'#edf1f8', muted:'#a4afc1', line:'#3b4758', glassBorder:'#354153',
    info:'#6a9bff', teal:'#22d3ee', warning:'#fbbf24', violet:'#a78bfa', pink:'#f472b6',
    success:'#6ed7ac', danger:'#f87171', soft:'#a7b5c7',
    focus:'#93b4ff', shadow:'0 4px 16px #00000020',
    ambient:'radial-gradient(ellipse at 45% -20%, #23344b 0%, transparent 52%)'
  })
});
export const brands = Object.freeze({
  corporate: Object.freeze({
    light: Object.freeze({primary:'#b91727', active:'#fff0f1', onPrimary:'#ffffff'}),
    dark: Object.freeze({primary:'#fa737e', active:'#462434', onPrimary:'#171923'})
  }),
  cortex: Object.freeze({
    light: Object.freeze({primary:'#346cf1', active:'#eaf0ff', onPrimary:'#ffffff'}),
    dark: Object.freeze({primary:'#719cff', active:'#253957', onPrimary:'#141922'})
  })
});
export const geometry = Object.freeze({
  radiusControl:11, radiusCard:20, radiusRail:24, space:8, controlHeight:40, railWidth:232,
  fontBody:16, fontControl:14, fontMeta:13
});
export const font = '"Open Sans", system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Arial, sans-serif';
export function resolveTokens(appearance='light', brand='corporate'){
  if (!Object.hasOwn(appearances,appearance)) throw new RangeError('Unknown appearance');
  if (!Object.hasOwn(brands,brand)) throw new RangeError('Unknown brand');
  return Object.freeze({...appearances[appearance],...brands[brand][appearance],...geometry,font});
}
