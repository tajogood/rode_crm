import DateWindow from "../components/DateWindow";
import { defaultWindow } from "../lib/listWindow";
import { MetricLabel, MetricHint } from "../components/MetricLabel";
import { metricDefinitions } from "../lib/metricDefinitions";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Copy, Link2, Plus } from "lucide-react";
import { useState } from "react";
import { Badge, Card, Field, Loading, Modal, PageHeader, Pagination, ErrorBox } from "../components/ui";
import { api, qs } from "../lib/api";
import { useAuth } from "../lib/auth";
import { L, date, lbl, won } from "../lib/format";

const ST_TONE: Record<string, string> = { draft: "gray", pending_approval: "amber", approved: "blue", scheduled: "navy", sent: "forest", done: "forest" };
const CH = { email: "이메일", sms: "SMS", kakao: "카카오톡", instagram: "Instagram 게시물", blog: "네이버 블로그" } as Record<string, string>;

export default function Campaigns() {
  const { can } = useAuth();
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [window,setWindow]=useState(()=>defaultWindow(90));
  const [page,setPage]=useState(1);
  const { data, isLoading,error } = useQuery({ queryKey: ["campaigns",window,page], queryFn: () => api.get("/campaigns"+qs({...window,page,size:40})) });
  const act = useMutation({ mutationFn: ({ id, a }: { id: number; a: string }) => api.post(`/campaigns/${id}/${a}`), onSuccess: (r: any) => { qc.invalidateQueries({ queryKey: ["campaigns"] }); if (r.notice) alert(r.notice); } });
  return (
    <div>
      <PageHeader en="Marketing" title="마케팅 캠페인" desc="세그먼트 기반 타깃 캠페인과 UTM 추적 링크를 관리합니다. 실제 발송은 채널 API 연동·관리자 승인 후에만 활성화됩니다."
        actions={can("campaigns.edit") && <button className="btn-primary" onClick={() => setOpen(true)}><Plus size={14} />캠페인 만들기</button>} />
      <div className="grid grid-cols-1 xl:grid-cols-[1fr_340px] gap-4">
        <Card bodyClass="p-4">
          <DateWindow value={window} onChange={v=>{setWindow(v);setPage(1);}}/><p className="text-xs text-charcoal-400 my-2">등록일 기준 · 진행 중 캠페인은 기간 외에도 포함</p>{error&&<ErrorBox error={error}/>}
          {isLoading ? <Loading /> : (
            <div className="overflow-x-auto"><table className="w-full text-[12.5px]">
              <thead className="bg-ivory-200"><tr>{["캠페인", "채널", "상태", "일정", "대상(동의)", "발송", "클릭률", "문의", "예약 전환", "기여 매출", ""].map((h, i) => <th key={i} className="th"><MetricLabel scope="campaign" label={h}/></th>)}</tr></thead>
              <tbody>{data?.items?.map((c:any) => (
                <tr key={c.id}>
                  <td className="td max-w-[260px]"><div className="font-medium text-navy truncate">{c.name}</div><div className="text-[11px] text-charcoal-400">{c.objective} · utm_campaign={c.utm_campaign}</div></td>
                  <td className="td">{CH[c.channel] ?? c.channel}</td>
                  <td className="td"><Badge tone={ST_TONE[c.status]}>{lbl(L.campaignStatus, c.status)}</Badge></td>
                  <td className="td">{date(c.scheduled_at)}</td>
                  <td className="td text-right">{c.audience_count.toLocaleString()}</td><td className="td text-right">{c.sent_count.toLocaleString()}</td>
                  <td className="td text-right">{c.ctr !== null ? `${c.ctr}%` : "-"}</td><td className="td text-right">{c.inquiry_count}</td>
                  <td className="td text-right">미집계</td>
                  <td className="td text-right">미집계</td>
                  <td className="td">
                    {c.status === "draft" && can("campaigns.edit") && <button className="btn-outline h-7" onClick={() => act.mutate({ id: c.id, a: "request-approval" })}>승인 요청</button>}
                    {c.status === "pending_approval" && can("campaigns.approve") && <button className="btn-gold h-7" onClick={() => act.mutate({ id: c.id, a: "approve" })}>승인</button>}
                  </td>
                </tr>))}</tbody></table></div>
          )}
          <Pagination page={page} size={40} total={data?.total??0} onChange={setPage}/>
        </Card>
        <UTMBuilder />
      </div>
      <CreateCampaign key={String(open)} open={open} onClose={() => setOpen(false)} />
    </div>
  );
}

