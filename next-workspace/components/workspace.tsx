'use client';
import * as Tabs from '@radix-ui/react-tabs';
import {Activity,BarChart3,CalendarClock,Database,FlaskConical,House,Layers3,NotebookTabs} from 'lucide-react';
import {useEffect,useState} from 'react';
import {Overview} from './overview';
import {Explorer} from './explorer';
import {ForecastLab} from './forecast-lab';
import {Signals} from './signals';
import {Models} from './models';
import {Uncertainty} from './uncertainty';
import {Experiments} from './experiments';
import {DataView} from './data-view';
import {request,type Backtest} from '@/lib/types';
import {resultError} from './shared';
const nav=[['overview','Overview',House],['explore','Demand explorer',Activity],['forecast','Forecast lab',FlaskConical],['signals','Error signals',BarChart3],['models','Model evaluation',Layers3],['uncertainty','Uncertainty',CalendarClock],['experiments','Saved experiments',NotebookTabs],['data','Data & methodology',Database]] as const;
type View=typeof nav[number][0];
const valid=(x:string):x is View=>nav.some(n=>n[0]===x);
export default function Workspace(){
 const [view,setView]=useState<View>('overview'),[data,setData]=useState<Backtest|null>(null),[error,setError]=useState(''),[mobile,setMobile]=useState(false);
 useEffect(()=>{const media=window.matchMedia('(max-width: 760px)'),update=()=>setMobile(media.matches);update();media.addEventListener('change',update);return()=>media.removeEventListener('change',update)},[]);
 useEffect(()=>{const update=()=>{const key=location.hash.slice(1);setView(valid(key)?key:'overview')};update();addEventListener('hashchange',update);return()=>removeEventListener('hashchange',update)},[]);
 useEffect(()=>{const controller=new AbortController();request<Backtest>('/api/backtest',{signal:controller.signal}).then(setData).catch(e=>{if(e.name!=='AbortError')setError(resultError(e))});return()=>controller.abort()},[]);
 const navigate=(v:string)=>{if(valid(v)){setView(v);if(location.hash!=='#'+v)location.hash=v;window.scrollTo(0,0)}};
 return <Tabs.Root value={view} onValueChange={navigate} orientation={mobile?'horizontal':'vertical'} className="layout"><aside className="sidebar"><a className="brand" href="/project-home">C<span>·</span><b>currentcast</b></a><p className="sidebar-label">RESEARCH WORKSPACE</p><Tabs.List aria-label="Workspace sections" className="nav">{nav.map(([id,label,Icon])=><Tabs.Trigger key={id} value={id} className="nav-item"><Icon size={17} aria-hidden="true"/><span>{label}</span></Tabs.Trigger>)}</Tabs.List><p className="mobile-nav-hint">Scroll to see all sections →</p><p className="side-note">Historical data.<br/>Clearer questions.</p><a href="/previous-workspace" className="legacy">Open previous workspace ↗</a></aside><main className="main"><header className="topline"><span>GERMANY / <b>{nav.find(n=>n[0]===view)?.[1]}</b></span><span className="top-links"><a href="/project-home">Project home</a><a href="/research/">Research desk</a><span>HISTORICAL STUDY · UTC / MW</span></span></header><div className="content">{error?<div role="alert" className="error">Could not load the historical backtest: {error}. Check that the API server is running.</div>:!data?<p role="status">Loading historical backtest…</p>:<>
 <Tabs.Content value="overview"><Overview data={data}/></Tabs.Content><Tabs.Content value="explore"><Explorer data={data}/></Tabs.Content><Tabs.Content value="forecast"><ForecastLab data={data} onExperiments={()=>navigate('experiments')}/></Tabs.Content><Tabs.Content value="signals"><Signals data={data}/></Tabs.Content><Tabs.Content value="models"><Models data={data}/></Tabs.Content><Tabs.Content value="uncertainty"><Uncertainty data={data}/></Tabs.Content><Tabs.Content value="experiments"><Experiments/></Tabs.Content><Tabs.Content value="data"><DataView data={data}/></Tabs.Content></> }<footer><span>Currentcast · Historical research, not live grid operations</span><div className="footer-links"><a href="/project-home">Project home</a><a href="/research/">Research desk</a><a href="/previous-workspace">Original workspace</a><a href="https://data.open-power-system-data.org/time_series/2020-10-06/">Data source ↗</a></div></footer></div></main></Tabs.Root>
}
