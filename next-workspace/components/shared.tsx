'use client';
export const resultError=(e:unknown)=>e instanceof Error?e.message:'Something went wrong.';
export const month=(t:string)=>new Date(t).toLocaleDateString('en-GB',{month:'short',year:'numeric',timeZone:'UTC'});
export function Heading({title,description}:{title:string;description:string}){return <header className="page-heading"><h1>{title}<span>.</span></h1><p>{description}</p></header>}
export function Metric({label,value,detail}:{label:string;value:string;detail:string}){return <div><span>{label}</span><strong>{value}</strong><small>{detail}</small></div>}
export function Report({message}:{message:string}){return message?<p className="status" role="status">{message}</p>:null}
