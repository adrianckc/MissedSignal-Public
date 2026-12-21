import {useEffect, useState} from "react"
import {createRoot} from "react-dom/client"
import "./demo.css"

type Run = {at:string, start:string, result:"LATE_ARRIVAL" | "MATCH" | "BELOW_THRESHOLD"}
type Trial = {minutes:number, matches:number, repeat_event_hits:number, unique_events:number, runs:Run[]}
type Profile = {name:string, fields:string[], format:string, trials:Record<string,Trial>}
type Exercise = {
  release:string, profiles:Record<string,Profile>, event:string, received:string,
  visible:Record<number,string>, windows:number[], alerts:number
}
const data:Exercise = JSON.parse(document.getElementById("exercise")!.textContent!)
const x = (time:string) => {
  const [h,m,s=0] = time.split(":").map(Number)
  return ((h-10)*60+m+s/60)/15*100
}
const pos = (time:string) => x(time)+"%"

function Demo(){
  const [zh,setZh] = useState(false)
  const [profile,setProfile] = useState("qradar")
  const [minutes,setMinutes] = useState(5)
  const [delay,setDelay] = useState(0)
  const tr = (en:string,hk:string) => zh ? hk : en
  const lang = tr("en","zh-HK")
  useEffect(()=>{
    document.documentElement.lang=lang
    document.title="MissedSignal / "+(zh?"面試示範":"Interview demo")
  },[lang,zh])
  const current = data.profiles[profile]
  const trial = current.trials[minutes+"/"+delay]
  const visible = data.visible[delay]
  const stages = [tr("Trace the miss","追查漏報"),tr("Test a change","測試改動"),tr("Find the limit","找出臨界點")]
  const stage = delay ? 2 : minutes === 5 ? 0 : 1
  function choose(i:number){
    setMinutes(i===0?5:10)
    setDelay(i===2?120:0)
  }
  const statuses = {
    LATE_ARRIVAL: tr("Too late","尚未可搜尋"),
    MATCH: tr("Match","命中"),
    BELOW_THRESHOLD: tr("Outside window","時段以外")
  }
  const title = stage===0 ? tr("Why did the 10:05 run miss?","點解 10:05 冇偵測到登入？") :
    stage===1 ? tr("What does a longer window cost?","延長回溯時段有咩代價？") :
    tr("When does the fix stop working?","再遲幾耐會漏報？")
  const finding = trial.repeat_event_hits ?
    tr("Two runs match the same sign-in. Verify deduplication before widening the window.",
       "兩次執行都命中同一次登入。延長回溯時段前，先核實去重機制。") :
    trial.matches ? trial.runs[1].result==="MATCH" ?
      tr("The 10:10 run catches the sign-in. It is searchable by execution time and still inside the window.",
         "到 10:10 執行時，登入事件已可搜尋，亦仍在回溯時段內，所以重播命中。") :
      tr("Only the 10:15 run catches the sign-in. Check whether that delay meets the response target.",
         "只有 10:15 嘅重播命中。要再核實呢個延遲係咪符合回應目標。") :
    minutes===5 ?
      tr("At 10:05 the sign-in was still unsearchable. At 10:10 the query only covered events after 10:05.",
         "10:05 執行時仍然搜尋唔到呢次登入。到下一次執行，事件已經超出五分鐘回溯時段。") :
      tr("The event becomes searchable after 10:10. The 10:15 window starts too late to include the sign-in.",
         "事件喺 10:10 之後先可以搜尋。到 10:15，登入時間已經早過回溯時段嘅起點。")
  const prompt = stage===0 ?
    tr("Separate event time, receipt and search visibility. Receipt alone cannot prove that a query could see a row.",
       "分開事件發生、平台接收同可搜尋三個時間。單憑接收時間，未能證明查詢當刻已經搵到事件。") :
    stage===1 ?
    tr("Compare 10 and 20 minutes. Count distinct events as well as matched runs. A repeated hit may be suppressed downstream.",
       "比較 10 同 20 分鐘。要同時計算不同事件同命中次數，下游系統可能會抑制重複告警。") :
    tr("With a 10-minute window, switch from +120 to +121 seconds. Verify native time boundaries and test benign controls before approval.",
       "用 10 分鐘時段，由 +120 秒轉去 +121 秒。審批前先核實平台點處理時間邊界，再用正常活動作對照測試。")
  return <main>
    <header>
      <strong><svg width="27" height="27" viewBox="0 0 28 28" aria-hidden="true">
        <path d="M2 15h5l4-11 5 20 4-12h6" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinejoin="round"/>
      </svg> MissedSignal</strong>
      <span className="version">v{data.release}</span>
      <span className="isolate">{tr("Synthetic data · AI off","合成資料 · AI 已停用")}</span>
      <button id="language" lang={zh?"en":"zh-HK"} onClick={()=>setZh(!zh)}>{zh?"English":"繁體中文"}</button>
      {location.protocol==="file:" ?
        <a href={"briefs/"+lang+".html"} target="_blank" rel="noopener noreferrer">{tr("Speaking notes","面試講稿")} ↗</a> :
        <a href={"briefs/"+lang+".pdf"} download={"MissedSignal-interview-"+lang+".pdf"}>{tr("Interview PDF","面試講稿 PDF")} ↓</a>}
    </header>
    <section className="intro">
      <div><small>{tr("DETECTION ENGINEERING   /   CASE 01","偵測工程   /   個案 01")}</small>
        <h1>{title}</h1></div>
      <label>{tr("Export profile","匯出格式")}
        <select value={profile} onChange={e=>setProfile(e.target.value)}>
          {Object.entries(data.profiles).map(([key,p])=><option key={key} value={key}>{p.name}</option>)}
        </select>
      </label>
    </section>
    <nav aria-label={tr("Interview steps","面試步驟")}>
      {stages.map((s,i)=><button key={i} aria-pressed={stage===i} onClick={()=>choose(i)}><b>0{i+1}</b> {s}</button>)}
    </nav>
    <div className="layout">
      <section className="story">
        <div className="head"><h2>{tr("One sign-in, three executions","一次登入，三次執行")}</h2><code>UTC</code></div>
        <div className="clocks">
          {[[tr("Sign-in","登入"),data.event],[tr("Received","接收"),data.received],[tr("Searchable","可搜尋"),visible]].map(([s,t],i)=>
            <div key={i}><span>{s}</span><strong>{t}</strong></div>)}
        </div>
        <div className="plot" role="group" aria-label={tr("Window replay","時段重播")}>
          <div className="axis" aria-hidden="true">
            <span>10:00</span><span>10:05</span><span>10:10</span><span>10:15</span>
          </div>
          <div className="markers" aria-hidden="true">
            <svg width="100%" height="100%">
              {[data.event,data.received,visible].map((t,i)=>
                <g key={i} className={"clock c"+i}>
                  <line x1={pos(t)} x2={pos(t)} y1="7" y2="100%"/>
                  <circle cx={pos(t)} cy="7" r="4.8"/>
                </g>)}
            </svg>
          </div>
          {trial.runs.map((r,i)=>
            <div key={i} className={"run "+r.result}>
              <code>{r.at}</code>
              <div className="rail" title={"("+r.start+", "+r.at+"]"}>
                <svg width="100%" height="28" aria-hidden="true">
                  <rect x={pos(r.start)} width={minutes/15*100+"%"} height="28" rx="3"/>
                  <path d={x(r.start)<0?"M8 8L2 14L8 20":""} stroke="currentColor" strokeWidth="2" fill="none"/>
                  <line x1={pos(r.at)} x2={pos(r.at)} y1="0" y2="28" stroke="currentColor" strokeWidth="5"/>
                </svg>
              </div>
              <div className="outcome"><b>{statuses[r.result]}</b><code>({r.start}, {r.at}]</code></div>
            </div>)}
        </div>
        <p className="legend">{tr("Bars show event-time windows. A left arrow marks a start before 10:00.",
          "橫條顯示事件回溯時段。向左箭嘴代表時段早於 10:00 開始。")}</p>
        <div className="source"><span>{current.format}</span><code>{current.fields[0]}</code> → <code>{current.fields[1]}</code> → <code>available</code></div>
      </section>
      <section className="controls">
        <h2>{tr("Replay settings","重播設定")}</h2>
        <fieldset><legend>{tr("Lookback","回溯時段")}</legend>
          {data.windows.map(m=><button key={m} aria-pressed={minutes===m} onClick={()=>setMinutes(m)}>{m}{tr(" min"," 分鐘")}</button>)}
        </fieldset>
        <fieldset className="delay"><legend>{tr("Extra search delay","額外可搜尋延遲")}</legend>
          {Object.keys(data.visible).map(Number).map(d=><button key={d} aria-pressed={delay===d} onClick={()=>setDelay(d)}>{d?"+":""}{d}{tr("s"," 秒")}</button>)}
        </fieldset>
        <div className="stats" aria-live="polite" aria-atomic="true">
          {[[tr("Matches","命中次數"),trial.matches],[tr("Repeat hits","重複命中"),trial.repeat_event_hits],[tr("Recorded alerts","實際告警"),data.alerts]].map(([label,num],i)=>
            <div key={i}><b>{num}</b>{label}</div>)}
        </div>
        <p className="caution">{tr("Replay models eligibility only. Alert delivery and tickets require separate evidence.",
          "重播只判斷事件是否符合規則。告警送達同開單都需要另外查證。")}</p>
      </section>
    </div>
    <section className="decision">
      <div aria-live="polite"><small>{tr("FINDING","調查結果")}</small><p>{finding}</p></div>
      <button id="next" onClick={()=>choose((stage+1)%3)}>{stage===2?tr("Restart","重新開始"):stages[stage+1]} <span aria-hidden="true">{stage===2?"↺":"→"}</span></button>
    </section>
    <details><summary>{tr("Presenter notes","面試提示")}</summary><p>{prompt}</p></details>
  </main>
}

createRoot(document.getElementById("root")!).render(<Demo/>)
