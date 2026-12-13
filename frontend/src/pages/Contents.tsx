import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Badge, Card, Loading, PageHeader, Pagination, Poster } from "../components/ui";
import { api, qs } from "../lib/api";
import { useAuth } from "../lib/auth";
import { L, date, lbl } from "../lib/format";

export default function Contents() {
  const { can } = useAuth();
  const qc = useQueryClient();
  const [platform, setPlatform] = useState("");
  const [type, setType] = useState("");
  const [sort, setSort] = useState("posted_at");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const params = { platform, type, sort, q, page, size: 30 };
  const { data, isLoading } = useQuery({ queryKey: ["posts", params], queryFn: () => api.get(`/social/posts${qs(params)}`) });
  const perfs = useQuery({ queryKey: ["perf-options"], queryFn: () => api.get(`/performances${qs({ when: "upcoming", size: 50 })}`) });
  const link = useMutation({ mutationFn: ({ id, pid }: { id: number; pid: number | null }) => api.patch(`/social/posts/${id}`, { performance_id: pid }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["posts"] }) });
  return (
    <div>
      <PageHeader en="Contents" title="콘텐츠 관리" desc="게시물·릴스·블로그·카카오 메시지를 공연·캠페인과 연결해 성과를 추적합니다. 원본 링크로 각 플랫폼에서 확인할 수 있습니다." />
      <Card bodyClass="p-4">
        <div className="flex flex-wrap gap-2 mb-3">
          <select className="input" value={platform} onChange={(e) => { setPlatform(e.target.value); setPage(1); }} aria-label="플랫폼"><option value="">전체 채널</option>
            {["instagram", "naver_blog", "kakao_channel"].map((p) => <option key={p} value={p}>{L.platform[p]}</option>)}</select>
          <select className="input" value={type} onChange={(e) => { setType(e.target.value); setPage(1); }} aria-label="유형"><option value="">전체 유형</option>
            {Object.entries(L.postType).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
          <select className="input" value={sort} onChange={(e) => setSort(e.target.value)} aria-label="정렬"><option value="posted_at">최신순</option><option value="views">조회수순</option><option value="reach">도달순</option><option value="likes">좋아요순</option></select>
          <input className="input w-56" placeholder="제목 검색" value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} />
        </div>
        {isLoading ? <Loading /> : (
          <>
            <div className="overflow-x-auto"><table className="w-full text-[12.5px]">
              <thead className="bg-ivory-200"><tr>{["", "콘텐츠", "채널·유형", "게시일", "조회", "도달", "좋아요", "댓글", "저장", "참여율(CRM 계산)", "연결 공연"].map((h, i) => <th key={i} className="th">{h}</th>)}</tr></thead>
              <tbody>{data?.items.map((p: any) => (
                <tr key={p.id}>
                  <td className="td w-10"><Poster theme={p.theme} title="" small /></td>
                  <td className="td max-w-[340px]">{p.url ? <a href={p.url} target="_blank" rel="noreferrer" className="text-navy hover:underline truncate block">{p.title}</a> : <span className="truncate block">{p.title}</span>}
                    <div className="flex gap-1 mt-0.5">{p.tags.map((t: string) => <Badge key={t}>#{t}</Badge>)}</div></td>
                  <td className="td">{lbl(L.platform, p.platform)}<div className="text-charcoal-400 text-[11px]">{lbl(L.postType, p.type)}</div></td>
                  <td className="td">{date(p.posted_at)}</td>
                  {["views", "reach", "likes", "comments", "saves"].map((k) => <td key={k} className="td tabular-nums text-right">{p[k] === null ? <span className="text-charcoal-300">미제공</span> : p[k].toLocaleString()}</td>)}
                  <td className="td text-right">{p.engagement_rate !== null ? `${p.engagement_rate}%` : <span className="text-charcoal-300">-</span>}</td>
                  <td className="td">{can("campaigns.edit") ? (
                    <select className="input h-7 max-w-44" value={p.performance_id || ""} onChange={(e) => link.mutate({ id: p.id, pid: Number(e.target.value) || null })} aria-label="공연 연결">
                      <option value="">연결 안 함</option>{p.performance_id && !perfs.data?.items.some((x: any) => x.id === p.performance_id) && <option value={p.performance_id}>공연 #{p.performance_id}</option>}
                      {perfs.data?.items.map((x: any) => <option key={x.id} value={x.id}>{x.title.slice(0, 24)}</option>)}</select>
                  ) : p.performance_id ? <Link to={`/performances/${p.performance_id}`} className="text-navy underline">공연 #{p.performance_id}</Link> : "-"}</td>
                </tr>))}</tbody></table></div>
            <Pagination page={page} size={30} total={data?.total ?? 0} onChange={setPage} />
          </>
        )}
      </Card>
    </div>
  );
}
