import { Alert, Button, Dropdown, Form, Input, Modal, Select } from 'antd';
import { useEffect, useId, useMemo, useRef, useState, type ReactNode, type Ref, type MouseEvent } from 'react';
import type { MenuProps } from 'antd';
import { useUIStrings } from './i18n.js';
import { normalizeSearch, type Language, type MessageKey } from './messages.js';

export type AuthValues={username:string;password:string};
type EntryCommon={brand:ReactNode;art?:ReactNode;title?:ReactNode;description?:ReactNode;toolbar?:ReactNode;notice?:ReactNode;busy?:boolean;error?:string};
export type EntryProps=EntryCommon & (
  | {mode:'local';onEnter:()=>void}
  | {mode:'credentials';onSubmit:(values:AuthValues)=>void|Promise<void>}
);
/** Presentation only. No identity, credential persistence, token or network behavior. */
export function LoginScreen(props:EntryProps){
  const {t}=useUIStrings();
  const [form]=Form.useForm<AuthValues>();
  return <div className="cui-entry">
    <header className="cui-entry-header"><div className="cui-workspace-brand">{props.brand}</div>{props.toolbar}</header>
    <div className="cui-entry-card">
      <section className="cui-entry-form">
        <h1>{props.title??t('auth.title')}</h1>
        {(props.description||props.mode==='local')&&<p>{props.description??t('auth.local')}</p>}
        {props.error&&<Alert role="alert" type="error" showIcon title={props.error}/>}
        {props.mode==='credentials'?<Form form={form} layout="vertical" onFinish={async values=>{
          try{await props.onSubmit(values)}finally{form.resetFields(['password'])}
        }}>
          <Form.Item label={t('auth.username')} name="username" rules={[{required:true,message:t('auth.required')}]}>
            <Input autoComplete="username" disabled={props.busy}/>
          </Form.Item>
          <Form.Item label={t('auth.password')} name="password" rules={[{required:true,message:t('auth.required')}]}>
            <Input.Password autoComplete="current-password" disabled={props.busy}/>
          </Form.Item>
          <Button block type="primary" htmlType="submit" loading={props.busy}>{t(props.busy?'auth.busy':'auth.submit')}</Button>
        </Form>:<Button block type="primary" loading={props.busy} onClick={props.onEnter}>{t(props.busy?'auth.busy':'auth.submit')}</Button>}
        {props.notice&&<div className="cui-entry-note">{props.notice}</div>}
      </section>
      {props.art&&<div className="cui-entry-art">{props.art}</div>}
    </div>
  </div>;
}

export interface WorkspaceItem {
  id:string;href?:string;labelKey?:MessageKey;label?:string;descriptionKey?:MessageKey;description?:string;icon?:ReactNode;onSelect:()=>void;disabled?:boolean;
}

