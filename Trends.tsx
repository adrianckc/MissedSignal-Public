import {useEffect,useState} from "react"
import {platforms,saveFile,type CaseInput} from "./coverageData"
import {api,offset,request,type History,type Labels,type Result,type Session,type Work} from "./trendData"
import {TrendChart} from "./TrendChart"
import {TrendHistory} from "./TrendHistory"
import {TrendReview} from "./TrendReview"
import "./trends.css"

type Props={active:boolean;ai:boolean;tz:string;current?:string;inspect:(c:CaseInput)=>void}

function Monthly({data,work,ai}:{data:Session;work:Work;ai:boolean}){
  const [language,choose]=useState("en")
  const [audience,select]=useState("full")
  const [local,opt]=useState(false)
  const [message,notify]=useState("")
  const {history,result:{month,zone,profile}}=data
  function download(kind:string){
    notify("")
    void work(async()=>{
      const options={zone,language,audience,masked:true,local_ai:ai&&local&&audience!=="technical"}
      const res=await request("report/"+kind,{history,month,profile,options})
      const status=res.headers.get("X-Report-AI")
      saveFile(await res.blob(),"MissedSignal-trends-"+month+"-"+(profile||"all")+"-"+language+"-"+audience+"."+kind)
      notify("Masked "+kind.toUpperCase()+" ready · local AI "+(status||"off"))
    })
  }
  return <div className="trPanel">
    <h2>Monthly report · {month} {zone} · {profile?platforms[profile]:"All profiles"}</h2>
    <p>Includes the selected period and profile. Reports use aliases and aggregate measures. Local table filters only change the workspace.</p>
    <div className="trActions">
      <select aria-label="Monthly language" value={language} onChange={e=>choose(e.target.value)}>
        <option value="en">English</option><option value="zh-HK">繁體中文（香港）</option>
      </select>
      <select aria-label="Monthly audience" value={audience} onChange={e=>{select(e.target.value);if(e.target.value==="technical")opt(false)}}>
        <option value="full">Full report</option><option value="executive">Executive summary</option><option value="technical">Engineering detail</option>
      </select>
      {ai&&audience!=="technical"&&<label className="trCheck"><input type="checkbox" checked={local}
        onChange={e=>opt(e.target.checked)}/> Optional local AI · select one check from counts</label>}
      <button className="primary" onClick={()=>download("pdf")}>Monthly PDF</button>
      <button onClick={()=>download("html")}>Monthly HTML</button>
    </div>
    {message&&<p role="status">{message}</p>}
  </div>
}

export function Trends({active,current,tz,ai,inspect}:Props){
  const zone=tz==="UTC"?"UTC":"HKT"
  const [labels,setLabels]=useState<Labels>()
  const [data,show]=useState<Session>()
  const [busy,lock]=useState(false)
  const [error,warn]=useState("")
  const [panel,open]=useState("")
  const [revision,increment]=useState(0)
  const work:Work=async job=>{
    if(busy)return
    warn("");lock(true)
    try{await job()}
    catch(e){warn(e instanceof Error?e.message:"Check the history and local server.")}
    finally{lock(false)}
  }
  async function update(history:History,month?:string,profile?:string|null){
    const result=await api<Result>("review",{history,zone,month,profile})
    show({history:{...history,policy:result.policy},result})
    increment(n=>n+1)
  }
  function refresh(){
    void work(async()=>{
      if(!labels)setLabels(await api<Labels>("catalog"))
      if(data)await update(data.history,data.result.month,data.result.profile)
      else await update(await api<History>("demo"))
    })
  }
  // Serialize changes. A time-zone change during a download is replayed once the request settles.
  useEffect(()=>{
    if(active&&!busy&&!error&&data?.result.zone!==zone)refresh()
  },[active,busy,error,data,zone])
  if(!active&&(!data||!labels))return null
  if(!data||!labels)return <div className="trends">
    {error?<p role="alert">{error} <button onClick={refresh}>Retry review</button></p>:<p role="status">Replaying case history…</p>}
  </div>
  const {result,history}=data
  const {month,profile}=result
  const change=(m?:string,p=profile)=>void work(()=>update(history,m,p))
  const changeProfile=(p:string)=>change(month,p||null)
  const stale=zone!==result.zone
  return <div className="trends" hidden={!active} aria-busy={busy}>
    {error&&<p role="alert">{error} <button onClick={()=>warn("")}>Dismiss</button></p>}
    {stale&&<p role="status">Updating calendar to {zone}… {error&&<button onClick={refresh}>Retry review</button>}</p>}
    <fieldset disabled={busy||stale}>
      <div className="trLineUp trTitle">
        <div><small>{result.synthetic?"Synthetic exercise":"Local history"} · {history.records.length} cases · {result.profiles.length} profiles</small>
          <h1>Detection trends</h1></div>
        <div className="trActions">
          <button aria-expanded={panel==="history"} onClick={()=>open(panel==="history"?"":"history")}>History &amp; policy</button>
          <button className="primary" aria-expanded={panel==="report"} onClick={()=>open(panel==="report"?"":"report")}>Monthly report</button>
        </div>
      </div>
      {active&&panel==="history"&&<TrendHistory key={"sources-"+revision} data={data} current={current} work={work}
        review={(h,keep)=>keep?update(h,month,profile):update(h)}/>}
      {active&&panel==="report"&&<Monthly key={"export-"+revision} ai={ai} data={data} work={work}/>}
      <div className="trLineUp trControls">
        <div className="trActions">
          <div className="trCalendar">
            <button aria-label="Previous month" disabled={month==="1000-01"} onClick={()=>change(offset(month,-1))}>‹</button>
            <input aria-label="Review month" type="month" min="1000-01" max="9999-12" value={month}
              onChange={e=>{if(e.target.validity.valid&&e.target.value&&e.target.value!==month)change(e.target.value)}}/>
            <button aria-label="Next month" disabled={month==="9999-12"} onClick={()=>change(offset(month,1))}>›</button>
          </div>
          <button className="trLink" onClick={()=>change()}>Latest</button>
          <select aria-label="Trends profile" value={profile??""} onChange={e=>changeProfile(e.target.value)}>
            <option value="">All profiles</option>
            {result.profiles.map(p=><option key={p} value={p}>{platforms[p]}</option>)}
          </select>
        </div>
        <code aria-live="polite">{busy?"Working…":result.series[0].month+" — "+month+" · "+result.zone}</code>
      </div>
      <TrendChart result={result} month={change}/>
      <details className="trMethod">
        <summary>How to read these measures</summary>
        <p>Select a chart month to end the six-month review there. The final execution dates each rule case.
          Health credits recorded detections and verified quiet outcomes over all labeled cases, including unresolved ones.
          Miss rate uses only expected alerts with known outcomes. A dash means insufficient evidence.</p>
        <p>Rule warnings use at least {result.policy.min_samples} known outcomes or explicit search samples per month.
          Health below {result.policy.health_floor}% or down {result.policy.drop_points} points triggers review.
          Search P95 is flagged over {result.policy.latency_seconds} s, or if it rises by {result.policy.drift_seconds} s or more to at least 1.5× last month.
          Compare like samples. A changing mix can move the totals. Replay does not verify delivery.</p>
      </details>
      <TrendReview key={"review-"+revision} data={data} labels={labels} inspect={inspect} profile={changeProfile}
        applyDelay={seconds=>void work(()=>update({...history,policy:{...history.policy,test_seconds:seconds}},month,profile))}/>
    </fieldset>
  </div>
}
