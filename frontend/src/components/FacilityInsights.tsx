import { MetricLabel } from "./MetricLabel";
import { useQuery } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, qs } from "../lib/api";
import { won } from "../lib/format";
import { Card, ErrorBox, Loading } from "./ui";

const DAYS = ["월","화","수","목","금","토","일"];
const pct = (v: number | null) => v == null ? "—" : v.toFixed(1) + "%";
const money = (v: number | null) => v == null ? "—" : won(v);
export default function FacilityInsights({ filters }: { filters: Record<string, unknown> }) {
  const q = useQuery({ queryKey: ["facility-insights",filters], queryFn: () => api.get("/facility-insights"+qs(filters)) });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const d = q.data;
  if (!d) return null;
  const hours = Array.from({length:24},(_,i)=>i).filter(h=>d.heatmap.some((c:any)=>c.hour===h && c.rate!=null));
  return <div className="space-y-4 mb-4">
    <p className="text-[12px] text-charcoal-400">{d.demo_mode ? "[가상 데이터] " : ""}{d.notice} 시설·월 필터 적용.</p>
    <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
      <Card title={<MetricLabel scope="facility" label="시설별 예약 가동률"/>}>
        <div style={{height:Math.max(220,d.facilities.length*28)}}><ResponsiveContainer>
          <BarChart data={d.facilities.filter((f:any)=>f.rate!=null)} layout="vertical" margin={{left:12,right:18}}>
            <CartesianGrid strokeDasharray="3 3" horizontal={false}/><XAxis type="number" domain={[0,100]} tickFormatter={v=>v+"%"}/>
            <YAxis type="category" dataKey="name" width={112} tick={{fontSize:11}}/>
            <Tooltip formatter={(v:number)=>[pct(v),"예약 가동률"]}/><Bar dataKey="rate" fill="#506E62" radius={[0,4,4,0]} barSize={14}/>
          </BarChart></ResponsiveContainer></div>
      </Card>
      <Card title={<MetricLabel scope="facility" label="요일·시간별 예약 가동률 (%)"/>}>
        <div className="overflow-x-auto"><table className="w-full text-[11px] border-separate border-spacing-1">
          <thead><tr><th>요일</th>{hours.map(h=><th key={h}>{h}시</th>)}</tr></thead>
          <tbody>{DAYS.map((day,i)=><tr key={day}><th>{day}</th>{hours.map(h=>{
            const c=d.heatmap.find((x:any)=>x.dow===i+1&&x.hour===h);
            const v=c?.rate;
            return <td key={h} className="text-center rounded p-1 min-w-[35px]" title={day+" "+h+"시 · "+(c?.occupied_hours??0)+" / "+(c?.available_hours??0)+"시간"}
              style={{background:v==null?"#eee":v>=75?"#365D50":v>=50?"#8FA99E":v>=25?"#C5D3C6":"#F2EDE2",color:v!=null&&v>=75?"white":"#24394B"}}>{v==null?"—":Math.round(v)}</td>;
          })}</tr>)}</tbody>
        </table></div>
        <p className="text-[11px] text-charcoal-400 mt-2">0%는 운영 가능하지만 예약 없음, —는 운영시간 없음 또는 산출 불가. 중복·휴관 시간은 제외.</p>
      </Card>
    </div>
    {d.financial_visible && <><Card title={<MetricLabel scope="facility" label="시설별 순수납 비교 (결제 − 환불)"/>}>
      <div style={{height:Math.max(220,d.facilities.length*26)}}><ResponsiveContainer>
        <BarChart data={d.facilities.filter((f:any)=>f.net!=null)} layout="vertical" margin={{left:12,right:22}}>
          <CartesianGrid strokeDasharray="3 3" horizontal={false}/><XAxis type="number" tickFormatter={v=>Math.round(v/10000)+"만"}/>
          <YAxis type="category" dataKey="name" width={112} tick={{fontSize:11}}/>
          <Tooltip formatter={(v:number)=>[money(v),"순수납"]}/><Bar dataKey="net" fill="#B39A6B" radius={[0,4,4,0]} barSize={14}/>
        </BarChart></ResponsiveContainer></div>
    </Card>
    <Card title={<MetricLabel scope="facility" label="시설별 수납 및 공간 수익성 참고 지표"/>}>
      <div className="overflow-x-auto"><table className="w-full text-[12px]">
        <thead><tr>{["시설","운영 가능(h)","예약 점유(h)","가동률","결제","환불","순수납","운영 가능 시간당 순수납"].map(h=><th className="th" key={h}><MetricLabel scope="facility" label={h}/></th>)}</tr></thead>
        <tbody>{d.facilities.map((f:any)=><tr key={f.id}><td className="td">{f.name}</td>
          <td className="td text-right">{f.available_hours??"—"}</td><td className="td text-right">{f.occupied_hours??"—"}</td>
          <td className="td text-right">{pct(f.rate)}</td><td className="td text-right">{money(f.paid)}</td>
          <td className="td text-right">{money(f.refunded)}</td><td className="td text-right">{money(f.net)}</td>
          <td className="td text-right">{money(f.net_per_available_hour)}</td></tr>)}</tbody>
      </table></div>
      <p className="text-[11px] text-charcoal-400 mt-2">수납 자료가 없으면 —로 표시. 운영비·인건비 등 원가 미연동으로 이익률은 산출하지 않습니다.</p>
    </Card></>}
  </div>;
}
