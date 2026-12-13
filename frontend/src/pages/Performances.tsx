import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Badge, Loading, PageHeader, Pagination, Poster, Tabs } from "../components/ui";
import { api, qs } from "../lib/api";
import { dt } from "../lib/format";

const TYPE_TONE: Record<string, string> = { 자체기획: "gold", 대관공연: "navy", 마스터클래스: "forest", 콩쿠르: "amber" };

export default function Performances() {
  const [when, setWhen] = useState<"upcoming" | "past">("upcoming");
  const [type, setType] = useState("");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const params = { when, type, q, page, size: 24 };
  const { data, isLoading } = useQuery({ queryKey: ["perfs", params], queryFn: () => api.get(`/performances${qs(params)}`) });
  return (
    <div>
      <PageHeader en="Performances" title="공연관리" desc="기존 홈페이지에 등록된 공연을 수집해 SNS 콘텐츠·캠페인·고객 문의와 연결합니다. (예매 시스템은 개발하지 않음)" />
      <div className="flex flex-wrap gap-2 mb-4 items-center">
        <Tabs value={when} onChange={(v) => { setWhen(v); setPage(1); }} items={[{ value: "upcoming", label: "예정 공연" }, { value: "past", label: "지난 공연" }]} />
        <select className="input" value={type} onChange={(e) => { setType(e.target.value); setPage(1); }} aria-label="공연 유형">
          <option value="">전체 유형</option>{Object.keys(TYPE_TONE).map((t) => <option key={t}>{t}</option>)}
        </select>
        <input className="input w-56" placeholder="공연명·주최 검색" value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} />
      </div>
      {isLoading ? <Loading /> : (
        <>
          <div className="grid grid-cols-2 md:grid-cols-4 xl:grid-cols-6 gap-4">
            {data?.items.map((p: any) => (
              <Link key={p.id} to={`/performances/${p.id}`} className="group">
                <Poster theme={p.poster_theme} title={p.title} />
                <div className="mt-2">
                  <Badge tone={TYPE_TONE[p.type]}>{p.type}</Badge>
                  <div className="text-[13px] font-semibold text-navy mt-1 line-clamp-2 group-hover:underline">{p.title}</div>
                  <div className="text-[11.5px] text-charcoal-400">{dt(p.starts_at)} · {p.venue}</div>
                  <div className="text-[11px] text-charcoal-300 mt-0.5">SNS {p.sns_posts} · 문의 {p.inquiries}{p.tickets_sold !== null ? ` · 판매 ${p.tickets_sold}/${p.seats}` : ""}</div>
                </div>
              </Link>
            ))}
          </div>
          <Pagination page={page} size={24} total={data?.total ?? 0} onChange={setPage} />
        </>
      )}
    </div>
  );
}
