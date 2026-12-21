import {useEffect,useRef,useState,useImperativeHandle,type Ref} from "react"
import {ScopeEditor} from "./ScopeEditor"
import {type Review,type CaseInput,type Cell,type Catalog,type Portfolio,type State,type Summary,type Check,
  states,marks,platforms,short,checks,keyOf,request,saveFile} from "./coverageData"
import "./coverage.css"

const allStates=Object.keys(states) as State[]
const measures=Object.keys(checks) as Check[]
const percent=(n:number,total:number)=>(n*100/total).toFixed(1)+"%"

function Score({s,profile}:{s:Summary;profile:string}){
  return <div className="socScore">
    <div><small>Detection health</small><div className="socValue">{s.health?.toFixed(1)??"—"} <span>/ 100</span></div>
      <p>{s.passed} of {s.required} checks passed</p></div>
    <div><small>All checks passed</small><div className="socValue">{percent(s.states.verified,s.targets)}</div>
      <p>{s.states.verified} of {s.targets} targets</p></div>
    <div className="socDistribution">
      <div className="socLine"><small>{profile?platforms[profile]:"All profiles"}</small>
        <span>{s.mapped} mapped · {s.tested} tested · {s.rules} rules</span></div>
      <div className="socBar" aria-hidden="true">{allStates.map(k=>
        <i className={k} key={k} style={{width:percent(s.states[k],s.targets)}}/>)}</div>
      <div className="socLegend">{allStates.map(k=>
        <span key={k}><i className={k}/>{states[k]} <b>{s.states[k]}</b></span>)}</div>
    </div>
  </div>
}

function Exports({review,ai,tz}:{review:Review;ai:boolean;tz:string}){
  const [lang,language]=useState("en"),[kind,audience]=useState("full")
  const [scope,choose]=useState("")
  const [local,enable]=useState(false),[busy,wait]=useState(false),[message,status]=useState("")
  async function save(format:string){
    wait(true);status("")
    try{
      if(format==="layer"){
        const query=new URLSearchParams({language:lang})
        if(scope)query.set("profile",scope)
        const r=await request("layer?"+query,review.plan)
        saveFile(await r.blob(),"MissedSignal-layer-"+(scope||"all")+"-"+lang+".json")
        status("Navigator layer generated locally.")
        return
      }
      const options={language:lang,audience:kind,zone:tz==="UTC"?"UTC":"HKT",local_ai:ai&&local&&kind!=="technical"}
      const r=await request("report/"+format,{portfolio:review.plan,options})
      const priority=r.headers.get("X-Report-AI")
      saveFile(await r.blob(),"MissedSignal-coverage-"+lang+"-"+kind+"-masked."+format)
      status("Report generated"+(priority==="included"?" · Local AI priority included":
        priority==="off"?"":" · Generated without AI priority ("+priority+")"))
    }catch(e){status(String(e))}
    finally{wait(false)}
  }
  return <div className="socEditor">
    <div className="bar">
      <select aria-label="Coverage report language" value={lang} onChange={e=>language(e.target.value)}>
        <option value="en">English</option><option value="zh-HK">繁體中文（香港）</option></select>
      <select aria-label="Coverage report audience" value={kind} onChange={e=>audience(e.target.value)}>
        <option value="full">Full report</option><option value="executive">Executive summary</option>
        <option value="technical">Technical review</option></select>
      {ai&&kind!=="technical"&&<label><input type="checkbox" checked={local} onChange={e=>enable(e.target.checked)}/> Ask local AI to prioritize a check</label>}
      <button disabled={busy} onClick={()=>save("pdf")} className="primary">Coverage PDF</button>
      <button disabled={busy} onClick={()=>save("html")}>Coverage HTML</button>
      <span role="status">{busy?"Generating…":message}</span>
    </div>
    <p>All {review.result.summary.targets} targets · {tz} · Filters do not change exports. Reports omit case, event and rule IDs.
      Technique IDs, platform names and gaps remain visible. Review before sharing.</p>
    <div className="bar">
      <select value={scope} aria-label="Navigator layer scope" onChange={e=>choose(e.target.value)}>
        <option value="">All profiles</option>
        {Object.keys(review.result.profiles).map(p=><option key={p} value={p}>{platforms[p]}</option>)}
      </select>
      <button disabled={busy} onClick={()=>save("layer")}>Navigator layer JSON</button>
      <small>Layer 4.5 · Local download</small>
    </div>
  </div>
}

