import { MetricLabel, MetricHint } from "../components/MetricLabel";
import { metricDefinitions } from "../lib/metricDefinitions";
import { useQuery } from "@tanstack/react-query";
import { Info } from "lucide-react";
import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Badge, Card, Loading, PageHeader, Poster, cx } from "../components/ui";
import { api, qs } from "../lib/api";
import { L, compact, date, lbl } from "../lib/format";

const DOW = ["월", "화", "수", "목", "금", "토", "일"];

export default function Social() {
  const [period, setPeriod] = useState("30d");
  const { data, isLoading } = useQuery({ queryKey: ["social", period], queryFn: () => api.get(`/social/overview${qs({ period })}`) });
  const top = useQuery({ queryKey: ["social-top"], queryFn: () => api.get(`/social/posts${qs({ platform: "instagram", sort: "views", size: 10 })}`) });
  if (isLoading || !data) return <Loading />;
  const igTrend = data.trend.filter((t: any) => t.platform === "instagram");
  const hours = [9, 12, 18, 19, 20, 21];
  return (
    <div>
      <PageHeader en="Social Media" title="SNS 통합관리" desc="운영 중인 SNS 채널의 성과를 통합 조회합니다."
        actions={<select className="input" value={period} onChange={(e) => setPeriod(e.target.value)} aria-label="기간">
          <option value="30d">최근 30일</option><option value="90d">최근 90일</option><option value="12m">최근 12개월</option></select>} />
      <div className="flex items-start gap-2 rounded-lg bg-white border border-gold-100 px-3.5 py-2.5 text-[12px] text-charcoal-400 mb-4"><Info size={14} className="text-gold mt-0.5 shrink-0" />{data.notice}</div>
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4 mb-4">
        {data.accounts.map((a: any) => (
          <div key={a.id} className={cx("card p-4", !a.connected && "opacity-70")}>
            <div className="flex items-center justify-between">
              <div className="font-semibold text-navy">{lbl(L.platform, a.platform)}</div>
              <Badge tone={a.connected ? (a.status === "데모" ? "blue" : "amber") : "gray"}>{a.status}</Badge>
            </div>
            <div className="text-[11.5px] text-charcoal-400">{a.handle}</div>
            {a.connected ? (
              <>
                <div className="mt-3 text-[24px] font-bold text-navy leading-none">{a.followers?.toLocaleString() ?? "-"}<span className="text-[12px] font-medium text-charcoal-400 ml-1">{a.follower_label}<MetricHint text={metricDefinitions.social["팔로워"]}/></span></div>
                <div className="text-[11.5px] text-forest mt-1">{a.growth !== null ? `+${a.growth.toLocaleString()} (${a.growth_rate}%)` : "-"}</div>
                <div className="grid grid-cols-3 gap-2 mt-3 text-[11.5px]">
                  <div><div className="text-charcoal-400"><MetricLabel scope="social" label="콘텐츠"/></div><b className="text-navy">{a.posts}</b></div>
                  <div><div className="text-charcoal-400"><MetricLabel scope="social" label="조회"/></div><b className="text-navy">{compact(a.views)}</b></div>
                  <div><div className="text-charcoal-400"><MetricLabel scope="social" label="도달"/></div><b className="text-navy">{a.reach ? compact(a.reach) : "미제공"}</b></div>
                </div>
              </>
            ) : <div className="mt-3 text-[12.5px] text-charcoal-400">채널 운영 여부 확인 후 YouTube Data/Analytics API로 연동합니다.</div>}
          </div>
        ))}
      </div>
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4 mb-4">
        <Card title={<MetricLabel scope="social" label="Instagram 팔로워·도달 추이 (주간, 최근 6개월)"/>}>
          <div className="h-[240px]"><ResponsiveContainer>
            <LineChart data={igTrend}><CartesianGrid vertical={false} stroke="#EFEBE0" />
              <XAxis dataKey="wk" tickFormatter={(w) => w.slice(5)} tick={{ fontSize: 10.5 }} axisLine={false} tickLine={false} />
              <YAxis yAxisId="l" tick={{ fontSize: 10.5 }} axisLine={false} tickLine={false} width={48} domain={["dataMin - 100", "dataMax + 100"]} />
              <YAxis yAxisId="r" orientation="right" tickFormatter={compact} tick={{ fontSize: 10.5 }} axisLine={false} tickLine={false} width={40} />
              <Tooltip /><Line yAxisId="l" dataKey="followers" name="팔로워" stroke="#24394B" strokeWidth={2} dot={false} />
              <Line yAxisId="r" dataKey="reach" name="주간 도달" stroke="#B39A6B" strokeWidth={2} dot={false} />
            </LineChart></ResponsiveContainer></div>
        </Card>
        <Card title={<MetricLabel scope="social" label="콘텐츠 유형별 평균 성과 (Instagram)"/>}>
          <div className="h-[240px]"><ResponsiveContainer>
            <BarChart data={data.by_type.map((t: any) => ({ ...t, name: lbl(L.postType, t.post_type) }))}><CartesianGrid vertical={false} stroke="#EFEBE0" />
              <XAxis dataKey="name" tick={{ fontSize: 11.5 }} axisLine={false} tickLine={false} /><YAxis tickFormatter={compact} tick={{ fontSize: 10.5 }} axisLine={false} tickLine={false} width={40} />
              <Tooltip /><Bar dataKey="avg_views" name="평균 조회" fill="#24394B" radius={[3, 3, 0, 0]} /><Bar dataKey="avg_reach" name="평균 도달" fill="#B39A6B" radius={[3, 3, 0, 0]} />
            </BarChart></ResponsiveContainer></div>
          <div className="flex gap-4 text-[12px] text-charcoal-400">{data.by_type.map((t: any) => <span key={t.post_type}>{lbl(L.postType, t.post_type)} 참여율 <b className="text-navy">{t.er}%</b></span>)}</div>
        </Card>
      </div>
      <div className="grid grid-cols-1 xl:grid-cols-[1.4fr_1fr] gap-4">
        <Card title={<MetricLabel scope="social" label="인기 콘텐츠 TOP 10 (조회수 · Instagram 공식 지표)"/>}>
          {top.isLoading ? <Loading /> : (
            <ul className="divide-y divide-ivory-300">{top.data?.items.map((p: any, i: number) => (
              <li key={p.id} className="flex items-center gap-3 py-2">
                <span className="w-5 text-center font-serif text-[16px] text-gold-600">{i + 1}</span>
                <Poster theme={p.theme} title="" small />
                <div className="flex-1 min-w-0"><a href={p.url} target="_blank" rel="noreferrer" className="text-[12.5px] font-medium text-navy hover:underline truncate block">{p.title}</a>
                  <div className="text-[11px] text-charcoal-400">{lbl(L.postType, p.type)} · {date(p.posted_at)}</div></div>
                <div className="text-right text-[11.5px]"><div className="font-semibold text-navy">{p.views?.toLocaleString()}</div><div className="text-charcoal-400">참여율 {p.engagement_rate}%</div></div>
              </li>))}</ul>
          )}
        </Card>
        <div className="space-y-4">
          <Card title={<MetricLabel scope="social" label="게시 요일·시간대별 평균 참여율"/>}>
            <table className="text-[11px] border-separate border-spacing-[3px] w-full">
              <thead><tr><th />{hours.map((h) => <th key={h} className="font-normal text-charcoal-400">{h}시</th>)}</tr></thead>
              <tbody>{DOW.map((d, i) => <tr key={d}><td className="text-charcoal-400 pr-1">{d}</td>{hours.map((h) => {
                const c = data.heatmap.find((x: any) => x.dow === i + 1 && x.hour === h);
                const er = c?.er ?? 0;
                return <td key={h} title={c ? `${c.posts}건 · ${er}%` : "게시 없음"} className="h-7 rounded text-center" style={{ background: c ? `rgba(80,110,98,${Math.min(0.15 + er / 14, 0.95)})` : "#F7F5EF", color: er > 7 ? "white" : "#292929" }}>{c ? er.toFixed(1) : ""}</td>;
              })}</tr>)}</tbody>
            </table>
          </Card>
          <Card title={<MetricLabel scope="social" label="콘텐츠 주제별 평균 도달"/>}>
            <ul className="space-y-2">{data.by_tag.map((t: any) => (
              <li key={t.tag} className="text-[12.5px]"><div className="flex justify-between mb-1"><span>#{t.tag} <span className="text-charcoal-300">({t.posts})</span></span><b className="text-navy">{t.avg_reach.toLocaleString()}</b></div>
                <div className="h-1.5 bg-ivory-300 rounded-full"><div className="h-full bg-gold rounded-full" style={{ width: `${(t.avg_reach / data.by_tag[0].avg_reach) * 100}%` }} /></div></li>))}</ul>
          </Card>
        </div>
      </div>
    </div>
  );
}
