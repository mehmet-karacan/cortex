export type Appearance = 'light' | 'dark';
export type Brand = 'corporate' | 'cortex';
export type ColorTokens = Readonly<{
  bg:string; surface:string; subtle:string; glass:string; ink:string; muted:string; line:string; glassBorder:string;
  info:string; teal:string; warning:string; violet:string; pink:string; success:string; danger:string; soft:string;
  focus:string; shadow:string; ambient:string; primary:string; active:string; onPrimary:string;
}>;
export type GeometryTokens = Readonly<{
  radiusControl:number; radiusCard:number; radiusRail:number; space:number; controlHeight:number; railWidth:number;
  fontBody:number; fontControl:number; fontMeta:number;
}>;
export type DesignTokens = ColorTokens & GeometryTokens & {readonly font:string};
export const appearances: Readonly<Record<Appearance, Omit<ColorTokens,'primary'|'active'|'onPrimary'>>>;
export const brands: Readonly<Record<Brand, Readonly<Record<Appearance, Pick<ColorTokens,'primary'|'active'|'onPrimary'>>>>>;
export const geometry: GeometryTokens;
export const font: string;
export function resolveTokens(appearance?:Appearance, brand?:Brand):DesignTokens;
