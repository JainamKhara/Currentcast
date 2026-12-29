"use strict";
fetch("/api/backtest").then(response=>{if(!response.ok)throw new Error();return response.json()}).then(data=>{
  const vals=[data.model_metrics.mae,data.weekly_metrics.mae,data.baseline_metrics.mae],max=Math.max(...vals);
  ["model","week","day"].forEach((name,i)=>{
    document.querySelector("#metric-"+name).innerHTML=Math.round(vals[i]).toLocaleString("en-US")+' <small>MW MAE</small>';
    document.querySelector("#bar-"+name).style.width=(vals[i]/max*100)+"%";
  });
}).catch(()=>{document.querySelector("#metric-status").textContent="Metrics unavailable. Open the workspace after starting the local server."});
