import { useUIStrings } from './i18n.js';
import { Alert, Button, Empty, Spin } from 'antd';
import { useId, type MouseEventHandler, type ReactNode, type Ref } from 'react';

export type Tone='info'|'teal'|'warning'|'violet'|'pink'|'success'|'danger'|'soft';
export interface ShellProps {
  brand:ReactNode; navigation:ReactNode; sidebarFooter?:ReactNode;
  toolbar:ReactNode; children:ReactNode; mainId?:string; mainRef?:Ref<HTMLElement>;
}
export function AppShell({brand,navigation,sidebarFooter,toolbar,children,mainId='main',mainRef}:ShellProps){
  const {t}=useUIStrings();
  return <div className="cui-shell">
    <a className="cui-skip" href={'#'+mainId} onClick={e=>{
      const target=document.getElementById(mainId);
      if(target){e.preventDefault();target.focus();}
    }}>{t('nav.skip')}</a>
    <aside className="cui-rail">
      <div className="cui-brand">{brand}</div>
      {navigation}
      {sidebarFooter&&<div className="cui-rail-footer">{sidebarFooter}</div>}
    </aside>
    <div className="cui-body">
      <header className="cui-toolbar">{toolbar}</header>
      <main className="cui-main" id={mainId} ref={mainRef} tabIndex={-1}>{children}</main>
    </div>
  </div>;
}

export interface NavigationItem {
  id:string; label:ReactNode; href:string; icon?:ReactNode; onClick?:MouseEventHandler<HTMLAnchorElement>;
}
export function Navigation({items,activeId,label}:{
  items:readonly NavigationItem[];activeId:string;label?:string;
}){
  const {t}=useUIStrings();
  return <nav className="cui-navigation" aria-label={label??t('nav.label')}>
    {items.map(item=><a key={item.id} href={item.href} onClick={item.onClick} aria-current={item.id===activeId?'page':undefined}>
      {item.icon&&<span className="cui-nav-icon" aria-hidden="true">{item.icon}</span>}
      <span className="cui-nav-label">{item.label}</span>
    </a>)}
  </nav>;
}

export function PageHeader({title,description,actions}:{
  title:ReactNode;description?:ReactNode;actions?:ReactNode;
}){
  return <header className="cui-page-header">
    <div><h1>{title}</h1>{description&&<p>{description}</p>}</div>
    {actions&&<div className="cui-actions">{actions}</div>}
  </header>;
}

export function Surface({title,description,actions,children,className='',label}:{
  title?:ReactNode;description?:ReactNode;actions?:ReactNode;children:ReactNode;className?:string;label?:string;
}){
  const id=useId();
  return <section className={'cui-surface '+className} aria-label={label} aria-labelledby={title?id:undefined}>
    {(title||description||actions)&&<div className="cui-surface-head">
      <div>{title&&<h2 id={id}>{title}</h2>}{description&&<p>{description}</p>}</div>
      {actions&&<div className="cui-actions">{actions}</div>}
    </div>}
    {children}
  </section>;
}

export function MetricGrid({children,label}:{children:ReactNode;label?:string}){
  const {t}=useUIStrings();
  return <section className="cui-metrics" aria-label={label??t('common.summary')}>{children}</section>;
}

export function MetricCard({label,value,icon,tone='info',detail,unit,unavailable}:{
  label:ReactNode; value:number|string|null|undefined; icon?:ReactNode;tone?:Tone;detail?:ReactNode;unit?:string;unavailable?:string;
}){
  const {t,number}=useUIStrings();
  const missing=value==null || (typeof value==='number'&&!Number.isFinite(value));
  return <article className="cui-metric">
    <div className="cui-metric-head"><div className="cui-metric-label">{label}</div>
      {icon&&<span className="cui-metric-icon" data-tone={tone} aria-hidden="true">{icon}</span>}
    </div>
    <div className={'cui-metric-value'+(missing?' cui-metric-missing':'')}>
      {missing?(unavailable??t('common.unknown')):typeof value==='number'?number(value):value}
      {!missing&&unit&&<span className="cui-metric-unit"> {unit}</span>}
    </div>
    {detail&&<div className="cui-metric-detail">{detail}</div>}
  </article>;
}

export function PanelGrid({children,wideFirst=false}:{children:ReactNode;wideFirst?:boolean}){
  return <div className={'cui-panel-grid'+(wideFirst?' cui-panel-grid-wide':'')}>{children}</div>;
}

/** Pass a semantic icon from the consuming application's existing field/status mapping. The label remains theme text color. */
export function StatusLabel({children,icon,tone='soft'}:{children:ReactNode;icon?:ReactNode;tone?:Tone}){
  return <span className="cui-status" data-tone={tone}>
    {icon&&<span className="cui-status-icon" aria-hidden="true">{icon}</span>}
    <span>{children}</span>
  </span>;
}

export function FilterSection({title,open,onOpenChange,actions,children,className=''}:{
  title?:ReactNode;open:boolean;onOpenChange:(open:boolean)=>void;actions?:ReactNode;children:ReactNode;className?:string;
}){
  const id=useId();
  const {t}=useUIStrings();
  return <section className={"cui-surface cui-filter "+className} aria-label={typeof title==='string'?title:t('common.filters')}>
    <div className="cui-surface-head">
      <Button type="text" aria-expanded={open} aria-controls={id} onClick={()=>onOpenChange(!open)}>{title??t('common.filters')}</Button>
      {actions&&<div className="cui-actions">{actions}</div>}
    </div>
    <div id={id} hidden={!open}>{children}</div>
  </section>;
}

export type AsyncStateProps =
  | {state:'loading';message?:string}
  | {state:'error';message:string;retry?:()=>void}
  | {state:'empty'|'no-results';message?:string;action?:ReactNode}
  | {state:'ready';children:ReactNode};

export function AsyncState(props:AsyncStateProps){
  const {t}=useUIStrings();
  if(props.state==='ready')return <>{props.children}</>;
  if(props.state==='loading')return <div className="cui-async" role="status"><Spin/><span>{props.message??t('common.loading')}</span></div>;
  if(props.state==='error')return <Alert type="error" showIcon title={props.message} action={props.retry&&<Button onClick={props.retry}>{t('common.retry')}</Button>}/>;
  return <div className="cui-async"><Empty description={props.message??(props.state==='empty'?t('common.empty'):t('common.noResults'))}>{props.action}</Empty></div>;
}
