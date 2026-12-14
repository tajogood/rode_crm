import { MetricLabel, MetricHint } from "../components/MetricLabel";
import { metricDefinitions } from "../lib/metricDefinitions";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Bar, CartesianGrid, Cell, ComposedChart, Line, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Card, Change, ErrorBox, INTEG_TONE, IntegStatus, Kpi, Loading, NotConnected, PageHeader, cx } from "../components/ui";
import { api, qs } from "../lib/api";
import { L, ago, compact, lbl, n, won } from "../lib/format";

const PIE_COLORS = ["#24394B", "#B39A6B", "#506E62", "#8FA99E", "#CDB991", "#5B7389", "#BDBDBD", "#E4DED0"];

export default function Dashboard() {
  const [period, setPeriod] = useState("30d");
  const [facility, setFacility] = useState("");
  const [ctype, setCtype] = useState("");
  const [channel, setChannel] = useState("");
  const { data: meta } = useQuery({ queryKey: ["meta"], queryFn: () => api.get("/meta") });
  const { data, isLoading, error } = useQuery({
    queryKey: ["dashboard", period, facility, ctype, channel],
    queryFn: () => api.get(`/dashboard${qs({ period, facility_id: facility, customer_type: ctype, channel })}`),
  });
  const periodLabel = { "7d": "최근 7일", "30d": "최근 30일", "90d": "최근 90일", "12m": "최근 12개월" }[period];
  const k = data?.kpis;
  const inflowTotal = (data?.inflow ?? []).reduce((s: number, x: any) => s + x.cnt, 0);
  const inflow = (data?.inflow ?? []).slice(0, 5).map((x: any) => ({ name: lbl(L.channel, x.channel), value: x.cnt }));
  const rest = (data?.inflow ?? []).slice(5).reduce((s: number, x: any) => s + x.cnt, 0);
  if (rest) inflow.push({ name: "기타", value: rest });
  const maxSns = Math.max(1, ...(data?.sns_channels ?? []).map((c: any) => c.metric || 0));

  return (
    <div>
      <PageHeader en="Business Overview" title="경영 대시보드" desc="고객, 시설 운영 및 디지털 마케팅 종합 현황 · 기준 Asia/Seoul"
        actions={<>
          <Link to="/briefing" className="btn-outline">일일 경영 브리핑</Link>
          <select className="input" value={facility} onChange={(e) => setFacility(e.target.value)} aria-label="시설 필터">
            <option value="">전체 시설</option>
            {meta?.facilities?.map((f: any) => <option key={f.id} value={f.id}>{f.name}</option>)}
          </select>
          <select className="input" value={ctype} onChange={(e) => setCtype(e.target.value)} aria-label="고객 유형 필터">
            <option value="">전체 고객 유형</option>
            {meta?.lookups?.customer_type?.map((t: any) => <option key={t.code} value={t.code}>{t.label}</option>)}
          </select>
          <select className="input" value={channel} onChange={(e) => setChannel(e.target.value)} aria-label="예약 채널 필터">
            <option value="">전체 채널</option>
            {["homepage", "naver", "phone", "visit", "email"].map((c) => <option key={c} value={c}>{lbl(L.channel, c)}</option>)}
          </select>
          <select className="input bg-ivory-300 border-transparent font-medium text-navy" value={period} onChange={(e) => setPeriod(e.target.value)} aria-label="기간">
            <option value="7d">최근 7일</option><option value="30d">최근 30일</option><option value="90d">최근 90일</option><option value="12m">최근 12개월</option>
          </select>
        </>} />
      {isLoading && <Loading />}
      {error && <ErrorBox error={error} />}
      {k && (
        <div className="space-y-4">
          <div className="grid grid-cols-2 xl:grid-cols-4 gap-4">
            <Kpi to="/customers" label="통합 고객" metricHint={metricDefinitions.dashboard["통합 고객"]} value={`${n(k.total_customers.value)}명`}
              sub={<>신규 {n(k.new_customers.value)}명 · <Change v={k.new_customers.change} suffix="직전 기간 대비" /></>} tone="up" />
            <Kpi to="/reservations" label={`예약 (${periodLabel})`} metricHint={metricDefinitions.dashboard["예약"]} value={`${n(k.reservations.value)}건`} sub={<Change v={k.reservations.change} suffix="직전 기간 대비" />}
              tone={(k.reservations.change ?? 0) >= 0 ? "up" : "down"} />
            <Kpi to="/analytics" label={`매출 (${periodLabel})`} metricHint={metricDefinitions.dashboard["매출"]} value={won(k.revenue.value, true)} hint={k.revenue.note}
              sub={<><Change v={k.revenue.change} suffix="직전 기간 대비" /> · 추정</>} tone={(k.revenue.change ?? 0) >= 0 ? "up" : "down"} />
            <Kpi to="/social" label="SNS 도달 (Instagram)" metricHint={metricDefinitions.dashboard["SNS 도달 (Instagram)"]} value={compact(k.sns_reach.value)} hint={k.sns_reach.note}
              sub={<Change v={k.sns_reach.change} suffix="직전 기간 대비" />} tone={(k.sns_reach.change ?? 0) >= 0 ? "up" : "down"} />
          </div>

          <div className="grid grid-cols-2 md:grid-cols-4 xl:grid-cols-6 gap-3">
            <Kpi label="활성 고객" metricHint={metricDefinitions.dashboard["활성 고객"]} value={n(k.active_customers.value)} sub="최근 90일 이용" to="/customers?sort=last_visit_at" />
            <Kpi label="재방문율" metricHint={metricDefinitions.dashboard["재방문율"]} value={k.revisit_rate.value !== null ? `${k.revisit_rate.value}%` : "데이터 없음"} sub="2회 이상 이용 고객" />
            <Kpi label="우수 고객" metricHint={metricDefinitions.dashboard["우수 고객"]} value={n(k.vip_customers.value)} sub="VIP · 골드" to="/customers?grade=VIP,골드" />
            <Kpi label="대관 신청" metricHint={metricDefinitions.dashboard["대관 신청"]} value={n(k.rental_requests.value)} sub={periodLabel} to="/reservations" />
            <Kpi label="예약 취소율" metricHint={metricDefinitions.dashboard["예약 취소율"]} value={k.cancel_rate.value !== null ? `${k.cancel_rate.value}%` : "데이터 없음"} sub={periodLabel} />
            <Kpi label="평균 이용금액" metricHint={metricDefinitions.dashboard["평균 이용금액"]} value={won(k.avg_spend.value, true)} sub="결제 고객 1인당" />
            <Kpi label="신규 상담" metricHint={metricDefinitions.dashboard["신규 상담"]} value={n(k.new_conversations.value)} sub={<Change v={k.new_conversations.change} suffix="직전 기간 대비" />} to="/inbox" />
            <Kpi label="미처리 상담" metricHint={metricDefinitions.dashboard["미처리 상담"]} value={n(k.open_conversations.value)} sub={`기한 초과 ${k.open_conversations.overdue}건`} tone="down" to="/inbox?status=open" />
            <Kpi label="Instagram 팔로워" metricHint={metricDefinitions.dashboard["Instagram 팔로워"]} value={n(k.sns_followers.value)} sub={k.sns_followers.change_abs !== null ? `+${n(k.sns_followers.change_abs)} (${periodLabel})` : undefined} tone="up" to="/social" />
            <Kpi label="캠페인 예약 전환율" metricHint={metricDefinitions.dashboard["캠페인 예약 전환율"]} value="미집계" sub="전환 추적 데이터 확보 후" to="/campaigns" />
            <div className="card px-4 py-3.5" title={k.web_visitors.note}>
              <div className="text-[12px] text-charcoal-400"><MetricLabel scope="dashboard" label="홈페이지 방문자"/></div>
              <NotConnected desc="GA4 설치 확인 전 · 0 아님" />
            </div>
            <div className="card px-4 py-3.5">
              <div className="text-[12px] text-charcoal-400">기준</div>
              <div className="text-[12px] text-navy mt-1 leading-relaxed">매출: 결제−환불<br />회계 미연동 추정치</div>
            </div>
          </div>

          <div className="grid grid-cols-1 xl:grid-cols-[1.75fr_1fr] gap-4">
            <Card title={<MetricLabel scope="dashboard" label="매출 및 예약 추이"/>} actions={<span className="text-[11.5px] text-charcoal-400">최근 8개월 · 막대 매출 / 선 예약 건수</span>}>
              <div className="h-[260px]">
                <ResponsiveContainer>
                  <ComposedChart data={data.trend} margin={{ top: 10, right: 8, left: 0, bottom: 0 }}>
                    <CartesianGrid vertical={false} stroke="#EFEBE0" />
                    <XAxis dataKey="month" tickFormatter={(m) => `${Number(m.slice(5))}월`} tick={{ fontSize: 11, fill: "#6B6B6B" }} axisLine={false} tickLine={false} />
                    <YAxis yAxisId="l" tickFormatter={(v) => `${Math.round(v / 10_000_000) / 10}억`} tick={{ fontSize: 11, fill: "#8F8F8F" }} axisLine={false} tickLine={false} width={44} />
                    <YAxis yAxisId="r" orientation="right" tick={{ fontSize: 11, fill: "#8F8F8F" }} axisLine={false} tickLine={false} width={36} />
                    <Tooltip formatter={(v: number, name) => (name === "revenue" ? [won(v), "순매출"] : [`${v}건`, "예약"])} labelFormatter={(m) => `${m}`} />
                    <Bar yAxisId="l" dataKey="revenue" fill="#B39A6B" radius={[3, 3, 0, 0]} barSize={26} />
                    <Line yAxisId="r" dataKey="reservations" stroke="#506E62" strokeWidth={2.2} dot={{ r: 3, fill: "#506E62" }} />
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
            </Card>
            <Card title={<MetricLabel scope="dashboard" label="고객 유입 채널"/>} actions={<span className="text-[11.5px] text-charcoal-400">최근 12개월 신규 고객</span>}>
              <div className="flex items-center gap-4">
                <div className="relative h-[190px] w-[190px] shrink-0">
                  <ResponsiveContainer>
                    <PieChart>
                      <Pie data={inflow} dataKey="value" innerRadius={58} outerRadius={86} paddingAngle={1.5} stroke="none">
                        {inflow.map((_: any, i: number) => <Cell key={i} fill={PIE_COLORS[i % PIE_COLORS.length]} />)}
                      </Pie>
                      <Tooltip formatter={(v: number) => [`${v}명`]} />
                    </PieChart>
                  </ResponsiveContainer>
                  <div className="absolute inset-0 grid place-items-center pointer-events-none">
                    <div className="text-center"><div className="text-[20px] font-bold text-navy">{inflowTotal.toLocaleString()}</div><div className="text-[11px] text-charcoal-400">명</div></div>
                  </div>
                </div>
                <ul className="space-y-2 text-[12.5px] flex-1">
                  {inflow.map((x: any, i: number) => (
                    <li key={x.name} className="flex items-center gap-2">
                      <span className="h-2.5 w-2.5 rounded-full" style={{ background: PIE_COLORS[i % PIE_COLORS.length] }} />
                      <span className="flex-1 text-charcoal">{x.name}</span>
                      <span className="text-charcoal-400">{Math.round((x.value / Math.max(inflowTotal, 1)) * 100)}%</span>
                    </li>
                  ))}
                </ul>
              </div>
            </Card>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            <Card title="채널별 데이터 현황" actions={<Link to="/integrations" className="text-[12px] text-gold-600 hover:underline">연동센터</Link>}>
              <ul className="space-y-2.5">
                {data.integrations.map((i: any) => (
                  <li key={i.code} className="flex items-center gap-2 text-[12.5px]">
                    <span className={cx("h-2 w-2 rounded-full", {
                      forest: "bg-forest", blue: "bg-[#2F5A80]", amber: "bg-gold", red: "bg-[#B5523C]", gray: "bg-charcoal-200", navy: "bg-navy",
                    }[INTEG_TONE[i.status] || "gray"])} />
                    <span className="flex-1 truncate">{i.name}</span>
                    <IntegStatus status={i.status} />
                  </li>
                ))}
              </ul>
            </Card>
            <Card title={<MetricLabel scope="dashboard" label="SNS 마케팅 성과"/>} actions={<span className="text-[11px] text-charcoal-400">채널별 공식 지표 · 합산 안 함</span>}>
              <ul className="space-y-4">
                {data.sns_channels.map((c: any, i: number) => (
                  <li key={c.platform}>
                    <div className="flex justify-between text-[12.5px] mb-1.5">
                      <span>{lbl(L.platform, c.platform)} <span className="text-charcoal-300 text-[11px]">{c.metric_label}</span></span>
                      <span className="font-medium text-navy">{c.connected ? c.metric.toLocaleString() : "미연동"}</span>
                    </div>
                    <div className="h-2 rounded-full bg-ivory-300 overflow-hidden">
                      <div className="h-full rounded-full" style={{ width: c.connected ? `${(c.metric / maxSns) * 100}%` : "0%", background: ["#B39A6B", "#506E62", "#8F8F8F", "#BDBDBD"][i] }} />
                    </div>
                  </li>
                ))}
              </ul>
            </Card>
            <Card title={<>{`시설별 가동률 (${periodLabel})`}<MetricHint text={metricDefinitions.dashboard["시설별 가동률"]}/></>} actions={<span className="text-[11px] text-charcoal-400">예약 점유 · 휴관·점검 반영</span>}>
              <ul className="space-y-2.5">
                {data.utilization.map((u: any) => (
                  <li key={u.name}>
                    <div className="flex justify-between text-[12.5px] mb-1"><span>{u.name}</span><span className="text-navy font-medium">{u.rate == null ? "—" : u.rate + "%"}</span></div>
                    <div className="h-1.5 rounded-full bg-ivory-300"><div className="h-full rounded-full bg-navy" style={{ width: `${Math.min(u.rate ?? 0, 100)}%` }} /></div>
                  </li>
                ))}
              </ul>
            </Card>
          </div>
          <p className="text-[11.5px] text-charcoal-300">마지막 갱신 {ago(new Date().toISOString())} · KPI 카드를 클릭하면 상세 목록으로 이동합니다.</p>
        </div>
      )}
    </div>
  );
}
