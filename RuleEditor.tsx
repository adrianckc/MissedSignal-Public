import {useRef,useState} from "react"
import {type Book,type Runner,post,readJSON,textFile} from "./ruleData"

export function Upload({title,accept,load,run,max}:{title:string;accept:string;load:(s:string)=>Promise<void>;run:Runner;max?:number}){
  const ref=useRef<HTMLInputElement>(null)
  return <><input type="file" aria-label={title+" file"} ref={ref} accept={accept} onChange={e=>{
    const file=e.target.files?.[0];e.target.value=""
    if(file)void run(async()=>load(await textFile(file,max)))
  }}/><button type="button" onClick={()=>ref.current?.click()}>{title}</button></>
}

function Signoff({actor,name,note,reason}:{actor:string;name:(s:string)=>void;note:string;reason:(s:string)=>void}){
  return <div className="rpSignoff">
    <label>Recorded by<input required maxLength={80} value={actor} onChange={e=>name(e.target.value)} placeholder="Name or team alias"/></label>
    <label>Reason<input required maxLength={500} value={note} onChange={e=>reason(e.target.value)} placeholder="Why this change or decision?"/></label>
  </div>
}

type Props = {book:Book;run:Runner;accept:(b:Book)=>void;cancel:()=>void}
export function RuleEditor({book,run,accept,cancel,mode,training}:Props&{mode:string;training:Book}){
  const fresh=mode==="new",restore=mode==="restore"
  const template=fresh?training:book
  const rev=template.package.revisions[template.result.candidate-1]
  const [yaml,edit]=useState(()=>fresh?rev.source.replace(template.result.rule_id,crypto.randomUUID()):rev.source)
  const [minutes,windowSize]=useState(String(rev.lookback)),[count,threshold]=useState(String(rev.threshold))
  const [cases,test]=useState(()=>JSON.stringify(training.package.suite,null,2))
  const [actor,name]=useState(""),[note,reason]=useState("")
  const [preview,show]=useState<Book>()
  function propose(){
    void run(async()=>{
      const base=fresh?{suite:readJSON(cases)}:{package:book.package}
      const settings=restore?{restore:book.result.candidate}:{settings:{source:yaml,threshold:Number(count),lookback:Number(minutes)}}
      show(await post<Book>("draft",{...base,...settings,actor:actor.trim(),note:note.trim()}))
    })
  }
  return <form className="rpEditor" onSubmit={e=>{e.preventDefault();propose()}} onChange={()=>show(undefined)}>
    <div className="rpSection">
      <h2>{fresh?"Start a rule history":restore?"Restore R"+book.result.candidate+" as a draft":"New revision from R"+book.result.candidate}</h2>
      <button type="button" onClick={cancel}>Cancel</button>
    </div>
    {restore?<p>The YAML, window and threshold will be copied exactly. The active approval remains in place until this draft is independently approved.</p>:
    <div className={"rpCompose"+(fresh?" fresh":"")}>
      <div>
        <div className="rpSection"><small>Sigma YAML</small>
          <Upload title="Import YAML" accept=".yml,.yaml" load={async text=>{edit(text);show(undefined)}} run={run} max={131072}/></div>
        <textarea aria-label="Sigma YAML" spellCheck={false} value={yaml} onChange={e=>edit(e.target.value)} required/>
      </div>
      {fresh?<div>
        <div className="rpSection"><small>Control suite · JSON</small>
          <Upload title="Import suite" accept=".json" load={async text=>{test(text);show(undefined)}} run={run}/></div>
        <textarea aria-label="Control suite JSON" spellCheck={false} value={cases} onChange={e=>test(e.target.value)} required/>
        <p>Starts with synthetic controls. Replace them with scoped, labeled cases before reviewing your own logic. Use portable fixtures or profile-specific exports.</p>
      </div>:<div className="rpHelp">
        <small>Locked controls</small><h2>{book.package.suite.tests.length} cases · {book.package.suite.profiles.length} profiles</h2>
        <p>Keep the UUID and log source. Use the same evidence for each revision. Start a new rule history for a new scope.</p>
        <p>The YAML file defines matching. Lookback and count are local replay settings.</p>
      </div>}
    </div>}
    {!restore&&<details><summary>Supported Sigma subset</summary>
      <p>Use a title, UUIDv4, scoped logsource and named field maps. Select with and, or, not and parentheses. Strings ignore case.
        Use literal values or lists and contains, startswith, endswith or a final all modifier. Quote ambiguous values such as 'yes' and 'no'.
        Wildcards, regex, aliases, correlation and unrecognized fields are rejected.</p>
    </details>}
    <div className="rpSettings">
      <label>Lookback (min)<input type="number" min="1" max="10080" required readOnly={restore} value={minutes} onChange={e=>windowSize(e.target.value)}/></label>
      <label>Count threshold<input type="number" min="1" max="250000" required readOnly={restore} value={count} onChange={e=>threshold(e.target.value)}/></label>
      <Signoff actor={actor} name={name} note={note} reason={reason}/>
    </div>
    <div className="rpTools">
      <button className={preview?"":"primary"} type="submit">Test draft</button>
      {preview&&<>
        <span role="status" className={preview.result.quality.passed?"pass":"fail"}>
          {preview.result.quality.points}/100 · {preview.result.quality.passed?"Checks passed":"Blocked · "+preview.result.quality.failures.join(", ")}
        </span>
        <code>{preview.result.summary.total} tests · {preview.result.summary.after.FN} missed · {preview.result.summary.after.FP} false positives · {preview.result.summary.after.UNKNOWN} unknown</code>
        <button type="button" className="primary" onClick={()=>{
          if(!fresh||confirm("Replace the current workspace with this new draft? Save any other package first."))accept(preview)
        }}>Record draft</button>
      </>}
    </div>
    <p>Testing keeps your history unchanged. Recording appends the tested draft in this tab. Save the package before refreshing.</p>
  </form>
}

const actions:Record<string,string>={submit:"Submit for review",approve:"Approve revision",reject:"Reject revision",retire:"Retire rule"}
export function RuleDecision({book,run,accept,cancel,action}:Props&{action:string}){
  const [actor,name]=useState(""),[note,reason]=useState("")
  function submit(){
    if((action==="retire"||action==="reject")&&!confirm(actions[action]+" in this local package? This decision stays in its history."))return
    void run(async()=>accept(await post<Book>("move",{package:book.package,action,actor:actor.trim(),note:note.trim()})))
  }
  return <form className="rpEditor" onSubmit={e=>{e.preventDefault();submit()}}>
    <div className="rpSection"><h2>{actions[action]} · R{book.result.candidate}</h2><button type="button" onClick={cancel}>Cancel</button></div>
    <p>{action==="approve"?"Use a reviewer distinct from the draft author and submitter. ":""}
      {action==="retire"?"Retirement closes this history. ":""}
      These are self-declared labels. This action only updates the package in this tab.</p>
    <Signoff actor={actor} name={name} note={note} reason={reason}/>
    <div className="rpTools"><button className="primary">Record decision</button></div>
  </form>
}
