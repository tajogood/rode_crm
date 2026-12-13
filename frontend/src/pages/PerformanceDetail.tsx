import { useQuery } from "@tanstack/react-query";
import { ExternalLink } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { Badge, CONV_TONE, Card, Empty, Loading, NotConnected, PageHeader, Poster } from "../components/ui";
import { api } from "../lib/api";
import { L, date, dt, lbl, won } from "../lib/format";

export default function PerformanceDetail() {
  const { id } = useParams();
  const { data: p, isLoading } = useQuery({ queryKey: ["perf", id], queryFn: () => api.get(`/performances/${id}`) });
  if (isLoading || !p) return <Loading />;
  const reach = p.sns_posts.reduce((s: number, x: any) => s + (x.platform === "instagram" ? x.reach || 0 : 0), 0);
  return (
    <div>
      <PageHeader en="Performance" title={p.title} desc={`${dt(p.starts_at)} · ${p.venue} · ${p.type} · 출처 ${lbl(L.source, p.source)} ${p.external_id}`}
        actions={<>
          <Link to="/performances" className="btn-outline">목록</Link>
          {p.detail_url && <a className="btn-outline" href={p.detail_url} target="_blank" rel="noreferrer">홈페이지 상세 <ExternalLink size={13} /></a>}
          <Link to="/campaigns" className="btn-primary">홍보 캠페인 만들기</Link>
        </>} />
      <div className="grid grid-cols-1 xl:grid-cols-[220px_1fr] gap-5">
        <div className="space-y-3">
          <Poster theme={p.poster_theme} title={p.title} />
          <Card title="공연 정보" bodyClass="text-[12.5px] space-y-1.5">
            <div><span className="text-charcoal-400">출연</span> {p.artists.join(", ")}</div>
            <div><span className="text-charcoal-400">주최</span> {p.organizer}</div>
            {p.rental_customer && <div><span className="text-charcoal-400">대관 고객</span> <Link className="text-navy underline" to={`/customers/${p.rental_customer.id}`}>{p.rental_customer.name}</Link></div>}
            <div><span className="text-charcoal-400">장르</span> {p.genre}</div>
          </Card>
        </div>
        <div className="space-y-4">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            <div className="card px-4 py-3"><div className="text-[11.5px] text-charcoal-400">티켓 판매</div>
              {p.ticket_stats.available ? <div className="text-[20px] font-bold text-navy">{p.ticket_stats.sold}/{p.ticket_stats.seats}석</div> : <NotConnected label="데이터 없음" desc={p.ticket_stats.note} />}</div>
            <div className="card px-4 py-3"><div className="text-[11.5px] text-charcoal-400">연결된 SNS 콘텐츠</div><div className="text-[20px] font-bold text-navy">{p.sns_posts.length}건</div></div>
            <div className="card px-4 py-3"><div className="text-[11.5px] text-charcoal-400">Instagram 도달 합계</div><div className="text-[20px] font-bold text-navy">{reach.toLocaleString()}</div></div>
            <div className="card px-4 py-3"><div className="text-[11.5px] text-charcoal-400">고객 문의</div><div className="text-[20px] font-bold text-navy">{p.inquiries.length}건</div></div>
          </div>
          <Card title="홍보 콘텐츠 반응">
            {p.sns_posts.length === 0 ? <Empty title="연결된 콘텐츠가 없습니다." desc="콘텐츠 관리에서 게시물을 이 공연과 연결하세요." /> : (
              <table className="w-full text-[12.5px]"><thead className="bg-ivory-200"><tr>{["채널", "콘텐츠", "게시일", "조회", "도달", "참여율(CRM)"].map((h) => <th key={h} className="th">{h}</th>)}</tr></thead>
                <tbody>{p.sns_posts.map((x: any) => <tr key={x.id}><td className="td">{lbl(L.platform, x.platform)}</td><td className="td max-w-[320px] truncate">{x.title}</td><td className="td">{date(x.posted_at)}</td>
                  <td className="td">{x.views?.toLocaleString() ?? "-"}</td><td className="td">{x.reach?.toLocaleString() ?? "-"}</td><td className="td">{x.engagement_rate ?? "-"}{x.engagement_rate !== null && "%"}</td></tr>)}</tbody></table>
            )}
          </Card>
          <div className="grid lg:grid-cols-2 gap-4">
            <Card title="관련 캠페인">
              {p.campaigns.length === 0 ? <Empty title="캠페인 없음" /> : <ul className="space-y-2 text-[12.5px]">{p.campaigns.map((c: any) => (
                <li key={c.id} className="flex justify-between"><span>{c.name} <Badge>{lbl(L.campaignStatus, c.status)}</Badge></span><span className="text-charcoal-400">예약 {c.reservation_count} · {won(c.attributed_revenue, true)}</span></li>))}</ul>}
            </Card>
            <Card title="고객 문의">
              {p.inquiries.length === 0 ? <Empty title="문의 없음" /> : <ul className="space-y-1.5 text-[12.5px]">{p.inquiries.map((c: any) => (
                <li key={c.id}><Link className="flex justify-between gap-2 hover:text-navy" to={`/inbox?id=${c.id}`}><span className="truncate">{c.subject}</span><Badge tone={CONV_TONE[c.status]}>{lbl(L.convStatus, c.status)}</Badge></Link></li>))}</ul>}
            </Card>
          </div>
        </div>
      </div>
    </div>
  );
}
