import { MetricLabel, MetricHint } from "../components/MetricLabel";
import { metricDefinitions } from "../lib/metricDefinitions";
import { useQuery } from "@tanstack/react-query";
import { Info } from "lucide-react";
import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, Cell, Legend, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Badge, Card, GRADE_TONE, Loading, PageHeader } from "../components/ui";
import { api } from "../lib/api";
import { L, lbl, won } from "../lib/format";

const C = ["#24394B", "#B39A6B", "#506E62", "#8FA99E", "#CDB991", "#5B7389", "#BDBDBD"];
const eok = (v: number) => `${(v / 100_000_000).toFixed(1)}억`;

export default function Analytics() {
  const { data, isLoading } = useQuery({ queryKey: ["analytics"], queryFn: () => api.get("/analytics") });
  if (isLoading || !data) return <Loading />;
  const k = data.kpi;
  return (
    <div>
      <PageHeader en="Analytics" title="매출 및 경영분석" desc="최근 12개월 · 결제일 기준 · Asia/Seoul" />
      <div className="flex items-start gap-2 rounded-lg bg-white border border-gold-100 px-3.5 py-2.5 text-[12px] text-charcoal-400 mb-4"><Info size={14} className="text-gold mt-0.5 shrink-0" />{data.notice}</div>
      <div className="grid grid-cols-2 md:grid-cols-5 gap-3 mb-4">
        {[["평균 고객 생애가치", won(k.ltv, true)], ["고객 재방문율", `${k.revisit_rate}%`], ["예약 취소율 (12개월)", `${k.cancel_rate}%`], ["문의→예약 전환율 (30일 내)", k.inquiry_conversion !== null ? `${k.inquiry_conversion}%` : "데이터 없음"], ["교차 서비스 이용률", `${k.cross_use_rate}%`]].map(([l, v]) => (
          <div key={l} className="card px-4 py-3"><div className="text-[11.5px] text-charcoal-400"><MetricLabel scope="analytics" label={l}/></div><div className="text-[20px] font-bold text-navy">{v}</div></div>))}
      </div>
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        <Card title={<MetricLabel scope="analytics" label="월별 매출 (결제 · 환불 · 순매출)"/>}>
          <div className="h-[260px]"><ResponsiveContainer><BarChart data={data.monthly}><CartesianGrid vertical={false} stroke="#EFEBE0" />
            <XAxis dataKey="month" tickFormatter={(m) => m.slice(2)} tick={{ fontSize: 10.5 }} axisLine={false} tickLine={false} /><YAxis tickFormatter={eok} tick={{ fontSize: 10.5 }} axisLine={false} tickLine={false} width={40} />
            <Tooltip formatter={(v: number) => won(v)} /><Legend wrapperStyle={{ fontSize: 11.5 }} />
            <Bar dataKey="net" name="순매출" fill="#24394B" radius={[3, 3, 0, 0]} /><Bar dataKey="refunded" name="환불" fill="#B5523C" radius={[3, 3, 0, 0]} />
          </BarChart></ResponsiveContainer></div>
        </Card>
        <Card title={<MetricLabel scope="analytics" label="시설별 매출 · 예약 시간당 매출"/>}>
          <table className="w-full text-[12.5px]"><thead className="bg-ivory-200"><tr><th className="th">시설</th><th className="th text-right"><MetricLabel scope="analytics" label="순매출"/></th><th className="th text-right"><MetricLabel scope="analytics" label="건수"/></th><th className="th text-right"><MetricLabel scope="analytics" label="시간당 매출"/></th></tr></thead>
            <tbody>{data.by_facility.map((f: any) => <tr key={f.name}><td className="td">{f.name}</td><td className="td text-right">{won(f.net, true)}</td><td className="td text-right">{f.cnt.toLocaleString()}</td><td className="td text-right">{won(f.per_hour)}</td></tr>)}</tbody></table>
        </Card>
        <Card title={<MetricLabel scope="analytics" label="고객 유형별 매출"/>}>
          <div className="flex items-center gap-4"><div className="h-[210px] w-[210px]"><ResponsiveContainer><PieChart>
            <Pie data={data.by_customer_type} dataKey="net" nameKey="type" innerRadius={55} outerRadius={92} stroke="none">{data.by_customer_type.map((_: any, i: number) => <Cell key={i} fill={C[i % C.length]} />)}</Pie>
            <Tooltip formatter={(v: number) => won(v, true)} /></PieChart></ResponsiveContainer></div>
            <ul className="text-[12.5px] space-y-1.5">{data.by_customer_type.map((t: any, i: number) => <li key={t.type} className="flex gap-2 items-center"><span className="h-2.5 w-2.5 rounded-full" style={{ background: C[i % C.length] }} />{t.type}<b className="text-navy ml-2">{won(t.net, true)}</b></li>)}</ul></div>
        </Card>
        <Card title={<MetricLabel scope="analytics" label="예약 채널별 · 신규/기존 고객 매출"/>}>
          <div className="grid grid-cols-2 gap-4 text-[12.5px]">
            <ul className="space-y-2">{data.by_channel.map((c: any) => <li key={c.channel} className="flex justify-between"><span>{lbl(L.channel, c.channel)}</span><b className="text-navy">{won(c.net, true)}</b></li>)}</ul>
            <ul className="space-y-2">{data.new_vs_existing.map((c: any) => <li key={c.seg} className="flex justify-between"><span>{c.seg}</span><b className="text-navy">{won(c.net, true)}</b></li>)}</ul>
          </div>
        </Card>
        <Card title={<MetricLabel scope="analytics" label="고객별 누적 매출 TOP 10"/>}>
          <table className="w-full text-[12.5px]"><tbody>{data.top_customers.map((c: any, i: number) => (
            <tr key={c.id}><td className="td w-6 text-gold-600 font-serif">{i + 1}</td><td className="td"><Link to={`/customers/${c.id}`} className="text-navy hover:underline">{c.name}</Link> <span className="text-charcoal-300">{c.crm_no}</span></td>
              <td className="td"><Badge tone={GRADE_TONE[c.grade]}>{c.grade}</Badge></td><td className="td text-right">{c.reservation_count}회</td><td className="td text-right font-medium">{won(c.total_amount)}</td></tr>))}</tbody></table>
        </Card>
        <Card title={<MetricLabel scope="analytics" label="캠페인 전환 및 매출 기여"/>}><p className="text-charcoal-400 text-[12px]">예약 전환 추적 데이터 확보 전까지 미집계합니다.</p></Card>
      </div>
    </div>
  );
}