/** Same app-supplied module registry drives launcher, dock and command entries. */
export function NavigationRail({items,activeId}:{items:readonly WorkspaceItem[];activeId:string}){
  const {t}=useUIStrings();
  return <nav className="cui-dock" aria-label={t('nav.label')}>
    {items.map(item=>{
      const content=<>{item.icon&&<span aria-hidden="true">{item.icon}</span>}<span>{item.labelKey?t(item.labelKey):item.label??item.id}</span></>;
      return item.href&&!item.disabled?<a key={item.id} href={item.href} aria-current={activeId===item.id?'page':undefined}
        onClick={(event:MouseEvent<HTMLAnchorElement>)=>{if(event.metaKey||event.ctrlKey||event.shiftKey||event.altKey)return;event.preventDefault();item.onSelect()}}>{content}</a>:
        <button type="button" key={item.id} disabled={item.disabled} aria-current={activeId===item.id?'page':undefined} onClick={item.onSelect}>{content}</button>;
    })}
  </nav>;
}
export interface WorkspaceProject {id:string;name:string;description?:ReactNode;icon?:ReactNode;onSelect:()=>void;disabled?:boolean;selected?:boolean}
export function WorkspaceLauncher({name,items,projects=[],recentId,projectActions}:{name?:string;items:readonly WorkspaceItem[];projects?:readonly WorkspaceProject[];recentId?:string;projectActions?:ReactNode}){
  const {t}=useUIStrings();
  return <section className="cui-launcher">
    <h1>{name?t('workspace.greeting',{name}):t('workspace.greetingAnonymous')}</h1>
    <p>{t('workspace.choose')}</p>
    <h2>{t('workspace.modules')}</h2>
    <div className="cui-launcher-grid">{items.map(item=><button type="button" key={item.id} disabled={item.disabled} className="cui-launcher-tile" onClick={item.onSelect}>
      {item.icon&&<div className="cui-launcher-icon" aria-hidden="true">{item.icon}</div>}
      <strong>{item.labelKey?t(item.labelKey):item.label??item.id}</strong>
      {(item.descriptionKey||item.description)&&<span>{item.descriptionKey?t(item.descriptionKey):item.description}</span>}
      {recentId===item.id&&<small>{t('workspace.recent')}</small>}
    </button>)}</div>
    {(projects.length>0||projectActions)&&<section className="cui-surface"><div className="cui-surface-head"><h2>{t('workspace.projects')}</h2>{projectActions}</div>{projects.map(project=><button type="button" key={project.id} className="cui-project-row" aria-current={project.selected?'true':undefined} onClick={project.onSelect} disabled={project.disabled}>
      {project.icon&&<span aria-hidden="true">{project.icon}</span>}<span><strong>{project.name}</strong>{project.description&&<small>{project.description}</small>}</span>
    </button>)}</section>}
  </section>;
}
export function LanguageSwitcher({language,onChange}:{language:Language;onChange:(language:Language)=>void}){
  const {t}=useUIStrings();
  return <Select virtual={false} aria-label={t('language.label')} value={language} options={[{label:'Türkçe',value:'tr'},{label:'English',value:'en'}]} onChange={onChange}/>;
}
export function ProfileMenu({name,avatar,description,actions}:{name:string;avatar?:ReactNode;description?:ReactNode;actions:readonly {id:string;labelKey:MessageKey;icon?:ReactNode;onSelect:()=>void}[]}){
  const {t}=useUIStrings();
  const items:MenuProps['items']=[{key:'identity',label:<div><strong>{name}</strong>{description&&<div>{description}</div>}</div>,disabled:true},{type:'divider'},...actions.map(a=>({key:a.id,label:t(a.labelKey),icon:a.icon}))];
  return <Dropdown trigger={['click']} menu={{items,onClick:({key})=>actions.find(a=>a.id===key)?.onSelect()}} placement="bottomRight">
    <Button aria-label={t('profile.label')}>{avatar}<span>{name}</span></Button>
  </Dropdown>;
}

