import {useState} from "react"
import "./investigations.css"

type Data=Record<string,any>
type Snapshot={id:number; name:string; status:string; created:string; notes:string; source:string; report:Data}
type Input=Omit<Snapshot,"id">
const storeName="snapshots"
async function transaction<T>(mode:IDBTransactionMode, run:(s:IDBObjectStore)=>IDBRequest<T>):Promise<T>{
  const db=await new Promise<IDBDatabase>((yes,no)=>{
    const req=indexedDB.open("MissedSignal-local",1)
    req.onupgradeneeded=()=>req.result.createObjectStore(storeName,{keyPath:"id",autoIncrement:true})
    req.onsuccess=()=>yes(req.result)
    req.onerror=()=>no(req.error)
  })
  try{
    return await new Promise<T>((yes,no)=>{
      const tx=db.transaction(storeName,mode)
      const request=run(tx.objectStore(storeName))
      tx.oncomplete=()=>yes(request.result)
      tx.onabort=()=>no(tx.error||new Error("Storage aborted"))
    })
  }finally{db.close()}
}

// Trends only requests the saved inputs on demand. Do not transfer notes or old findings.
export async function snapshotInputs(){
  const items=await transaction<Snapshot[]>("readonly",store=>store.getAll())
  return items.reverse().map(({id,name,created,source})=>({id,name,created,source}))
}

// The engine serializes microseconds. Date alone would merge two runs within a millisecond.
function instant(at:string){
  const tail=at.match(/\.\d{3}(\d{3})/)?.[1]??"000"
  return new Date(at).toISOString().replace("Z",tail+"Z").replace(".000000Z","Z")
}

type Finding={level:string; support:string; refs:string[]; against:string[]; limits:string[]; window:string}
function findings(item:Snapshot){
  const result=new Map<string,Finding>()
  for(const rule of item.report.diagnostics.rules){
    for(const f of rule.findings){
      const key=JSON.stringify([rule.id,instant(f.at),f.code])
      result.set(key,{level:f.level,support:f.support,refs:f.event_ids,against:f.against,limits:f.limits,
        window:"("+instant(f.start)+", "+instant(f.end)+"]"})
    }
  }
  return result
}
function FindingDetail({f}:{f?:Finding}){
  if(!f)return <>—</>
  return <><strong>{f.level}</strong><p>{f.support}</p>
    {f.refs.length>0&&<p>Events · {f.refs.join(", ")}</p>}
    {f.against.length>0&&<p>Counterevidence · {f.against.join(" ")}</p>}
    {f.limits.length>0&&<p>Limits · {f.limits.join(" ")}</p>}
    <code>{f.window}</code></>
}
function TrialDetail({rule}:{rule?:Data}){
  if(!rule)return <>—</>
  const v=rule.validation
  return <>{rule.profile} · {v.minutes?v.minutes+" min · ":""}{v.verdict}
    {v.minutes&&<p>Recovered {v.recovered.length} · Lost {v.lost.length} · Repeated {v.repeated.length}</p>}
    {v.reasons.length>0&&<p>{v.reasons.join(" ")}</p>}</>
}
function Comparison({a,b}:{a:Snapshot;b:Snapshot}){
  const left=findings(a),right=findings(b)
  const changes=[...new Set([...left.keys(),...right.keys()])].filter(k=>JSON.stringify(left.get(k))!==JSON.stringify(right.get(k)))
  const sameScope=a.report.case_id===b.report.case_id&&a.report.diagnostics.scope===b.report.diagnostics.scope
  const rules=(s:Snapshot)=>new Map<string,Data>(s.report.diagnostics.rules.map((r:Data)=>[r.id,r]))
  const first=rules(a),second=rules(b)
  return <section className="comparison">
    <h2>{a.name} → {b.name}</h2>
    <p>{a.status} → {b.status} · {a.report.release} → {b.report.release}</p>
    <p>{a.report.input_sha256===b.report.input_sha256?"Identical input":"Different inputs"} · {changes.length} changed findings</p>
    {!sameScope&&<p className="bad">Different case IDs or scopes. Treat this as a side-by-side review only.</p>}
    <div className="scroll"><table><thead><tr><th>Primary rule</th><th>1 · {a.name}</th><th>2 · {b.name}</th></tr></thead>
      <tbody>{Object.keys(a.report.metrics).map(k=><tr key={k}><td>{k}</td><td>{a.report.metrics[k]}</td><td>{b.report.metrics[k]}</td></tr>)}
        <tr><td>Primary lookback</td><td>{a.report.lookback} min</td><td>{b.report.lookback} min</td></tr>
        <tr><td>Primary threshold</td><td>{a.report.threshold}</td><td>{b.report.threshold}</td></tr>
      </tbody></table></div>
    <div className="scroll"><table><thead><tr><th>Trials by rule</th><th>1 · {a.name}</th><th>2 · {b.name}</th></tr></thead>
      <tbody>{[...new Set([...first.keys(),...second.keys()])].map(id=><tr key={id}>
        <td>{id}</td><td><TrialDetail rule={first.get(id)}/></td><td><TrialDetail rule={second.get(id)}/></td>
      </tr>)}</tbody></table></div>
    <p>Findings are matched by rule ID, execution instant and code. Removal alone does not prove remediation.</p>
    {changes.map(k=>{
      const [id,at,code]=JSON.parse(k)
      return <div className="difference" key={k}><strong>{!left.has(k)?"Added":!right.has(k)?"Removed":"Changed"}</strong> · {id} · {at} · {code}
        <div className="evidencePair"><div>1 · <FindingDetail f={left.get(k)}/></div><div>2 · <FindingDetail f={right.get(k)}/></div></div></div>
    })}
  </section>
}

