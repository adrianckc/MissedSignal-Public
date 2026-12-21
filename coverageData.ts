export type CaseInput=Record<string,any>
export type State="verified"|"failed"|"inconclusive"|"untested"|"unmapped"
export type Check="execution"|"telemetry"|"positive"|"negative"|"delivery"
export type Verdict="pass"|"fail"|"unknown"
export type Checks=Record<Check,Verdict>
export type Target={technique:string;priority:string;profiles:string[]}
export type Mapping={id:string;profile:string;technique:string;tests:{label:string;case:CaseInput}[]}
export type Portfolio={version:1;scope:Target[];rules:Mapping[]}
export type Catalog={
  techniques:Record<string,{name:string;tactics:string[]}>
  version:string;tactics:Record<string,string>;profiles:string[];actions:Record<string,string>;license:string
}
export type Cell={
  technique:string;profile:string;priority:string;state:State;checks:Checks;actions:string[]
  rules:{index:number;checks:Checks;tests:{label:string;outcome:string;predictions:string[];findings:string[]}[]}[]
}
export type Summary={
  targets:number;mapped:number;tested:number;rules:number;tests:number;health:number|null
  passed:number;failed:number;unknown:number;required:number;states:Record<State,number>
}
export type Assessment={cells:Cell[];profiles:Record<string,Summary>;summary:Summary;queue:number[];synthetic:boolean}
export type Review={plan:Portfolio;result:Assessment}

export const states:Record<State,string>={verified:"Passed",failed:"Failed",inconclusive:"Inconclusive",untested:"Untested",unmapped:"Unmapped"}
export const marks:Record<State,string>={verified:"✓",failed:"×",inconclusive:"?",untested:"U",unmapped:"–"}
export const checks:Record<Check,string>={execution:"Execution",telemetry:"Telemetry",positive:"Incident detected",negative:"Benign rejected",delivery:"Alert agreement"}
export const platforms:Record<string,string>={qradar:"QRadar",sentinel:"Sentinel",splunk:"Splunk",elastic:"Elastic",opensearch:"OpenSearch",wazuh:"Wazuh",chronicle:"Chronicle",arcsight:"ArcSight",graylog:"Graylog",sumo:"Sumo Logic",generic:"Generic",custom:"Custom"}
export const short:Record<string,string>={opensearch:"OpenS.",chronicle:"Chron.",arcsight:"ArcS.",sumo:"Sumo"}
export function keyOf(c:Cell){return c.technique+" "+c.profile}

export async function request(path:string,body?:unknown){
  const response=await fetch("/coverage/"+path,body!==undefined?{method:"POST",
    headers:{"Content-Type":"application/json","X-Local-Review":"1"},body:JSON.stringify(body)}:{})
  if(!response.ok){
    const detail=(await response.json()).detail
    throw Error(typeof detail==="string"?detail:detail?.[0]?.msg||"Invalid portfolio")
  }
  return response
}

export function saveFile(blob:Blob,name:string){
  const link=document.createElement("a")
  link.href=URL.createObjectURL(blob);link.download=name;link.click()
  setTimeout(()=>URL.revokeObjectURL(link.href),3000)
}
