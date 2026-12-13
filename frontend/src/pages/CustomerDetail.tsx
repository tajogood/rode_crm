import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BedDouble, CalendarCheck, CreditCard, Lightbulb, MessageSquare, Mic2, Music, NotebookPen, RotateCcw, Undo2, UserX } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Link, Navigate, useNavigate, useParams } from "react-router-dom";
import { Badge, Card, ErrorBox, GRADE_TONE, Loading, Modal, PageHeader, Tabs, cx } from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { L, ago, date, dt, lbl, won } from "../lib/format";

const KIND_ICON: Record<string, ReactNode> = {
  reservation: <CalendarCheck size={14} />, payment: <CreditCard size={14} />, refund: <RotateCcw size={14} />,
  conversation: <MessageSquare size={14} />, note: <NotebookPen size={14} />, merge: <Undo2 size={14} />,
};
const KIND_TONE: Record<string, string> = { reservation: "bg-navy text-white", payment: "bg-gold text-white", refund: "bg-[#B5523C] text-white",
  conversation: "bg-forest text-white", note: "bg-ivory-400 text-navy" };
const CAT_ICON: Record<string, ReactNode> = { hall: <Music size={14} />, practice: <Music size={14} />, room: <Music size={14} />, stay: <BedDouble size={14} />, studio: <Mic2 size={14} /> };

