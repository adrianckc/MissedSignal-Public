import {useEffect,useState} from "react"
import "./benchmark.css"

type Outcome="TP"|"TN"|"FP"|"FN"|"UNKNOWN"
type Row={id:string;story:string;label:string;baseline:Outcome;candidate:Outcome;
  baseline_runs:string[];candidate_runs:string[]}
type Score=Record<string,number|null>
type Summary={rows:Row[];baseline:Score;candidate:Score;changes:Record<string,number>;failures:string[]}
type Rule={name:string;lookback:number;threshold:number;match:Record<string,string>}
type Trial={lookback:number;threshold:number;exclude_tests:boolean}
const post=(trial:Trial)=>({method:"POST",headers:{"X-Local-Review":"1","Content-Type":"application/json"},body:JSON.stringify(trial)})
type Report={cases:number;evaluations:number;profiles:Record<string,Summary>;
  failures:string[];rules:{baseline:Rule;candidate:Rule};gates:Record<string,number>;corpus_sha256:string}
const pct=(n:number|null)=>n===null?"—":(100*n).toFixed(2)+"%"
const fields=[["accuracy","Accuracy"],["precision","Precision"],["recall","Recall"],["f1","F1"],
  ["fpr","False positive rate"],["fnr","False negative rate"],["coverage","Coverage"]]
const outcomes:Outcome[]=["TP","FP","FN","TN","UNKNOWN"]
const transition=(r:Row)=>r.baseline+" → "+r.candidate

function Version({name,rule,counts}:{name:string;rule:Rule;counts:Score}){
  return <section>
    <small>{name} · {rule.lookback} min</small>
    <h2>{rule.name}</h2>
    <code>≥ {rule.threshold} · {Object.entries(rule.match).map(([k,v])=>k+" = "+v).join(" AND ")}</code>
    <div className="outcomes">{outcomes.map(k=><div key={k}><small>{k}</small>
      <b className={k==="FP"||k==="FN"?"bad":"good"}>{counts[k]}</b></div>)}</div>
  </section>
}

