import {useState} from "react"
import "./workspace.css"

type Stage = {label:string; state:string; detail:string; groups:Group[]}
const groups = ["late","unknown","missing","matched","other"] as const
type Group = typeof groups[number]
type Run = Record<Group,string[]> & {
  start:string; end:string; at:string; result:string; prediction:string; stages:Stage[]
}
type Row = {id:string; time:string; available:string|null; ingested:string|null; missing:string[]}
export type Report = {runs:Run[]; trial:Run[]; timeline:Row[]; profile:string; lookback:number}
type Format = (value:string)=>string

function tone(state:string){
  if(["missing","late","failed","absent","RUN_FAILED","LATE_ARRIVAL","NO_TICKET","MATCH_WITHOUT_ALERT"].includes(state))return "danger"
  if(["complete","checked","visible","ok","met","recorded","present","MATCH","ALERT_RECORDED"].includes(state))return "ok"
  return "neutral"
}

function plotRange(runs:Run[],row?:Row){
  const points = runs.flatMap(run=>[run.start,run.end,run.at])
  if(row)points.push(row.time,row.available||row.time,row.ingested||row.time)
  const a=Math.min(...points.map(Date.parse)), b=Math.max(...points.map(Date.parse))
  return {
    ticks:Array.from({length:5},(_,i)=>new Date(a+(b-a)*i/4).toISOString()),
    x:(s:string)=>12+676*(Date.parse(s)-a)/Math.max(1,b-a)
  }
}

function initialStage(run:Run){
  if(run.result==="NO_TICKET")return 6
  if(run.result==="MATCH_WITHOUT_ALERT")return 5
  if(run.stages[3].state!=="ok")return 3
  if(run.missing.length)return 1
  if(run.late.length||run.unknown.length)return 2
  return 4
}

