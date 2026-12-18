// Stable presentation keys; domain identifiers are never translated.
export const messages = {
  tr: {
    'auth.title':'Hoş Geldiniz', 'auth.username':'Kullanıcı Adı', 'auth.password':'Şifre', 'auth.submit':'Giriş Yap',
    'auth.local':'Yerel çalışma alanınıza giriş yapın.', 'auth.busy':'Giriş Yapılıyor', 'auth.showPassword':'Şifreyi Göster', 'auth.hidePassword':'Şifreyi Gizle',
    'auth.required':'Zorunlu Alan', 'auth.remember':'Oturumu Hatırla',
    'nav.home':'Ana Sayfa','nav.workspace':'Çalışma Alanı','nav.overview':'Genel Bakış','nav.sources':'Kaynaklar','nav.jobs':'Taramalar','nav.settings':'Ayarlar',
    'nav.usage':'Model Kullanımı','nav.agents':'Uzman Ajanlar', 'nav.label':'Yönetim Menüleri','nav.skip':'Ana İçeriğe Geç',
    'workspace.greeting':'Hoş geldiniz, {name}.','workspace.greetingAnonymous':'Hoş geldiniz.','workspace.modules':'Modüller','workspace.projects':'Projeler',
    'workspace.recent':'Son Çalışılan','workspace.choose':'Çalışma alanınızı seçin.', 'workspace.resume':'Son Çalışmaya Devam Et',
    'workspace.overviewDescription':'Bilgi katmanı ve ilişkiler','workspace.sourcesDescription':'Depolar ve veri kaynakları','workspace.jobsDescription':'İşler ve model kullanımı','workspace.settingsDescription':'Modeller ve uzman ajanlar',
    'search.open':'Her yerde ara…','search.title':'Komut Merkezi','search.placeholder':'Ekran, nesne veya işlem arayın…','search.results':'Arama Sonuçları','search.quick':'Hızlı Erişim',
    'search.noResults':'Sonuç Bulunamadı','search.select':'Seç','search.activate':'Aç','search.screen':'Ekran','search.action':'İşlem',
    'profile.label':'Profil','profile.signOut':'Oturumu Kapat','profile.appearance':'Görünüm',
    'theme.light':'Açık Temaya Geç','theme.dark':'Koyu Temaya Geç','language.label':'Dil',
    'common.close':'Kapat','common.cancel':'Vazgeç','common.save':'Kaydet','common.retry':'Tekrar Dene','common.loading':'Yükleniyor',
    'common.empty':'Henüz Kayıt Yok','common.noResults':'Eşleşen Kayıt Bulunamadı','common.unknown':'Bilinmiyor','common.filters':'Filtreler',
    'common.summary':'Özet','common.project':'Proje','common.selectProject':'Proje Seç','common.notifications':'Bildirimler',
    'common.addSource':'Kaynak Ekle','common.scan':'Tara','common.objectSearch':'Nesne Ara',
  },
  en: {
    'auth.title':'Welcome','auth.username':'Username','auth.password':'Password','auth.submit':'Sign In',
    'auth.local':'Enter your local workspace.','auth.busy':'Signing In','auth.showPassword':'Show Password','auth.hidePassword':'Hide Password',
    'auth.required':'Required Field','auth.remember':'Remember Session',
    'nav.home':'Home','nav.workspace':'Workspace','nav.overview':'Overview','nav.sources':'Sources','nav.jobs':'Scans','nav.settings':'Settings',
    'nav.usage':'Model Usage','nav.agents':'Expert Agents','nav.label':'Management Navigation','nav.skip':'Skip to Main Content',
    'workspace.greeting':'Welcome, {name}.','workspace.greetingAnonymous':'Welcome.','workspace.modules':'Modules','workspace.projects':'Projects',
    'workspace.recent':'Last Visited','workspace.choose':'Choose your workspace.','workspace.resume':'Resume Your Work',
    'workspace.overviewDescription':'Knowledge layer and relationships','workspace.sourcesDescription':'Repositories and data sources','workspace.jobsDescription':'Jobs and model usage','workspace.settingsDescription':'Models and expert agents',
    'search.open':'Search everywhere…','search.title':'Command Center','search.placeholder':'Search screens, objects or actions…','search.results':'Search Results','search.quick':'Quick Access',
    'search.noResults':'No Results Found','search.select':'Select','search.activate':'Open','search.screen':'Screen','search.action':'Action',
    'profile.label':'Profile','profile.signOut':'Sign Out','profile.appearance':'Appearance',
    'theme.light':'Switch to Light Theme','theme.dark':'Switch to Dark Theme','language.label':'Language',
    'common.close':'Close','common.cancel':'Cancel','common.save':'Save','common.retry':'Retry','common.loading':'Loading',
    'common.empty':'No Records Yet','common.noResults':'No Matching Records','common.unknown':'Unknown','common.filters':'Filters',
    'common.summary':'Summary','common.project':'Project','common.selectProject':'Select Project','common.notifications':'Notifications',
    'common.addSource':'Add Source','common.scan':'Scan','common.objectSearch':'Search Objects',
  },
} as const;
export type Language=keyof typeof messages;
export type MessageKey=keyof typeof messages.tr;
export type MessageParams=Readonly<Record<string,string|number>>;
export const languages:readonly Language[]=['tr','en'];
export const isLanguage=(value:unknown):value is Language=>value==='tr'||value==='en';
export function translate(language:Language,key:MessageKey,params:MessageParams={}):string {
  const template=messages[language]?.[key]??messages.tr[key]??key;
  return template.replace(/\{([\w]+)\}/g,(all,name:string)=>name in params?String(params[name]):all);
}
export function formatNumber(language:Language,value:number,options?:Intl.NumberFormatOptions){
  return new Intl.NumberFormat(language==='tr'?'tr-TR':'en-US',options).format(value);
}
export function normalizeSearch(value:string,language:Language){
  return value.toLocaleLowerCase(language).normalize('NFD').replace(/\p{Diacritic}/gu,'').replace(/ı/g,'i').trim();
}
