import {useState} from "react"
import {platforms,type CaseInput} from "./coverageData"
import {months,outcomes,percent,seconds,type Labels,type Rule,type Session,type Evidence} from "./trendData"

type Props={data:Session;labels:Labels;inspect:(value:CaseInput)=>void;profile:(name:string)=>void;applyDelay:(s:number)=>void}
type Mode="queue"|"patterns"|"delay"|"latency"|"all"

function openEvidence({history}:Session,e:Evidence,inspect:Props["inspect"]){
  if(confirm("Open this case in Investigation? This replaces the current editor. Your Trends review stays in this tab."))
    inspect(history.records[e.index].case)
}

function RuleDetails({rule,pattern,data,labels,inspect}:Props&{rule:Rule;pattern?:string}){
  const [filter,choose]=useState(pattern||"current")
  const [q,search]=useState("")
  const [limit,more]=useState(12)
  const {current,previous}=rule
  const {history,result}=data
  const proof=result.evidence.filter(e=>e.alias===rule.alias)
  const recurring=rule.patterns.find(p=>p.code===filter)
  const examples=recurring?new Set(recurring.witnesses):null
  const visible=proof.filter(e=>(examples?examples.has(e.index):filter==="all"||e.month===result.month)
    &&(e.case_id+" "+outcomes[e.outcome]+" "+e.signals.join(" ")).toLowerCase().includes(q.trim().toLowerCase()))
  function rank(e:Evidence){
    return ["missed","noise","unknown","unlabeled","detected","quiet"].indexOf(e.outcome)
  }
  visible.sort((a,b)=>rank(a)-rank(b)||b.signals.length-a.signals.length||b.date.localeCompare(a.date))
  return <div className="trDetail">
    <div className="trLineUp"><small>{platforms[rule.profile]} · {rule.alias}</small>
      <em className={rule.priority}>{rule.priority==="clear"?"No flags":rule.priority}</em></div>
    <h2>{rule.rule}</h2>
    <div className="trAdvice">
      <strong>{labels.actions[rule.action][0]}</strong>
      <p>{labels.actions[rule.action][1]}</p>
    </div>
    {rule.flags.length>0&&<p>{rule.flags.map(k=>labels.flags[k]).join(" · ")}</p>}
    <dl className="trCompare">
      <div><dt>Previous → current</dt><dd>{rule.series[4].month} → {result.month}</dd></div>
      <div><dt>Detection health</dt><dd>{percent(previous.health)} → {percent(current.health)}</dd></div>
      <div><dt>Search P95</dt><dd>{seconds(previous.search.p95)} → {seconds(current.search.p95)}</dd></div>
      <div><dt>Receipt P95</dt><dd>{seconds(previous.ingest.p95)} → {seconds(current.ingest.p95)}</dd></div>
      {current.tested>0&&<div><dt>Delay test · +{result.policy.test_seconds} s</dt><dd>{current.lost} of {current.tested} lost</dd></div>}
    </dl>
    {rule.flags.includes("configuration")&&<p>Configuration varies. Month-to-month warnings are paused.</p>}
    <details><summary>Six-month rule history</summary>
      <table><thead><tr><th>Month</th><th>Cases</th><th>Health</th><th>Miss rate</th><th>P95</th></tr></thead>
        <tbody>{rule.series.map(p=><tr key={p.month}><td title={p.month}>{months[Number(p.month.slice(-2))-1]}</td>
          <td>{p.total}</td><td>{percent(p.health)}</td><td>{percent(p.miss_rate)}</td><td>{seconds(p.search.p95)}</td></tr>)}</tbody>
      </table>
    </details>
    {rule.patterns.map(p=><button className="trRepeat" key={p.code} onClick={()=>{choose(p.code);search("");more(12)}}>
      {labels.actions[p.code][0]} · {p.cases} cases on {p.days} days →
    </button>)}
    <div className="trLineUp"><h3>Source cases · {visible.length}</h3>
      <select aria-label="Evidence window" value={filter} onChange={e=>{choose(e.target.value);more(12)}}>
        <option value="current">This month</option><option value="all">Six months</option>
        {rule.patterns.map(p=><option key={p.code} value={p.code}>Recurring · {p.code}</option>)}
      </select>
    </div>
    <input aria-label="Find source cases" placeholder="Filter cases, outcomes or signals" value={q} onChange={e=>{search(e.target.value);more(12)}}/>
    {!visible.length&&<p>No matching cases. Try the six-month window.</p>}
    <div className="trEvidence">{visible.slice(0,limit).map(e=>{
      const recorded=history.records[e.index]
      return <details key={e.index}>
        <summary><span className={e.outcome}>{outcomes[e.outcome]}</span> · {e.date} · {e.case_id}</summary>
        <p>Expected {recorded.expected} · {e.runs} run{e.runs===1?"":"s"} · alert history {recorded.alerts_complete?"attested":"unverified"}</p>
        <p>Search P95 {seconds(e.search.p95)} · Trial {e.trial.replaceAll("_"," ").toLowerCase()}</p>
        {e.signals.map(k=><p key={k}>{labels.actions[k][0]} · {labels.actions[k][1]}</p>)}
        {e.margin!==null&&<p>Timing margin {seconds(e.margin)} · {e.margin<result.policy.test_seconds?"Loses all matches":"Keeps a match"} at +{result.policy.test_seconds} s</p>}
        <button onClick={()=>openEvidence(data,e,inspect)}>Replay {e.case_id}</button>
      </details>
    })}</div>
    {visible.length>limit&&<button className="trLink" onClick={()=>more(limit+20)}>Show more cases</button>}
  </div>
}

