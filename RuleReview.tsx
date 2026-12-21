import {useState} from "react"
import {platforms,saveFile} from "./coverageData"
import {type Book,type Review,type Runner,type Outcome,outcomes,choice,request,tone} from "./ruleData"

function Result({value}:{value:Outcome|null}){
  if(!value)return <>—</>
  return <span title={outcomes[value]} className={value==="UNKNOWN"?"warn":tone(value==="TP"||value==="TN")}>{value}</span>
}

type ImpactProps={result:Review;replay:(index:number)=>void}
export function Impact({result:r,replay}:ImpactProps){
  const [profile,setProfile]=useState("")
  const [filter,setFilter]=useState("all")
  const [query,search]=useState("")
  const [limit,more]=useState(8)
  const rows=r.rows.filter(x=>(!profile||x.profile===profile)&&
    (filter==="all"||x.change===filter||x.outcome===filter||
      (filter==="open"&&["FP","FN","UNKNOWN"].includes(x.outcome)))&&
    x.case_id.toLowerCase().includes(query.toLowerCase().trim()))
  const order=["regressed","improved","changed","initial","unchanged"]
  rows.sort((a,b)=>order.indexOf(a.change)-order.indexOf(b.change))
  const summary=profile?r.profiles[profile]:r.summary
  const counts:Outcome[]=["TP","FN","FP","TN","UNKNOWN"]
  return <>
    <div className="rpSection"><h2>Control replay</h2><select aria-label="Rule replay profile" value={profile}
      onChange={e=>{setProfile(e.target.value);more(8)}}>
      <option value="">All {Object.keys(r.profiles).length} profiles</option>
      {Object.keys(r.profiles).map(p=><option value={p} key={p}>{platforms[p]}</option>)}</select>
    </div>
    <div className="rpOutcomes" aria-label="Replay totals">{counts.map(key=>
      <button key={key} aria-pressed={filter===key} onClick={()=>{setFilter(filter===key?"all":key);more(8)}}>
        <small>{key==="TN"?"Benign cleared":outcomes[key]}</small>
        <span>{summary.before&&<span>{summary.before[key]} → </span>}
          <strong className={summary.after[key]&&["FN","FP","UNKNOWN"].includes(key)?"fail":""}>{summary.after[key]}</strong></span>
      </button>)}</div>
    <div className="rpTools">
      <input type="search" aria-label="Find control" placeholder="Find a case" value={query}
        onChange={e=>{search(e.target.value);more(8)}}/>
      <select aria-label="Rule outcome" value={filter} onChange={e=>{setFilter(e.target.value);more(8)}}>
        <option value="all">All decisions</option><option value="open">Missed, noisy or unknown</option>
        {r.baseline&&<><option value="regressed">Regressed</option><option value="improved">Improved</option>
          <option value="changed">Other changes</option><option value="unchanged">Unchanged</option></>}
        {counts.map(k=><option key={k} value={k}>{k} · {outcomes[k]}</option>)}
      </select>
      <button onClick={()=>{setProfile("");search("");setFilter("all");more(8)}}>Reset</button>
      <code role="status">{rows.length} / {r.rows.length} tests</code>
    </div>
    <div className="rpTable" tabIndex={0} aria-label="Control results">
      <table><thead><tr><th>Case</th><th>Profile</th><th>Expected</th><th>{r.baseline?"R"+r.baseline:"Prior"}</th>
        <th>R{r.candidate}</th><th>Change</th><th>Repeat hits</th><th>Trace</th></tr></thead>
        <tbody>{rows.slice(0,limit).map(row=><tr key={row.index}><td><code>{row.case_id}</code></td>
          <td>{platforms[row.profile]}</td><td>{row.label}</td>
          <td data-rev={r.baseline?"R"+r.baseline:"Prior"}><Result value={row.before}/></td>
          <td data-rev={"R"+r.candidate}><Result value={row.outcome}/></td>
          <td className={row.change}>{row.change}</td>
          <td>{row.prior_repeats!==null?row.prior_repeats+" → ":""}{row.repeats}</td>
          <td><button aria-label={"Trace "+platforms[row.profile]+" "+row.case_id} onClick={()=>replay(row.index)}>Replay ↗</button></td></tr>)}</tbody>
      </table>
    </div>
    {!rows.length&&<p>No matching controls. Check the filters or supply tests for this profile.</p>}
    {rows.length>limit&&<button onClick={()=>more(limit+24)}>Show more tests</button>}
    <p>TP and TN are correct decisions. FN is a miss. FP is a false alarm. Regressions include new repeated event hits.
      The profile changes totals above. Other filters change the table only.</p>
  </>
}

