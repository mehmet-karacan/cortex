import test from 'node:test';
import assert from 'node:assert/strict';
import {createElement as h} from 'react';
import {renderToStaticMarkup as render} from 'react-dom/server';
import {messages,translate,formatNumber,normalizeSearch,LanguageProvider,LoginScreen,NavigationRail,WorkspaceLauncher,WorkspaceShell,CommandCenter,MetricCard,AsyncState,UIProvider} from '../dist/index.js';
const items=[{id:'home',labelKey:'nav.home',onSelect:()=>{}},{id:'overview',labelKey:'nav.overview',descriptionKey:'workspace.overviewDescription',onSelect:()=>{}},{id:'sources',labelKey:'nav.sources',onSelect:()=>{}}];
const localize=(language,element)=>render(h(LanguageProvider,{language},element));
test('common Turkish and English keys are identical, complete and contain matching interpolation parameters',()=>{
  assert.deepEqual(Object.keys(messages.tr).sort(),Object.keys(messages.en).sort());
  for(const key of Object.keys(messages.tr)){
    assert.ok(messages.tr[key].trim());assert.ok(messages.en[key].trim());
    const placeholders=s=>[...s.matchAll(/\{(\w+)\}/g)].map(m=>m[1]).sort();
    assert.deepEqual(placeholders(messages.tr[key]),placeholders(messages.en[key]));
  }
  assert.equal(translate('tr','auth.submit'),'Giriş Yap');
  assert.equal(translate('en','auth.submit'),'Sign In');
  assert.equal(translate('en','workspace.greeting',{name:'Mehmet'}),'Welcome, Mehmet.');
});
test('numeric formatting and Turkish-insensitive search are locale-aware',()=>{
  assert.equal(formatNumber('tr',1234.5),'1.234,5');assert.equal(formatNumber('en',1234.5),'1,234.5');
  assert.equal(normalizeSearch('MODEL KULLANIMI','tr'),normalizeSearch('Model Kullanımı','tr'));
  assert.equal(normalizeSearch('ŞİFRE','tr'),'sifre');
});
test('local entry never renders login credentials or an invented identity',()=>{
  const html=localize('tr',h(LoginScreen,{brand:'Cortex',mode:'local',onEnter:()=>{}}));
  assert.match(html,/Giriş Yap/);assert.doesNotMatch(html,/type="password"|Kullanıcı Adı|Mehmet/);
});
test('credential entry has a controlled form without demo credentials',()=>{
  const html=localize('en',h(LoginScreen,{brand:'Cortex',mode:'credentials',onSubmit:()=>{}}));
  assert.match(html,/Username/);assert.match(html,/Password/);assert.match(html,/Sign In/);assert.doesNotMatch(html,/cortex-demo/);
});
test('launcher localizes labels and annotates recent module rather than repeating a card',()=>{
  const html=localize('en',h(WorkspaceLauncher,{items:items.slice(1),recentId:'overview'}));
  assert.match(html,/Welcome\./);assert.match(html,/Last Visited/);assert.match(html,/Knowledge layer and relationships/);
  assert.equal((html.match(/>Overview</g)||[]).length,1);
});
test('shared shell renders a single search/profile, and hides dock plus project picker on launcher',()=>{
  for(const home of [true,false]){
    const html=localize('tr',h(WorkspaceShell,{home,brand:'Cortex',navigation:h(NavigationRail,{items,activeId:'overview'}),projectPicker:'PROJECT-CONTROL',search:'SEARCH-CONTROL',profile:'PROFILE-CONTROL'},'Content'));
    assert.equal((html.match(/SEARCH-CONTROL/g)||[]).length,1);
    assert.equal((html.match(/PROFILE-CONTROL/g)||[]).length,1);
    assert.equal((html.match(/PROJECT-CONTROL/g)||[]).length,home?0:1);
    assert.equal((html.match(/<nav /g)||[]).length,home?0:1);
    assert.equal((html.match(/<main /g)||[]).length,1);
  }
});
test('common previous components consume selected language rather than fixed Turkish text',()=>{
  const html=localize('en',h('div',{},h(MetricCard,{label:'Metric',value:1234}),h(MetricCard,{label:'Missing',value:null}),h(AsyncState,{state:'empty'})));
  assert.match(html,/1,234/);assert.match(html,/Unknown/);assert.match(html,/No Records Yet/);assert.doesNotMatch(html,/Bilinmiyor|Henüz Kayıt Yok/);
});
test('UIProvider sets lang and supports both locales',()=>{
  assert.match(render(h(UIProvider,{appearance:'light',brand:'cortex',language:'en'},'Content')),/<div class="cui-root" lang="en"/);
});
