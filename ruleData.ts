import {saveFile} from "./coverageData"

export type Package = {
  version:1
  suite:{mode:"portable"|"exports";logsource:Record<string,string>;profiles:string[];tests:unknown[]}
  revisions:Revision[]
}
export type Revision = {
  source:string;lookback:number;threshold:number;restored_from:number|null;sha256:string
  steps:{action:string;actor:string;note:string;at:string}[]
}
export type Quality = {
  number:number;title:string;state:string;checks:Record<string,boolean>;passed:boolean;points:number
  against:number|null;failures:string[]
}
export type Outcome = "TP"|"FP"|"TN"|"FN"|"UNKNOWN"
export type Row = {
  index:number;profile:string;label:string;case_id:string;before:Outcome|null;outcome:Outcome;change:string
  approved_outcome:Outcome|null;repeats:number;prior_repeats:number|null;approved_repeats:number|null
  predictions:string[]
}
type Summary = {
  total:number;before:Record<Outcome,number>|null;after:Record<Outcome,number>
  regressed:number;improved:number;changed:number
}
export type Review = {
  active:number|null;rule_id:string;history:Quality[];candidate:number;baseline:number|null;quality:Quality
  minimum:number;required:string[];criteria:Record<string,string>;next_actions:string[]
  techniques:string[]
  changes:{path:string[];before:unknown;after:unknown}[]
  summary:Summary;profiles:Record<string,Summary>;rows:Row[]
}
export type Book = {package:Package;result:Review}
export type Runner = (fn:()=>Promise<void>)=>Promise<void>
export const outcomes:Record<Outcome,string> = {
  TP:"Incident detected",TN:"Benign rejected",FN:"Incident missed",FP:"False positive",UNKNOWN:"Inconclusive"
}
export function tone(pass:boolean){return pass?"pass":"fail"}
export function choice(book:Book){
  return {package:book.package,baseline:book.result.baseline,candidate:book.result.candidate}
}
export function readJSON(text:string){
  return JSON.parse(text,(_,v)=>{
    if(typeof v==="number"&&(!Number.isFinite(v)||(Number.isInteger(v)&&!Number.isSafeInteger(v))))
      throw Error("Use strings for identifiers outside the safe integer range.")
    return v
  })
}
export async function request(path:string,body?:unknown){
  const r=await fetch("/rules/"+path,body===undefined?{}:{method:"POST",
    headers:{"Content-Type":"application/json","X-Local-Review":"1"},body:JSON.stringify(body)})
  if(!r.ok){
    const error=await r.json()
    throw Error(typeof error.detail==="string"?error.detail:"Invalid rule package")
  }
  return r
}
export async function post<T>(path:string,body?:unknown):Promise<T>{
  return readJSON(await (await request(path,body)).text())
}
export function savePackage(pack:Package){
  if(confirm("Save the complete unmasked package? It contains all rule text, test data and review history.")){
    saveFile(new Blob([JSON.stringify(pack,null,2)+"\n"],{type:"application/json"}),
      "MissedSignal-rule-R"+pack.revisions.length+".json")
  }
}
export async function textFile(file:File,max=4000000){
  if(file.size>max)throw Error("File exceeds the input limit.")
  return new TextDecoder("utf-8",{fatal:true}).decode(await file.arrayBuffer())
}
