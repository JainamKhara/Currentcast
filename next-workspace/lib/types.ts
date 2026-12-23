export type Metric = {mae:number;rmse:number};
export type Observation = {time:string;actual:number;forecast:number;baseline:number;weekly:number;error:number;flag:boolean;global_radius:number;hourly_radius:number;quantile_lower:number;quantile_upper:number};
export type Interval = {coverage:number;mean_width_mw:number};
export type WindowData = {test_start:string;test_end:string;model_metrics:Metric;weekly_metrics:Metric;baseline_metrics:Metric;intervals:Record<string,Interval>;feature_importance:{feature:string;mae_increase_mw:number;repeat_std_mw:number}[];drift:{ks_statistic:number;mean_shift_mw:number}};
export type Backtest = {rows:Observation[];test_start:string;test_end:string;threshold:number;model_metrics:Metric;weekly_metrics:Metric;baseline_metrics:Metric;intervals:Record<string,Interval>;rolling_windows:WindowData[];quality:Record<string,unknown>;manifest:Record<string,unknown>};
export type ScenarioInput = {target_time:string;lag24:number;lag48:number;lag168:number;change_percent:number};
export type Forecast = {forecast_mw:number;empirical_interval_90?:{lower_mw:number;upper_mw:number}|null};
export type Scenario = {baseline:Forecast;scenario:Forecast;difference_mw:number;assumption:string};
export type Experiment = {id:number;name:string;created_at:string;inputs:ScenarioInput;result:Scenario;model_sha256:string|null};
export type Review = {target_time:string;status:'investigating'|'reviewed';note:string};
export async function request<T>(url:string,options:RequestInit={}):Promise<T>{const headers=new Headers(options.headers);if(options.body)headers.set('Content-Type','application/json');const token=typeof window==='undefined'?null:sessionStorage.getItem('currentcast-token');if(token)headers.set('Authorization','Bearer '+token);const response=await fetch(url,{...options,headers});if(!response.ok){let message=`Request failed (${response.status}).`;try{const body=await response.json();if(typeof body.detail==='string')message=body.detail}catch{}throw new Error(message)}return response.status===204?undefined as T:response.json() as Promise<T>}
export const format=(n:number)=>Math.round(n).toLocaleString('en-US');
export const stamp=(s:string)=>new Date(s).toLocaleString('en-GB',{day:'2-digit',month:'short',hour:'2-digit',minute:'2-digit',hour12:false,timeZone:'UTC'});
export const mean=(v:number[])=>v.length?v.reduce((a,b)=>a+b,0)/v.length:0;
export function quantile(values:number[],p:number){if(!values.length)return 0;const a=[...values].sort((x,y)=>x-y),pos=(a.length-1)*p,lo=Math.floor(pos),f=pos-lo;return a[lo]*(1-f)+a[Math.min(lo+1,a.length-1)]*f}
export function download(name:string,head:string[],values:(string|number|boolean)[][]){const quote=(x:string|number|boolean)=>`"${String(x).replaceAll('"','""')}"`;const blob=new Blob([[head,...values].map(row=>row.map(quote).join(',')).join('\n')],{type:'text/csv'});const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),2000)}