function DelayTest({data,inspect,applyDelay}:Props){
  const {result}=data
  const policy=result.policy.test_seconds
  const [value,set]=useState(String(policy))
  const [all,show]=useState(false)
  const delay=Number(value)
  const valid=Number.isInteger(delay)&&delay>=1&&delay<=86400
  const rules=new Map(result.rules.map(r=>[r.alias,r]))
  const cases=result.evidence.filter((e):e is Evidence&{margin:number}=>e.month===result.month&&e.margin!==null)
    .sort((a,b)=>a.margin-b.margin)
  const lost=cases.filter(e=>e.margin<delay)
  const rows=all?cases:lost
  return <div className="trDelay">
    <div className="trLineUp">
      <h2>What if events became searchable later?</h2>
      <code>Report setting · +{policy} s</code>
    </div>
    <p>Move every searchable timestamp forward by the same amount. Keep event times, thresholds and all recorded runs fixed.
      Only complete positive cases with matching alert and replay outcomes qualify. The preview leaves observed results unchanged.</p>
    <form className="trActions" onSubmit={e=>{e.preventDefault();if(valid)applyDelay(delay)}}>
      <input aria-label="Preview delay" type="range" min="1" max={Math.max(300,policy)} value={Math.min(Math.max(300,policy),delay)}
        onChange={e=>set(e.target.value)}/>
      <label>Extra delay (s) <input aria-label="Extra delay in seconds" type="number" required min="1" max="86400"
        value={value} onChange={e=>set(e.target.value)}/></label>
      <button className="primary" disabled={!valid||policy===delay}>Apply to review</button>
    </form>
    {!valid?<p role="alert">Enter a whole number from 1 to 86,400 seconds.</p>:!cases.length?
      <p>No eligible detections this month. Check the evidence or the selected profile.</p>:<>
      <div className="trLineUp">
        <h3 aria-live="polite">Extra delay of {delay} s removes all matches in {lost.length} of {cases.length} eligible cases</h3>
        <label className="trCheck"><input checked={all} type="checkbox" onChange={e=>show(e.target.checked)}/> Include retained matches</label>
      </div>
      <p>The margin is the largest extra delay that leaves a match in at least one run. An event visible exactly at execution still qualifies.</p>
      {!!rows.length&&<div className="trScroll">
        <table><thead><tr><th>Profile</th><th>Rule</th><th>Case</th><th>Margin</th><th>Replay at +{delay} s</th><th>Evidence</th></tr></thead>
          <tbody>{rows.map(e=>{
            const r=rules.get(e.alias)!
            return <tr key={e.index}><td>{platforms[r.profile]}</td><td>{r.alias} · {r.rule}</td><td>{e.case_id}</td>
              <td>{seconds(e.margin)}</td>
              <td className={e.margin<delay?"noise":"detected"}>{e.margin<delay?"No matches":"Retained"}</td>
              <td><button className="trLink" aria-label={"Inspect timing "+e.case_id} onClick={()=>openEvidence(data,e,inspect)}>Replay →</button></td>
            </tr>
          })}</tbody>
        </table>
      </div>}
    </>}
  </div>
}

function Latency({data:{result},profile}:Props){
  const list=Object.entries(result.platforms).sort((a,b)=>(b[1].search.p95??-1)-(a[1].search.p95??-1))
  return <>
    <p>Receipt and search delays start at event time. Each in-window row counts once per rule case. Missing clocks are excluded. Select a profile to narrow the review.</p>
    {!list.length?<p>No recent rows.</p>:<div className="trScroll">
      <table><thead><tr><th>SIEM</th><th>Rows</th><th>Receipt n</th><th>Receipt P50 / P95</th>
        <th>Search n</th><th>Search P50 / P95</th><th>Over {result.policy.latency_seconds} s</th><th>Invalid</th></tr></thead>
        <tbody>{list.map(([id,s])=><tr key={id}>
          <td><button className="trLink" onClick={()=>profile(id)}>{platforms[id]}</button></td>
          <td>{s.events}</td><td>{s.ingest.n}</td><td>{seconds(s.ingest.p50)} / {seconds(s.ingest.p95)}</td>
          <td>{s.search.n}</td><td>{seconds(s.search.p50)} / {seconds(s.search.p95)}</td>
          <td className={s.over?"noise":""}>{s.search.n?s.over:"—"}</td><td>{s.invalid}</td>
        </tr>)}</tbody>
      </table>
    </div>}
  </>
}

