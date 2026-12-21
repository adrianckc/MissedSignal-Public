import {useState, useRef} from "react"
import {createRoot} from "react-dom/client"
import "./style.css"
import {Results,Controls,subtitle} from "./view"
import {Benchmark} from "./Benchmark"
import {Investigations} from "./Investigations"
import {Coverage,type CoverageImport} from "./Coverage"
import {Rules} from "./Rules"
import {Trends} from "./Trends"
import {StageTransfer} from "./StageTransfer"

type Data = Record<string,any>
const pretty = (x:any)=> JSON.stringify(x,null,2)

function Desk({config}:{config:Data}){
  const cases=config.cases, first=Object.keys(cases)[0]
  const [current,choose]=useState(first)
  const [source,edit]=useState(pretty(cases[first]))
  const [report,show]=useState<Data>()
  const [error,warn]=useState("")
  const [note,explain]=useState("")
  const [tz,zone]=useState("UTC")
  const [busy,wait]=useState(false)
  const [area,navigate]=useState("investigate")
  const lab=area==="benchmark",coverage=area==="coverage",rules=area==="rules",trends=area==="trends"
  const seq=useRef(0)
  const importRules=useRef<CoverageImport>(null)
  function change(s:string){
    seq.current++; edit(s); show(undefined); warn(""); explain(""); wait(false)
  }
  async function submit(s:string,ai=false){
    const n=++seq.current
    wait(true);warn("");explain("")
    try{
      const r=await fetch(ai?"/summary":"/analyze",{method:"POST",
        headers:{"Content-Type":"application/json","X-Local-Review":"1"},body:s})
      const out=await r.json()
      if(!r.ok) throw Error(typeof out.detail==="string"?out.detail:"Invalid input")
      if(n===seq.current) ai?explain(out.note):show(out)
    }catch(e){if(n===seq.current) warn(String(e))}
    finally{if(n===seq.current)wait(false)}
  }
  const init=useRef(false)
  const start=(node:HTMLElement|null)=>{if(node&&!init.current){init.current=true;void submit(source)}}
  function load(s:string,label:string){navigate("investigate");choose(label);change(s);void submit(s)}
  function download(data:string,kind:string){
    const link=document.createElement("a")
    link.href=URL.createObjectURL(new Blob([data],{type:"application/json"}))
    link.download=config.name+"-"+kind+".json";link.click()
    setTimeout(()=>URL.revokeObjectURL(link.href),1000)
  }
  function time(s:string){
    return s?new Intl.DateTimeFormat("en-GB",{timeZone:tz,day:"2-digit",month:"short",hour:"2-digit",minute:"2-digit",second:"2-digit",hourCycle:"h23"}).format(new Date(s)):"Unknown"
  }
  let obj
  try{obj=JSON.parse(source)}catch{}
  return <main ref={start}>
   <header><strong><span className="logo">◈</span> {config.name}</strong>
   <a className="demoLink" href="/demo" target="_blank" rel="noopener noreferrer">Interview demo ↗</a>
   <button className={trends?"selected":""} onClick={()=>navigate(trends?"investigate":"trends")}>{trends?"Back to investigation":"Trends"}</button>
   <button className={rules?"selected":""} onClick={()=>navigate(rules?"investigate":"rules")}>{rules?"Back to investigation":"Rules"}</button>
   <button className={coverage?"selected":""} onClick={()=>navigate(coverage?"investigate":"coverage")}>{coverage?"Back to investigation":"Coverage"}</button>
   <button className={lab?"selected":""} onClick={()=>navigate(lab?"investigate":"benchmark")}>{lab?"Back to investigation":"Benchmark lab"}</button>
   <select aria-label="Time zone" value={tz} onChange={e=>zone(e.target.value)}><option>UTC</option><option value="Asia/Hong_Kong">HKT</option></select>
   <small>AI {config.ai?"ON REQUEST":"OFF"}</small></header>
   <div hidden={!lab}><Benchmark active={lab} inspect={(c:Data)=>load(pretty(c),"Replay "+c.case_id)}/></div>
   <Trends active={trends} ai={config.ai} tz={tz} current={report?source:undefined}
     inspect={c=>{load(pretty(c),"Replay "+c.case_id);window.scrollTo(0,0)}}/>
   <Coverage active={coverage} current={report?obj:undefined} ai={config.ai} tz={tz} incoming={importRules}
     inspect={c=>load(pretty(c),"Replay "+c.case_id)}/>
   <Rules active={rules} ai={config.ai} tz={tz} inspect={c=>load(pretty(c),"Replay "+c.case_id)}
     transfer={async plan=>{
       if(!await importRules.current?.(plan))throw Error("Coverage is busy or could not validate this portfolio.")
       navigate("coverage");window.scrollTo(0,0)
     }}/>
   <div hidden={area!=="investigate"}><div className="layout">
    <aside><h4>Synthetic cases</h4>
      {Object.keys(cases).map(k=><button className={current===k?"selected":""} key={k} onClick={()=>load(pretty(cases[k]),k)}>{k}</button>)}
      <h4>Workspace</h4>
      <label>↑ Open case JSON<input type="file" accept=".json" onChange={async e=>{
        const file=e.target.files?.[0];if(file)load(await file.text(),file.name);e.target.value=""
      }}/></label>
      <button onClick={()=>download(source,"case")}>↓ Save case</button>
      <button disabled={!report} onClick={()=>download(pretty(report),"report")}>↓ Export findings</button>
      <p>Save edits before switching cases. JSON and saved history contain unmasked data.</p>
    </aside>
    <article><small>{subtitle}</small><h1>{current.replace(/^\d+ /,"")}</h1>
     <Controls data={obj} update={(v:Data)=>load(pretty(v),"Custom case")}/>
     <details><summary>Case editor · JSON</summary>
       <textarea spellCheck={false} aria-label="Case JSON" value={source} onChange={e=>{choose("Custom case"); change(e.target.value)}}/>
     </details>
     <div className="bar"><button className="primary" disabled={busy} onClick={()=>submit(source)}>Run analysis →</button>
     {busy&&"Working…"}{report&&<code>{report.case_id} / {report.mode}</code>}</div>
     {error&&<p role="alert">{error}</p>}
     {report&&<>
      <Investigations key={report.input_sha256} source={source} report={report} ai={config.ai} tz={tz}
        restore={s=>load(s,"Reopened snapshot")}/>
      <div className="metrics">{Object.entries(report.metrics).map(([k,v])=><section key={k}><small>{k}</small><b>{String(v)}</b></section>)}</div>
      <Results report={report} time={time} data={obj}/>
      <p>{report.reason}</p>
      {config.ai&&<button disabled={busy} onClick={()=>submit(source,true)}>Summarize investigation with local AI</button>}
      {note&&<section><small>Engine counts · AI-selected check when valid · advisory only</small><p>{note}</p></section>}
      <StageTransfer key={report.input_sha256} tool={config.name} raw={source}/>
      <details><summary>Full findings · JSON</summary><pre>{pretty(report)}</pre></details>
     </>}
    </article>
   </div></div>
  </main>
}
fetch("/examples").then(r=>r.json()).then(config=>createRoot(document.getElementById("root")!).render(<Desk config={config}/>))
