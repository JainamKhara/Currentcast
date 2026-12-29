"use strict";
const $ = (selector) => document.querySelector(selector);
const number = (n) => Math.round(n).toLocaleString("en-US");
const date = (t, options = {month:"short", day:"numeric"}) => new Date(t).toLocaleDateString("en-GB", {...options,timeZone:"UTC"});
const time = (t) => new Date(t).toLocaleString("en-GB", {month:"short",day:"2-digit",hour:"2-digit",minute:"2-digit",hour12:false,timeZone:"UTC"});
let data, days = 7, selectedRows = [];

function chart(rows) {
  const svg = $("#chart"), showBaseline = $("#baseline-toggle").checked;
  const values = rows.flatMap(r => showBaseline ? [r.actual,r.forecast,r.weekly] : [r.actual,r.forecast]);
  const lo = Math.floor(Math.min(...values)/5000)*5000, hi = Math.ceil(Math.max(...values)/5000)*5000;
  const min = lo === hi ? lo - 5000 : lo, max = hi;
  const left=58, right=805, top=18, bottom=276;
  const first=Date.parse(rows[0].time), last=Date.parse(rows.at(-1).time);
  const x = i => left+(right-left)*(Date.parse(rows[i].time)-first)/Math.max(last-first,1);
  const y = v => bottom-(v-min)/(max-min)*(bottom-top);
  const line = key => rows.map((r,i) => (i && Date.parse(r.time)-Date.parse(rows[i-1].time)===3600000 ? "L" : "M")+x(i).toFixed(1)+","+y(r[key]).toFixed(1)).join(" ");
  let markup = "";
  for(let i=0;i<=4;i++){
    let v=min+(max-min)*i/4, py=y(v);
    markup += '<line class="grid" x1="'+left+'" x2="'+right+'" y1="'+py+'" y2="'+py+'"/><text x="0" y="'+(py+4)+'">'+Math.round(v/1000)+'k</text>';
  }
  if(showBaseline) markup += '<path class="baseline-line" d="'+line("weekly")+'"/>';
  markup += '<path class="forecast-line" d="'+line("forecast")+'"/><path class="actual-line" d="'+line("actual")+'"/>';
  markup += rows.map((r,i)=>r.flag?'<circle class="flag-marker" cx="'+x(i)+'" cy="'+y(r.actual)+'" r="3.5"/>':"").join("");
  svg.innerHTML = markup;
  svg.setAttribute("aria-label", "Actual and predicted hourly electricity demand from "+time(rows[0].time)+" to "+time(rows.at(-1).time)+" UTC, measured in megawatts. A table of flagged deviations follows.");
}

function render(){
  const end = Date.parse($("#end-date").value+"T23:00:00Z"), start = end - (days*24-1)*3600000;
  const rows = data.rows.filter(r => {const t=new Date(r.time).getTime();return t>=start&&t<=end});
  if (!rows.length) {
    selectedRows=[];$("#avg").textContent="—";$("#peak").textContent="—";$("#flag-count").textContent="—";
    $("#coverage").textContent="No observations in the selected period.";$("#chart").innerHTML="";
    $("#point-detail").textContent="No hour to inspect.";$("#anomaly-rows").innerHTML='<tr><td colspan="5">No observations in this period.</td></tr>';
    return;
  }
  selectedRows=rows;
  $("#avg").textContent=number(rows.reduce((a,b)=>a+b.actual,0)/rows.length);
  $("#peak").textContent=number(Math.max(...rows.map(r=>r.actual)));
  const flags = rows.filter(r=>r.flag);
  $("#flag-count").textContent=flags.length;
  $("#chart-start").textContent=time(rows[0].time);
  $("#chart-end").textContent=time(rows.at(-1).time);
  chart(rows);
  $("#point").max=rows.length-1;
  $("#point").value=rows.length-1;
  showPoint();
  const expected=Math.round((Date.parse(rows.at(-1).time)-Date.parse(rows[0].time))/3600000)+1;
  $("#coverage").textContent=rows.length+" observed hours shown"+(expected>rows.length?"; "+(expected-rows.length)+" missing hours are shown as gaps.":".")+(start<Date.parse(data.test_start)?" The requested range starts before available test data.":"");
  const top = flags.sort((a,b)=>Math.abs(b.error)-Math.abs(a.error)).slice(0,5);
  $("#anomaly-rows").innerHTML = top.length ? top.map(r=>'<tr><td data-label="Time (UTC)">'+time(r.time)+'</td><td data-label="Actual">'+number(r.actual)+' MW</td><td data-label="Forecast">'+number(r.forecast)+' MW</td><td data-label="Deviation">'+(r.error>=0?"+":"−")+number(Math.abs(r.error))+' MW</td><td data-label="Status"><span class="flag">FLAGGED</span></td></tr>').join("") : '<tr><td colspan="5">No deviations exceeded the threshold in this period.</td></tr>';
}