export function RuleDiff({book}:{book:Book}){
  const {result:r,package:pack}=book
  const prior=r.baseline&&pack.revisions[r.baseline-1],current=pack.revisions[r.candidate-1]
  function source(yaml:string,n:number){
    return <div key={n}>
      <div className="rpSection"><h2>R{n} · Sigma YAML</h2><button onClick={()=>{
        if(confirm("Save unmasked Sigma YAML? The package stores the window, threshold and controls separately."))
          saveFile(new Blob([yaml],{type:"application/yaml"}),"missedsignal_r"+String(n).padStart(3,"0")+".yml")
      }}>Save R{n} YAML</button></div>
      <pre tabIndex={0}>{yaml}</pre>
    </div>
  }
  return <>
    <div className="rpSection"><h2>Changed fields</h2><code>{r.changes.length} changes</code></div>
    {r.changes.length?<table className="rpDiff"><thead><tr><th>Field</th><th>R{r.baseline}</th><th>R{r.candidate}</th></tr></thead>
      <tbody>{r.changes.map((c,i)=><tr key={i}><td>{c.path[0]==="text"?"YAML formatting only":c.path.join(" / ")}</td>
        <td><code>{c.before===null?"—":JSON.stringify(c.before)}</code></td>
        <td><code>{c.after===null?"—":JSON.stringify(c.after)}</code></td></tr>)}</tbody></table>:
      <p>{prior?"No changed fields.":"This is the first revision."}</p>}
    <p>Scheduling is stored outside Sigma. R{r.candidate} uses a {current.lookback}-minute window and a threshold of {current.threshold} events.</p>
    <div className="rpSources">{prior&&source(prior.source,r.baseline!)}{source(current.source,r.candidate)}</div>
    <p>R{r.candidate} · SHA-256 of the YAML, schedule and control suite</p><code>{current.sha256}</code>
  </>
}

export function QualityChecks({result:r}:{result:Review}){
  return <>
    <div className="rpSection"><h2>Detection rule quality</h2><strong>{r.quality.points} / 100</strong></div>
    <p>Each check earns 10 points. Approval requires {r.minimum} points and every required check.
      Documentation checks verify presence and recognized values. A passing score does not establish production protection.</p>
    <table className="rpChecks"><thead><tr><th>Criterion</th><th>Policy</th><th>Result</th></tr></thead>
      <tbody>{Object.entries(r.quality.checks).map(([k,v])=><tr key={k}><td>{r.criteria[k]}</td>
        <td>{r.required.includes(k)?"Required":"Metadata"}</td>
        <td className={tone(v)}>{v?"✓ Pass":"× Fail"}</td></tr>)}</tbody></table>
    <p>{r.quality.against?"Regression gate compares against R"+r.quality.against+".":"The first approval has no previous rule to regress against."}
      {" "}Unknown outcomes block approval. Check complete exports, visibility, run status and mappings.</p>
    {r.quality.against!==null&&r.quality.against!==r.baseline&&
      <p>Open the baseline selector above to compare controls against R{r.quality.against} directly.</p>}
  </>
}

export function RuleActivity({book,tz}:{book:Book;tz:string}){
  const date=new Intl.DateTimeFormat("en-GB",{timeZone:tz,day:"2-digit",month:"short",year:"numeric",hour:"2-digit",minute:"2-digit",hourCycle:"h23"})
  return <><div className="rpSection"><h2>Decision history</h2><code>{tz==="UTC"?"UTC":"HKT"}</code></div>
    <p>Names are self-declared. Verify reviewer identity in your Git review process.</p>
    {book.package.revisions.map((rev,i)=><div key={i} className="rpLog">
      <small>R{i+1} · {book.result.history[i].state}{rev.restored_from?" · Restored from R"+rev.restored_from:""}</small>
      {rev.steps.map(step=><div key={step.action}><code>{date.format(new Date(step.at))}</code>
        <div><span>{step.action}</span> · {step.actor}<p>{step.note}</p></div></div>)}
    </div>).reverse()}</>
}

export function RuleExports({book,ai,tz,run}:{book:Book;ai:boolean;tz:string;run:Runner}){
  const [language,lang]=useState("en"),[audience,select]=useState("full")
  const [local,enable]=useState(false),[message,show]=useState("")
  function generate(kind:string){
    void run(async()=>{
      show("")
      const options={language,audience,zone:tz==="UTC"?"UTC":"HKT",local_ai:ai&&local&&audience!=="technical"}
      const res=await request("report/"+kind,{...choice(book),options})
      saveFile(await res.blob(),"MissedSignal-rules-"+language+"-"+audience+"-masked."+kind)
      const flag=res.headers.get("X-Report-AI")
      show("Report generated"+(flag==="off"?"":flag==="included"?" · Local AI priority included":" · Without AI priority ("+flag+")"))
    })
  }
  return <div className="rpExport">
    <div className="rpTools">
      <select aria-label="Rule report language" value={language} onChange={e=>lang(e.target.value)}>
        <option value="en">English</option><option value="zh-HK">繁體中文（香港）</option></select>
      <select aria-label="Rule report audience" value={audience} onChange={e=>select(e.target.value)}>
        <option value="full">Full report</option><option value="executive">Executive summary</option>
        <option value="technical">Technical review</option></select>
      {ai&&audience!=="technical"&&<label><input type="checkbox" checked={local} onChange={e=>enable(e.target.checked)}/> Ask local AI to prioritize a check</label>}
      <button className="primary" onClick={()=>generate("pdf")}>Rule PDF</button>
      <button onClick={()=>generate("html")}>Rule HTML</button>
      <span role="status">{message}</span>
    </div>
    <p>Masked · {tz==="UTC"?"UTC":"HKT"} · All profiles for this comparison. Review the visible settings, versions, times and counts before sharing.</p>
  </div>
}
