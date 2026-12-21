import {useState} from "react"

type StageProps = {tool:string, raw:string, zh?:boolean, tenant?:string, subject?:string}

export function StageTransfer({tool,raw,zh=false,tenant="",subject=""}:StageProps){
  const tr=(en:string,hk:string)=>zh?hk:en
  const [org,setOrg]=useState(tenant)
  const [entity,setEntity]=useState(subject)
  const [parent,setParent]=useState("")
  const study=!["MissedSignal","ClosureLens","ShiftTrace"].includes(tool)
  const [confirmed,confirm]=useState(false)
  const [busy,setBusy]=useState(false)
  const [message,say]=useState("")
  function reset(){confirm(false);say("")}
  async function save(){
    setBusy(true);say("")
    try{
      const r=await fetch("/workflow/stage",{method:"POST",headers:{"Content-Type":"application/json","X-Local-Review":"1"},
         body:JSON.stringify({tenant:org,subject:entity,confirmed,document:raw,investigation_id:study?parent:undefined})})
      if(!r.ok)throw Error()
      const uri=URL.createObjectURL(await r.blob())
      const link=document.createElement("a")
      link.href=uri;link.download=tool+"-stage.json";link.click()
      setTimeout(()=>URL.revokeObjectURL(uri),4000)
      say(study?tr("In ClosureLens /workflow, choose Analyses → Link files.","請到 ClosureLens /workflow 的「專項分析」選擇「連結檔案」。"):
          tr("Open this stage under Import cases in the ClosureLens workflow.","請在 ClosureLens 調查流程的「匯入個案」開啟此檔。"))
      confirm(false)
    }catch{say(tr("Check the case, scope and file size.","請檢查個案、範圍及檔案大小。"))}
    finally{setBusy(false)}
  }
  return <details className="stage-export">
    <summary>{tr("SOC workflow · Export this stage","SOC 調查流程 · 匯出此階段")}</summary>
    <p>{tr("Raw JSON contains private inputs. Check the tenant and subject against ClosureLens /workflow.",
      "JSON 包含未遮蔽的個案資料。請與 ClosureLens /workflow 核對租戶和調查對象。")}
      {study&&tr(" Supply the parent investigation ID. The original case ID is preserved."," 請填寫主個案編號。原本的分析編號會保留。")}</p>
    <div className="bar">
      {study&&<label>{tr("Investigation ID","主個案編號")} <input aria-label="Stage investigation" disabled={busy} value={parent} maxLength={180} onChange={e=>{setParent(e.target.value);reset()}}/></label>}
      <label>{tr("Tenant","租戶")} <input aria-label="Stage tenant" readOnly={!!tenant} disabled={busy} value={org} maxLength={180} onChange={e=>{setOrg(e.target.value);reset()}}/></label>
      <label>{tr("Subject","調查對象")} <input aria-label="Stage subject" readOnly={!!subject} disabled={busy} value={entity} maxLength={180} onChange={e=>{setEntity(e.target.value);reset()}}/></label>
      <label><input type="checkbox" aria-label="Stage scope verified" checked={confirmed} disabled={busy} onChange={e=>confirm(e.target.checked)}/> {tr("I verified the scope","已核實範圍")}</label>
      <button disabled={!confirmed||busy||!org.trim()||!entity.trim()||(study&&!parent.trim())} onClick={()=>void save()}>{tr("Download stage JSON","下載階段 JSON")}</button>
    </div>
    {message&&<p role="status">{message}</p>}
  </details>
}