export interface CommandItem {id:string;label?:string;labelKey?:MessageKey;category?:string;categoryKey?:MessageKey;keywords?:readonly string[];icon?:ReactNode;onSelect:()=>void;disabled?:boolean}
/** Presentational command router. Consumers must supply only authorized entries and own actual routes/actions. */
export function CommandCenter({open,onOpenChange,items,hotkey=true,queryAction}:{open:boolean;queryAction?:(query:string)=>CommandItem|undefined;onOpenChange:(open:boolean)=>void;items:readonly CommandItem[];hotkey?:boolean}){
  const {t,language}=useUIStrings();const input=useRef<React.ComponentRef<typeof Input>>(null);
  const id=useId();const [query,setQuery]=useState('');const [active,setActive]=useState(0);
  const label=(item:CommandItem)=>item.labelKey?t(item.labelKey):item.label??item.id;
  const category=(item:CommandItem)=>item.categoryKey?t(item.categoryKey):item.category??'';
  const filtered=useMemo(()=>{
    const matches=items.filter(item=>!item.disabled&&normalizeSearch([item.labelKey?t(item.labelKey):item.label??item.id,item.categoryKey?t(item.categoryKey):item.category??'',...(item.keywords??[])].join(' '),language).includes(normalizeSearch(query,language)));
    const searchAction=query.trim()?queryAction?.(query.trim()):undefined;
    return searchAction?[...matches,searchAction]:matches;
  },[items,query,language,queryAction]);
  const selected=Math.min(active,Math.max(0,filtered.length-1));
  useEffect(()=>{if(!open){setQuery('');setActive(0)}},[open]);
  useEffect(()=>{if(open&&filtered[selected])document.getElementById(id+'-'+selected)?.scrollIntoView({block:'nearest'})},[open,id,selected,filtered]);
  useEffect(()=>{if(!hotkey)return;const handler=(event:KeyboardEvent)=>{
    if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==='k'&&!event.isComposing){event.preventDefault();onOpenChange(true)}
    else if(open&&event.key==='Escape'&&!event.isComposing){event.preventDefault();onOpenChange(false)}
  };window.addEventListener('keydown',handler);return ()=>window.removeEventListener('keydown',handler)},[hotkey,onOpenChange,open]);
  function run(item:CommandItem){onOpenChange(false);item.onSelect()}
  return <Modal open={open} onCancel={()=>onOpenChange(false)} footer={null} title={t('search.title')}
    width={620} getContainer={false} destroyOnHidden afterOpenChange={visible=>{if(visible)input.current?.focus()}}>
    <Input ref={input} role="combobox" aria-expanded={open} aria-controls={id} aria-activedescendant={filtered[selected]?id+'-'+selected:undefined}
      aria-label={t('search.placeholder')} aria-autocomplete="list" placeholder={t('search.placeholder')} value={query} onChange={event=>{setQuery(event.target.value);setActive(0)}}
      onKeyDown={event=>{if(event.key==='ArrowDown'||event.key==='ArrowUp'){event.preventDefault();setActive(Math.max(0,Math.min(filtered.length-1,selected+(event.key==='ArrowDown'?1:-1))))}else if(event.key==='Enter'&&filtered[selected]){event.preventDefault();run(filtered[selected])}}}/>
    <div className="cui-command-heading">{t(query?'search.results':'search.quick')}</div>
    <div id={id} role="listbox" aria-label={t('search.results')} className="cui-command-list">
      {filtered.map((item,i)=><button type="button" key={item.id} id={id+'-'+i} role="option" aria-selected={i===selected} className="cui-command-item" tabIndex={-1} onMouseMove={()=>setActive(i)} onClick={()=>run(item)}>
        {item.icon&&<span aria-hidden="true">{item.icon}</span>}<span>{label(item)}</span><small>{category(item)}</small>
      </button>)}
      {!filtered.length&&<div className="cui-command-empty">{t('search.noResults')}</div>}
    </div>
    <div className="cui-command-footer"><span>↑ ↓ {t('search.select')}</span><span>Enter {t('search.activate')}</span><span>Esc {t('common.close')}</span></div>
  </Modal>;
}

/** One shared toolbar; never render search/profile in dock. Launcher replaces dock and project picker. */
export function WorkspaceShell({brand,home,navigation,projectPicker,search,themeControl,languageControl,notifications,profile,children,mainRef,mainId='main'}:{
  brand:ReactNode;home:boolean;navigation:ReactNode;projectPicker?:ReactNode;search:ReactNode;themeControl?:ReactNode;languageControl?:ReactNode;notifications?:ReactNode;profile?:ReactNode;children:ReactNode;mainRef?:Ref<HTMLElement>;mainId?:string;
}){
  const {t}=useUIStrings();
  return <div className={'cui-workspace'+(home?' cui-workspace-home':'')}>
    <a className="cui-skip" href={'#'+mainId} onClick={e=>{const target=document.getElementById(mainId);if(target){e.preventDefault();target.focus()}}}>{t('nav.skip')}</a>
    {!home&&<aside className="cui-workspace-rail">{navigation}</aside>}
    <div className="cui-workspace-body">
      <header className="cui-workspace-top"><div className="cui-workspace-brand">{brand}</div><div className="cui-workspace-tools">{!home&&projectPicker}{search}{notifications}{languageControl}{themeControl}{profile}</div></header>
      <main id={mainId} ref={mainRef} tabIndex={-1} className="cui-main">{children}</main>
    </div>
  </div>;
}