function UTMBuilder() {
  const [f, setF] = useState({ target_url: "https://www.rodeartscenter.com/main/", source: "instagram", medium: "social", campaign: "", content: "" });
  const m = useMutation({ mutationFn: () => api.post("/utm", f) });
  return (
    <Card title={<span className="flex items-center gap-1.5"><Link2 size={14} className="text-gold" />UTM 추적 링크 생성</span>}>
      <div className="space-y-2.5">
        <Field label="이동할 URL"><input className="input" value={f.target_url} onChange={(e) => setF({ ...f, target_url: e.target.value })} /></Field>
        <div className="grid grid-cols-2 gap-2">
          <Field label="utm_source"><select className="input" value={f.source} onChange={(e) => setF({ ...f, source: e.target.value })}>{["instagram", "naver_blog", "kakao", "email", "sms", "youtube"].map((s) => <option key={s}>{s}</option>)}</select></Field>
          <Field label="utm_medium"><select className="input" value={f.medium} onChange={(e) => setF({ ...f, medium: e.target.value })}>{["social", "message", "email", "bio_link", "paid"].map((s) => <option key={s}>{s}</option>)}</select></Field>
        </div>
        <Field label="utm_campaign"><input className="input" placeholder="예: 2027_newyear_concert" value={f.campaign} onChange={(e) => setF({ ...f, campaign: e.target.value })} /></Field>
        <Field label="utm_content (선택)"><input className="input" placeholder="예: reel_teaser" value={f.content} onChange={(e) => setF({ ...f, content: e.target.value })} /></Field>
        <button className="btn-primary w-full" disabled={!f.campaign} onClick={() => m.mutate()}>링크 생성</button>
        {m.data && (
          <div className="rounded-lg bg-ivory-200 p-2.5 text-[11.5px] break-all">
            {m.data.url}
            <button className="btn-ghost h-6 px-1.5 ml-1" onClick={() => navigator.clipboard?.writeText(m.data.url)} aria-label="복사"><Copy size={12} /></button>
            <div className="text-charcoal-400 mt-1.5">{m.data.notice}</div>
          </div>
        )}
        {m.error && <div className="text-[12px] text-[#9A4634]">{(m.error as Error).message}</div>}
      </div>
    </Card>
  );
}

function CreateCampaign({ open, onClose }: { open: boolean; onClose: () => void }) {
  const qc = useQueryClient();
  const segs = useQuery({ queryKey: ["segments"], queryFn: () => api.get<any[]>("/segments"), enabled: open });
  const perfs = useQuery({ queryKey: ["perf-options"], queryFn: () => api.get(`/performances${qs({ when: "upcoming", size: 50 })}`), enabled: open });
  const [f, setF] = useState<any>({ name: "", objective: "공연 홍보", channel: "kakao", segment_id: "", performance_id: "", message: "" });
  const seg = segs.data?.find((s) => String(s.id) === String(f.segment_id));
  const m = useMutation({ mutationFn: () => api.post("/campaigns", { ...f, segment_id: Number(f.segment_id) || null, performance_id: Number(f.performance_id) || null }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["campaigns"] }); onClose(); } });
  return (
    <Modal open={open} onClose={onClose} title="캠페인 만들기">
      <div className="space-y-3">
        <Field label="캠페인명"><input className="input" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="목적"><select className="input" value={f.objective} onChange={(e) => setF({ ...f, objective: e.target.value })}>{["공연 홍보", "재방문 유도", "신규 유입", "교차 판매"].map((o) => <option key={o}>{o}</option>)}</select></Field>
          <Field label="채널"><select className="input" value={f.channel} onChange={(e) => setF({ ...f, channel: e.target.value })}>{Object.entries(CH).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
        </div>
        <Field label="타깃 세그먼트"><select className="input" value={f.segment_id} onChange={(e) => setF({ ...f, segment_id: e.target.value })}>
          <option value="">선택</option>{segs.data?.map((s) => <option key={s.id} value={s.id}>{s.name} ({s.count}명)</option>)}</select></Field>
        {seg && <div className="text-[12px] rounded-lg bg-forest-50 text-forest-700 px-3 py-2">대상 미리보기: 전체 {seg.count.toLocaleString()}명 중 마케팅 수신 동의 <b>{seg.consent_count.toLocaleString()}명</b>에게만 발송됩니다.</div>}
        <Field label="연결 공연"><select className="input" value={f.performance_id} onChange={(e) => setF({ ...f, performance_id: e.target.value })}>
          <option value="">없음</option>{perfs.data?.items.map((p: any) => <option key={p.id} value={p.id}>{p.title}</option>)}</select></Field>
        <Field label="메시지"><textarea className="input h-24 py-2" value={f.message} onChange={(e) => setF({ ...f, message: e.target.value })} placeholder="AI Assistant 에서 홍보 문구 초안을 만들 수 있습니다." /></Field>
        <p className="text-[11.5px] text-charcoal-400">저장하면 '초안' 상태가 됩니다. 승인 요청 → 경영진/관리자 승인 → (채널 API 연동 시) 발송 순서로 진행됩니다.</p>
        {m.error && <div className="text-[12px] text-[#9A4634]">{(m.error as Error).message}</div>}
        <div className="flex justify-end gap-2"><button className="btn-outline" onClick={onClose}>취소</button><button className="btn-primary" disabled={!f.name || m.isPending} onClick={() => m.mutate()}>초안 저장</button></div>
      </div>
    </Modal>
  );
}