fetch("/api/backtest").then(response=>{
  if(!response.ok) throw new Error("Data file could not be loaded.");
  return response.json();
}).then(result=>{
  data=result;
  $("#end-date").min=data.test_start.slice(0,10);
  $("#end-date").max=$("#end-date").value=data.test_end.slice(0,10);
  $("#period").textContent=date(data.test_start,{day:"numeric",month:"short",year:"numeric"})+" – "+date(data.test_end,{day:"numeric",month:"short",year:"numeric"});
  $("#mae").textContent=number(data.model_metrics.mae);
  $("#model-val").textContent=number(data.model_metrics.mae)+" MW";
  $("#base-val").textContent=number(data.baseline_metrics.mae)+" MW";
  $("#week-val").textContent=number(data.weekly_metrics.mae)+" MW";
  const scale=Math.max(data.model_metrics.mae,data.baseline_metrics.mae,data.weekly_metrics.mae);
  $("#model-bar").style.width=(data.model_metrics.mae/scale*100)+"%";
  $("#base-bar").style.width=(data.baseline_metrics.mae/scale*100)+"%";
  $("#week-bar").style.width=(data.weekly_metrics.mae/scale*100)+"%";
  const delta=(1-data.model_metrics.mae/data.weekly_metrics.mae)*100;
  $("#comparison").textContent=Math.abs(delta).toFixed(1)+"% "+(delta>=0?"lower":"higher")+" mean absolute error than the previous-week baseline across the final test set.";
  $("#threshold-note").textContent="Flagged when absolute error exceeds "+number(data.threshold)+" MW, the validation 95th percentile. Alerts are available only after actual demand is observed; they are not verified incidents.";
  $("#evaluation-rows").innerHTML=data.rolling_windows.map(w=>'<tr><td data-label="Test period">'+date(w.test_start,{day:"numeric",month:"short",year:"numeric"})+' – '+date(w.test_end,{day:"numeric",month:"short",year:"numeric"})+'</td><td data-label="Model MAE">'+number(w.model_metrics.mae)+' MW</td><td data-label="Last week MAE">'+number(w.weekly_metrics.mae)+' MW</td><td data-label="Yesterday MAE">'+number(w.baseline_metrics.mae)+' MW</td></tr>').join("");
  const q=data.quality;
  $("#quality-note").textContent="Input quality: "+number(q.raw_rows)+" rows, "+number(q.missing_load)+" missing loads, "+number(q.duplicate_timestamps)+" duplicate timestamps, "+number(q.negative_load)+" negative values, "+number(q.missing_timestamp_hours)+" missing timestamp hours; "+number(q.excluded_rows_after_alignment)+" hourly rows excluded after lag creation.";
  $("#dashboard").hidden=false;
  render();
}).catch(error=>{console.error(error);$("#load-error").hidden=false;$("#load-error").textContent="Unable to load the backtest. Start the local server and check that static/data.json exists."});
document.querySelectorAll(".range button").forEach(button=>{
  button.setAttribute("aria-pressed",String(button.classList.contains("active")));
  button.addEventListener("click",()=>{
    days=Number(button.dataset.days);
    document.querySelectorAll(".range button").forEach(b=>{b.classList.toggle("active",b===button);b.setAttribute("aria-pressed",String(b===button))});
    render();
  });
});
$("#baseline-toggle").addEventListener("change",render);
function showPoint(){
  const r=selectedRows[Number($("#point").value)];
  if(!r)return;
  $("#point").setAttribute("aria-valuetext",time(r.time)+" UTC");
  $("#point-detail").textContent=time(r.time)+" UTC · actual "+number(r.actual)+" MW · forecast "+number(r.forecast)+" MW · error "+(r.error>=0?"+":"−")+number(Math.abs(r.error))+" MW"+(r.flag?" · flagged":"");
}
$("#point").addEventListener("input",showPoint);
$("#end-date").addEventListener("change",event=>{
  const input=event.target;
  if(!input.value||input.value<input.min||input.value>input.max){input.value=input.max}
  render();
});
$("#download").addEventListener("click",()=>{
  const end=Date.parse($("#end-date").value+"T23:00:00Z"),start=end-(days*24-1)*3600000;
  const rows=data.rows.filter(r=>{const t=Date.parse(r.time);return t>=start&&t<=end});
  const csv=["time_utc,actual_mw,forecast_mw,baseline_mw,error_mw,flagged,weekly_baseline_mw",...rows.map(r=>[r.time,r.actual,r.forecast,r.baseline,r.error,r.flag,r.weekly].join(","))].join("\n");
  const link=document.createElement("a"), url=URL.createObjectURL(new Blob([csv],{type:"text/csv"}));
  link.href=url;link.download="currentcast-backtest.csv";link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
});
