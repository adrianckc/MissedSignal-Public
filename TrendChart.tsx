import {useState} from "react"
import {months,outcomes,percent,seconds,type Outcome,type Period,type Result} from "./trendData"

const metrics={
  health:{label:"Detection health",get:(p:Period)=>p.health,fmt:percent},
  misses:{label:"Miss rate",get:(p:Period)=>p.miss_rate,fmt:percent},
  search:{label:"Search P95",get:(p:Period)=>p.search.p95,fmt:seconds}
}
type Metric=keyof typeof metrics
const keys=Object.keys(metrics) as Metric[]

function compact(value:number|null,metric:Metric){
  if(value===null||metric!=="search")return percent(value)
  const units:[number,string][]=[[31536000,"y"],[86400,"d"],[3600,"h"],[1,"s"]]
  const [size,unit]=units.find(([n])=>value>=n)??units[3]
  const scaled=value/size
  if(value>0&&value<0.01)return "<.01s"
  return Number(scaled.toFixed(scaled>=100?0:scaled>=1?1:2))+unit
}

function metricContext(key:Metric,p:Period){
  const n=p.outcomes
  if(!p.total)return "No cases in this month"
  if(key==="misses")return n.missed+" missed / "+p.miss_base+" known positives"
  if(key==="search")return p.search.n+" search samples · receipt P95 "+seconds(p.ingest.p95)
  return n.detected+n.quiet+" verified successes / "+p.labeled+" labeled"
}

function scale(metric:Metric,values:(number|null)[],reference:number|null){
  const known=values.filter((v):v is number=>v!==null)
  if(reference!==null)known.push(reference)
  if(metric==="health")return [Math.max(0,Math.floor(Math.min(...known)/10)*10-10),100]
  const high=Math.max(0,...known)
  const step=metric==="misses"?10:Math.pow(10,Math.max(0,Math.floor(Math.log10(high||1))-1))
  const upper=Math.max(1,Math.ceil(high*1.1/step))*step
  return [0,metric==="misses"?Math.min(100,upper):upper]
}

function Chart({result,month}:{result:Result;month:(m:string)=>void}){
  const [key,choose]=useState<Metric>("health")
  const [focus,hover]=useState<number>()
  const {series,policy}=result
  const metric=metrics[key]
  const ref=key==="search"?policy.latency_seconds:key==="health"?policy.health_floor:null
  const values=series.map(metric.get)
  const [min,max]=scale(key,values,ref)
  const y=(v:number)=>100*(max-v)/(max-min)
  const x=(i:number)=>(i+0.5)*100/6
  const index=focus??5
  const point=series[index]
  const paths:string[]=[]
  values.forEach((value,i)=>{
    if(value===null)return
    if(!i||values[i-1]===null)paths.push("M"+x(i)+" "+y(value))
    else paths[paths.length-1]+=" L"+x(i)+" "+y(value)
  })
  return <div className="trGraph">
    <div className="trMetrics" role="group" aria-label="Chart metric">
      {keys.map(k=>{
        const m=metrics[k]
        return <button key={k} aria-pressed={k===key} aria-label={m.label} onClick={()=>choose(k)}>
          {m.label}<b>{m.fmt(m.get(series[5]))}</b>
        </button>
      })}
    </div>
    <div className="trPlot" role="group" aria-label={metric.label+" over six months"}>
      {[max,(min+max)/2,min].map(tick=><div key={tick} className="trLine" style={{top:y(tick)+"%"}}>
        <span>{compact(tick,key)}</span></div>)}
      {ref!==null&&<div className="trReference" style={{top:y(ref)+"%"}}/>}
      <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
        <defs><linearGradient id="trShade" x1="0" y1="0" x2="0" y2="1">
          <stop stopColor="#45d8cf" stopOpacity=".25"/><stop offset="1" stopColor="#45d8cf" stopOpacity=".01"/>
        </linearGradient></defs>
        {paths.map((path,i)=>{
          const points=path.slice(1).split(" L")
          if(points.length===1)return null
          const first=points[0].split(" ")[0],last=points[points.length-1].split(" ")[0]
          return <g key={i}>
            <path d={path+" L"+last+" 100 L"+first+" 100Z"} fill="url(#trShade)"/>
            <path vectorEffect="non-scaling-stroke" d={path} strokeWidth="2.5" stroke="currentColor" fill="none"/>
          </g>
        })}
      </svg>
      {series.map((p,i)=>{
        const value=values[i]
        const text=metric.fmt(value)
        return <button key={p.month} className={"trPoint"+(i===index?" focused":"")}
          style={{left:100*i/6+"%"}} aria-label={"Review "+p.month+" · "+metric.label+" "+text}
          aria-current={i===5?"date":undefined}
          onMouseEnter={()=>hover(i)} onMouseLeave={()=>hover(undefined)}
          onFocus={()=>hover(i)} onBlur={()=>hover(undefined)}
          onClick={()=>{hover(undefined);if(i!==5)month(p.month)}}>
          <span className={value===null?"gap":"dot"} style={{top:(value===null?50:y(value))+"%"}}>
            <span>{compact(value,key)}</span>
          </span>
          <span className="trMonth">{months[Number(p.month.slice(-2))-1]}</span>
        </button>
      })}
    </div>
    <div className="trCaption" aria-live="polite">
      <span>{point.month} · {metricContext(key,point)}</span>
      {ref!==null&&<span className="trKey">{key==="health"?"Floor ":"Budget "}{metric.fmt(ref)}</span>}
    </div>
  </div>
}

function Outcomes({result}:{result:Result}){
  const now=result.series[5]
  const colors:Record<Outcome,string>={detected:"#5edbd9",quiet:"#8599dd",missed:"#ff928e",noise:"#ffbf72",unknown:"#a7b6cc",unlabeled:"#7c8ca3"}
  const entries=Object.keys(colors) as Outcome[]
  const weight=(key:Outcome)=>now.outcomes[key]*100/(now.total||1)
  let left=0
  return <div className="trMix">
    <div className="trLineUp"><h2>Case outcomes</h2><code>{now.total} {now.total===1?"case":"cases"}</code></div>
    <svg className="trBar" viewBox="0 0 100 5" preserveAspectRatio="none" aria-hidden="true">
      {entries.map(key=>{
        const x=left
        left+=weight(key)
        return <rect key={key} x={x} y="0" width={weight(key)} height="5" fill={colors[key]}/>
      })}
    </svg>
    <dl>{entries.map(key=><div key={key}>
      <dt><span style={{backgroundColor:colors[key]}}/>{outcomes[key]}</dt>
      <dd>{now.total?now.outcomes[key]:"—"}</dd>
    </div>)}</dl>
    <p>{now.total?<>{now.determined} of {now.labeled} labeled outcomes known. {now.recovered} {now.recovered===1?"miss":"misses"} regained a match in trial replay.</>:
      "No cases in this period. Review the month and profile before drawing conclusions."}</p>
  </div>
}

export function TrendChart({result,month}:{result:Result;month:(m:string)=>void}){
  return <div className="trOverview"><Chart result={result} month={month}/><Outcomes result={result}/></div>
}