export function Benchmark({active,inspect}:{active:boolean;inspect:(data:Record<string,unknown>)=>void}){
  const [snapshot,show]=useState<Report>()
  const [custom,replace]=useState<{trial:Trial;report:Report}>()
  const [busy,wait]=useState(false)
  const report=custom?.report??snapshot
  const [profile,choose]=useState("generic")
  const [filter,setFilter]=useState("changed")
  const [query,search]=useState("")
  const [error,warn]=useState("")
  const [page,move]=useState(0)
  useEffect(()=>{
    if(!active||report)return
    const controller=new AbortController()
    fetch("/static/benchmark.json",{signal:controller.signal}).then(r=>{
      if(!r.ok)throw Error("Run python benchmark.py --refresh to build the local report.")
      return r.json()
    }).then(show).catch(e=>{if(!controller.signal.aborted)warn(String(e))})
    return ()=>controller.abort()
  },[active,report])
  if(!report)return <article>{error||"Reading the local benchmark…"}</article>
  const summary=report.profiles[profile]
  const rows=summary.rows.filter(r=>
    (filter==="all"||(filter==="changed"&&r.baseline!==r.candidate)||filter===r.candidate||filter===transition(r))&&
    (r.id+" "+r.story).toLowerCase().includes(query.toLowerCase()))
  function apply(key:string){setFilter(key);move(0)}
  const limit=12
  async function compare(form:HTMLFormElement){
    const data=new FormData(form)
    const trial={lookback:Number(data.get("minutes")),threshold:Number(data.get("count")),exclude_tests:data.has("exclude")}
    warn("");wait(true)
    try{
      const response=await fetch("/benchmark/compare",post(trial))
      if(!response.ok)throw Error("Comparison failed. The previous results remain visible.")
      replace({trial,report:await response.json()});apply("changed");search("")
    }catch(e){warn(String(e))}
    finally{wait(false)}
  }
  function download(){
    const link=document.createElement("a")
    link.href=URL.createObjectURL(new Blob([JSON.stringify(report,null,2)],{type:"application/json"}))
    link.download=custom?"trial.json":"benchmark.json"
    link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000)
  }
  async function replay(id:string){
    wait(true)
    try{
      const r=await fetch("/benchmark/case/"+profile+"/"+id,custom?post(custom.trial):undefined)
      if(!r.ok)throw Error("Scenario unavailable")
      inspect(await r.json());window.scrollTo(0,0)
    }catch(e){warn(String(e))}
    finally{wait(false)}
  }
  return <article className="bench">
    <small>Detection regression / synthetic suite</small>
    <div className="bar"><h1>Rule comparison</h1>
      <select aria-label="Benchmark profile" value={profile} onChange={e=>{choose(e.target.value);move(0)}}>
        {Object.keys(report.profiles).map(name=><option key={name}>{name}</option>)}
      </select>
      <button onClick={download} disabled={busy}>Export JSON ↓</button>
      <strong className={report.failures.length?"bad":"good"}>{report.failures.length?"Gates failed":"Gates passed"}</strong>
    </div>
    <p>{report.cases} scenarios · {Object.keys(report.profiles).length} formats · {report.evaluations.toLocaleString("en")} evaluations.
      Counts below use one format. These labels represent a synthetic investigation exercise.</p>
    <details className="experiment"><summary>Try another rule · synthetic data only</summary>
      <form className="bar" key={custom?"trial":"original"} onSubmit={e=>{e.preventDefault();void compare(e.currentTarget)}}>
        <label>Minutes <input type="number" name="minutes" min="1" max="10080" required defaultValue={report.rules.candidate.lookback}/></label>
        <label>Threshold <input type="number" name="count" min="1" max="100" required defaultValue={report.rules.candidate.threshold}/></label>
        <label><input type="checkbox" name="exclude" defaultChecked={report.rules.candidate.match.authorized_test==="no"}/> Exclude authorized tests</label>
        <button className="primary" disabled={busy}>{busy?"Working…":"Run comparison"}</button>
        {custom&&<button type="button" disabled={busy} onClick={()=>{replace(undefined);apply("changed");search("");warn("")}}>Restore snapshot</button>}
      </form>
      <p>Results reflect the last completed run. Trial gates use the same budgets. The committed snapshot stays unchanged.</p>
    </details>
    {error&&<p role="alert">{error}</p>}
    {summary.failures.length>0&&<p role="alert">{summary.failures.join(" · ")}</p>}
    <div className="pair">
      <Version rule={report.rules.baseline} counts={summary.baseline} name="Baseline"/>
      <Version rule={report.rules.candidate} counts={summary.candidate} name="Candidate"/>
    </div>
    <div className="pair breakdown">
      <section><h2>Detection metrics</h2>
        <div className="score"><small>Metric</small><small>Before</small><small>After</small></div>
        {fields.map(([k,label])=><div className="score" key={k}><span>{label}</span>
          <code>{pct(summary.baseline[k])}</code><code>{pct(summary.candidate[k])}</code></div>)}
      </section>
      <section><h2>Changed decisions</h2>
        {Object.entries(summary.changes).map(([key,count])=>
          <button className="delta" key={key} aria-pressed={filter===key} onClick={()=>apply(key)}>
            <span>{key}</span><progress aria-label={key} max={Math.max(...Object.values(summary.changes))} value={count}/>{count}
          </button>)}
        <p>Choose a transition to see the cases. Unknown results are excluded from accuracy and tracked by coverage.</p>
        <details><summary>Quality gate policy</summary>
        {Object.entries(report.gates).map(([k,v])=><div key={k}>{k.replaceAll("_"," ")} · {v}</div>)}
        <p>All profiles must agree on event membership and run predictions. CI also checks the frozen report.</p>
        <code>{report.corpus_sha256}</code></details>
      </section>
    </div>
    <div className="bar">
      <h2>Scenario explorer</h2>
      <select aria-label="Outcome filter" value={filter} onChange={e=>apply(e.target.value)}>
        <option value="all">All cases</option><option value="changed">Changes only</option>
        {outcomes.map(k=><option value={k} key={k}>Candidate {k}</option>)}
        {Object.keys(summary.changes).map(k=><option key={k}>{k}</option>)}
      </select>
      <input aria-label="Search scenarios" placeholder="ID or story" value={query}
        onChange={e=>{search(e.target.value);move(0)}}/>
      <code>{rows.length} cases</code>
    </div>
    <p>Replay opens both rule versions in the investigation view and replaces unsaved edits.</p>
    <div className="scroll"><table><thead><tr><th>ID</th><th>Independent label</th><th>Before</th><th>After</th><th>Inspect</th></tr></thead>
      <tbody>{rows.slice(page*limit,(page+1)*limit).map(r=><tr key={r.id}>
        <td>{r.id}</td><td>{r.story} · {r.label}</td>
        <td>{r.baseline} <code>{r.baseline_runs.join(", ")}</code></td>
        <td>{r.candidate} <code>{r.candidate_runs.join(", ")}</code></td>
        <td><button disabled={busy} onClick={()=>replay(r.id)}>Replay</button></td>
      </tr>)}</tbody></table></div>
    <div className="bar"><button disabled={!page} onClick={()=>move(page-1)}>Previous</button>
      {page+1} / {Math.max(1,Math.ceil(rows.length/limit))}
      <button disabled={(page+1)*limit>=rows.length} onClick={()=>move(page+1)}>Next</button></div>
  </article>
}
