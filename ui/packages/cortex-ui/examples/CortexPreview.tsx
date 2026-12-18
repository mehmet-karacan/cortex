import {App as AntApp, Button, Select} from 'antd';
import {useState} from 'react';
import {
  UIProvider,LoginScreen,WorkspaceShell,WorkspaceLauncher,NavigationRail,CommandCenter,LanguageSwitcher,ProfileMenu,
  PageHeader,MetricGrid,MetricCard,Surface,PanelGrid,useUIStrings
} from '@cortex/ui';
import type {Appearance,Language,WorkspaceItem,CommandItem,MessageKey} from '@cortex/ui';
const modules=[
  {id:'overview',labelKey:'nav.overview',descriptionKey:'workspace.overviewDescription',glyph:'▤'},
  {id:'sources',labelKey:'nav.sources',descriptionKey:'workspace.sourcesDescription',glyph:'▱'},
  {id:'jobs',labelKey:'nav.jobs',descriptionKey:'workspace.jobsDescription',glyph:'◫'},
  {id:'settings',labelKey:'nav.settings',descriptionKey:'workspace.settingsDescription',glyph:'⚙'},
] as const;
const brand=<strong className="demo-brand">Cortex</strong>;
function Content({language,setLanguage,appearance,setAppearance}:{
  language:Language;setLanguage:(v:Language)=>void;appearance:Appearance;setAppearance:(v:Appearance)=>void;
}){
  const {t}=useUIStrings();
  const [signed,setSigned]=useState(false);
  const [page,setPage]=useState('home');
  const [recent,setRecent]=useState<string>();
  const [project,setProject]=useState('GPU');
  const [command,setCommand]=useState(false);
  const changePage=(id:string)=>{setPage(id);if(id!=='home')setRecent(id)};
  const items:WorkspaceItem[]=modules.map(m=>({id:m.id,labelKey:m.labelKey,descriptionKey:m.descriptionKey,icon:<span style={{fontSize:24}}>{m.glyph}</span>,onSelect:()=>changePage(m.id)}));
  const dock:WorkspaceItem[]=[{id:'home',labelKey:'nav.home',icon:<span>⌂</span>,onSelect:()=>changePage('home')},...items];
  const commands:CommandItem[]=dock.map(item=>({id:item.id,labelKey:item.labelKey,categoryKey:'search.screen',icon:item.icon,onSelect:item.onSelect}));
  const languageControl=<LanguageSwitcher language={language} onChange={setLanguage}/>;
  const themeControl=<Button onClick={()=>setAppearance(appearance==='light'?'dark':'light')}>{t(appearance==='light'?'theme.dark':'theme.light')}</Button>;
  if(!signed)return <LoginScreen mode="local" brand={brand} toolbar={<>{languageControl}{themeControl}</>} art={<h2>Project Intelligence</h2>} onEnter={()=>{setSigned(true);setPage('home')}}/>;
  return <WorkspaceShell brand={brand} home={page==='home'} navigation={<NavigationRail items={dock} activeId={page}/>}
    projectPicker={<Select aria-label={t('common.selectProject')} value={project} options={['GPU','SKY'].map(v=>({label:v,value:v}))} onChange={setProject}/>}
    search={<Button onClick={()=>setCommand(true)}>{t('search.open')} <kbd>Ctrl K</kbd></Button>} languageControl={languageControl} themeControl={themeControl}
    profile={<ProfileMenu name="Demo" actions={[{id:'signout',labelKey:'profile.signOut',onSelect:()=>setSigned(false)}]}/>}>
    {page==='home'?<WorkspaceLauncher items={items} recentId={recent} projects={['GPU','SKY'].map(id=>({id,name:id,onSelect:()=>{setProject(id);changePage('overview')}}))}/>:
      <><PageHeader title={t((modules.find(m=>m.id===page)?.labelKey??'nav.home') as MessageKey)}/>
      {page==='overview'?<MetricGrid><MetricCard label="PL/SQL" value={project==='GPU'?812:472}/><MetricCard label="Java" value={project==='GPU'?496:366}/></MetricGrid>:
      <PanelGrid><Surface title={t('common.summary')}>{project}</Surface><Surface title={t('common.project')}>{t('common.empty')}</Surface></PanelGrid>}</>}
    <CommandCenter items={commands} open={command} onOpenChange={setCommand}/>
  </WorkspaceShell>
}
export function CortexPreview(){
  const [appearance,setAppearance]=useState<Appearance>('light');
  const [language,setLanguage]=useState<Language>('tr');
  return <UIProvider appearance={appearance} brand="cortex" language={language}><AntApp><Content appearance={appearance} setAppearance={setAppearance} language={language} setLanguage={setLanguage}/></AntApp></UIProvider>
}
