import { useState, type ReactNode } from "react";
import { CalendarClock, CheckCircle2, Clock, CreditCard, MessageSquare, NotebookPen, RotateCcw, XCircle, History } from "lucide-react";
import { Link } from "react-router-dom";
import { cx } from "./ui";
import { L, dt, lbl } from "../lib/format";

type Activity = { at: string; kind: string; title: string; detail?: string; status?: string; source?: string; source_id?: string; collected_at?: string; author?: string; link?: string; reservation_group?: string; activity_id?: string; end_at?: string; scheduled_at?: string };
type Group = "upcoming"|"ongoing"|"completed"|"cancelled"|"review"|"note"|"payment"|"refund"|"conversation"|"other";
type Style = { label:string; icon:ReactNode; color:string; bg:string; border:string };
const styles:Record<Group,Style>={
  upcoming:{label:"예정 예약",icon:<CalendarClock size={16}/>,color:"text-blue-800",bg:"bg-blue-50",border:"border-blue-200"},
  ongoing:{label:"이용 시간 중",icon:<Clock size={16}/>,color:"text-blue-800",bg:"bg-blue-50",border:"border-blue-200"},
  completed:{label:"이용 완료",icon:<CheckCircle2 size={16}/>,color:"text-emerald-800",bg:"bg-emerald-50",border:"border-emerald-200"},
  cancelled:{label:"취소·노쇼",icon:<XCircle size={16}/>,color:"text-red-800",bg:"bg-red-50",border:"border-red-200"},
  review:{label:"예약 상태 확인",icon:<Clock size={16}/>,color:"text-orange-800",bg:"bg-orange-50",border:"border-orange-200"},
  note:{label:"직원 메모",icon:<NotebookPen size={16}/>,color:"text-slate-700",bg:"bg-slate-100",border:"border-slate-300"},
  payment:{label:"결제",icon:<CreditCard size={16}/>,color:"text-amber-800",bg:"bg-amber-50",border:"border-amber-200"},
  refund:{label:"환불",icon:<RotateCcw size={16}/>,color:"text-red-800",bg:"bg-red-50",border:"border-red-200"},
  conversation:{label:"상담",icon:<MessageSquare size={16}/>,color:"text-violet-800",bg:"bg-violet-50",border:"border-violet-200"},
  other:{label:"기타 활동",icon:<History size={16}/>,color:"text-slate-700",bg:"bg-slate-50",border:"border-slate-200"},
};
function group(t:Activity):Group {
  if(t.kind==="reservation"){
    if(t.status==="completed")return "completed";
    if(t.status==="cancelled"||t.status==="no_show")return "cancelled";
    if(t.reservation_group==="upcoming"||t.reservation_group==="ongoing")return t.reservation_group;
    return "review";
  }
  if(t.kind==="note"||t.kind==="payment"||t.kind==="refund"||t.kind==="conversation")return t.kind;
  return "other";
}
const sections=[
  {id:"future",title:"다가오는 예약",desc:"가까운 일정부터 · 신청/확정 구분",groups:["ongoing","upcoming"] as Group[]},
  {id:"notes",title:"직원 메모",desc:"최근 작성순 · 내부 공유",groups:["note"] as Group[]},
  {id:"review",title:"상태 확인이 필요한 예약",desc:"예약 시간이 지났지만 완료 처리되지 않은 건 등",groups:["review"] as Group[]},
  {id:"history",title:"지난 이용 및 활동",desc:"최근 활동순 · 완료, 결제, 환불, 상담, 취소",groups:["completed","payment","refund","conversation","cancelled","other"] as Group[]},
];
const filters=[{id:"all",label:"전체"},{id:"future",label:"예정 예약"},{id:"completed",label:"이용 완료"},{id:"note",label:"직원 메모"},{id:"payment",label:"결제·환불"},{id:"conversation",label:"상담"},{id:"cancelled",label:"취소·노쇼"},{id:"review",label:"상태 확인"},{id:"other",label:"기타"}];
function matches(g:Group,filter:string){
  return filter==="all"||g===filter||(filter==="future"&&(g==="upcoming"||g==="ongoing"))||(filter==="payment"&&g==="refund");
}
const timestamp=(t:Activity)=>Date.parse(t.at)||0;
export default function CustomerTimeline({items}:{items:Activity[]}){
  const [filter,setFilter]=useState("all");
  const [limits,setLimits]=useState<Record<string,number>>({});
  const typed=items.map(t=>({t,g:group(t)}));
  return <div className="min-w-0 space-y-4">
    <div className="flex flex-wrap gap-1.5" role="group" aria-label="활동 유형 필터">
      {filters.filter(f=>f.id!=="other"||typed.some(x=>x.g==="other")).map(f=>{
        const count=typed.filter(x=>matches(x.g,f.id)).length;
        return <button type="button" key={f.id} aria-pressed={filter===f.id} onClick={()=>{setFilter(f.id);setLimits({});}}
          className={cx("rounded-md border px-2.5 py-1.5 text-[12px] font-medium whitespace-nowrap",filter===f.id?"bg-navy text-white border-navy":"bg-white text-charcoal-400 border-ivory-400 hover:border-navy hover:text-navy")}>{f.label} <span className="opacity-75 tabular-nums">{count}</span></button>;
      })}
    </div>
    {sections.map(section=>{
      const rows=typed.filter(x=>section.groups.includes(x.g)&&matches(x.g,filter)).sort((a,b)=>section.id==="future"?timestamp(a.t)-timestamp(b.t):timestamp(b.t)-timestamp(a.t));
      if(!rows.length)return null;
      const limit=limits[section.id]??(section.id==="history"?12:6);
      return <section key={section.id} className="rounded-xl border border-ivory-400 bg-white min-w-0">
        <header className="px-3.5 py-3 border-b border-ivory-300 bg-ivory-100 rounded-t-xl">
          <div className="flex flex-wrap items-center gap-2"><h3 className="font-semibold text-navy text-[13px]">{section.title}</h3><span className="text-[11px] text-charcoal-400">{rows.length}건</span></div>
          <p className="text-[11px] text-charcoal-400 mt-0.5">{section.desc}</p>
        </header>
        <ol className="p-3 space-y-2">
          {rows.slice(0,limit).map(({t,g},i)=>{
            const s=styles[g];
            return <li key={t.activity_id||[t.kind,t.source_id,t.at,i].join(":")} className={cx("flex items-start gap-3 rounded-lg border border-l-4 p-3 min-w-0",s.border,s.bg)}>
              <span className={cx("shrink-0 flex items-center justify-center rounded-lg h-8 w-8 bg-white border",s.color,s.border)} aria-hidden="true">{s.icon}</span>
              <div className="flex-1 min-w-0">
                <div className="flex flex-wrap gap-x-2 gap-y-1 items-center">
                  <span className={cx("rounded px-1.5 py-0.5 text-[10.5px] font-semibold border bg-white",s.color,s.border)}>{s.label}</span>
                  {t.kind==="reservation"&&t.status&&<span className={cx("text-[11px] font-medium",s.color)}>{lbl(L.resStatus,t.status)}</span>}
                  <time dateTime={t.at} className="ml-auto text-[11.5px] text-charcoal-400 tabular-nums">{dt(t.at)}</time>
                </div>
                <div className="mt-1 text-[13px] font-semibold text-navy break-words">{t.link?<Link to={t.link} className="hover:underline">{t.title}</Link>:t.title}</div>
                {t.detail&&<div className="mt-0.5 text-[12px] text-charcoal whitespace-pre-wrap break-words">{t.detail}</div>}
                {t.author&&<div className="mt-1 text-[11px] text-charcoal-400">작성자: {t.author}</div>}
                {t.scheduled_at&&t.scheduled_at!==t.at&&<div className="text-[11px] text-charcoal-400">원래 예약일: {dt(t.scheduled_at)}</div>}
                <div className="mt-1 text-[10.5px] text-charcoal-400 break-words">원본 {lbl(L.source,t.source)}{t.source_id?" · "+t.source_id:""}{t.collected_at?" · 수집 "+dt(t.collected_at):""}</div>
              </div>
            </li>;
          })}
        </ol>
        {rows.length>limit&&<div className="px-3 pb-3"><button type="button" className="btn-outline w-full" onClick={()=>setLimits(v=>({...v,[section.id]:limit+20}))}>활동 더 보기 ({rows.length-limit}건 남음)</button></div>}
      </section>;
    })}
    {!typed.some(x=>matches(x.g,filter))&&<div className="rounded-lg border border-ivory-300 p-6 text-center text-sm text-charcoal-400">해당 활동 이력이 없습니다.</div>}
  </div>;
}