export function Workspace({report:r,time,minutes,estimate,initialRun=0,initialEvent=""}:{
  report:Report;time:Format;minutes:number;estimate:boolean;initialRun?:number;initialEvent?:string
}){
  const [index,select]=useState(initialRun)
  const [trial,setTrial]=useState(false)
  const [stage,pick]=useState<number|null>(null)
  const [focus,point]=useState(initialEvent)
  const [zoom,setZoom]=useState(false)
  const runs=trial?r.trial:r.runs
  const run=runs[index]
  const active=stage??initialStage(run)
  const node=run.stages[active]
  const refs=node.groups.flatMap(key=>run[key])
  const selected=focus||refs[0]||groups.flatMap(k=>run[k])[0]||r.timeline[0]?.id
  const row=r.timeline.find(event=>event.id===selected)
  const group=groups.find(k=>run[k].includes(selected))||"outside window"
  const {ticks,x}=plotRange(zoom?[run]:[...r.runs,...r.trial],row)
  const dayChange=time(ticks[0]).slice(0,6)!==time(ticks[4]).slice(0,6)
  function choose(i:number){select(i);pick(null)}
  const visible=zoom?[run]:runs
  const fmt=(s:string|null)=>s?time(s):"Unknown"
  return <div className="replay">
    <div className="heading">
      <h2>Detection pipeline</h2>
      <div className="switch">
        <button aria-pressed={!trial} onClick={()=>{setTrial(false);pick(null)}}>Baseline · {r.lookback}m</button>
        {!!r.trial.length&&<button aria-pressed={trial} onClick={()=>{setTrial(true);pick(null)}}>Trial · {minutes}m</button>}
      </div>
    </div>
    <div className="replay-context" data-replay-context aria-live="polite">
      <div><span className="replay-caption">Selected run</span><span data-mode>{trial?"Trial":"Baseline"} · {index+1} / {runs.length}</span></div>
      <div><span className="replay-caption">{trial?"Modeled prediction":"Baseline finding"}</span><span className={tone(trial?run.prediction:run.result)}>{(trial?run.prediction:run.result).replaceAll("_"," ")}</span></div>
      <p data-model-boundary>Predicted matches are not recorded alerts. Trial results never establish delivery.</p>
    </div>
    <div className="steps">{run.stages.map((s,i)=>
      <button key={s.label} className={tone(s.state)} aria-pressed={active===i}
        onClick={()=>{pick(i);point("")}}>
        <small>0{i+1}</small>{s.label}<span>{s.state}</span>
      </button>)}</div>
    <section className="inspect" aria-live="polite">
      <small>Run {index+1} / {r.profile} · {node.label}</small>
      <div>{node.detail}</div>
      {refs.slice(0,12).map(id=><button key={id} aria-pressed={row?.id===id} onClick={()=>point(id)}>{id}</button>)}
      {refs.length>12&&<small> + {refs.length-12} more in export</small>}
    </section>
    <div className="heading"><h2>Rule execution timeline</h2>
      <button aria-pressed={zoom} onClick={()=>setZoom(!zoom)}>{zoom?"All windows":"Focus window"}</button>
    </div>
    <div className="legend"><span>▬ Query window</span><span>◆ Executed</span>
      <span>● Event</span><span>□ Receipt</span><span>▲ Searchable</span>
    </div>
    <section className="tracks">
      <div className="chart">
        <div className="track axis"><small>{time(ticks[0]).slice(0,6)}</small>
          <div>{ticks.map((s,i)=><code key={i} title={time(s)}>{dayChange&&<>{time(s).slice(0,6)}<br/></>}{time(s).slice(-8)}</code>)}</div><small>Replay</small></div>
        {visible.map((s,i)=>{
          const n=zoom?index:i, at=x(s.at)
          return <button className="track" key={n} aria-label={"Run "+(n+1)+" "+time(s.at)+" "+s.prediction}
            title={`(${time(s.start)}, ${time(s.end)}] · executed ${time(s.at)}`}
            aria-pressed={index===n} onClick={()=>choose(n)}>
            <code>#{n+1} {time(s.at).slice(-8)}</code>
            <svg viewBox="0 0 700 34" aria-hidden="true">
              <path d="M12 17H688" stroke="#3b4a61"/>
              <rect x={x(s.start)} y="9" width={Math.max(1,x(s.end)-x(s.start))} height="16" rx="4" fill="#277887"/>
              {row&&<line x1={x(row.time)} x2={x(row.time)} y1="1" y2="33" stroke="#ffd089" strokeWidth="2"/>}
              {row?.available&&<line x1={x(row.available)} x2={x(row.available)} y1="1" y2="33" stroke="#8fefcd" strokeWidth="2" strokeDasharray="4"/>}
              <line x1={x(s.end)} x2={at} y1="17" y2="17" stroke="#d6e6ed" strokeDasharray="4"/>
              <path d={`M${at} 7l10 10 -10 10 -10 -10Z`} fill="#a7faf2"/>
            </svg>
            <small className={tone(s.prediction)}>{s.prediction.replaceAll("_"," ")}</small>
          </button>})}
        {row&&<div className="track event"><code>{row.id}</code>
          <svg viewBox="0 0 700 38" aria-hidden="true">
            <path d="M12 19H688" stroke="#384960"/>
            <circle cx={x(row.time)} cy="8" r="7" fill="#ffd089"/>
            {row.ingested&&<rect x={x(row.ingested)-5} y="14" width="10" height="10" stroke="#c1a3ff" strokeWidth="3" fill="none"/>}
            {row.available&&<path d={`M${x(row.available)} 22l9 15h-18Z`} fill="#8fefcd"/>}
          </svg><small>{group}</small></div>}
      </div>
    </section>
    <div className="heading">
      <div className="switch">
        <button aria-label="Previous run" disabled={index===0} onClick={()=>choose(index-1)}>←</button>
        <button aria-label="Next run" disabled={index===runs.length-1} onClick={()=>choose(index+1)}>→</button>
      </div>
      <code>({time(run.start)}, {time(run.end)}] · executed {time(run.at)}</code>
    </div>
    <p>Modeled <em>{run.prediction}</em> · {trial?"Trial excludes alert and ticket outcomes":"Baseline finding: "+run.result}</p>
    {row&&<details open className="eventDetail"><summary>Trace event · {row.id} · {group}</summary>
      <select aria-label="Trace event" value={row.id} onChange={e=>point(e.target.value)}>
        {r.timeline.map(x=><option key={x.id}>{x.id}</option>)}
      </select>
      <p>Event {fmt(row.time)} · Receipt {fmt(row.ingested)} · Searchable {fmt(row.available)}
        {!row.available&&estimate&&row.ingested?" (receipt used as proxy)":""}</p>
      {row.missing.length>0&&<p>Missing fields: {row.missing.join(", ")}</p>}
    </details>}
  </div>
}