export function TrendReview(props:Props){
  const {data:{result},labels}=props
  const [mode,select]=useState<Mode>("queue")
  const [chosen,pick]=useState("")
  const [q,find]=useState("")
  const [tier,group]=useState("")
  const tabs:Record<Mode,string>={queue:"Priority queue · "+result.open,patterns:"Recurring · "+result.repeated,
    delay:"Delay test · +"+result.policy.test_seconds+" s",latency:"Latency · "+Object.keys(result.platforms).length,all:"All rules · "+result.rules.length}
  const all=mode==="all"
  const repeat=mode==="patterns"
  const filtered=result.rules.filter(r=>(all||r.priority!=="clear")&&(!tier||r.priority===tier)&&
    [r.rule,r.profile,platforms[r.profile],r.alias,...r.signals.map(s=>labels.actions[s][0]),...r.flags.map(f=>labels.flags[f])]
    .join(" ").toLowerCase().includes(q.trim().toLowerCase()))
  const rows=filtered.flatMap<{rule:Rule;pattern?:Rule["patterns"][number];id:string}>(rule=>repeat?rule.patterns.map(pattern=>({rule,pattern,id:rule.alias+pattern.code})):
    [{rule,pattern:undefined,id:rule.alias}])
  const active=rows.find(row=>row.id===chosen)??rows[0]
  return <div className="trReview">
    <div className="trTabs" role="group" aria-label="Review tables">
      {(Object.keys(tabs) as Mode[]).map(k=><button key={k} aria-pressed={mode===k}
        onClick={()=>{select(k);pick("");group("");find("")}}>{tabs[k]}</button>)}
    </div>
    {mode==="delay"?<DelayTest {...props}/>:mode==="latency"?<Latency {...props}/>:<div className="trSplit">
      <div>
        <div className="trActions">
          <input aria-label="Find trend rules" placeholder="Find rule, SIEM or signal" value={q} onChange={e=>find(e.target.value)}/>
          <select aria-label="Review priority" value={tier} onChange={e=>group(e.target.value)}>
            <option value="">All priorities</option>
            {(["P1","P2","P3"] as const).map(k=><option value={k} key={k}>{k} · {result.priorities[k]}</option>)}
            {all&&<option value="clear">No flags · {result.priorities.clear}</option>}
          </select>
        </div>
        {repeat&&<p>Same rule, profile and signal on ≥{result.policy.repeat_days} days within three months, including this month. Check the evidence before attributing a cause.</p>}
        {rows.length?<div className="trList">
          <div className="trRow trHead"><span>Tier</span><span>Rule / profile</span><span>{repeat?"Signal":"Review lead"}</span>
             <span>{repeat?"Days":"Misses"}</span><span>{repeat?"Cases":"Health"}</span></div>
          {rows.map(({rule:r,id,pattern:p})=><button key={id} className="trRow" aria-pressed={active?.id===id}
            aria-label={"Inspect "+r.rule+(p?" "+p.code:"")} onClick={()=>{
              pick(id)
              if(matchMedia("(max-width:920px)").matches)document.querySelector(".trDetail")?.scrollIntoView({block:"start"})
            }}>
            <em className={r.priority}>{r.priority==="clear"?"—":r.priority}</em>
            <span>{r.rule}<code>{r.alias} / {platforms[r.profile]}</code></span>
            <span>{p?labels.actions[p.code][0]:r.flags.includes("drift")&&r.action==="latency"?labels.flags.drift:labels.actions[r.action][0]}
              <code>{p?p.first+" – "+p.last:r.patterns.length?r.patterns[0].days+" distinct days":r.current.total+" cases"}</code>
            </span>
            <span>{p?p.days:r.current.miss_base?r.current.outcomes.missed:"—"}</span>
            <span>{p?p.cases:percent(r.current.health)}</span>
          </button>)}
        </div>:<p className="trBlank">{result.rules.length?"No matches here. Check all rules or adjust the filters.":"No rules in this or the previous month."}</p>}
        <p>Review order reflects the supplied evidence. P1 comes first. Rules with no current cases are shown for one month after the last observation.</p>
      </div>
      {active&&<RuleDetails {...props} key={active.id} rule={active.rule} pattern={active.pattern?.code}/>}
    </div>}
  </div>
}
