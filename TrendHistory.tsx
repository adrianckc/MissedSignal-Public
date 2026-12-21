import {useState} from "react"
import {snapshotInputs} from "./Investigations"
import {readJSON,textFile} from "./ruleData"
import {saveFile,type CaseInput} from "./coverageData"
import {api,type History,type Policy,type RecordInput,type Session,type Work} from "./trendData"

type Props={
  data:Session;current?:string;work:Work
  review:(value:History,preserve?:boolean)=>Promise<void>
}
const fields:Record<keyof Policy,[string,number,number]>={
  min_samples:["Minimum samples",2,500],health_floor:["Health floor (%)",1,100],drop_points:["Health drop (points)",1,100],
  latency_seconds:["Search budget (s)",1,86400],drift_seconds:["Delay rise (s)",1,86400],repeat_days:["Recurrence days",2,90],
  test_seconds:["Delay test (s)",1,86400]
}

function AddRecord({current,data,review,work}:Props){
  const [snapshots,save]=useState<Awaited<ReturnType<typeof snapshotInputs>>>()
  const [id,pick]=useState(0)
  const [rule,setRule]=useState(0)
  const fresh=data.result.synthetic
  const source=id?snapshots?.find(s=>s.id===id)?.source:current
  let cases:CaseInput[]=[]
  if(source){
    try{
      const {related_rules,...first}=readJSON(source)
      cases=[first,...(related_rules??[])]
    }catch{/* Keep invalid saved inputs out of the review. */}
  }
  const selected=cases[rule]
  return <>
    <h2>Add one rule case</h2>
    <p>Choose a reviewed case and label the intended outcome independently. Saved notes and previous findings stay out of this review.</p>
    <div className="trActions">
      <select aria-label="Investigation source" value={id} onChange={e=>{pick(Number(e.target.value));setRule(0)}}>
        <option value={0}>Current investigation</option>
        {snapshots?.map(s=><option key={s.id} value={s.id}>{s.name} · {s.created}</option>)}
      </select>
      <button onClick={()=>work(async()=>{save(await snapshotInputs());pick(0);setRule(0)})}>List saved snapshots</button>
    </div>
    {snapshots?.length===0&&<p>No snapshots saved in this browser.</p>}
    {selected?<form key={JSON.stringify([id,rule,source?.length,selected.case_id])} onSubmit={e=>{
      e.preventDefault()
      const v=new FormData(e.currentTarget)
      const row:RecordInput={rule:String(v.get("rule")).trim(),expected:v.get("expected") as RecordInput["expected"],
        case:selected,alerts_complete:v.has("alerts")}
      const history={...data.history,scope:String(v.get("scope")).trim(),records:[...(fresh?[]:data.history.records),row]}
      void work(()=>review(history))
    }}>
      <p><code>{selected.case_id}</code> · {selected.profile||"generic"}</p>
      <div className="trInputs">
        {cases.length>1&&<label>Rule in case
          <select aria-label="Rule in case" value={rule} onChange={e=>setRule(Number(e.target.value))}>
            {cases.map((c,i)=><option key={i} value={i}>{c.rule_id}</option>)}
          </select>
        </label>}
        <label>Scope
          <input name="scope" aria-label="History scope" maxLength={100} required readOnly={!fresh||!!selected.scope}
            defaultValue={fresh?(selected.scope??"Local review"):data.history.scope}/>
        </label>
        <label>Stable rule ID
          <input name="rule" aria-label="History rule ID" required maxLength={100} readOnly={!!selected.rule_id}
            defaultValue={selected.rule_id||""} placeholder="Rule ID"/>
        </label>
        <label>Expected outcome
          <select name="expected" aria-label="History expected outcome" defaultValue="unlabeled">
            <option value="unlabeled">Unlabeled</option><option value="alert">Expect alert</option><option value="quiet">Expect quiet</option>
          </select>
        </label>
      </div>
      <label className="trCheck"><input type="checkbox" name="alerts"/> I verified complete alert history for these executions.</label>
      <p>Recorded zeroes need both complete event exports and complete alert history. Unknown results stay separate.</p>
      <button className="primary">{fresh?"Start local history":"Add case"}</button>
    </form>:<p>No valid input selected. Run an investigation or choose a saved snapshot with safe JSON numbers.</p>}
  </>
}

export function TrendHistory(props:Props){
  const {data:{history,result},review,work}=props
  const [index,pick]=useState(0)
  const [editing,toggle]=useState(false)
  const save=()=>{
    if(!confirm("Download the complete, unmasked history including all event data and rule definitions?"))return
    saveFile(new Blob([JSON.stringify(history)+"\n"],{type:"application/json"}),"MissedSignal-history.json")
  }
  return <div className="trPanel">
    <div className="trLineUp">
      <h2>{history.scope} · {history.records.length} rule {history.records.length===1?"case":"cases"}</h2>
      <div className="trActions">
        <label className="trPicker">Open history JSON<input type="file" accept=".json" aria-label="Open history JSON" onChange={e=>{
          const file=e.target.files?.[0];e.target.value=""
          if(!file||(!result.synthetic&&!confirm("Replace the current in-memory review with this history?")))return
          void work(async()=>{const text=await textFile(file);readJSON(text);await review(await api<History>("open",text))})
        }}/></label>
        <button onClick={save}>Save history JSON</button>
        <button onClick={()=>{if(confirm("Replace this review and its policy with the synthetic exercise?"))
          void work(async()=>review(await api<History>("demo")))}}>Reset to exercise</button>
      </div>
    </div>
    <p>Changes stay in this tab until you reload. Downloads include unmasked inputs. Only use approved data. The first local case replaces the exercise.</p>
    <div className="trEditGrid">
      <div><AddRecord {...props}/>
        {!result.synthetic&&history.records.length>1&&<>
          <button className="trLink" onClick={()=>toggle(!editing)}>Remove a case…</button>
          {editing&&<div className="trActions">
            <select aria-label="Case to remove" value={index} onChange={e=>pick(Number(e.target.value))}>
              {history.records.map((r,i)=><option key={i} value={i}>{r.case.profile||"generic"} · {r.rule} · {r.case.case_id}</option>)}
            </select>
            <button onClick={()=>{if(confirm("Remove this rule case from memory? Saved snapshots and files are unchanged."))
              void work(()=>review({...history,records:history.records.filter((_,i)=>i!==index)}))}}>Remove selected</button>
          </div>}
        </>}
      </div>
      <form onSubmit={e=>{
        e.preventDefault()
        const values=new FormData(e.currentTarget)
        const policy={...result.policy}
        for(const k of Object.keys(fields) as (keyof Policy)[])policy[k]=Number(values.get(k))
        void work(()=>review({...history,policy},true))
      }}>
        <h2>Warning thresholds</h2>
        <p>Compare consecutive months per rule. Delay must also rise to at least 1.5× the previous P95. Recurrence counts distinct days in three months.</p>
        <div className="trInputs">
          {(Object.keys(fields) as (keyof Policy)[]).map(k=><label key={k}>{fields[k][0]}
            <input type="number" name={k} min={fields[k][1]} max={fields[k][2]} defaultValue={result.policy[k]} required/>
          </label>)}
        </div>
        <button>Apply thresholds</button>
      </form>
    </div>
  </div>
}
