import {Workspace, type Report} from "./Workspace"
import {useState,useRef} from "react"
import {Diagnostics} from "./Diagnostics"
export const subtitle="v1.1.0 · Cross-SIEM investigation"
const hints:Record<string,string>={
 qradar:"Ariel events · deviceTime is the source clock. Map startTime explicitly if required. endTime is storage only.",
 sentinel:"Log Analytics tables · choose a table for multi-table responses. Use actual execution times including scheduling delays.",
 splunk:"Search JSON, JSONL, json_rows or json_cols · export final results with _time. _indextime is an index clock.",
 elastic:"Search hits · include _source and all pages. ECS event.ingested is a receipt clock.",
 opensearch:"Search hits · export full _source. Check shard failures and result totals.",
 wazuh:"Wazuh alert JSON or indexer hits · verify the timestamp and receipt mappings.",
 sumo:"Search job messages[].map · verify page boundaries and _messagetime.",
 graylog:"Search messages[].message · verify total_results and the timestamp mapping.",
 custom:"Enter the path to the row array and the event time column. Dotted paths are supported."
}
type Data=Record<string,any>
export function Controls({data:d,update}:{data?:Data,update:(v:Data)=>void}){
 if(!d||typeof d!=="object")return null
 return <><div className="bar">
  <select aria-label="SIEM profile" value={d.profile||"generic"} onChange={e=>update({...d,profile:e.target.value,table_name:null,records_path:null,complete:false,estimate:false})}>
    {"generic qradar sentinel splunk elastic opensearch wazuh chronicle arcsight graylog sumo custom".split(" ").map(x=><option key={x}>{x}</option>)}
  </select>
  <label>↑ Replace events<input type="file" accept=".csv,.jsonl,.json" onChange={async e=>{
    const f=e.target.files?.[0];if(f)update({...d,rows:await f.text(),complete:false,estimate:false,runs:[],run_mapping:{},case_id:"IMPORT",source:d.profile||"generic",dependencies:{},scope:null,rule_id:null,related_rules:[]});e.target.value=""
  }}/></label>
  <label>↑ Load runs<input type="file" aria-label="Load executions" accept=".csv,.jsonl,.json" onChange={async e=>{
    const f=e.target.files?.[0];if(f)update({...d,runs:await f.text(),complete:false});e.target.value=""
  }}/></label>
  Primary trial min <input type="number" aria-label="Trial minutes" min="1" value={d.trial??""} onChange={e=>update({...d,trial:Number(e.target.value)||null})}/>
 </div>
 <p>{hints[d.profile]||"CSV, JSON arrays or JSONL. Verify the rule and clocks before interpreting results."}</p>
 {Array.isArray(d.runs)&&!d.runs.length&&<p>Demo runs cleared. Load your execution file with at, end, status and optional alerts, ticket. Or edit runs in the case JSON.</p>}
 <details><summary>Map export columns · edit count rule</summary>
 <form key={JSON.stringify([d.profile,d.mapping,d.match,d.lookback,d.threshold,d.complete,d.estimate,d.records_path,d.table_name,d.run_mapping])}
 onSubmit={e=>{
   e.preventDefault()
   const f=new FormData(e.currentTarget), mapping={...d.mapping}
   for(const k of ["time","ingested","available","id"]){
     const value=String(f.get(k)).trim()
     if(value)mapping[k]=value;else delete mapping[k]
   }
   const change:Data={...d,mapping,records_path:f.get("records_path")||null,table_name:f.get("table_name")||null,
     lookback:Number(f.get("lookback")),threshold:Number(f.get("threshold")),
     complete:f.has("complete"),estimate:f.has("estimate")}
   change.run_mapping=Object.fromEntries(["at","end","status","alerts","ticket"].flatMap(k=>{
     const key=String(f.get("run_"+k)).trim()
     return key?[[k,key]]:[]
   }))
   if(f.has("field"))change.match={[String(f.get("field"))]:String(f.get("value"))}
   update(change)
 }}>
 <p>Blank columns use profile defaults. Nested keys accept dots. Confirm execution times in the JSON editor.</p>
 <div className="fields">
 <label>JSON array path<input name="records_path" defaultValue={d.records_path??""} placeholder="data.items"/></label>
 {d.profile==="sentinel"&&<label>Table name<input name="table_name" defaultValue={d.table_name??""} placeholder="PrimaryResult"/></label>}
 {["time","ingested","available","id"].map(k=><label key={k}>{k} column<input name={k} defaultValue={d.mapping?.[k]??""}/></label>)}
 {!d.sigma&&!d.sigma_yaml&&Object.keys(d.match??{}).length===1&&<>
 <label>Match field<input name="field" required defaultValue={Object.keys(d.match)[0]}/></label>
 <label>Equals<input name="value" required defaultValue={String(Object.values(d.match)[0])}/></label></>}
 <label>Lookback (min)<input type="number" name="lookback" min="1" required defaultValue={d.lookback??5}/></label>
 <label>Threshold<input type="number" name="threshold" min="1" required defaultValue={d.threshold??1}/></label>
 </div>
 <h4>Execution history columns</h4>
 <div className="fields">
 {["at","end","status","alerts","ticket"].map(k=><label key={k}>{k}<input name={"run_"+k} defaultValue={d.run_mapping?.[k]??""} placeholder={k}/></label>)}
 </div>
 <p><input id="complete" name="complete" type="checkbox" defaultChecked={d.complete===true}/> Complete export for all windows</p>
 <p><input id="estimate" name="estimate" type="checkbox" defaultChecked={d.estimate===true}/> Estimate visibility from ingestion or receipt time</p>
 <button>Apply mapping</button></form></details></>
}
export function Results(props:{report:Data,time:(s:string)=>string,data:Data}){
 return <Review key={props.report.input_sha256} {...props}/>
}
function EvidenceTable({timeline,source,time}:{timeline:Data[],source:string,time:(s:string)=>string}){
 const [query,setQuery]=useState("")
 const input=useRef<HTMLInputElement>(null)
 const needle=query.trim().toLowerCase()
 const visible=timeline.filter(x=>!needle||[x.id,...x.missing].some(value=>String(value).toLowerCase().includes(needle)))
 return <>
 <h2>Evidence timeline · {source}</h2>
 <div className="evidence-filter">
   <label htmlFor="evidence-query">Find evidence by reference or missing field</label>
   <input id="evidence-query" data-search-evidence ref={input} type="search" value={query} onChange={e=>setQuery(e.target.value)} placeholder="e.g. EV-01"/>
   <button data-clear-evidence onClick={()=>{setQuery("");input.current?.focus()}}>Clear</button>
   <span role="status">{visible.length} / {timeline.length} events</span>
 </div>
 <p className="evidence-scroll-hint" id="evidence-scroll-hint">Scroll sideways to see every timestamp and missing field.</p>
 <div className="scroll" data-evidence-list role="region" aria-label="Evidence timeline" aria-describedby="evidence-scroll-hint" tabIndex={0}><table><thead><tr><th>Ref</th><th>Event</th><th>Ingest / receipt</th><th>Searchable</th><th>Missing fields</th></tr></thead><tbody>
 {visible.map(x=><tr key={x.id}><td>{x.id}</td><td>{time(x.time)}</td><td>{time(x.ingested)}</td><td>{time(x.available)}</td><td>{x.missing.join(", ")||"—"}</td></tr>)}
 </tbody></table></div>
 {!visible.length&&<p data-evidence-empty>{timeline.length?"No matching events. Clear the search to see all evidence.":"No timeline events supplied."}</p>}
 </>
}
function Review({report,time,data:input}:{report:Data,time:(s:string)=>string,data:Data}){
 const [rule,setRule]=useState(0)
 const [target,setTarget]=useState({run:0,event:"",rev:0})
 function select(i:number){setRule(i);setTarget({run:0,event:"",rev:0})}
 function trace(run:number,event:string){
   setTarget(prev=>({run:run-1,event,rev:prev.rev+1}))
   requestAnimationFrame(()=>document.querySelector(".replay")?.scrollIntoView({block:"start"}))
 }
 const r=rule?report.related_replays[rule-1]:report
 const data=rule?input.related_rules[rule-1]:input
 const audit=r.import_audit
 return <>
 <Diagnostics group={report.diagnostics} index={rule} select={select} time={time} trace={trace}/>
 {audit.warnings.map((w:string)=><p role="alert" key={w}>{w} Coverage forced to unverified.</p>)}
 <details><summary>Import audit · {audit.format} · {audit.rows} rows · {audit.complete?"attested":"unverified"}</summary>
 <section><div>Searchable time supplied: {audit.available} · Receipt time supplied: {audit.ingested}</div>
 <div>Generated IDs: {audit.generated_ids} · Rows missing rule fields: {audit.missing_fields}</div>
 <code>{Object.entries(audit.mapping).map(([k,v])=>k+" → "+v).join(" / ")}</code></section></details>
 <Workspace key={rule+"-"+target.rev} report={r as Report} time={time} minutes={data.trial} estimate={data.estimate}
   initialRun={target.run} initialEvent={target.event}/>
 <h2>Execution windows · {r.lookback} min</h2>
 <div className="scroll"><table><thead><tr><th>Executed</th><th>Baseline</th><th>Evidence</th><th>Trial · {data.trial??"off"} min</th></tr></thead><tbody>
 {r.runs.map((run:Data,i:number)=><tr key={i}><td>{time(run.at)}</td><td><em>{run.result}</em></td>
 <td>{["late","matched","missing","unknown","other"].map(k=>run[k].length?<div key={k}>{k} · {run[k].join(", ")}</div>:null)}</td>
 <td className="good">{r.trial[i]?.result}</td></tr>)}
 </tbody></table></div>
 <h2>Replay comparison</h2>
 <div className="scroll"><table><thead><tr><th>Window</th><th>Predicted matches</th><th>Distinct events</th><th>Repeated event hits</th></tr></thead>
 <tbody>{r.comparison.map((x:Data,i:number)=><tr key={i}><td>{i?"Trial":"Baseline"} · {x.minutes} min</td><td>{x.matches}</td><td>{x.unique_events}</td><td>{x.repeat_event_hits}</td></tr>)}</tbody></table></div>
 <EvidenceTable key={rule} timeline={r.timeline} source={r.source} time={time}/></>
}
