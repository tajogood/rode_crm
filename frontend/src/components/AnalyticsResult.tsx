import {useState} from "react";
import {Bar,BarChart,Line,LineChart,CartesianGrid,ResponsiveContainer,Tooltip,XAxis,YAxis} from "recharts";
type Column={key:string;label:string;type:string;unit?:string};
const colors=["#506E62","#B39A6B","#42678C"];
export default function AnalyticsResult({result}:{result:{columns:Column[];rows:Record<string,any>[];view:string;truncated:boolean}}){
 const [view,setView]=useState(result.view||"table");
 const dims=result.columns.filter(c=>c.type==="dimension"),nums=result.columns.filter(c=>c.type==="number");
 const [metric,setMetric]=useState(nums[0]?.key||"");
 const selected=nums.find(c=>c.key===metric);
 const data=result.rows.map((r,i)=>({...r,label:dims.map(d=>r[d.key]).join(" · ")||String(i+1)}));
 const fmt=(v:any,c:Column)=>v==null?"—":c.type==="number"?Number(v).toLocaleString("ko-KR")+(c.unit||""):String(v);
 return <div className="mt-3 space-y-3 min-w-0">
 <div className="flex flex-wrap gap-1">{[["table","표"],["bar","막대"],["line","추세"],["text","텍스트"]].map(([k,l])=><button type="button" key={k} aria-pressed={view===k} className={"btn-outline "+(view===k?"bg-navy text-white":"")} onClick={()=>setView(k)}>{l}</button>)}<button className="btn-outline" onClick={()=>{const csv=[result.columns.map(c=>c.label),...result.rows.map(r=>result.columns.map(c=>r[c.key]??""))].map(r=>r.map(v=>'"'+String(v).replace(/"/g,'""')+'"').join(",")).join("\n");navigator.clipboard.writeText(csv)}}>CSV 복사</button></div>
 {view==="table"?<div className="overflow-auto max-h-[420px]"><table className="w-full text-xs"><thead><tr>{result.columns.map(c=><th className="th" key={c.key}>{c.label}</th>)}</tr></thead><tbody>{result.rows.map((r,i)=><tr key={i}>{result.columns.map(c=><td className="td" key={c.key}>{fmt(r[c.key],c)}</td>)}</tr>)}</tbody></table></div>:view==="text"?<div className="space-y-1">{result.rows.map((r,i)=><p key={i}>{result.columns.map(c=>c.label+": "+fmt(r[c.key],c)).join(" · ")}</p>)}</div>:<><select className="input" value={metric} onChange={e=>setMetric(e.target.value)}>{nums.map(c=><option key={c.key} value={c.key}>{c.label}</option>)}</select><div className="h-[280px]"><ResponsiveContainer>{view==="line"?<LineChart data={data}><CartesianGrid strokeDasharray="3 3"/><XAxis dataKey="label" tick={{fontSize:10}}/><YAxis/><Tooltip/><Line dataKey={metric} name={selected?.label} stroke={colors[0]} connectNulls={false}/></LineChart>:<BarChart data={data}><CartesianGrid strokeDasharray="3 3"/><XAxis dataKey="label" tick={{fontSize:10}}/><YAxis/><Tooltip/><Bar dataKey={metric} name={selected?.label} fill={colors[0]}/></BarChart>}</ResponsiveContainer></div></>}
 {!result.rows.length&&<p>조회 결과가 없습니다.</p>}{result.truncated&&<p className="text-red-700 text-xs">일부 결과만 표시됨 · 조회 조건을 좁혀 주세요.</p>}<p className="text-xs text-charcoal-400">보기 전환은 AI 재호출 없이 처리됩니다. — 는 미집계입니다.</p></div>;
}