export default function CustomerDetail() {
  const { id } = useParams();
  const { can } = useAuth();
  const qc = useQueryClient();
  const nav = useNavigate();
  const [filter, setFilter] = useState("all");
  const [note, setNote] = useState("");
  const [tagOpen, setTagOpen] = useState(false);
  const { data, isLoading, error } = useQuery({ queryKey: ["customer", id], queryFn: () => api.get(`/customers/${id}`) });
  const { data: meta } = useQuery({ queryKey: ["meta"], queryFn: () => api.get("/meta") });
  const refresh = () => qc.invalidateQueries({ queryKey: ["customer", id] });
  const addNote = useMutation({ mutationFn: () => api.post(`/customers/${id}/notes`, { body: note }), onSuccess: () => { setNote(""); refresh(); } });
  const revoke = useMutation({ mutationFn: (channel?: string) => api.post(`/customers/${id}/consent/revoke`, { channel }), onSuccess: refresh });
  const del = useMutation({ mutationFn: () => api.del(`/customers/${id}`), onSuccess: () => nav("/customers") });
  const setTags = useMutation({ mutationFn: (ids: number[]) => api.put(`/customers/${id}/tags`, { tag_ids: ids }), onSuccess: refresh });

  if (isLoading) return <Loading />;
  if (error) return <ErrorBox error={error} />;
  if (data.redirect_to) return <Navigate to={`/customers/${data.redirect_to}`} replace />;
  const c = data.customer, s = data.stats;
  const timeline = data.timeline.filter((t: any) => filter === "all" || t.kind === filter || (filter === "payment" && t.kind === "refund"));

  return (
    <div>
      <PageHeader en="Customer 360" title={c.name}
        desc={`${c.crm_no} · ${c.kind === "group" ? "단체" : "개인"} · 등록 ${date(c.created_at)} · 최초 출처 ${lbl(L.source, c.source_system)}`}
        actions={<>
          <Link to="/customers" className="btn-outline">목록</Link>
          {can("customers.delete") && <button className="btn-outline text-[#9A4634]" onClick={() => confirm("개인정보를 삭제(비식별화)합니다. 거래 이력은 통계용으로만 남습니다. 계속할까요?") && del.mutate()}><UserX size={14} />개인정보 삭제</button>}
        </>} />
      <div className="flex flex-wrap items-center gap-1.5 -mt-3 mb-5">
        <Badge tone={GRADE_TONE[c.grade]}>{c.grade}</Badge>
        {c.types.map((t: string) => <Badge key={t} tone="navy">{t}</Badge>)}
        {c.tags.map((t: any) => <Badge key={t.id} tone={t.color}>#{t.name}</Badge>)}
        {can("customers.edit") && <button className="text-[12px] text-gold-600 hover:underline ml-1" onClick={() => setTagOpen(true)}>태그 편집</button>}
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-[300px_1fr] gap-4">
        <div className="space-y-4">
          <Card title="기본 정보">
            <dl className="grid grid-cols-[80px_1fr] gap-y-2 text-[12.5px]">
              {[["연락처", c.phone], ["이메일", c.email], ["국가/지역", [c.country, c.region].filter(Boolean).join(" ")], ["소속", c.organization_name],
                ["악기", c.instrument], ["전공", c.major], ["직업", c.job], ["유입 채널", lbl(L.channel, c.first_channel)],
                ["담당자", c.owner?.name], ["관심사", (c.interests || []).map((x: string) => x.replace("interest:", "")).join(", ")]].map(([k, v]) => (
                <div key={k as string} className="contents"><dt className="text-charcoal-400">{k}</dt><dd className="text-charcoal break-all">{v || <span className="text-charcoal-300">미확인</span>}</dd></div>
              ))}
            </dl>
            {c.pii_masked && <p className="text-[11px] text-gold-700 mt-3">개인정보 조회 권한이 없어 일부 정보가 마스킹되었습니다.</p>}
          </Card>
          <Card title="연결된 외부 계정">
            <ul className="space-y-2 text-[12px]">
              {data.external_ids.map((e: any) => (
                <li key={e.source + e.external_id} className="flex justify-between gap-2">
                  <span>{lbl(L.source, e.source)}</span><span className="text-charcoal-400 font-mono text-[11px]">{e.external_id}</span>
                </li>
              ))}
            </ul>
            <p className="text-[11px] text-charcoal-300 mt-3">SNS 계정은 확인 가능한 식별정보가 있을 때만 연결합니다.</p>
          </Card>
          <Card title="마케팅 수신 동의">
            <ul className="space-y-2 text-[12.5px]">
              {data.consents.map((x: any) => (
                <li key={x.channel} className="flex items-center gap-2">
                  <span className="w-14 uppercase text-charcoal-400 text-[11px]">{x.channel}</span>
                  {x.granted ? <Badge tone="forest">동의 {date(x.granted_at)}</Badge> : x.revoked_at ? <Badge tone="red">철회 {date(x.revoked_at)}</Badge> : <Badge>미동의</Badge>}
                  {x.granted && can("customers.edit") && <button className="ml-auto text-[11px] text-[#9A4634] hover:underline" onClick={() => revoke.mutate(x.channel)}>철회</button>}
                </li>
              ))}
            </ul>
          </Card>
        </div>

        <div className="space-y-4 min-w-0">
          <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
            {[["누적 이용금액", won(s.net_paid), `결제 ${won(s.paid, true)} · 환불 ${won(s.refunded, true)}`], ["이용 횟수", `${s.visit_count}회`, `취소 ${s.cancelled_count}건`],
              ["평균 이용금액", won(s.avg_amount, true), "순결제 기준"], ["최근 이용일", s.last_visit_at ? date(s.last_visit_at) : "없음", s.last_visit_at ? ago(s.last_visit_at) : ""],
              ["예약금액 합계", won(s.booked_amount, true), "취소 제외 · 결제액과 구분"]].map(([l, v, sub]) => (
              <div key={l} className="card px-4 py-3"><div className="text-[11.5px] text-charcoal-400">{l}</div><div className="text-[18px] font-bold text-navy mt-0.5">{v}</div><div className="text-[11px] text-charcoal-300 mt-0.5">{sub}</div></div>
            ))}
          </div>
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <Card title="서비스 이용 현황">
              <div className="grid grid-cols-5 gap-2">
                {["hall", "practice", "room", "studio", "stay"].map((k) => {
                  const u = s.by_category[k];
                  return (
                    <div key={k} className={cx("rounded-lg p-2.5 text-center border", u ? "border-gold-300 bg-gold-50" : "border-ivory-300 bg-ivory-100 opacity-60")}>
                      <div className="flex justify-center text-gold-700">{CAT_ICON[k]}</div>
                      <div className="text-[11px] mt-1 text-charcoal-400">{L.category[k]}</div>
                      <div className="text-[15px] font-bold text-navy">{u ? u.count : 0}</div>
                    </div>
                  );
                })}
              </div>
            </Card>
            <Card title={<span className="flex items-center gap-1.5"><Lightbulb size={14} className="text-gold" />추천 서비스</span>}>
              {data.recommendations.length ? (
                <ul className="space-y-2">{data.recommendations.map((r: any) => (
                  <li key={r.service} className="text-[12.5px]"><b className="text-navy">{r.service}</b><div className="text-charcoal-400 text-[12px]">{r.reason}</div></li>
                ))}</ul>
              ) : <div className="text-charcoal-400 text-[12.5px]">규칙에 해당하는 추천이 없습니다.</div>}
            </Card>
          </div>

          <Card title="고객 활동 타임라인" actions={<Tabs value={filter} onChange={setFilter} items={[
            { value: "all", label: "전체" }, { value: "reservation", label: "예약" }, { value: "payment", label: "결제·환불" },
            { value: "conversation", label: "상담" }, { value: "note", label: "메모" }]} />}>
            {can("customers.edit") && (
              <div className="flex gap-2 mb-4">
                <input className="input flex-1" placeholder="직원 메모 남기기 (예: 다음 리사이틀 일정 문의 예정)" value={note} onChange={(e) => setNote(e.target.value)} />
                <button className="btn-primary" disabled={!note.trim()} onClick={() => addNote.mutate()}>메모 저장</button>
              </div>
            )}
            <ol className="relative border-l border-ivory-400 ml-3 space-y-3.5 max-h-[560px] overflow-y-auto pr-2">
              {timeline.slice(0, 150).map((t: any, i: number) => (
                <li key={i} className="ml-5">
                  <span className={cx("absolute -left-[11px] mt-0.5 h-[22px] w-[22px] rounded-full grid place-items-center", KIND_TONE[t.kind] || "bg-ivory-400 text-navy")}>{KIND_ICON[t.kind]}</span>
                  <div className="flex flex-wrap items-baseline gap-x-2">
                    {t.link ? <Link to={t.link} className="text-[13px] font-medium text-navy hover:underline">{t.title}</Link> : <span className="text-[13px] font-medium text-navy">{t.title}</span>}
                    <span className="text-[11.5px] text-charcoal-400">{dt(t.at)}</span>
                  </div>
                  {t.detail && <div className="text-[12px] text-charcoal-400">{t.detail}{t.author ? ` — ${t.author}` : ""}</div>}
                  <div className="text-[10.5px] text-charcoal-300">원본 {lbl(L.source, t.source)}{t.source_id ? ` · ${t.source_id}` : ""}{t.collected_at ? ` · 수집 ${dt(t.collected_at)}` : ""}</div>
                </li>
              ))}
              {!timeline.length && <li className="ml-5 text-charcoal-400">활동 이력이 없습니다.</li>}
            </ol>
          </Card>
          {data.tasks.length > 0 && (
            <Card title="담당 업무 및 후속 일정">
              <ul className="text-[12.5px] space-y-1.5">{data.tasks.map((t: any) => <li key={t.id} className="flex gap-2"><Badge tone={t.status === "done" ? "forest" : "amber"}>{lbl(L.taskStatus, t.status)}</Badge>{t.title}<span className="ml-auto text-charcoal-400">{date(t.due_at)}</span></li>)}</ul>
            </Card>
          )}
        </div>
      </div>
      <TagModal key={String(tagOpen)} open={tagOpen} onClose={() => setTagOpen(false)} all={meta?.tags || []} current={c.tags.map((t: any) => t.id)} onSave={(ids) => { setTags.mutate(ids); setTagOpen(false); }} />
    </div>
  );
}

function TagModal({ open, onClose, all, current, onSave }: { open: boolean; onClose: () => void; all: any[]; current: number[]; onSave: (ids: number[]) => void }) {
  const [sel, setSel] = useState<number[]>(current);
  return (
    <Modal open={open} onClose={onClose} title="고객 태그">
      <div className="flex flex-wrap gap-2">
        {all.map((t) => (
          <button key={t.id} onClick={() => setSel(sel.includes(t.id) ? sel.filter((x) => x !== t.id) : [...sel, t.id])}
            className={cx("chip border", sel.includes(t.id) ? "bg-navy text-white border-navy" : "border-ivory-400 text-charcoal-400")}>{t.name}</button>
        ))}
      </div>
      <div className="flex justify-end gap-2 mt-5"><button className="btn-outline" onClick={onClose}>취소</button><button className="btn-primary" onClick={() => onSave(sel)}>저장</button></div>
    </Modal>
  );
}
