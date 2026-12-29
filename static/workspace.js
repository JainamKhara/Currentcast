"use strict";
const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)];
const fmt=n=>Math.round(n).toLocaleString("en-US");
const date=(t,options={day:"numeric",month:"short"})=>new Date(t).toLocaleDateString("en-GB",{...options,timeZone:"UTC"});
const stamp=t=>new Date(t).toLocaleString("en-GB",{day:"2-digit",month:"short",hour:"2-digit",minute:"2-digit",hour12:false,timeZone:"UTC"});
const mean=values=>values.reduce((a,b)=>a+b,0)/values.length;
const esc=s=>String(s).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const views={overview:"Overview",explore:"Demand explorer",forecast:"Forecast lab",signals:"Error signals",models:"Model evaluation",uncertainty:"Uncertainty",experiments:"Saved experiments",data:"Data & methodology"};
let data, range=7, selected=[], alerts=[], alertPage=0, reviews=new Map(), reviewTime=null;
function privateFetch(url,options={}){const headers=new Headers(options.headers||{}),token=sessionStorage.getItem("currentcast-token");if(token)headers.set("Authorization","Bearer "+token);return fetch(url,{...options,headers})}

function navigate(){
  const requested=location.hash.slice(1), view=Object.hasOwn(views,requested)?requested:"overview";
  $$(".view").forEach(el=>el.hidden=el.id!=="view-"+view);
  $$("nav a").forEach(a=>{a.classList.toggle("active",a.dataset.page===view);if(a.dataset.page===view)a.setAttribute("aria-current","page");else a.removeAttribute("aria-current")});
  $("#page-name").textContent=views[view];
  if(view==="experiments" && data) refreshExperiments();
  if(view==="signals" && data) refreshReviews();
  window.scrollTo({top:0,behavior:"instant"});
}
window.addEventListener("hashchange",navigate);

function lineChart(rows,element,week=false){
  if(!rows.length){element.innerHTML='<div class="chart-empty">No observations in this period.</div>';return}
  const all=rows.flatMap(r=>week?[r.actual,r.forecast,r.weekly]:[r.actual,r.forecast]);
  let low=Math.floor(Math.min(...all)/5000)*5000,high=Math.ceil(Math.max(...all)/5000)*5000;
  if(low===high)low-=5000;
  const first=Date.parse(rows[0].time),last=Date.parse(rows.at(-1).time);
  const x=i=>52+746*(Date.parse(rows[i].time)-first)/Math.max(last-first,1);
  const y=v=>250-(v-low)/(high-low)*225;
  const path=key=>rows.map((r,i)=>(i&&Date.parse(r.time)-Date.parse(rows[i-1].time)===3600000?"L":"M")+x(i).toFixed(1)+","+y(r[key]).toFixed(1)).join(" ");
  let svg='<svg viewBox="0 0 820 270" role="img" aria-label="Actual demand and 24-hour-ahead forecast in megawatts">';
  for(let i=0;i<=4;i++){const v=low+(high-low)*i/4;svg+='<line class="grid" x1="52" x2="798" y1="'+y(v)+'" y2="'+y(v)+'"/><text x="0" y="'+(y(v)+4)+'">'+Math.round(v/1000)+'k</text>'}
  if(week)svg+='<path class="week-line" d="'+path("weekly")+'"/>';
  svg+='<path class="forecast-line" d="'+path("forecast")+'"/><path class="actual-line" d="'+path("actual")+'"/>';
  svg+=rows.map((r,i)=>r.flag?'<circle class="flag-marker" cx="'+x(i)+'" cy="'+y(r.actual)+'" r="3.5"/>':"").join("");
  element.innerHTML=svg+"</svg>";
}

