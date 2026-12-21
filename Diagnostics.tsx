import {useState} from "react"
import "./diagnostics.css"

type Finding = {
  rank:number; code:string; title:string; component:string; run:number; at:string;
  level:string; support:string; event_ids:string[]; against:string[]; limits:string[]; check:string
}
type Rule = {
  id:string; profile:string; dependencies:Record<string,string>; findings:Finding[];
  validation:{verdict:string; minutes?:number; reasons:string[]; recovered?:string[];
    lost?:string[]; added?:string[]; repeated?:string[]; unresolved?:string[]}
}
type Group = {
  scope:string|null; rules:Rule[];
  shared:{component:string;dependency:string;code:string;start:string;end:string;
    witnesses:{rule:string;run:number}[]}[]
}
type Props={group:Group;index:number;select:(n:number)=>void;time:(v:string)=>string;trace:(n:number,event:string)=>void}
const text=(s:string)=>s.replaceAll("_"," ")
const list=(refs:string[])=>refs.slice(0,10).join(", ")+(refs.length>10?" +"+(refs.length-10):"")

function MapView({group,index,select,time}:Props){
  const links=group.rules.map(rule=>Object.entries(rule.dependencies).map(([k,v])=>k+" / "+v))
  const deps=[...new Set(links.flat())].sort()
  if(!deps.length)return null
  const height=Math.max(deps.length,group.rules.length)*48
  const y=(i:number,n:number)=>height*(i+0.5)/n
  return <>
    <h2>Dependency graph</h2>
    <div className="scroll graph">
      <svg viewBox={`0 0 800 ${height}`} aria-label="Declared dependencies to rules and candidate counts">
        {links.map((keys,i)=>keys.map(k=>{
          const a=y(deps.indexOf(k),deps.length),b=y(i,links.length)
          return <path key={i+k} className={i===index?"lit":""} d={`M282 ${a} C365 ${a},365 ${b},450 ${b}`}/>
        }))}
        {deps.map((d,i)=><g key={d} transform={`translate(8 ${y(i,deps.length)})`}>
          <title>{d}</title><rect width="274" height="34" rx="6" y="-17"/>
          <text x="10" y="5">{d.length>35?d.slice(0,34)+"…":d}</text></g>)}
        {group.rules.map((r,i)=><g key={r.id} transform={`translate(450 ${y(i,links.length)})`}
          role="button" tabIndex={0} aria-label={"Inspect "+r.id} aria-pressed={i===index}
          onClick={()=>select(i)} onKeyDown={e=>{if(["Enter"," "].includes(e.key)){e.preventDefault();select(i)}}}>
          <title>{r.id} · {r.profile}</title><rect width="340" height="34" rx="6" y="-17"/>
          <text x="10" y="5">{r.id.length>20?r.id.slice(0,19)+"…":r.id} · {r.profile.slice(0,11)}</text>
          <text x="327" y="5" textAnchor="end">{r.findings.length} flags</text></g>)}
      </svg>
    </div>
    {group.shared.length===0?<p>No shared candidate with overlapping query windows.</p>:
      <div className="patterns">{group.shared.map((s,i)=><section key={i}>
      <small>Shared candidate · {text(s.code)}</small>
      <div>{s.component} / {s.dependency} · ({time(s.start)}, {time(s.end)}]</div>
      {s.witnesses.map(w=><button key={w.rule} onClick={()=>select(group.rules.findIndex(r=>r.id===w.rule))}>{w.rule} · run {w.run}</button>)}
      <p>Shared timing and dependency warrant review. They do not establish a common outage.</p>
    </section>)}</div>}
  </>
}

function Evidence({rule,time,trace}:{rule:Rule;time:Props["time"];trace:Props["trace"]}){
  const [which,pick]=useState(0)
  const f=rule.findings[which], v=rule.validation
  return <>
    <h2>Ranked findings · {rule.id}</h2>
    {f?<div className="causes">
      <div className="ranks">{rule.findings.map((item,i)=>
        <button aria-pressed={i===which} key={i} onClick={()=>pick(i)}>
          <small>#{item.rank} · run {item.run} · {item.level}</small><br/>{item.title}
        </button>)}</div>
      <section aria-live="polite">
        <small>{rule.dependencies[f.component]||f.component} · {time(f.at)}</small>
        <div>{f.support}</div>
        {f.event_ids.length>0&&<code>{list(f.event_ids)}</code>}
        {f.against.map(s=><p key={s} className="bad">Counterevidence · {s}</p>)}
        {f.limits.map(s=><p key={s}>Limit · {s}</p>)}
        <p className="good">Next check · {f.check}</p>
        <button onClick={()=>trace(f.run,f.event_ids[0]??"")}>Trace run {f.run} ↓</button>
      </section>
    </div>:<p>No candidate identified from supplied evidence. This does not verify end-to-end health.</p>}
    <h2>Remediation replay {v.minutes?"· "+v.minutes+" min":""}</h2>
    <section className="validation"><em>{text(v.verdict)}</em>
      {Object.entries({Recovered:v.recovered,Added:v.added,Lost:v.lost,Repeated:v.repeated,Unresolved:v.unresolved}).map(([k,ids])=>
        ids?.length?<div key={k}>{k} · {list(ids)}</div>:null)}
      {v.reasons.map(s=><p key={s}>{s}</p>)}
      <p>Offline window comparison only. Verify alert delivery and false positives separately.</p>
    </section>
  </>
}

export function Diagnostics(props:Props){
  const {group,index,select}=props
  const rule=group.rules[index]
  return <div className="diagnostics">
    {group.rules.length>1&&<>
      <h2>Compare rules · {group.scope}</h2>
      <p>Top metrics and trial controls refer to the primary rule. Investigation panels follow the selected rule.</p>
      <div className="ruleList">{group.rules.map((x,i)=><button aria-pressed={index===i} key={i} onClick={()=>select(i)}>
        {x.id} · {x.profile}{!i?" · primary":""}
      </button>)}</div>
    </>}
    <MapView {...props}/>
    <Evidence key={rule.id} rule={rule} time={props.time} trace={props.trace}/>
  </div>
}