function History({source,report,restore}:{source:string;report:Data;restore:(s:string)=>void}){
  const [items,show]=useState<Snapshot[]>([])
  const [chosen,choose]=useState<number[]>([])
  const [message,notify]=useState("")
  const [busy,lock]=useState(false)
  const [loaded,ready]=useState(false)
  const [filter,search]=useState("")
  async function work(job?:()=>Promise<unknown>){
    lock(true);notify("")
    try{
      if(job)await job()
      const rows=await transaction<Snapshot[]>("readonly",store=>store.getAll())
      show(rows.reverse());ready(true)
      choose(old=>old.filter(id=>rows.some(r=>r.id===id)))
    }catch(e){notify("Local storage unavailable or full. "+String(e))}
    finally{lock(false)}
  }
  const selected=chosen.map(n=>items.find(i=>i.id===n)).filter((s):s is Snapshot=>!!s)
  const query=filter.trim().toLowerCase()
  const visible=items.filter(s=>chosen.includes(s.id)||
    [s.name,s.status,s.notes,s.report.case_id,s.report.profile,s.created].some(value=>value.toLowerCase().includes(query)))
  return <>
    <p>Optional local history stores unmasked case inputs, results and notes in this browser profile, without application encryption. Only save approved data on a trusted device. Clearing site data deletes the history.</p>
    <form className="bar" onSubmit={e=>{
      e.preventDefault()
      const form=e.currentTarget
      const values=new FormData(form)
      const row:Input={name:String(values.get("name")).trim()||report.case_id,
        created:new Date().toISOString(),notes:String(values.get("notes")),status:String(values.get("status")),source,report}
      void work(async()=>{await transaction("readwrite",store=>store.add(row));form.reset();search("")})
    }}>
      <input aria-label="Snapshot name" name="name" placeholder="Snapshot name" maxLength={100}/>
      <select aria-label="Investigation status" name="status">
        <option>Investigating</option><option>Needs evidence</option><option>Reviewed</option>
      </select>
      <input aria-label="Review notes" name="notes" placeholder="Notes · never exported" maxLength={1000}/>
      <button disabled={busy} className="primary">Save snapshot</button>
      <button disabled={busy} type="button" onClick={()=>work()}>Load history</button>
    </form>
    {message&&<p role="alert">{message}</p>}
    {loaded&&<><p>{items.length} saved · Select two in comparison order. Selected snapshots stay visible when filtering.</p>
      <input aria-label="Filter history" type="search" value={filter} onChange={e=>search(e.target.value)}
        placeholder="Search name, case ID, status, platform, notes or date"/>
      {!visible.length&&<p>{items.length?"No matching snapshots.":"No saved snapshots in this browser."}</p>}</>}
    <div className="snapshots">{visible.map(s=><section key={s.id}>
      <div className="bar">
        <label><input type="checkbox" aria-label={"Compare "+s.name} checked={chosen.includes(s.id)}
          disabled={!chosen.includes(s.id)&&chosen.length===2} onChange={e=>choose(e.target.checked?[...chosen,s.id]:chosen.filter(id=>id!==s.id))}/>
          {chosen.includes(s.id)?" "+(chosen.indexOf(s.id)+1)+" · ":" "}{s.name}</label>
        <code>{s.status} · {s.created}</code>
        <button disabled={busy} onClick={()=>{if(confirm("Replace the current editor with this input and rerun it?"))restore(s.source)}}>Reopen</button>
        <button disabled={busy} onClick={()=>{if(confirm("Permanently remove this local snapshot?"))void work(()=>transaction("readwrite",store=>store.delete(s.id)))}}>Delete</button>
      </div>
      <p>{s.report.case_id} · {s.report.profile} · {s.notes}</p>
    </section>)}</div>
    {selected.length===2&&<Comparison a={selected[0]} b={selected[1]}/>}
  </>
}