type Inspect=(c:CaseInput)=>void
function Inspector({cell,review,catalog,inspect}:{cell:Cell;review:Review;catalog:Catalog;inspect:Inspect}){
  const tech=catalog.techniques[cell.technique]
  return <div className="socInspector" aria-label="Selected target" role="region">
    <div className="socLine"><small>{cell.priority} · {platforms[cell.profile]}</small>
      <span className={cell.state}>{states[cell.state]}</span></div>
    <h2>{tech.name}</h2>
    <code>{cell.technique} · {tech.tactics.map(id=>catalog.tactics[id]).join(" / ")}</code>
    <dl>{measures.map(k=><div key={k}><dt>{checks[k]}</dt><dd className={cell.checks[k]}>{cell.checks[k]}</dd></div>)}</dl>
    <small>{cell.actions.length?"Recommended checks":"Next review"}</small>
    {cell.actions.length?cell.actions.map(a=><p key={a}>{catalog.actions[a]}</p>):
      <p>Retest after changes to the rule, schedule or telemetry.</p>}
    {cell.rules.map(rule=>{
      const input=review.plan.rules[rule.index]
      return <div className="socRule" key={input.id}>
        <div className="socLine"><strong>{input.id}</strong><small>{rule.tests.length} tests</small></div>
        {rule.tests.map((t,i)=><button key={i} onClick={()=>inspect(input.tests[i].case)}
          aria-label={"Replay "+input.id+" "+t.label+" "+(i+1)}>
          <span>{t.label} · {t.outcome}</span><span>Replay ↗</span>
          <code>{t.predictions.join(" · ")}</code>
        </button>)}
      </div>
    })}
  </div>
}

