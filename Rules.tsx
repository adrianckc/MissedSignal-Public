import {useEffect,useRef,useState} from "react"
import {type CaseInput,type Portfolio} from "./coverageData"
import {type Book,type Review,post,choice,tone,savePackage} from "./ruleData"
import {RuleEditor,RuleDecision,Upload} from "./RuleEditor"
import {Impact,QualityChecks,RuleActivity,RuleDiff,RuleExports} from "./RuleReview"
import "./rules.css"

const tabs=["Impact","Rule diff","Quality checks","Activity log"]
function railClass(state:string){
  return state==="approved"?"pass":state==="rejected"?"fail":state==="review"||state==="draft"?"warn":""
}
type Props={active:boolean;tz:string;ai:boolean;inspect:(c:CaseInput)=>void;transfer:(p:Portfolio)=>Promise<void>}
export function Rules({active,tz,ai,inspect,transfer}:Props){
  const [book,set]=useState<Book>(),[training,store]=useState<Book>()
  const [busy,wait]=useState(false),[error,warn]=useState(""),[notice,status]=useState("")
  const [tab,select]=useState("Impact"),[editor,edit]=useState(""),[reports,show]=useState(false)
  const [tag,pick]=useState("")
  const first=useRef(true)
  const top=useRef<HTMLDivElement>(null)
  async function run(fn:()=>Promise<void>){
    wait(true);warn("");status("")
    try{await fn()}catch(e){warn(String(e))}
    finally{wait(false)}
  }
  function reset(){select("Impact");pick("");edit("");show(false);warn("");status("")}
  function start(data:Book){set(data);reset()}
  function demo(){
    void run(async()=>{
      const data=await post<Book>("demo")
      store(data);start(data)
    })
  }
  useEffect(()=>{if(active&&first.current){first.current=false;demo()}},[active])
  if(!book||!training)return active?<div className="rp">{error?
    <><p role="alert">{error}</p><button onClick={demo}>Retry</button></>:"Checking rule history…"}</div>:null
  const {package:pack,result:r}=book
  const head=r.history[r.history.length-1],q=r.quality
  const current=pack.revisions[r.candidate-1],viewingHead=head.number===r.candidate
  const canDraft=["approved","rejected"].includes(head.state)
  const canRestore=canDraft&&q.state==="superseded"
  const props={book,run,accept:(data:Book)=>{
    start(data)
    status("R"+data.result.candidate+" · "+data.result.quality.state+" in this tab. Save the package to keep this change.")
    window.scrollTo(0,0)
  },cancel:()=>{edit("");warn("")}}
  function open(mode:string){edit(mode);show(false);warn("");status("");window.scrollTo(0,0)}
  function compare(candidate:number,baseline?:number){
    void run(async()=>{
      const result=await post<Review>("review",{package:pack,candidate,baseline})
      set({package:pack,result});show(false)
      if(window.innerWidth<970)top.current?.scrollIntoView({block:"start"})
    })
  }
  function replay(index:number){
    if(!confirm("Replace the investigation editor with this control replay? The rule package stays in this tab."))return
    void run(async()=>{
      const data=await post<CaseInput>("replay",{...choice(book!),index})
      inspect(data);window.scrollTo(0,0)
    })
  }
  const blocked=!q.passed
  const technique=r.techniques.includes(tag)?tag:r.techniques[0]
  function handoff(){
    if(!confirm("Replace the current Coverage portfolio with this approval and all its controls? Save any other portfolio first."))return
    void run(async()=>transfer(await post<Portfolio>("portfolio",{...choice(book!),technique})))
  }
  return <div hidden={!active} className="rp">
    <fieldset disabled={busy} aria-busy={busy}>
      <div className="rpHeader">
        <div><small>Detection-as-Code · {pack.suite.mode==="portable"?"Portable controls":"Local exports"}</small>
          <h1>Rule lifecycle</h1></div>
        {!editor&&<div className="rpTools">
          <Upload title="Open package" accept=".json" run={run} load={async text=>{
            const imported=await post<Book>("open",{text})
            if(confirm("Replace this workspace with the validated package? Save your changes first."))start(imported)
          }}/>
          <button onClick={()=>savePackage(pack)}>Save package</button>
          <button aria-expanded={reports} onClick={()=>{show(!reports);warn("")}}>Rule reports</button>
          <button onClick={()=>open("new")}>Start rule</button>
          {canDraft&&<button className="primary" onClick={()=>open("draft")}>New revision</button>}
        </div>}
      </div>
      {reports&&<RuleExports book={book} ai={ai} tz={tz} run={run}/>}
      {editor?<>
        {["new","draft","restore"].includes(editor)?<RuleEditor {...props} mode={editor} training={training}/>:
          <RuleDecision {...props} action={editor}/>}
        {busy&&<p role="status">Checking package…</p>}
        {error&&<p role="alert">{error}</p>}
      </>:<>
        {busy&&<span className="rpBusy" role="status">Working…</span>}
        {notice&&<p role="status" className="pass">{notice}</p>}
        {error&&<p role="alert">{error}</p>}
        <div className="rpGrid" ref={top}>
          <div className="rpBody">
            <div className="rpHeading">
              <div><small>Sigma · {r.active?"Active approval R"+r.active:"No active approval"}</small>
                <h2>{q.title}</h2></div>
              <div className="rpSelect">
                {r.candidate>1&&<><select value={r.baseline!} aria-label="Rule baseline"
                  onChange={e=>compare(r.candidate,Number(e.target.value))}>
                  {r.history.slice(0,r.candidate-1).map(x=><option value={x.number} key={x.number}>R{x.number}</option>)}
                </select><span>→</span></>}
                <select value={r.candidate} aria-label="Rule candidate" onChange={e=>compare(Number(e.target.value))}>
                  {r.history.map(x=><option value={x.number} key={x.number}>R{x.number} · {x.state}</option>)}
                </select>
              </div>
            </div>
            <div className="rpSummary">
              <button onClick={()=>select("Quality checks")} className="rpScore">
                <b className={tone(q.passed)}>{q.points}<span> / 100</span></b>
                <div><small>Rule quality</small>
                  <div className="rpMeter" aria-hidden="true">{Object.entries(q.checks).map(([k,v])=>
                    <i key={k} className={tone(v)}/>)}</div></div>
              </button>
              <div><small>Replays</small><b>{r.summary.total}</b></div>
              <div><small>Improved</small><b className={r.summary.improved?"pass":""}>{r.summary.improved}</b></div>
              <div><small>Regressed</small><b className={r.summary.regressed?"fail":""}>{r.summary.regressed}</b></div>
            </div>
            <div className="rpGate" aria-live="polite">
              <span className={tone(!blocked)}>{blocked?"× Checks blocked":"✓ Checks passed"}</span>
              <span>{q.against?"Regression gate against R"+q.against:"No previous approval"}</span>
              <span>{current.lookback} min · ≥ {current.threshold} events</span>
            </div>
            <div className="rpTabs">{tabs.map(t=><button key={t} aria-pressed={tab===t} onClick={()=>select(t)}>{t}
              {t==="Rule diff"&&<span> {r.changes.length}</span>}</button>)}</div>
            <div className="rpPanel" key={r.candidate+"-"+r.baseline+"-"+current.sha256+"-"+tab}>
              {tab==="Impact"?<Impact result={r} replay={replay}/>:tab==="Rule diff"?<RuleDiff book={book}/>:
                tab==="Quality checks"?<QualityChecks result={r}/>:<RuleActivity book={book} tz={tz}/>}
            </div>
          </div>
          <div className="rpRail">
            <div className="rpSection"><h2>Version history</h2><code>{r.history.length} / 20</code></div>
            <div className="rpVersions">
              {r.history.slice().reverse().map(item=>{
                const rev=pack.revisions[item.number-1],step=rev.steps[rev.steps.length-1]
                return <button key={item.number} aria-pressed={item.number===r.candidate} onClick={()=>compare(item.number)}
                   aria-label={"View R"+item.number+" "+item.state}>
                  <span className="rpMark">R{item.number}</span>
                  <span className={railClass(item.state)}>{item.state}</span>
                  <code>{item.points}/100</code>
                  <span className="rpReason">{step.note}</span>
                </button>
              })}
            </div>
            <div className="rpActions">
              {viewingHead&&r.next_actions.includes("submit")&&<button className="primary" onClick={()=>open("submit")}>Submit for review</button>}
              {viewingHead&&r.next_actions.includes("approve")&&<button className="primary" disabled={blocked} onClick={()=>open("approve")}>Approve revision</button>}
              {viewingHead&&r.next_actions.includes("reject")&&<button onClick={()=>open("reject")}>Reject revision</button>}
              {viewingHead&&r.next_actions.includes("retire")&&<button onClick={()=>open("retire")}>Retire rule</button>}
              {canRestore&&<button onClick={()=>open("restore")}>Restore R{q.number} as draft</button>}
              {!viewingHead&&<button onClick={()=>compare(head.number)}>Latest revision</button>}
            </div>
            {blocked&&<p className="warn">Approval blocked. See Quality checks for the failed criteria.</p>}
            <div className="rpScope">
              <small>Evidence scope</small>
              <p>{pack.suite.tests.length} labeled cases · {pack.suite.profiles.length} profiles</p>
              {pack.suite.mode==="portable"&&<p>Each case is encoded for every profile. Repeated encodings count as one case.</p>}
              {r.active===r.candidate&&technique&&<>
                <div className="rpTools">
                  <select aria-label="Coverage technique" value={technique} onChange={e=>pick(e.target.value)}>
                    {r.techniques.map(t=><option key={t}>{t}</option>)}</select>
                  <button onClick={handoff}>Open in Coverage</button>
                </div>
                <p>Only use a tag that describes these cases. Delivery remains unverified.</p>
              </>}
              <p>Local simulation only. No SIEM writes. Save the unmasked package before refreshing.</p>
              <button onClick={()=>{if(confirm("Restore the training history? This replaces your workspace."))start(training)}}>Reset to training data</button>
            </div>
          </div>
        </div>
      </>}
    </fieldset>
  </div>
}
