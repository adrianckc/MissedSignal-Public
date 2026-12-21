import {useState} from "react"
import {type Catalog,type CaseInput,type Portfolio,type Review,platforms,saveFile} from "./coverageData"

type Props={catalog:Catalog;current?:CaseInput;review:Review;busy:boolean;
  submit:(plan:Portfolio,focus?:string)=>Promise<boolean>;error:(message:string)=>void;reset:()=>void}

export function ScopeEditor({catalog,current,review,busy,submit,error,reset}:Props){
  const {plan,result}=review
  const [mode,setMode]=useState(current?"case":"target")
  const [technique,setTechnique]=useState("")
  const [ruleIndex,pickRule]=useState(0)
  const inputs=current?[current,...(current.related_rules??[])]:[]
  const sample=inputs[ruleIndex]
  const fromCase=mode==="case"
  const source=sample?.profile?.toLowerCase()??"generic"
  const profile=Object.hasOwn(platforms,source)?source:"custom"
  const code=technique.trim().toUpperCase()
  const entry=catalog.techniques[code]
  const existing=!result.synthetic&&plan.scope.find(t=>t.technique===code)
  const overwrite=()=>result.synthetic||confirm("Replace the current in-memory portfolio? Download a copy first if you need it.")
  async function load(file:File){
    if(file.size>4_000_000){error("Use a portfolio under 4 MB.");return}
    try{
      const imported=JSON.parse(await file.text())
      if(overwrite())await submit(imported)
    }catch{error("Use a valid UTF-8 JSON portfolio. Your current results are unchanged.")}
  }
  function add(form:HTMLFormElement){
    if(!entry){error("Select a technique ID from the local Enterprise catalog.");return}
    if(fromCase&&!sample){error("Run an investigation before attaching a test.");return}
    const fields=new FormData(form)
    const p=fromCase?profile:String(fields.get("profile"))
    const id=(fromCase&&sample.rule_id)||String(fields.get("id")??"").trim()
    const copy:Portfolio=result.synthetic?{version:1,scope:[],rules:[]}:structuredClone(plan)
    const target=copy.scope.find(t=>t.technique===code)
    if(!target)copy.scope.push({technique:code,profiles:[p],priority:String(fields.get("priority"))})
    else if(!target.profiles.includes(p))target.profiles.push(p)
    else if(mode==="target"){error("That target already exists.");return}
    if(mode!=="target"){
      if(!id){error("Give the rule a stable ID.");return}
      let rule=copy.rules.find(r=>r.profile===p&&r.id===id)
      if(rule&&(rule.technique!==code||!fromCase)){
        error("That rule ID is already mapped on this profile. Use its existing technique to add a case.");return
      }
      if(!rule){rule={id,profile:p,technique:code,tests:[]};copy.rules.push(rule)}
      if(fromCase){
        const {related_rules,...single}=sample
        rule.tests??=[]
        rule.tests.push({label:String(fields.get("label")),case:single})
      }
    }
    void submit(copy,code+" "+p)
  }
  return <div className="socEditor">
    <div className="bar">
      <h2>Review scope</h2>
      <label>Open portfolio JSON<input type="file" accept=".json" aria-label="Open portfolio JSON" disabled={busy}
        onChange={e=>{const file=e.target.files?.[0];if(file)void load(file);e.target.value=""}}/></label>
      <button disabled={busy} onClick={()=>{
        if(result.synthetic||confirm("Portfolio JSON includes unmasked case inputs and identifiers. Save to a trusted location?"))
          saveFile(new Blob([JSON.stringify(plan)],{type:"application/json"}),"MissedSignal-portfolio.json")
      }}>Save portfolio JSON</button>
      {!result.synthetic&&<button disabled={busy} onClick={()=>{if(overwrite())reset()}}>Restore demo</button>}
    </div>
    <p>{result.synthetic?"Your first addition starts a separate local portfolio without the demo data. ":""}
      Changes live in this tab. Save before reloading. Portfolio JSON contains unmasked cases.</p>
    <form className="socFields" onSubmit={e=>{e.preventDefault();add(e.currentTarget)}}>
      <label>Add to scope<select value={mode} onChange={e=>setMode(e.target.value)}>
        <option value="case" disabled={!current}>Current investigation</option>
        <option value="rule">Rule without tests</option><option value="target">Target without rule</option>
      </select></label>
      <label>Enterprise technique<input required list="socTechniques" placeholder="ID or name" value={technique}
        onChange={e=>setTechnique(e.target.value)}/></label>
      <datalist id="socTechniques">{Object.entries(catalog.techniques).map(([id,t])=>
        <option key={id} value={id} label={t.name}/>)}</datalist>
      <label>Priority<select key={existing?(existing.priority??"P2"):"new"} defaultValue={existing?(existing.priority??"P2"):"P2"} disabled={!!existing} name="priority">
        <option>P1</option><option>P2</option><option>P3</option></select></label>
      {fromCase?<label>Investigation rule<select value={ruleIndex} onChange={e=>pickRule(Number(e.target.value))}>
        {inputs.map((c,i)=><option key={i} value={i}>{c.rule_id??c.case_id} · {c.profile??"generic"}</option>)}
      </select></label>:<label>Target profile<select name="profile">{catalog.profiles.map(p=>
        <option key={p} value={p}>{platforms[p]}</option>)}</select></label>}
      {mode!=="target"&&(!fromCase||!sample?.rule_id)&&<label>Rule ID<input name="id" required maxLength={100} placeholder="Stable rule ID"/></label>}
      {fromCase&&<label>Expected label<select name="label" required defaultValue="">
        <option value="" disabled>Choose a label</option><option value="incident">Incident</option><option value="benign">Benign</option>
      </select></label>}
      <button className="primary" disabled={busy}>{result.synthetic?"Start local review":"Add to review"}</button>
    </form>
    <p>{entry&&<span className="good">{code} · {entry.name} · </span>}
      Add only approved, scoped exports. Give each control a distinct case ID and independent events. Use one rule definition per ID.</p>
  </div>
}