export type CoverageImport=(plan:Portfolio)=>Promise<boolean>
type Props={active:boolean;current?:CaseInput;inspect:Inspect;ai:boolean;tz:string;incoming:Ref<CoverageImport>}
export function Coverage({active,current,inspect,ai,tz,incoming}:Props){
  const [catalog,setCatalog]=useState<Catalog>()
  const [review,show]=useState<Review>()
  const [panel,open]=useState("")
  const [profile,choose]=useState(""),[tactic,group]=useState(""),[state,filter]=useState("")
  const [query,search]=useState(""),[focus,select]=useState("")
  const [error,warn]=useState(""),[busy,lock]=useState(false)
  const [limit,more]=useState(10)
  const started=useRef(false)
  const desk=useRef<HTMLDivElement>(null),detail=useRef<HTMLDivElement>(null)

  function resetFilters(){
    choose("");group("");filter("");search("");more(10)
  }
  async function submit(plan:Portfolio,target=""){
    lock(true);warn("")
    try{
      const result=await (await request("check",plan)).json()
      show({plan,result});resetFilters();select(target)
      return true
    }catch(e){warn(String(e));return false}
    finally{lock(false)}
  }
  async function demo(){
    lock(true);warn("")
    try{
      const meta=await (await request("catalog")).json()
      setCatalog(meta)
      await submit(await (await request("demo")).json())
    }catch(e){warn(String(e))}
    finally{lock(false)}
  }
  useImperativeHandle(incoming,()=>async(plan:Portfolio)=>{
    if(busy)return false
    if(!catalog)setCatalog(await (await request("catalog")).json())
    if(!await submit(plan))return false
    started.current=true;open("")
    return true
  })
  useEffect(()=>{if(active&&!started.current){started.current=true;void demo()}},[active])
  if(!active)return null
  if(!catalog||!review)return <div className="soc">{error?<><p role="alert">{error}</p><button onClick={demo}>Retry</button></>:"Reading local evidence…"}</div>
  const {result}=review
  const allProfiles=Object.keys(result.profiles)
  const profiles=profile?[profile]:allProfiles
  const summary=profile?result.profiles[profile]:result.summary
  const cells=new Map(result.cells.map(c=>[keyOf(c),c]))
  const visible=result.cells.filter(c=>{
    const tech=catalog.techniques[c.technique]
    return (!profile||profile===c.profile)&&(!tactic||tech.tactics.includes(tactic))&&(!state||state===c.state)&&
      (c.technique+" "+tech.name+" "+c.rules.map(r=>review.plan.rules[r.index].id).join(" ")).toLowerCase().includes(query.toLowerCase().trim())
  })
  const keys=new Set(visible.map(keyOf))
  const techniques=[...new Set(visible.map(c=>c.technique))]
  const queue=result.queue.map(i=>result.cells[i]).filter(c=>keys.has(keyOf(c)))
  const selected=visible.find(c=>keyOf(c)===focus)??queue[0]??visible[0]
  function highlight(c:Cell,fromList=false){
    select(keyOf(c))
    if(window.innerWidth<1120)detail.current?.scrollIntoView({block:"start"})
    else if(fromList)desk.current?.scrollIntoView({block:"start"})
  }
  function toggle(name:string){open(panel===name?"":name);warn("")}
  return <div className="soc">
    <div className="socTop">
      <div><small>SOC engineering · {result.synthetic?"Synthetic exercise":"Local portfolio"} · <span>Enterprise ATT&amp;CK® {catalog.version}</span></small>
        <h1>Detection coverage</h1></div>
      <div className="bar">
        <button aria-expanded={panel==="setup"} onClick={()=>toggle("setup")}>Manage scope</button>
        <button aria-expanded={panel==="reports"} onClick={()=>toggle("reports")} className="primary">Export reports</button>
      </div>
    </div>
    {panel==="setup"&&<ScopeEditor catalog={catalog} current={current} busy={busy} review={review} submit={submit} error={warn} reset={demo}/>}
    {panel==="reports"&&<Exports review={review} ai={ai} tz={tz}/>}
    {error&&<p role="alert">{error}</p>}
    <Score s={summary} profile={profile}/>
    <details className="socMethod">
      <summary>How scoring works · {summary.passed} passed / {summary.failed} failed / {summary.unknown} unknown checks</summary>
      <p>Each exact technique and profile has five checks. Health is the percentage passed out of all required checks. Unknowns earn no credit. No score is shown if all evidence is unknown. A target passes only when every mapped rule passes all five checks. Parent IDs receive no automatic credit.</p>
      <p>Scores cover the selected profile. Other filters narrow the matrix and worklist only. These offline results cannot establish production protection or rank vendors.</p>
    </details>
    <div className="socFilters">
      <input type="search" placeholder="Find technique or rule" aria-label="Find technique or rule" value={query} onChange={e=>search(e.target.value)}/>
      <select aria-label="Coverage profile" value={profile} onChange={e=>choose(e.target.value)}>
        <option value="">All {allProfiles.length} profiles</option>{allProfiles.map(p=><option value={p} key={p}>{platforms[p]}</option>)}</select>
      <select aria-label="ATT&CK tactic" value={tactic} onChange={e=>group(e.target.value)}>
        <option value="">All tactics</option>{Object.entries(catalog.tactics).map(([id,name])=><option value={id} key={id}>{name}</option>)}</select>
      <select aria-label="Coverage state" value={state} onChange={e=>filter(e.target.value)}>
        <option value="">All states</option>{allStates.map(k=><option value={k} key={k}>{states[k]}</option>)}</select>
      <button onClick={resetFilters}>Reset filters</button><code aria-live="polite">{visible.length} targets</code>
    </div>
    {selected?<div className="socDesk" ref={desk}>
      <div className="socGrid">
        <div className="socMatrix" tabIndex={0} aria-label="Technique matrix">
          <table style={{minWidth:210+profiles.length*52}}><colgroup><col className="techniqueTitle"/>{profiles.map(p=><col key={p}/>)}</colgroup>
            <thead><tr><th scope="col">Technique</th>{profiles.map(p=><th scope="col" title={platforms[p]} key={p}>
              <button onClick={()=>choose(profile?"":p)} aria-label={"Filter by "+platforms[p]}>{short[p]||platforms[p]}</button>
            </th>)}</tr></thead>
            <tbody>{techniques.map(id=><tr key={id}><th scope="row">{catalog.techniques[id].name}<code>{id}</code></th>
              {profiles.map(p=>{
                const c=cells.get(id+" "+p)
                if(!c)return <td key={p} title="Out of scope" aria-label="Out of scope">/</td>
                const label=id+" "+platforms[p]+" "+states[c.state]
                return <td key={p}><button className={c.state} aria-label={label} title={label}
                  aria-pressed={c===selected} disabled={!keys.has(keyOf(c))} onClick={()=>highlight(c)}>{marks[c.state]}</button></td>
              })}
            </tr>)}</tbody>
          </table>
        </div>
        <div className="socMarks">{allStates.map(k=><button className={k} key={k} aria-pressed={state===k}
          onClick={()=>filter(state===k?"":k)}>{marks[k]} {states[k]}</button>)}<span>/ Out of scope</span></div>
        <p>Choose a cell to inspect the evidence. Header buttons focus one profile. Filters leave the exported scope intact.</p>
      </div>
      <div ref={detail}><Inspector cell={selected} review={review} catalog={catalog} inspect={c=>{
        if(confirm("Replace the investigation editor with this case and replay it? The portfolio stays open in this tab.")){
          inspect(c);window.scrollTo(0,0)
        }
      }}/></div>
    </div>:<p className="socEmpty">No targets match these filters. Try a different profile, tactic or status.</p>}
    <div className="socQueue">
      <div className="socLine"><h2>Engineering worklist</h2><code>{queue.length} to review</code></div>
      <p>Ordered by scope priority, outcome and failed checks. Select a row to review all recommendations.</p>
      {queue.slice(0,limit).map(c=><button key={keyOf(c)} aria-pressed={c===selected} onClick={()=>highlight(c,true)}>
        <span>{c.priority}</span><code>{c.technique}</code><span>{platforms[c.profile]}</span>
        <span className={c.state}>{states[c.state]}</span><span>{catalog.actions[c.actions[0]]}</span>
      </button>)}
      {queue.length>limit&&<button className="more" onClick={()=>more(limit+20)}>Show more checks</button>}
      {queue.length===0&&visible.length>0&&<p>No open actions for the visible targets.</p>}
    </div>
    <details><summary>Enterprise ATT&amp;CK® {catalog.version} · {Object.keys(catalog.techniques).length} techniques and sub-techniques · MITRE license</summary>
      <pre>{catalog.license}</pre></details>
  </div>
}