function bars(values, labels, element, color="#6e9cad", format=fmt){
  if(!values.length){element.innerHTML='<div class="chart-empty">No observations available.</div>';return}
  const max=Math.max(...values,1), w=820,h=250, left=48,right=808,top=15,bottom=215, slot=(right-left)/values.length;
  let svg='<svg viewBox="0 0 '+w+" "+h+'" role="img" aria-label="Bar chart">';
  for(let i=0;i<4;i++){const yy=bottom-(bottom-top)*i/3;svg+='<line class="grid" x1="'+left+'" x2="'+right+'" y1="'+yy+'" y2="'+yy+'"/><text x="0" y="'+(yy+4)+'">'+fmt(max*i/3)+'</text>'}
  values.forEach((v,i)=>{let height=(bottom-top)*v/max,x=left+i*slot+slot*.15;svg+='<rect x="'+x+'" y="'+(bottom-height)+'" width="'+(slot*.7)+'" height="'+height+'" rx="2" fill="'+color+'"><title>'+esc(labels[i])+": "+esc(format(v))+'</title></rect>';if(values.length<=12||i%4===0)svg+='<text x="'+(x+slot*.35)+'" y="240" text-anchor="middle">'+esc(labels[i])+'</text>'});
  element.innerHTML=svg+"</svg>";
}
function download(name,header,rows){
  const csv=[header,...rows].map(r=>r.join(",")).join("\n");
  const url=URL.createObjectURL(new Blob([csv],{type:"text/csv;charset=utf-8"})),a=document.createElement("a");
  a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),2000);
}
function selectedRange(){
  const end=Date.parse($("#end-date").value+"T23:00:00Z"),start=end-(range*24-1)*3600000;
  return data.rows.filter(r=>{const t=Date.parse(r.time);return t>=start&&t<=end});
}
function showHour(){
  const r=selected[Number($("#hour-slider").value)];if(!r){$("#hour-detail").textContent="No observation available.";return}
  $("#hour-slider").setAttribute("aria-valuetext",stamp(r.time)+" UTC");
  $("#hour-detail").textContent=stamp(r.time)+" UTC · Actual "+fmt(r.actual)+" MW · Forecast "+fmt(r.forecast)+" MW · Error "+(r.error>=0?"+":"−")+fmt(Math.abs(r.error))+" MW"+(r.flag?" · flagged":"");
}
function quantile(values,p){const sorted=[...values].sort((a,b)=>a-b),pos=(sorted.length-1)*p,lo=Math.floor(pos),fraction=pos-lo;return sorted[lo]*(1-fraction)+sorted[Math.min(lo+1,sorted.length-1)]*fraction}
function heatmap(rows){
  const names=["Mon","Tue","Wed","Thu","Fri","Sat","Sun"],groups=Array.from({length:7},()=>Array.from({length:8},()=>[]));
  rows.forEach(r=>{let t=new Date(r.time);groups[(t.getUTCDay()+6)%7][Math.floor(t.getUTCHours()/3)].push(r.actual)});
  const vals=groups.flat(1).filter(v=>v.length).map(mean),min=Math.min(...vals),max=Math.max(...vals),out=[];
  out.push('<span></span>',...Array.from({length:8},(_,i)=>'<span>'+String(i*3).padStart(2,"0")+'</span>'));
  groups.forEach((day,i)=>{out.push('<span>'+names[i]+'</span>');day.forEach((slot,j)=>{if(!slot.length){out.push('<span aria-label="No data">—</span>');return}const v=mean(slot),alpha=.15+.8*(v-min)/Math.max(max-min,1);out.push('<button type="button" style="background:rgba(39,96,126,'+alpha.toFixed(2)+')" data-heat="'+i+','+j+'" data-value="'+fmt(v)+'" aria-label="'+names[i]+' '+String(j*3).padStart(2,"0")+':00 to '+String(j*3+2).padStart(2,"0")+':59 UTC, '+fmt(v)+' MW average"></button>')})});
  $("#heatmap").innerHTML=out.join("");
  $$("#heatmap button").forEach(b=>b.onclick=()=>{$("#heat-detail").textContent=b.getAttribute("aria-label")});
}
function renderExplorer(){
  selected=selectedRange();
  const rows=selected;
  if(!rows.length){for(const id of ["selected-average","selected-peak","selected-mae","selected-hours","explore-start","explore-end"])$("#"+id).textContent="—";for(const id of ["explore-chart","heatmap","duration-chart","percentiles","percentile-list"])$("#"+id).innerHTML="";$("#hour-slider").max=0;$("#hour-slider").value=0;$("#hour-slider").disabled=true;$("#hour-detail").textContent="No hour to inspect.";$("#heat-detail").textContent="No observations available.";$("#coverage").textContent="No observations in this period.";return}
  $("#hour-slider").disabled=false;
  $("#selected-average").textContent=fmt(mean(rows.map(r=>r.actual)));
  $("#selected-peak").textContent=fmt(Math.max(...rows.map(r=>r.actual)));
  $("#selected-mae").textContent=fmt(mean(rows.map(r=>Math.abs(r.error))));
  $("#selected-hours").textContent=fmt(rows.length);
  $("#explore-start").textContent=stamp(rows[0].time);$("#explore-end").textContent=stamp(rows.at(-1).time);
  lineChart(rows,$("#explore-chart"),$("#show-week").checked);
  $("#hour-slider").max=rows.length-1;$("#hour-slider").value=rows.length-1;showHour();
  const expected=Math.round((Date.parse(rows.at(-1).time)-Date.parse(rows[0].time))/3600000)+1;
  const truncated=Date.parse($("#end-date").value+"T23:00:00Z")-(range*24-1)*3600000<Date.parse(data.test_start);
  $("#coverage").textContent=rows.length+" hourly observations"+(expected>rows.length?"; "+(expected-rows.length)+" missing hours shown as gaps":"")+(truncated?"; the requested range starts before the available test data":"")+".";
  heatmap(rows);
  const v=rows.map(r=>r.actual),qs=[.1,.25,.5,.75,.9],q=qs.map(p=>quantile(v,p));
  bars(q,["P10","P25","P50","P75","P90"],$("#duration-chart"),"#709baa",v=>fmt(v)+" MW");
  $("#percentiles").innerHTML=[0,2,4].map(i=>'<div><span>'+["LOW · P10","","MEDIAN · P50","","HIGH · P90"][i]+'</span><b>'+fmt(q[i])+' MW</b></div>').join("");
  $("#percentile-list").innerHTML=q.map((v,i)=>'<li>P'+Math.round(qs[i]*100)+': '+fmt(v)+' MW</li>').join("");
}

