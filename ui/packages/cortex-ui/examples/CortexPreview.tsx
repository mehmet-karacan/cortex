/* Isolated visual sample; no Cortex APIs, credentials or actual data. */
import { App as AntApp, Button, Select, Table } from 'antd';
import trTR from 'antd/locale/tr_TR';
import { useState } from 'react';
import { UIProvider, AppShell, Navigation, PageHeader, MetricGrid, MetricCard, PanelGrid, Surface, StatusLabel, FilterSection } from '@cortex/ui';
import type { Appearance, Brand } from '@cortex/ui';
const demoItems=[
  {id:'overview',label:'Genel Bakış'},{id:'sources',label:'Kaynaklar'},
  {id:'jobs',label:'Taramalar'},{id:'settings',label:'Ayarlar'},
];
const rows=[{id:'1',name:'gpu-db',project:'GPU',branch:'main',count:12482},{id:'2',name:'gpu-fusion',project:'GPU',branch:'main',count:8146},{id:'3',name:'sky-db',project:'SKY',branch:'master',count:7218}];
function SourceTable({project}:{project:string}){
  return <div className="demo-table"><Table rowKey="id" pagination={false} dataSource={rows.filter(row=>project==='all'||row.project===project)} columns={[
    {title:'Kaynak',dataIndex:'name'},{title:'Dal',dataIndex:'branch'},{title:'Durum',render:()=> <StatusLabel tone="success">Güncel</StatusLabel>},{title:'Nesne',dataIndex:'count',align:'right',render:n=>n.toLocaleString('tr-TR')}
  ]}/></div>;
}
function SampleGraph(){return <div className="demo-graph" aria-label="Temsili kaynak ilişkileri"><div className="demo-node">PL/SQL</div><div className="demo-node">Java Servisleri</div><div className="demo-node demo-node-center">Cortex</div><div className="demo-node">DDL Nesneleri</div><div className="demo-node">Dokümanlar</div></div>}
function SampleUsage(){return <><MetricCard label="Toplam token (örnek)" value="1,12 M"/><div className="demo-bars" aria-label="Temsili günlük token değerleri">{[82,140,114,179,161,232,215].map((n,i)=><div key={i} className="demo-bar" style={{height:n/2.5+'%'}} title={n+' bin token'}/>)}</div><div className="demo-legend">{['Pzt','Sal','Çar','Per','Cum','Cmt','Paz'].map(d=><span key={d}>{d}</span>)}</div></>}
function Agents(){return <>{['Analizci','Bağımsız Doğrulama','Değerlendirme'].map(a=><div className="demo-state" key={a}><strong>{a}</strong><StatusLabel tone="success">Başarılı (örnek)</StatusLabel></div>)}</>}
const metrics={all:[1284,862,4716,38324],GPU:[812,496,2841,20954],SKY:[472,366,1875,17370]} as const;
export function CortexPreview(){
  const [appearance,setAppearance]=useState<Appearance>('light');
  const [brand,setBrand]=useState<Brand>('cortex');
  const [active,setActive]=useState('overview');
  const [project,setProject]=useState<keyof typeof metrics>('all');
  const [filter,setFilter]=useState(true);
  const title=demoItems.find(item=>item.id===active)?.label;
  const v=metrics[project];
  return <UIProvider appearance={appearance} brand={brand} locale={trTR}>
    <AntApp><AppShell brand={<strong className="demo-brand">Cortex</strong>} navigation={<Navigation activeId={active} items={demoItems.map(item=>({...item,href:'#'+item.id,onClick:e=>{e.preventDefault();setActive(item.id)}}))}/>}
      sidebarFooter={<p className="demo-foot">Cortex UI 0.1.0<br/>Yerel tasarım önizlemesi</p>}
      toolbar={<><span>Cortex / {title}</span><div className="cui-actions"><Select aria-label="Proje" value={project} onChange={setProject} options={[{label:'Tüm Projeler',value:'all'},{label:'GPU',value:'GPU'},{label:'SKY',value:'SKY'}]}/><Select aria-label="Marka profili" value={brand} onChange={setBrand} options={[{label:'Cortex Mavisi',value:'cortex'},{label:'Kurumsal',value:'corporate'}]}/><Button onClick={()=>setAppearance(a=>a==='light'?'dark':'light')}>Temayı Değiştir</Button></div></>}>
      <PageHeader title={title} description="Tasarım çekirdeği · Temsili veri, API bağlantısı yok."/>
      {active==='overview'?<><MetricGrid><MetricCard label="PL/SQL Paketleri" value={v[0]}/><MetricCard label="Java Sınıfları" value={v[1]}/><MetricCard label="Metotlar" value={v[2]}/><MetricCard label="İndekslenen Nesneler" value={v[3]}/></MetricGrid>
      <PanelGrid wideFirst><Surface title="Bilgi İlişkileri" description="Örnek kaynak türleri"><SampleGraph/></Surface><Surface title="Model Kullanımı"><SampleUsage/></Surface></PanelGrid>
      <PanelGrid wideFirst><Surface title="Kaynaklar"><SourceTable project={project}/></Surface><Surface title="Ajan İş Akışı"><Agents/></Surface></PanelGrid></>:
      active==='sources'?<><FilterSection open={filter} onOpenChange={setFilter}>Üst çubukta proje seçerek listeyi filtreleyin.</FilterSection><Surface title="Kaynaklar"><SourceTable project={project}/></Surface></>:
      active==='jobs'?<PanelGrid><Surface title="Model Kullanımı"><SampleUsage/></Surface><Surface title="Son Analiz Çalışması"><Agents/></Surface></PanelGrid>:
      <Surface title="Görünüm"><p>Üst çubuktan tema ve marka profilini değiştirin. Gerçek LiteLLM/model ayarları bu önizlemede bağlı değildir.</p></Surface>}
    </AppShell></AntApp>
  </UIProvider>;
}