function Reports({source,tz,ai}:{source:string;tz:string;ai:boolean}){
  const [lang,language]=useState("en"),[kind,audience]=useState("full")
  const [masked,mask]=useState(true),[local,requestAI]=useState(false)
  const [message,status]=useState(""),[busy,wait]=useState(false)
  async function save(format:string){
    if(!masked&&!confirm("Internal report includes original identifiers and may contain sensitive information. Continue?"))return
    wait(true);status("")
    try{
      const options={language:lang,audience:kind,zone:tz==="UTC"?"UTC":"HKT",masked,local_ai:ai&&local&&kind!=="technical"}
      const reply=await fetch("/reports/"+format,{method:"POST",headers:{"Content-Type":"application/json","X-Local-Review":"1"},
        body:JSON.stringify({case:JSON.parse(source),options})})
      if(!reply.ok){const body=await reply.json();throw Error(typeof body.detail==="string"?body.detail:"Check report settings.")}
      const file=URL.createObjectURL(await reply.blob())
      const link=document.createElement("a");link.href=file
      link.download="MissedSignal-"+lang+"-"+kind+"-"+(masked?"masked":"internal")+"."+format
      link.click();setTimeout(()=>URL.revokeObjectURL(file),3000)
      const aiStatus=reply.headers.get("X-Report-AI")
      const notice=aiStatus==="unavailable"?" · Local AI unavailable. Generated without a priority.":
        aiStatus==="no-selection"?" · No valid AI selection. Generated without a priority.":
        aiStatus==="included"?" · Local AI priority included.":""
      status("Report generated · "+link.download+notice)
    }catch(e){status(String(e))}
    finally{wait(false)}
  }
  return <>
    <div className="bar">
      <select aria-label="Report language" value={lang} onChange={e=>language(e.target.value)}>
        <option value="en">English</option><option value="zh-HK">繁體中文（香港）</option>
      </select>
      <select aria-label="Report audience" value={kind} onChange={e=>audience(e.target.value)}>
        <option value="full">Full report</option><option value="executive">Executive summary</option>
        <option value="technical">Technical + evidence</option>
      </select>
      <label><input type="checkbox" checked={masked} onChange={e=>mask(e.target.checked)}/> Mask identifiers</label>
      {ai&&kind!=="technical"&&<label><input type="checkbox" checked={local} onChange={e=>requestAI(e.target.checked)}/> Ask local AI to prioritize a check</label>}
    </div>
    <p>Time zone: {tz}. {masked?"Aliases replace case, rule and event IDs. Times, profiles, counts and patterns remain.":"Internal use only. Original identifiers may appear."} Review before sharing. Raw logs and notes are excluded. This setting does not mask JSON exports or history.</p>
    <div className="bar">
      <button disabled={busy} className="primary" onClick={()=>save("pdf")}>Download PDF</button>
      <button disabled={busy} onClick={()=>save("html")}>Download HTML</button>
      <span role="status">{busy?"Generating…":message}</span>
    </div>
  </>
}

export function Investigations(props:{source:string;report:Data;restore:(s:string)=>void;tz:string;ai:boolean}){
  const [tab,open]=useState("")
  return <div className="investigations">
    <div className="bar">
      <button aria-expanded={tab==="report"} onClick={()=>open(tab==="report"?"":"report")}>Reports</button>
      <button aria-expanded={tab==="history"} onClick={()=>open(tab==="history"?"":"history")}>Investigation history</button>
    </div>
    {tab==="report"&&<section><Reports {...props}/></section>}
    {tab==="history"&&<section><History {...props}/></section>}
  </div>
}
