import {readJSON} from "./ruleData"
import type {CaseInput} from "./coverageData"

export type Outcome="missed"|"detected"|"noise"|"quiet"|"unknown"|"unlabeled"
export type Policy={min_samples:number;health_floor:number;drop_points:number;latency_seconds:number;drift_seconds:number;repeat_days:number;test_seconds:number}
export type RecordInput={rule:string;case:CaseInput;expected:"alert"|"quiet"|"unlabeled";alerts_complete:boolean}
export type History={version:1;scope:string;records:RecordInput[];policy:Policy}
export type Distribution={n:number;p50:number|null;p95:number|null}
export type Summary={
  total:number;labeled:number;determined:number;outcomes:Record<Outcome,number>
  miss_base:number;miss_rate:number|null;health:number|null;events:number;invalid:number
  ingest:Distribution;search:Distribution;over:number;recovered:number;tested:number;lost:number
}
export type Period=Summary&{month:string}
export type Pattern={code:string;cases:number;current:number;days:number;first:string;last:string;witnesses:number[]}
export type Tier="P1"|"P2"|"P3"|"clear"
export type Rule={
  alias:string;profile:string;rule:string;priority:Tier;action:string;signals:string[];flags:string[]
  patterns:Pattern[];current:Summary;previous:Summary;witnesses:number[];series:Period[]
}
export type Evidence={
  index:number;alias:string;case_id:string;date:string;month:string;outcome:Outcome;signals:string[]
  runs:number;trial:string;search:Distribution;margin:number|null
}
export type Result={
  month:string;zone:string;profile:string|null;profiles:string[];policy:Policy;series:Period[]
  platforms:Record<string,Summary>;rules:Rule[];evidence:Evidence[];open:number
  priorities:Record<Tier,number>;repeated:number;actions:Record<string,number>;synthetic:boolean
}
export type Labels={actions:Record<string,[string,string]>;flags:Record<string,string>}
export type Session={result:Result;history:History}
export type Work=(job:()=>Promise<void>)=>Promise<void>
export const outcomes:Record<Outcome,string>={
  detected:"Detected",quiet:"Quiet",missed:"Missed",noise:"Unexpected alert",unknown:"Unknown",unlabeled:"Unlabeled"
}
export const months=["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"]
export function offset(month:string,step:number){
  const [y,m]=month.split("-").map(Number)
  const i=y*12+m-1+step
  return Math.floor(i/12)+"-"+String(i%12+1).padStart(2,"0")
}
export function display(value:number|null,unit=""){
  if(value===null)return "—"
  if(value>0&&value<0.001)return "<0.001"+unit
  return Number(value.toFixed(3))+unit
}
export function percent(value:number|null){return display(value,"%")}
export function seconds(value:number|null){return display(value," s")}
export async function request(path:string,body?:unknown){
  const res=await fetch("/trends/"+path,body===undefined?{}:{method:"POST",
    headers:{"Content-Type":"application/json","X-Local-Review":"1"},body:typeof body==="string"?body:JSON.stringify(body)})
  if(!res.ok){
    const error=await res.json()
    throw Error(typeof error.detail==="string"?error.detail:"Check the history and options.")
  }
  return res
}
export async function api<T>(path:string,body?:unknown):Promise<T>{
  return readJSON(await (await request(path,body)).text())
}