function renderAlerts(){
  const threshold=Number($("#alert-threshold").value);
  $("#alert-value").textContent=fmt(threshold);
  alerts=data.rows.filter(r=>$("#alert-mode").value==="validation"?r.flag:Math.abs(r.error)>=threshold).sort((a,b)=>Math.abs(b.error)-Math.abs(a.error));
  const pages=Math.max(1,Math.ceil(alerts.length/10));alertPage=Math.min(alertPage,pages-1);
  const subset=alerts.slice(alertPage*10,alertPage*10+10);
  $("#alert-rows").innerHTML=subset.length?subset.map(r=>'<tr><td data-label="Time (UTC)">'+stamp(r.time)+'</td><td data-label="Actual">'+fmt(r.actual)+' MW</td><td data-label="Forecast">'+fmt(r.forecast)+' MW</td><td data-label="Error" class="negative">'+(r.error>=0?"+":"−")+fmt(Math.abs(r.error))+' MW</td><td data-label="Status"><span class="tag">'+(r.flag?"VALIDATION FLAG":"FILTER MATCH")+'</span></td><td data-label="Review"><button type="button" class="button secondary small" data-review="'+esc(r.time)+'">'+(reviews.has(r.time)?esc(reviews.get(r.time).status):"Add note")+'</button></td></tr>').join(""):'<tr><td colspan="6">No hours meet this filter.</td></tr>';
  $$("#alert-rows [data-review]").forEach(button=>button.onclick=()=>{reviewTime=button.dataset.review;const item=reviews.get(reviewTime);$("#review-title").textContent="Review "+stamp(reviewTime)+" UTC";$("#review-status").value=item?.status||"investigating";$("#review-note").value=item?.note||"";$("#review-delete").hidden=!item;$("#review-message").textContent="";$("#review-form").hidden=false;$("#review-note").focus()});
  $("#alert-count").textContent=fmt(alerts.length)+" matching hours · page "+(alertPage+1)+" of "+pages;
  $("#alerts-prev").disabled=alertPage===0;$("#alerts-next").disabled=alertPage>=pages-1;
}
async function refreshReviews(){
  try{const response=await privateFetch("/api/reviews");if(!response.ok)throw new Error(response.status===401?"Access token required. Set it in Saved experiments.":"Unable to load local reviews.");const result=await response.json();reviews=new Map(result.reviews.map(r=>[r.target_time,r]));renderAlerts()}
  catch(error){$("#review-message").textContent=error.message}
}
function renderSignals(){
  const errors=data.rows.map(r=>r.error),step=1000,min=-6000,max=6000,counts=Array(12).fill(0);
  errors.forEach(v=>{let i=Math.max(0,Math.min(11,Math.floor((v-min)/step)));counts[i]++});
  bars(counts,["≤−5k","−5k","−4k","−3k","−2k","−1k","0","1k","2k","3k","4k","≥5k"],$("#error-histogram"),"#6e9cad",v=>fmt(v)+" hours");
  $("#histogram-list").innerHTML=counts.map((v,i)=>'<li>'+((i===0)?"Below −5,000":(i===11?"5,000 and above":fmt(min+i*step)+" to "+fmt(min+(i+1)*step)))+' MW: '+v+' hours</li>').join("");
  $("#error-stats").innerHTML='<div><span>MEAN ERROR</span><b>'+fmt(mean(errors))+' MW</b></div><div><span>MEDIAN ERROR</span><b>'+fmt(quantile(errors,.5))+' MW</b></div><div><span>MAX ABSOLUTE</span><b>'+fmt(Math.max(...errors.map(Math.abs)))+' MW</b></div>';
  const groups=Array.from({length:24},()=>[]);data.rows.forEach(r=>groups[new Date(r.time).getUTCHours()].push(Math.abs(r.error)));
  const values=groups.map(v=>v.length?mean(v):0);bars(values,values.map((_,i)=>String(i).padStart(2,"0")),$("#hour-errors"),"#c49771",v=>fmt(v)+" MW MAE");
  $("#hour-error-list").innerHTML=values.map((v,i)=>'<li>'+String(i).padStart(2,"0")+':00 UTC: '+(groups[i].length?fmt(v)+" MW MAE":"no data")+'</li>').join("");
  const worst=values.indexOf(Math.max(...values));$("#worst-hour").textContent="Highest average error at "+String(worst).padStart(2,"0")+":00 UTC · "+fmt(values[worst])+" MW MAE.";
  $("#threshold").textContent=data.threshold.toLocaleString("en-US",{maximumFractionDigits:1});$("#alert-threshold").value=Math.round(data.threshold/100)*100;renderAlerts();
}
function renderModels(){
  const metric=$("#model-metric").value;
  $("#model-mae").innerHTML=fmt(data.model_metrics.mae)+' <small>MW MAE</small>';
  $("#week-mae").innerHTML=fmt(data.weekly_metrics.mae)+' <small>MW MAE</small>';
  $("#day-mae").innerHTML=fmt(data.baseline_metrics.mae)+' <small>MW MAE</small>';
  const windows=data.rolling_windows,max=Math.max(...windows.flatMap(w=>[w.model_metrics[metric],w.weekly_metrics[metric],w.baseline_metrics[metric]]));
  let svg='<svg viewBox="0 0 820 270" role="img" aria-label="Model and baseline errors across four seasonal backtests">';
  for(let i=0;i<=4;i++){const y=220-i*48;svg+='<line class="grid" x1="55" x2="800" y1="'+y+'" y2="'+y+'"/><text x="0" y="'+(y+4)+'">'+fmt(max*i/4)+'</text>'}
  windows.forEach((w,i)=>{const x=95+i*180,vals=[w.model_metrics[metric],w.weekly_metrics[metric],w.baseline_metrics[metric]],colors=["#205f83","#c27d44","#8699a2"];vals.forEach((v,j)=>{let height=v/max*192;svg+='<rect x="'+(x+j*34)+'" y="'+(220-height)+'" width="24" height="'+height+'" rx="2" fill="'+colors[j]+'"><title>'+esc(date(w.test_start,{month:"short",year:"numeric"}))+': '+fmt(v)+' MW</title></rect>'});svg+='<text x="'+(x+39)+'" y="245" text-anchor="middle">'+esc(date(w.test_start,{month:"short",year:"2-digit"}))+'</text>'});
  $("#model-chart").innerHTML=svg+"</svg>";
  $("#model-rows").innerHTML=windows.map(w=>'<tr><td data-label="Test period">'+date(w.test_start,{day:"numeric",month:"short",year:"numeric"})+' – '+date(w.test_end,{day:"numeric",month:"short",year:"numeric"})+'</td><td data-label="Model">'+fmt(w.model_metrics[metric])+' MW</td><td data-label="Last week">'+fmt(w.weekly_metrics[metric])+' MW</td><td data-label="Yesterday">'+fmt(w.baseline_metrics[metric])+' MW</td></tr>').join("");
  const week=Array.from({length:7},()=>[]);data.rows.forEach(r=>week[(new Date(r.time).getUTCDay()+6)%7].push(Math.abs(r.error)));const vals=week.map(v=>mean(v)),peak=Math.max(...vals);
  $("#weekday-errors").innerHTML=vals.map((v,i)=>'<div class="weekday-row"><span>'+["Mon","Tue","Wed","Thu","Fri","Sat","Sun"][i]+'</span><div class="weekday-track"><span style="width:'+(100*v/peak)+'%"></span></div><b>'+fmt(v)+' MW</b></div>').join("");
  const high=quantile(data.rows.map(r=>r.actual),.9),weekend=r=>[0,6].includes(new Date(r.time).getUTCDay());
  const groups=[["High demand",data.rows.filter(r=>r.actual>=high)],["Weekend",data.rows.filter(weekend)],["Weekday",data.rows.filter(r=>!weekend(r))]];
  $("#subgroup-rows").innerHTML=groups.map(([label,rows])=>'<tr><td data-label="Group">'+label+'</td><td data-label="Hours">'+rows.length+'</td><td data-label="Model MAE">'+fmt(mean(rows.map(r=>Math.abs(r.error))) )+' MW</td><td data-label="Weekly MAE">'+fmt(mean(rows.map(r=>Math.abs(r.actual-r.weekly))))+' MW</td></tr>').join("");
  renderDiagnostics();
}
function renderDiagnostics(){
  const w=data.rolling_windows[Number($("#diagnostic-window").value)],items=[...w.feature_importance].sort((a,b)=>Math.abs(b.mae_increase_mw)-Math.abs(a.mae_increase_mw));
  const max=Math.max(1,...items.map(item=>Math.abs(item.mae_increase_mw)));
  const labels={lag24:"24h lag",lag48:"48h lag",lag168:"168h lag",hour:"Hour",weekday:"Weekday",month:"Month"};
  $("#feature-importance").innerHTML=items.map(item=>'<div class="diagnostic-row"><span>'+esc(labels[item.feature]||item.feature)+'</span><div class="weekday-track"><span style="width:'+(100*Math.abs(item.mae_increase_mw)/max)+'%;'+(item.mae_increase_mw<0?'background:#a85743':'')+'"></span></div><b title="Standard deviation across three shuffles: '+fmt(item.repeat_std_mw)+' MW">'+(item.mae_increase_mw<0?"−":"+")+fmt(Math.abs(item.mae_increase_mw))+' <small>±'+fmt(item.repeat_std_mw)+'</small> MW</b></div>').join("");
  $("#drift-summary").innerHTML='<div><span>KS DISTANCE</span><strong>'+w.drift.ks_statistic.toFixed(3)+'</strong></div><div><span>TEST MEAN SHIFT</span><strong>'+(w.drift.mean_shift_mw>=0?"+":"−")+fmt(Math.abs(w.drift.mean_shift_mw))+' MW</strong></div>';
}
function renderIntervals(){
  const method=$("#interval-method").value, summary=data.intervals[method],end=Date.parse(data.test_end),rows=data.rows.filter(r=>Date.parse(r.time)>=end-47*3600000);
  $("#interval-coverage").textContent=(summary.coverage*100).toFixed(1)+"%";
  $("#interval-width").textContent="observed test coverage · "+fmt(summary.mean_width_mw)+" MW average width";
  const bounds=r=>method==="quantile"?[r.quantile_lower,r.quantile_upper]:(()=>{const radius=method==="global"?r.global_radius:r.hourly_radius;return [r.forecast-radius,r.forecast+radius]})();
  const values=rows.flatMap(r=>[r.actual,...bounds(r)]);
  const min=Math.floor(Math.min(...values)/5000)*5000,max=Math.ceil(Math.max(...values)/5000)*5000;
  const first=Date.parse(rows[0].time),last=Date.parse(rows.at(-1).time),x=i=>52+746*(Date.parse(rows[i].time)-first)/Math.max(1,last-first),y=v=>250-(v-min)/Math.max(max-min,1)*225;
  const points=key=>rows.map((r,i)=>(i&&Date.parse(r.time)-Date.parse(rows[i-1].time)===3600000?"L":"M")+x(i).toFixed(1)+","+y(r[key]).toFixed(1)).join(" ");
  const groups=[];rows.forEach((r,i)=>{if(!i||Date.parse(r.time)-Date.parse(rows[i-1].time)!==3600000)groups.push([]);groups.at(-1).push({r,i})});
  let svg='<svg viewBox="0 0 820 270" role="img" aria-label="Last 48 test hours showing actual, forecast, and empirical prediction interval">';
  for(let i=0;i<=4;i++){let v=min+(max-min)*i/4;svg+='<line class="grid" x1="52" x2="798" y1="'+y(v)+'" y2="'+y(v)+'"/><text x="0" y="'+(y(v)+4)+'">'+Math.round(v/1000)+'k</text>'}
  for(const group of groups){let upper=group.map(({r,i},j)=>(j?"L":"M")+x(i).toFixed(1)+","+y(bounds(r)[1]).toFixed(1)).join(" ");let lower=group.slice().reverse().map(({r,i})=>"L"+x(i).toFixed(1)+","+y(bounds(r)[0]).toFixed(1)).join(" ");svg+='<path class="interval-area" d="'+upper+lower+'Z"/>'}
  svg+='<path class="forecast-line" d="'+points("forecast")+'"/><path class="actual-line" d="'+points("actual")+'"/></svg>';
  $("#interval-chart").innerHTML=svg;
  $("#interval-windows").innerHTML=data.rolling_windows.map(w=>'<tr><td data-label="Test window">'+date(w.test_start,{month:"short",year:"numeric"})+'</td><td data-label="Global">'+(w.intervals.global.coverage*100).toFixed(1)+'%</td><td data-label="Hourly">'+(w.intervals.hourly.coverage*100).toFixed(1)+'%</td><td data-label="Quantile">'+(w.intervals.quantile.coverage*100).toFixed(1)+'%</td></tr>').join("");
  const hourlyGroups=Array.from({length:24},()=>[]);data.rows.forEach(r=>hourlyGroups[new Date(r.time).getUTCHours()].push(r));
  $("#interval-hourly").innerHTML=hourlyGroups.map((group,h)=>{const covered=group.filter(r=>{const [lo,hi]=bounds(r);return r.actual>=lo&&r.actual<=hi}).length;const width=group.length?mean(group.map(r=>{const [lo,hi]=bounds(r);return hi-lo})):0;return '<tr><td data-label="Hour">'+String(h).padStart(2,"0")+':00</td><td data-label="Observations">'+group.length+'</td><td data-label="Coverage">'+(group.length?(100*covered/group.length).toFixed(1)+"%":"—")+'</td><td data-label="Mean width">'+(group.length?fmt(width)+" MW":"—")+'</td></tr>'}).join("");
}
async function refreshExperiments(){
  const list=$("#experiments-list"),status=$("#experiments-status");
  status.textContent="Loading saved experiments…";
  try{
    const response=await privateFetch("/api/experiments");if(!response.ok)throw new Error(response.status===401?"Access token required. Open the token settings above.":"Could not load experiments.");
    const {experiments}=await response.json();
    status.textContent=experiments.length?experiments.length+" saved experiment(s), newest first.":"No saved experiments yet. Run a scenario and save it from the forecast lab.";
    list.innerHTML=experiments.map(e=>'<article class="experiment-item"><div><span class="kicker">'+esc(date(e.created_at,{day:"numeric",month:"short",year:"numeric"}))+'</span><h3>'+esc(e.name)+'</h3><p>Target '+esc(stamp(e.inputs.target_time))+' UTC · '+esc(e.inputs.change_percent)+'% input shift</p><p>Base '+fmt(e.result.baseline.forecast_mw)+' MW · scenario '+fmt(e.result.scenario.forecast_mw)+' MW · difference '+fmt(e.result.difference_mw)+' MW</p><small>Model '+esc(e.model_sha256?e.model_sha256.slice(0,12)+"…":"not recorded for this older experiment")+'</small></div><div class="experiment-actions"><button class="button secondary" data-restore="'+e.id+'">Restore inputs</button><button class="button text" data-delete="'+e.id+'">Delete</button></div></article>').join("");
    list.querySelectorAll("[data-restore]").forEach(b=>b.onclick=()=>{const e=experiments.find(x=>x.id===Number(b.dataset.restore));$("#target").value=e.inputs.target_time.slice(0,16);for(const id of ["lag24","lag48","lag168"])$("#"+id).value=e.inputs[id];$("#shift").value=e.inputs.change_percent;$("#shift-value").textContent=(e.inputs.change_percent>=0?"+":"")+e.inputs.change_percent+"%";$("#scenario-output").hidden=true;$("#scenario-empty").hidden=false;location.hash="forecast"});
    list.querySelectorAll("[data-delete]").forEach(b=>b.onclick=async()=>{if(!confirm("Delete this saved experiment?"))return;try{const res=await privateFetch("/api/experiments/"+b.dataset.delete,{method:"DELETE"});if(!res.ok)throw new Error("Unable to delete experiment.");await refreshExperiments()}catch(error){status.textContent=error.message}});
  }catch(error){status.textContent=error.message;list.textContent=""}
}
function loadExample(){
  const lookup=new Map(data.rows.map(r=>[r.time.slice(0,19),r.actual]));
  for(let i=data.rows.length-1;i>=0;i--){const r=data.rows[i],t=Date.parse(r.time),v=[24,48,168].map(h=>lookup.get(new Date(t-h*3600000).toISOString().slice(0,19)));if(v.every(Number.isFinite)){$("#target").value=r.time.slice(0,16);["lag24","lag48","lag168"].forEach((id,j)=>$("#"+id).value=v[j]);$("#lab-error").textContent="";return}}
  $("#lab-error").textContent="No example with all three lagged values is available.";
}
function init(result){
  data=result;$("#loading").hidden=true;$("#app").hidden=false;navigate();
  const rows=data.rows, last=rows.slice(-168), peak=rows.reduce((a,b)=>a.actual>b.actual?a:b);
  $("#overview-period").textContent=date(data.test_start,{day:"numeric",month:"short",year:"numeric"})+" – "+date(data.test_end,{day:"numeric",month:"short",year:"numeric"});
  $("#overview-mean").innerHTML=fmt(mean(rows.map(r=>r.actual)))+'<small> MW</small>';$("#overview-peak").innerHTML=fmt(peak.actual)+'<small> MW</small>';$("#overview-peak-date").textContent=stamp(peak.time)+" UTC";
  $("#overview-error").innerHTML=fmt(data.model_metrics.mae)+'<small> MW</small>';$("#overview-flags").textContent=fmt(rows.filter(r=>r.flag).length);
  const delta=(1-data.model_metrics.mae/data.weekly_metrics.mae)*100;$("#overview-delta").textContent=Math.abs(delta).toFixed(1)+"%";document.querySelector(".insight-metric span").innerHTML=(delta>=0?"lower":"higher")+" MAE than<br>last week’s baseline";
  lineChart(last,$("#overview-chart"));$("#overview-start").textContent=stamp(last[0].time);$("#overview-end").textContent=stamp(last.at(-1).time);
  $("#end-date").min=data.test_start.slice(0,10);$("#end-date").max=$("#end-date").value=data.test_end.slice(0,10);renderExplorer();renderSignals();renderModels();renderIntervals();loadExample();
  const q=data.quality;$("#quality-grid").innerHTML=[["RAW ROWS",q.raw_rows],["MISSING LOAD",q.missing_load],["DUPLICATES",q.duplicate_timestamps],["MISSING HOURS",q.missing_timestamp_hours],["NEGATIVE VALUES",q.negative_load],["EXCLUDED ROWS",q.excluded_rows_after_alignment]].map(([label,n])=>'<div><span>'+label+'</span><strong>'+fmt(n)+'</strong></div>').join("");
  const m=data.manifest;$("#manifest").innerHTML=[["MODEL",m.model],["TRAINING CUTOFF",date(m.training_cutoff,{day:"numeric",month:"short",year:"numeric"})+" · "+new Date(m.training_cutoff).toISOString().slice(11,16)+" UTC"],["FEATURES",m.features.join(", ")],["SOURCE SHA-256",m.source_sha256],["VERSIONS","Python "+m.python+" · scikit-learn "+m.scikit_learn]].map(([k,v])=>'<div class="manifest-row"><span>'+esc(k)+'</span><b>'+esc(v)+'</b></div>').join("");
}
fetch("/api/backtest").then(r=>{if(!r.ok)throw new Error("The backtest service is unavailable.");return r.json()}).then(init).catch(e=>{$("#loading").hidden=true;$("#error").hidden=false;$("#error").textContent=e.message+" Check that the local server is running and the data file exists."});
fetch("/holdout.json").then(r=>{if(!r.ok)throw new Error();return r.json()}).then(h=>{
  $("#holdout-summary").innerHTML='<div class="holdout-metrics"><div><span>MODEL MAE</span><b>'+fmt(h.model.mae)+' MW</b></div><div><span>WEEKLY MAE</span><b>'+fmt(h.weekly_baseline.mae)+' MW</b></div><div><span>90% BAND COVERAGE</span><b>'+(100*h.quantile_coverage).toFixed(1)+'%</b></div></div>';
  $("#source-gap").textContent=h.model_sha256 ? "same SMARD source" : "source unavailable";
}).catch(()=>{$("#holdout-summary").textContent="External evaluation unavailable.";$("#source-gap").textContent="not available"});

