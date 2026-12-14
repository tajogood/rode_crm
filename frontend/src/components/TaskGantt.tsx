import { useMemo,useState } from "react";
import { ChevronLeft,ChevronRight,CalendarRange,Diamond } from "lucide-react";
import { Card,cx } from "./ui";
import { dt } from "../lib/format";
import { DAY_MS,koreaDay,dayLabel,scheduleSpan } from "../lib/taskSchedule";

type Task={id:number;title:string;category:string;department?:string;assignee?:{id:number;name:string};status:string;priority:string;overdue:boolean;start_at?:string|null;due_at?:string|null};
const COLORS:Record<string,string>={cleaning:"#0f766e",performance:"#7c3aed",rental:"#2563eb",customer:"#059669",facility:"#c2410c",marketing:"#be185d",admin:"#64748b",other:"#78716c"};
const STATUS:Record<string,string>={todo:"할 일",in_progress:"진행 중",done:"완료"};
const STATUS_COLOR:Record<string,string>={todo:"#64748b",in_progress:"#2563eb",done:"#059669"};
const WEEK=["일","월","화","수","목","금","토"];
const today=()=>koreaDay(new Date().toISOString())!;
export default function TaskGantt({tasks,categories,onEdit}:{tasks:Task[];categories:Record<string,string>;onEdit:(task:Task)=>void}){
 const [anchor,setAnchor]=useState(()=>dayLabel(today()));
 const [range,setRange]=useState(30);
 const [groupBy,setGroupBy]=useState("category");
 const [collapsed,setCollapsed]=useState<Record<string,boolean>>({});
 const first=Math.floor(Date.parse(anchor+"T00:00:00Z")/DAY_MS);
 const days=Array.from({length:range},(_,i)=>first+i);
 const cell=range<=7?64:range<=14?46:range<=30?32:24;
 const timelineWidth=range*cell;
 const months=useMemo(()=>{const out:{label:string;length:number}[]=[];for(const day of days){const d=new Date(day*DAY_MS),label=d.getUTCFullYear()+"년 "+(d.getUTCMonth()+1)+"월";if(out[out.length-1]?.label===label)out[out.length-1].length++;else out.push({label,length:1});}return out;},[first,range]);
 const rows=tasks.map(t=>({t,span:scheduleSpan(t,first,range)}));
 const visible=rows.filter(r=>r.span.kind==="visible");
 const pending=rows.filter(r=>r.span.kind==="unscheduled"||r.span.kind==="invalid");
 const outside=rows.filter(r=>r.span.kind==="outside").length;
 const groups=new Map<string,typeof visible>();
 for(const row of visible){const t=row.t;const k=groupBy==="department"?t.department||"부서 미지정":groupBy==="assignee"?t.assignee?.name||"미배정":groupBy==="category"?categories[t.category]||"기타":"전체 업무";if(!groups.has(k))groups.set(k,[]);groups.get(k)!.push(row);}
 const now=today();
 const move=(n:number)=>setAnchor(dayLabel(first+n*range));
 const leftWidth=340;
 const gridStyle={gridTemplateColumns:leftWidth+"px "+timelineWidth+"px",minWidth:leftWidth+timelineWidth};
 const background=(day:number)=>{const dow=new Date(day*DAY_MS).getUTCDay();return day===now?"bg-red-50":dow===0||dow===6?"bg-slate-100/80":"bg-white";};
 const taskMeta=(t:Task)=><div className="min-w-0"><div className="flex gap-1.5 items-center"><span className="shrink-0 rounded-full w-2 h-2" style={{background:COLORS[t.category]||COLORS.other}}/><span className="text-[12.5px] font-medium text-navy truncate">{t.title}</span></div><div className="flex gap-2 text-[10.5px] text-charcoal-400 mt-0.5 truncate"><span>{t.department||"미지정"} · {t.assignee?.name||"미배정"}</span><span style={{color:t.overdue?"#b91c1c":STATUS_COLOR[t.status]}}>{t.overdue?"기한 초과":STATUS[t.status]||t.status}</span></div></div>;
 return <Card title="업무 일정 · 간트 차트" bodyClass="p-3 space-y-3 min-w-0">
  <div className="flex flex-wrap gap-2 items-center">
    <button type="button" className="btn-outline" aria-label="이전 기간" onClick={()=>move(-1)}><ChevronLeft size={14}/></button>
    <button type="button" className="btn-outline" onClick={()=>setAnchor(dayLabel(today()))}>오늘</button>
    <button type="button" className="btn-outline" aria-label="다음 기간" onClick={()=>move(1)}><ChevronRight size={14}/></button>
    <input type="date" className="input" aria-label="조회 시작일" value={anchor} onChange={e=>e.target.value&&setAnchor(e.target.value)}/>
    <select className="input" aria-label="조회 기간" value={range} onChange={e=>setRange(Number(e.target.value))}>{[7,14,30,60,90].map(n=><option key={n} value={n}>{n}일 보기</option>)}</select>
    <select className="input" aria-label="업무 그룹" value={groupBy} onChange={e=>{setGroupBy(e.target.value);setCollapsed({});}}><option value="category">업무 유형별</option><option value="department">부서별</option><option value="assignee">담당자별</option><option value="none">그룹 없음</option></select>
    <span className="text-xs text-charcoal-400 ml-auto">{dayLabel(first)} ~ {dayLabel(first+range-1)} · 표시 {visible.length}건 / 기간 외 {outside}건</span>
  </div>
  <div className="flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-charcoal-400">{Object.entries(categories).map(([k,label])=><span key={k} className="flex items-center gap-1"><span className="w-3 h-2 rounded-sm" style={{background:COLORS[k]||COLORS.other}}/>{label}</span>)}<span className="flex items-center gap-1"><Diamond size={11}/> 시작일 또는 마감일만 있음</span><span className="text-red-700">빨간 선: 오늘 / 빨간 테두리: 기한 초과</span></div>
  <div className="overflow-auto max-h-[65vh] rounded-lg border border-ivory-400 relative">
   <div style={gridStyle} className="grid sticky top-0 z-30 bg-white border-b border-ivory-400">
    <div className="sticky left-0 z-40 bg-ivory-200 px-3 py-3 flex items-center justify-between border-r border-ivory-400"><b className="text-xs text-navy">업무 / 부서 · 담당자 / 상태</b><span className="text-[11px] text-charcoal-400">시작 ~ 마감</span></div>
    <div><div className="flex bg-ivory-200 border-b border-ivory-400">{months.map((m,i)=><div key={i} className="shrink-0 text-center text-xs font-semibold text-navy py-1.5 border-r border-ivory-400" style={{width:m.length*cell}}>{m.label}</div>)}</div>
     <div className="flex">{days.map(day=><div key={day} style={{width:cell}} className={cx("shrink-0 text-center border-r border-ivory-300 py-1 text-[11px]",background(day),day===now&&"text-red-700 font-bold")}><div>{new Date(day*DAY_MS).getUTCDate()}</div><div>{WEEK[new Date(day*DAY_MS).getUTCDay()]}</div></div>)}</div>
    </div>
   </div>
   {[...groups.entries()].map(([name,items])=><div key={name}>
    <div className="grid bg-ivory-200 border-b border-ivory-400" style={gridStyle}>
      <button className="sticky left-0 z-20 bg-ivory-200 px-3 py-2 text-left font-semibold text-xs text-navy border-r border-ivory-400" onClick={()=>setCollapsed(v=>({...v,[name]:!v[name]}))} aria-expanded={!collapsed[name]}>{collapsed[name]?"▸":"▾"} {name} <span className="text-charcoal-400 font-normal ml-1">{items.length}건</span></button><div/>
    </div>
    {!collapsed[name]&&items.map(({t,span})=>{
      if(span.kind!=="visible")return null;
      const color=COLORS[t.category]||COLORS.other;
      const title=t.title+"\n"+(t.start_at?dt(t.start_at):"시작 미정")+" ~ "+(t.due_at?dt(t.due_at):"마감 미정")+"\n"+(t.assignee?.name||"미배정")+" · "+(STATUS[t.status]||t.status);
      return <div key={t.id} style={gridStyle} className="grid border-b border-ivory-300 group">
        <button type="button" onClick={()=>onEdit(t)} title={title} className="sticky left-0 z-10 bg-white group-hover:bg-ivory-100 border-r border-ivory-400 px-3 py-2 text-left flex gap-2 items-center justify-between min-w-0 min-h-[52px]">
          {taskMeta(t)}<span className="text-[10px] text-charcoal-400 shrink-0 text-right">{t.start_at?dayLabel(koreaDay(t.start_at)!).slice(5):"—"}<br/>{t.due_at?dayLabel(koreaDay(t.due_at)!).slice(5):"—"}</span>
        </button>
        <div className="relative min-h-[52px]">
          <div className="absolute inset-0 flex" aria-hidden="true">{days.map(day=><div key={day} style={{width:cell}} className={cx("shrink-0 border-r border-ivory-300",background(day))}/>)}</div>
          {now>=first&&now<first+range&&<div className="absolute top-0 bottom-0 border-l-2 border-red-400 pointer-events-none z-[1]" style={{left:(now-first)*cell+cell/2}}/>}
          {span.milestone?<button type="button" aria-label={title} title={title} onClick={()=>onEdit(t)} className="absolute top-1/2 -translate-y-1/2 z-[2] flex items-center gap-1" style={{left:span.left*cell+cell/2-8,color:t.overdue?"#b91c1c":color}}><Diamond size={16} fill="currentColor"/><span className="text-[10px] whitespace-nowrap bg-white/90 rounded px-1">{t.due_at?"마감":"시작"}</span></button>:
          <button type="button" title={title} aria-label={title} onClick={()=>onEdit(t)} className={cx("absolute z-[2] top-1/2 -translate-y-1/2 h-6 rounded text-white text-[10.5px] px-1.5 truncate text-left shadow-sm",t.overdue&&"ring-2 ring-red-500",t.status==="done"&&"opacity-65")} style={{left:span.left*cell+2,width:Math.max(8,span.length*cell-4),background:color,borderStyle:t.status==="todo"?"dashed":"solid",borderWidth:1,borderColor:"rgba(255,255,255,.65)"}}>{span.clippedLeft?"‹ ":""}{t.status==="done"?"✓ ":""}{t.title}{span.clippedRight?" ›":""}</button>}
        </div>
      </div>;
    })}
   </div>)}
   {!visible.length&&<div className="p-6 text-center text-sm text-charcoal-400">선택한 기간에 표시할 업무가 없습니다. 기간을 이동하거나 필터를 변경하세요.</div>}
  </div>
  {pending.length>0&&<details className="rounded-lg border border-ivory-400 p-3"><summary className="cursor-pointer text-xs font-medium text-navy">일정 미지정 / 확인 필요 {pending.length}건</summary><div className="mt-2 space-y-1">{pending.map(({t})=><button key={t.id} className="w-full p-2 text-left rounded hover:bg-ivory-200 flex justify-between gap-2" onClick={()=>onEdit(t)}>{taskMeta(t)}<span className="text-xs text-charcoal-400 shrink-0">일정 설정</span></button>)}</div></details>}
  <p className="text-[11px] text-charcoal-400"><CalendarRange size={12} className="inline mr-1"/>한국시간 기준 · 막대는 시작일~마감일의 계획 기간입니다. 날짜가 하나뿐이면 마름모로 표시하며, 업무 진행률은 임의 계산하지 않습니다. 업무명 또는 막대를 클릭하면 수정할 수 있습니다.</p>
 </Card>;
}
