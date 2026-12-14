import { MetricLabel, MetricHint } from "../components/MetricLabel";
import { metricDefinitions } from "../lib/metricDefinitions";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Card, ErrorBox, Loading, PageHeader } from "../components/ui";
import { api, qs } from "../lib/api";
import { won, dt } from "../lib/format";

const fields=[["net","순수납",true],["paid","결제액",true],["refunded","환불액",true],["requested","신규 예약 신청",false],["cancelled","예약 취소",false],["completed","이용 완료",false],["new_customers","신규 고객",false],["new_inquiries","신규 상담",false],["closed_inquiries","완료 상담",false],["performances","공연 일정",false]];
const counts=(v:any)=>v==null?"자료 없음":Number(v).toLocaleString()+"건";
export default function Briefing(){
  const [day,setDay]=useState("");
  const [kind,setKind]=useState("daily");
  const q=useQuery({queryKey:["briefing",day,kind],queryFn:()=>api.get("/reports/briefing"+qs({day,kind})),refetchInterval:60000});
  const d=q.data,p=d?.period,prev=d?.previous;
  return <div id="briefing-print">
    <style>{'@media print { body * { visibility:hidden; } #briefing-print, #briefing-print * {visibility:visible;} #briefing-print {position:absolute;left:0;top:0;width:100%;} #briefing-print .print-hide {display:none!important;} #briefing-print .card {break-inside:avoid;box-shadow:none;} }'}</style>
    <PageHeader en="Management Briefing" title="일일 경영 브리핑" desc="매일 날짜 기준 자동 집계 · AI 호출 없음 · 보고서 공통 양식"
      actions={<div className="flex gap-2 flex-wrap print-hide">
        <select className="input" value={kind} onChange={e=>setKind(e.target.value)}><option value="daily">일일</option><option value="weekly">주간</option><option value="monthly">월간</option></select>
        <input className="input" type="date" aria-label="보고서 기준일" value={day||d?.selected_day||""} max={d?.today} onChange={e=>setDay(e.target.value)}/>
        <button className="btn-outline" onClick={()=>{setDay("");setKind("daily");}}>전일</button>
        <button className="btn-outline" onClick={()=>q.refetch()}>새로고침</button>
        <button className="btn-primary" disabled={!d} onClick={()=>window.print()}>인쇄 / PDF 저장</button>
      </div>}/>
    {q.isLoading&&<Loading/>}{q.error&&<ErrorBox error={q.error}/>}
    {d&&<div className="space-y-4">
      <div className="text-[12px] text-charcoal-400">{d.demo_mode?"[가상 데이터] ":""}{p.start} ~ {p.end_exclusive} (종료일 미포함) · 갱신 {dt(d.generated_at)} · 1분마다 자동 갱신</div>
      <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-5 gap-3">
        {fields.filter(([k])=>k as string in p).map(([k,label,money])=>{
          const v=p[k as string],old=prev[k as string],diff=v!=null&&old!=null?v-old:null;
          return <div className="card p-4" key={k as string}><div className="text-charcoal-400 text-[12px]"><MetricLabel scope="briefing" label={String(label)} extra={"보고 기간: "+p.start+" ~ "+p.end_exclusive+" (종료일 미포함). 증감은 직전 동일 길이 기간과의 차이."}/></div>
            <div className="text-navy font-bold text-xl my-1">{money?won(v):counts(v)}</div>
            <div className="text-[11px] text-charcoal-400">직전 동일 기간 {diff==null?"—":(diff>0?"+":"")+(money?won(diff):counts(diff))}</div></div>;
        })}
      </div>
      {p.facilities&&<Card title={<MetricLabel scope="briefing" label="시설별 예약 가동률 및 순수납"/>} actions={<Link to="/reservations" className="text-gold-700 text-xs print-hide">시설 분석 열기</Link>}>
        <div className="h-[220px]"><ResponsiveContainer><BarChart data={p.facilities.filter((f:any)=>f.rate!=null)}><XAxis dataKey="name" tick={{fontSize:10}}/><YAxis domain={[0,100]} tickFormatter={v=>v+"%"}/><Tooltip formatter={(v:number)=>v+"%"}/><Bar dataKey="rate" name="예약 가동률" fill="#506E62"/></BarChart></ResponsiveContainer></div>
        <div className="overflow-auto"><table className="w-full text-[12px]"><thead><tr>{["시설","예약 가동률","예약시간","운영가능시간","순수납"].map(h=><th key={h} className="th">{h}</th>)}</tr></thead><tbody>{p.facilities.map((f:any)=><tr key={f.id}><td className="td">{f.name}</td><td className="td text-right">{f.rate==null?"—":f.rate+"%"}</td><td className="td text-right">{f.occupied_hours??"—"}</td><td className="td text-right">{f.available_hours??"—"}</td><td className="td text-right">{won(f.net)}</td></tr>)}</tbody></table></div>
      </Card>}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        <Card title="현재 확인할 업무 (보고일 기준 아님)">
          {([["open_inquiries","미처리 상담","/inbox"],["overdue_inquiries","기한 초과 상담","/inbox"],["open_tasks","미완료 업무","/tasks"],["overdue_tasks","기한 초과 업무","/tasks"]] as const).filter(([k])=>k in d.current_status).map(([k,label,url])=><div key={k} className="flex justify-between border-b border-ivory-300 py-2 text-sm"><Link to={url}>{label}</Link><MetricHint text={metricDefinitions.briefing[label]}/><b>{counts(d.current_status[k])}</b></div>)}
        </Card>
        <Card title="데이터 연동 상태 (현재)">
          {(d.current_status.integrations||[]).map((i:any)=><div className="flex justify-between gap-2 text-[12px] py-1.5" key={i.code}><span>{i.name}</span><span>{i.status} · {i.last_success_at?dt(i.last_success_at):"정상 수집 없음"}</span></div>)}
        </Card>
      </div>
      {p.sns&&<Card title={<MetricLabel scope="briefing" label="SNS 채널별 수집 지표 (매출 귀속 제외)"/>}><table className="w-full text-[12px]"><thead><tr>{["채널","일별 기록 수","도달","조회수"].map(x=><th className="th" key={x}><MetricLabel scope="briefing" label={x}/></th>)}</tr></thead><tbody>{p.sns.map((r:any)=><tr key={r.platform}><td className="td">{r.platform}</td><td className="td">{r.observed_days}</td><td className="td">{r.reach??"—"}</td><td className="td">{r.views??"—"}</td></tr>)}</tbody></table>{!p.sns.length&&<p className="text-charcoal-400 text-xs">수집 자료 없음</p>}</Card>}
      <p className="text-[12px] text-charcoal-400">{d.notice} 미연동 또는 자료 미수집 상태에서는 집계값이 실제 영업 실적을 보장하지 않습니다.</p>
    </div>}
  </div>
}