$$("[data-range]").forEach(b=>b.onclick=()=>{range=Number(b.dataset.range);$$("[data-range]").forEach(x=>{x.classList.toggle("selected",x===b);x.setAttribute("aria-pressed",String(x===b))});renderExplorer()});
$$("[data-range]").forEach(b=>b.setAttribute("aria-pressed",String(b.classList.contains("selected"))));
$("#show-week").onchange=renderExplorer;$("#end-date").onchange=e=>{let v=e.target;if(!v.value||v.value<v.min||v.value>v.max)v.value=v.max;renderExplorer()};$("#hour-slider").oninput=showHour;
$("#export-range").onclick=()=>download("currentcast-observations.csv",["time_utc","actual_mw","forecast_mw","previous_day_mw","previous_week_mw","error_mw","flagged"],selected.map(r=>[r.time,r.actual,r.forecast,r.baseline,r.weekly,r.error,r.flag]));
$("#alert-threshold").oninput=()=>{$("#alert-mode").value="custom";alertPage=0;renderAlerts()};$("#alert-mode").onchange=()=>{alertPage=0;renderAlerts()};$("#alerts-prev").onclick=()=>{alertPage--;renderAlerts()};$("#alerts-next").onclick=()=>{alertPage++;renderAlerts()};
$("#export-alerts").onclick=()=>download("currentcast-filtered-errors.csv",["time_utc","actual_mw","forecast_mw","error_mw","validation_flag"],alerts.map(r=>[r.time,r.actual,r.forecast,r.error,r.flag]));
$("#review-cancel").onclick=()=>{$("#review-form").hidden=true};
$("#review-form").onsubmit=async e=>{e.preventDefault();const button=e.submitter;button.disabled=true;try{const response=await privateFetch("/api/reviews",{method:"PUT",headers:{"Content-Type":"application/json"},body:JSON.stringify({target_time:reviewTime,status:$("#review-status").value,note:$("#review-note").value})});if(!response.ok)throw new Error(response.status===401?"Access token required. Set it in Saved experiments.":"Could not save the review.");await refreshReviews();$("#review-delete").hidden=false;$("#review-message").textContent="Review saved locally."}catch(error){$("#review-message").textContent=error.message}finally{button.disabled=false}};
$("#review-delete").onclick=async()=>{if(!confirm("Delete this saved review?"))return;try{const response=await privateFetch("/api/reviews?target_time="+encodeURIComponent(reviewTime),{method:"DELETE"});if(!response.ok)throw new Error("Could not delete the review.");await refreshReviews();$("#review-form").hidden=true}catch(error){$("#review-message").textContent=error.message}};
$("#model-metric").onchange=renderModels;$("#shift").oninput=e=>$("#shift-value").textContent=(e.target.value>=0?"+":"")+e.target.value+"%";$("#example").onclick=()=>{loadExample();$("#scenario-output").hidden=true;$("#scenario-empty").hidden=false};
$("#interval-method").onchange=renderIntervals;$("#refresh-experiments").onclick=refreshExperiments;
$("#diagnostic-window").onchange=renderDiagnostics;
$("#scenario-form").addEventListener("input",()=>{$("#scenario-output").hidden=true;$("#scenario-empty").hidden=false;$("#lab-error").textContent=""});
function scenarioInputs(){return {target_time:$("#target").value+":00Z",lag24:Number($("#lag24").value),lag48:Number($("#lag48").value),lag168:Number($("#lag168").value),change_percent:Number($("#shift").value)}}
$("#scenario-form").onsubmit=async e=>{e.preventDefault();const button=e.submitter;button.disabled=true;$("#lab-error").textContent="";try{const response=await fetch("/api/scenario",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(scenarioInputs())});const result=await response.json();if(!response.ok)throw new Error(typeof result.detail==="string"?result.detail:"Check the input values and target time.");$("#scenario-empty").hidden=true;$("#scenario-output").hidden=false;$("#scenario-base").textContent=fmt(result.baseline.forecast_mw);$("#scenario-adjusted").textContent=fmt(result.scenario.forecast_mw);$("#scenario-difference").textContent=(result.difference_mw>=0?"+":"−")+fmt(Math.abs(result.difference_mw))+" MW";$("#scenario-explanation").textContent=result.assumption;let interval=result.baseline.empirical_interval_90;$("#scenario-interval").textContent=interval?"Empirical 90% validation band for base forecast: "+fmt(interval.lower_mw)+" to "+fmt(interval.upper_mw)+" MW. Future coverage is not guaranteed.":""}catch(error){$("#lab-error").textContent=error.message}finally{button.disabled=false}};
$("#save-experiment").onclick=async e=>{const button=e.currentTarget,name=$("#experiment-name").value.trim(),status=$("#save-status");if(!name){status.textContent="Enter an experiment name.";return}button.disabled=true;try{const response=await privateFetch("/api/experiments",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({...scenarioInputs(),name})});if(!response.ok)throw new Error(response.status===401?"Access token required. Set it in Saved experiments.":"Could not save this experiment.");status.textContent="Saved locally. View it in Saved experiments."}catch(error){status.textContent=error.message}finally{button.disabled=false}};
$("#connect-token").onclick=()=>{const value=$("#access-token").value;if(!value){$("#access-status").textContent="Enter a token first.";return}sessionStorage.setItem("currentcast-token",value);$("#access-token").value="";$("#access-status").textContent="Token saved for this tab.";refreshExperiments()};
$("#clear-token").onclick=()=>{sessionStorage.removeItem("currentcast-token");$("#access-token").value="";$("#access-status").textContent="Token cleared.";refreshExperiments()};
let replay=[];
$("#run-replay").onclick=async e=>{
  const button=e.currentTarget;button.disabled=true;$("#replay-status").textContent="Running model inference…";$("#replay-output").hidden=true;
  try{
    const lookup=new Map(data.rows.map(r=>[Date.parse(r.time),r.actual])),rows=data.rows.slice(-24);
    const requests=rows.map(r=>{const t=Date.parse(r.time);return {target_time:r.time,lag24:lookup.get(t-24*3600000),lag48:lookup.get(t-48*3600000),lag168:lookup.get(t-168*3600000)}});
    if(requests.some(r=>[r.lag24,r.lag48,r.lag168].some(v=>!Number.isFinite(v))))throw new Error("Replay needs 168 hours of complete historical lag values.");
    const response=await fetch("/api/forecast/batch",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({requests})});
    const result=await response.json();if(!response.ok)throw new Error(typeof result.detail==="string"?result.detail:"Replay could not be completed.");
    replay=rows.map((r,i)=>({time:r.time,actual:r.actual,forecast:result.forecasts[i].forecast_mw,error:r.actual-result.forecasts[i].forecast_mw}));
    $("#replay-mae").textContent=fmt(mean(replay.map(r=>Math.abs(r.error))));
    $("#replay-rows").innerHTML=replay.map(r=>'<tr><td data-label="Time (UTC)">'+stamp(r.time)+'</td><td data-label="Actual">'+fmt(r.actual)+' MW</td><td data-label="Forecast">'+fmt(r.forecast)+' MW</td><td data-label="Error">'+(r.error>=0?"+":"−")+fmt(Math.abs(r.error))+' MW</td></tr>').join("");
    $("#replay-output").hidden=false;$("#replay-status").textContent=result.note;
  }catch(error){$("#replay-status").textContent=error.message}finally{button.disabled=false}
};
$("#export-replay").onclick=()=>download("currentcast-24h-replay.csv",["time_utc","actual_mw","forecast_mw","error_mw"],replay.map(r=>[r.time,r.actual,r.forecast,r.error.toFixed(1)]));
