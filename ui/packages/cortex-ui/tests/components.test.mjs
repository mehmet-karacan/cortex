import test from 'node:test';
import assert from 'node:assert/strict';
import {createElement as h} from 'react';
import {renderToStaticMarkup as render} from 'react-dom/server';
import {readFileSync} from 'node:fs';
import {
  resolveTokens, createAntTheme, UIProvider, AppShell, Navigation, PageHeader, Surface,
  MetricGrid, MetricCard, PanelGrid, StatusLabel, FilterSection, AsyncState
} from '../dist/index.js';

const appearances=['light','dark'],brands=['corporate','cortex'];
const css=readFileSync(new URL('../dist/styles.css',import.meta.url),'utf8');
function luminance(hex){
  const rgb=hex.match(/[a-f\d]{2}/gi).map(x=>parseInt(x,16)/255).map(x=>x<=0.04045?x/12.92:((x+.055)/1.055)**2.4);
  return .2126*rgb[0]+.7152*rgb[1]+.0722*rgb[2];
}
const ratio=(a,b)=>{const x=luminance(a),y=luminance(b);return(Math.max(x,y)+.05)/(Math.min(x,y)+.05)};
test('all 4 appearance/brand combinations synchronize CSS and AntD tokens',()=>{
  for(const appearance of appearances)for(const brand of brands){
    const t=resolveTokens(appearance,brand);
    const ant=createAntTheme(appearance,brand);
    assert.equal(ant.token.colorPrimary,t.primary);
    assert.equal(ant.token.colorBgContainer,t.surface);
    assert.equal(ant.token.colorText,t.ink);
    assert.equal(ant.token.colorTextLightSolid,t.onPrimary);
    assert.equal(ant.token.colorTextPlaceholder,t.muted);
    assert.equal(ant.components.Button.primaryColor,t.onPrimary);
    const selector='[data-cui-appearance="'+appearance+'"][data-cui-brand="'+brand+'"]';
    const block=css.split(selector+'{')[1]?.split('}')[0];
    assert.ok(block?.includes('--cui-primary:'+t.primary+';'));
    assert.ok(block?.includes('--cui-surface:'+t.surface+';'));
    assert.ok(ratio(t.ink,t.surface)>=4.5);
    assert.ok(ratio(t.muted,t.surface)>=4.5);
    assert.ok(ratio(t.onPrimary,t.primary)>=4.5);
  }
});
test('invalid configuration is rejected',()=>{
  assert.throws(()=>resolveTokens('invalid','corporate'),RangeError);
  assert.throws(()=>resolveTokens('light','invalid'),RangeError);
});
test('missing metrics are not turned into numeric zero; real zero and Turkish number formatting are preserved',()=>{
  assert.match(render(h(MetricCard,{label:'Paket',value:null})),/Bilinmiyor/);
  assert.match(render(h(MetricCard,{label:'Paket',value:NaN})),/Bilinmiyor/);
  assert.match(render(h(MetricCard,{label:'Paket',value:0})),/cui-metric-value">0</);
  assert.match(render(h(MetricCard,{label:'Paket',value:38324})),/38\.324/);
});
test('navigation uses one current page and preserves hash href',()=>{
  const html=render(h(Navigation,{activeId:'jobs',items:[{id:'overview',label:'Genel Bakış',href:'#overview'},{id:'jobs',label:'Taramalar',href:'#jobs'}]}));
  assert.equal((html.match(/aria-current="page"/g)||[]).length,1);
  assert.match(html,/href="#jobs"[^>]*aria-current="page"/);
});
test('shell has a keyboard skip link and focusable matching main landmark',()=>{
  const html=render(h(AppShell,{brand:'Cortex',navigation:'Menü',toolbar:'Ara',mainId:'workspace'},'İçerik'));
  assert.match(html,/href="#workspace"/);assert.match(html,/<main[^>]*id="workspace"[^>]*tabindex="-1"/);
});
test('status preserves label and hides decorative icon from accessibility tree',()=>{
  const html=render(h(StatusLabel,{tone:'success',icon:h('svg',{} )},'Başarılı'));
  assert.match(html,/data-tone="success"/);assert.match(html,/aria-hidden="true"/);assert.match(html,/Başarılı/);
});
test('filter toggle reports current state and keeps existing children in DOM',()=>{
  const html=render(h(FilterSection,{open:false,onOpenChange:()=>{}},h('form',{},'Form')));
  assert.match(html,/aria-label="Filtreler"/);
  assert.match(html,/aria-expanded="false"/);assert.match(html,/aria-controls=/);assert.match(html,/hidden=""/);assert.match(html,/<form>/);
});
test('async state represents all distinct states and includes a retry action',()=>{
  assert.match(render(h(AsyncState,{state:'loading'})),/Yükleniyor/);
  assert.match(render(h(AsyncState,{state:'empty'})),/Henüz Kayıt Yok/);
  assert.match(render(h(AsyncState,{state:'no-results'})),/Eşleşen Kayıt Bulunamadı/);
  assert.match(render(h(AsyncState,{state:'error',message:'Sunucu yanıt vermedi',retry:()=>{}})),/Tekrar Dene/);
  assert.match(render(h(AsyncState,{state:'ready'},'Hazır')),/Hazır/);
});
test('complete representative screen renders using actual React and AntD',()=>{
  const tree=h(UIProvider,{appearance:'dark',brand:'cortex'},
    h(AppShell,{brand:'Cortex',navigation:h(Navigation,{activeId:'overview',items:[{id:'overview',label:'Genel Bakış',href:'#overview'}]}),toolbar:'Proje'},
      h(PageHeader,{title:'Genel Bakış',description:'Örnek'}),
      h(MetricGrid,{},h(MetricCard,{label:'Sayı',value:52})),
      h(PanelGrid,{wideFirst:true},h(Surface,{title:'Kaynaklar'},'Örnek'),h(Surface,{title:'Model'},'Örnek'))
    ));
  const html=render(tree);
  for(const s of ['data-cui-appearance="dark"','data-cui-brand="cortex"','Genel Bakış','Kaynaklar','Model','52'])assert.ok(html.includes(s));
});
test('CSS has 320px-compatible reflow rules and transparency/motion fallbacks',()=>{
  assert.match(css,/@media\(max-width:480px\)/);assert.match(css,/@media\(prefers-reduced-transparency:reduce\)/);
  assert.match(css,/@media\(prefers-reduced-motion:reduce\)/);assert.match(css,/@supports not \(backdrop-filter:blur\(1px\)\)/);
});
