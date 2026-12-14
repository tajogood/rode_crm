import DateWindow from "../components/DateWindow";
import { defaultWindow } from "../lib/listWindow";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, ExternalLink, Instagram, Mail, MessageCircle, Phone, Globe, Store, ListPlus } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Badge, CONV_TONE, Empty, GRADE_TONE, Loading, PageHeader, Pagination, ErrorBox, cx } from "../components/ui";
import { api, qs } from "../lib/api";
import { useAuth } from "../lib/auth";
import { L, ago, date, dt, lbl, won } from "../lib/format";

const CH_ICON: Record<string, ReactNode> = {
  homepage: <Globe size={13} />, instagram_dm: <Instagram size={13} />, instagram_comment: <Instagram size={13} />,
  kakao: <MessageCircle size={13} />, email: <Mail size={13} />, phone: <Phone size={13} />, visit: <Store size={13} />,
};
const STATUSES = ["new", "checking", "in_progress", "waiting_customer", "follow_up", "done"];

export default function Inbox() {
  const [sp, setSp] = useSearchParams();
  const [status, setStatus] = useState(sp.get("status") || "open");
  const [channel, setChannel] = useState("");
  const [q, setQ] = useState("");
  const [overdue, setOverdue] = useState(sp.get("overdue") === "1");
  const [mine, setMine] = useState(false);
  const [window,setWindow]=useState(defaultWindow);
  const [includeOpen,setIncludeOpen]=useState(true);
  const [page,setPage]=useState(1);
  const [search,setSearch]=useState("");
  useEffect(()=>{const t=setTimeout(()=>setSearch(q),350);return ()=>clearTimeout(t);},[q]);
  useEffect(()=>setPage(1),[window,includeOpen,status,channel,search,overdue,mine]);
  const selected = Number(sp.get("id")) || null;
  const params = { status, channel, q:search, overdue: overdue || undefined, mine: mine || undefined, ...window,include_open:String(includeOpen),page,size:40 };
  const { data, isLoading,error } = useQuery({ queryKey: ["inbox", params], queryFn: () => api.get(`/inbox${qs(params)}`) });
  useEffect(() => {
    if (!selected && data?.items?.length) setSp((p) => { const n = new URLSearchParams(p); n.set("id", String(data.items[0].id)); return n; }, { replace: true });
  }, [data, selected, setSp]);

  return (
    <div>
      <PageHeader en="Unified Inbox" title="통합 상담관리" desc="홈페이지·인스타그램·카카오톡·이메일·전화 상담을 하나의 업무 화면에서 처리합니다." />
      <div className="card p-3 mb-3 space-y-2"><DateWindow value={window} onChange={setWindow}/><label className="flex gap-2 items-center text-xs"><input type="checkbox" checked={includeOpen} onChange={e=>setIncludeOpen(e.target.checked)}/>기간 이전·이후 미처리 상담도 포함</label><p className="text-xs text-charcoal-400">최근 메시지 날짜 기준 · 완료 상담은 선택 기간만 조회 · 상태 건수는 기간 및 미처리 포함 설정 기준</p></div>
      <div className="flex flex-wrap gap-2 mb-3 items-center">
        {[["open", "미처리 전체"], ...STATUSES.map((s) => [s, L.convStatus[s]]), ["", "전체"]].map(([v, l]) => (
          <button key={v} onClick={() => setStatus(v)} className={cx("chip border h-7 px-3", status === v ? "bg-navy text-white border-navy" : "bg-white border-ivory-400 text-charcoal-400 hover:text-navy")}>
            {l}{v && v !== "open" && data?.status_counts?.[v] !== undefined ? ` ${data.status_counts[v]}` : ""}
          </button>
        ))}
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-[340px_1fr] xl:grid-cols-[340px_1fr_300px] gap-3 h-[calc(100vh-315px)] min-h-[560px]">
        <div className="card flex flex-col min-h-0">
          <div className="p-3 border-b border-ivory-300 space-y-2">
            <input className="input w-full" placeholder="제목·고객명·SNS 계정 검색" value={q} onChange={(e) => setQ(e.target.value)} />
            <div className="flex gap-2 text-[12px] items-center">
              <select className="input h-7 flex-1" value={channel} onChange={(e) => setChannel(e.target.value)} aria-label="채널">
                <option value="">전체 채널</option>{Object.entries(L.convChannel).map(([k, v]) => <option key={k} value={k}>{v}{data?.open_by_channel?.[k] ? ` (${data.open_by_channel[k]})` : ""}</option>)}
              </select>
              <label className="flex items-center gap-1"><input type="checkbox" checked={overdue} onChange={(e) => setOverdue(e.target.checked)} />기한 초과</label>
              <label className="flex items-center gap-1"><input type="checkbox" checked={mine} onChange={(e) => setMine(e.target.checked)} />내 담당</label>
            </div>
          </div>
          <div className="overflow-y-auto flex-1">
            {isLoading && <Loading />}{error&&<ErrorBox error={error}/> }
            {data?.items?.length === 0 && <Empty title="해당 조건의 상담이 없습니다." />}
            {data?.items?.map((c: any) => (
              <button key={c.id} onClick={() => setSp((p) => { const n = new URLSearchParams(p); n.set("id", String(c.id)); return n; })}
                className={cx("w-full text-left px-3.5 py-3 border-b border-ivory-300 hover:bg-ivory-100", selected === c.id && "bg-gold-50 shadow-[inset_3px_0_0_#B39A6B]")}>
                <div className="flex items-center gap-1.5 text-[11.5px] text-charcoal-400">
                  <span className="text-navy">{CH_ICON[c.channel]}</span>{lbl(L.convChannel, c.channel)}
                  {!c.linked && <Badge tone="gray">미연결</Badge>}
                  <span className="ml-auto">{ago(c.last_message_at)}</span>
                </div>
                <div className="text-[13px] font-medium text-navy mt-1 truncate">{c.subject}</div>
                <div className="flex items-center gap-1.5 mt-1">
                  <span className="text-[12px] text-charcoal-400 truncate">{c.display_name}</span>
                  <span className="ml-auto flex gap-1">
                    {c.overdue && <Badge tone="red">기한 초과</Badge>}
                    {c.priority === "urgent" || c.priority === "high" ? <Badge tone="amber">{lbl(L.priority, c.priority)}</Badge> : null}
                    <Badge tone={CONV_TONE[c.status]}>{lbl(L.convStatus, c.status)}</Badge>
                  </span>
                </div>
              </button>
            ))}
          </div>
          <div className="px-3 py-2 border-t border-ivory-300"><Pagination page={page} size={40} total={data?.total??0} onChange={setPage}/></div>
        </div>
        {selected ? <Thread key={selected} id={selected} /> : <div className="card"><Empty title="상담을 선택하세요." /></div>}
      </div>
    </div>
  );
}

function Thread({ id }: { id: number }) {
  const qc = useQueryClient();
  const { can } = useAuth();
  const [body, setBody] = useState("");
  const [kind, setKind] = useState<"note" | "reply_log">("note");
  const [taskTitle, setTaskTitle] = useState("");
  const [messagePage,setMessagePage]=useState(1);
  const { data: meta } = useQuery({ queryKey: ["meta"], queryFn: () => api.get("/meta") });
  const { data: c, isLoading } = useQuery({ queryKey: ["conv", id,messagePage], queryFn: () => api.get(`/inbox/${id}?message_page=${messagePage}`) });
  const refresh = () => { qc.invalidateQueries({ queryKey: ["conv", id] }); qc.invalidateQueries({ queryKey: ["inbox"] }); };
  const patch = useMutation({ mutationFn: (b: any) => api.patch(`/inbox/${id}`, b), onSuccess: refresh });
  const send = useMutation({ mutationFn: () => api.post(`/inbox/${id}/messages`, { body, kind }), onSuccess: () => { setBody(""); setMessagePage(1); refresh(); } });
  const task = useMutation({ mutationFn: () => api.post(`/inbox/${id}/tasks`, { title: taskTitle }), onSuccess: () => { setTaskTitle(""); refresh(); } });
  if (isLoading || !c) return <div className="card"><Loading /></div>;
  const editable = can("inbox.edit");
  return (
    <>
      <div className="card flex flex-col min-h-0">
        <div className="px-5 py-3.5 border-b border-ivory-300">
          <div className="flex items-center gap-2 text-[12px] text-charcoal-400">{CH_ICON[c.channel]}{lbl(L.convChannel, c.channel)} · {c.category} · 접수 {dt(c.created_at)}
            {c.origin_link && <a href={c.origin_link} target="_blank" rel="noreferrer" className="ml-auto inline-flex items-center gap-1 text-gold-700 hover:underline">원본 채널에서 열기 <ExternalLink size={12} /></a>}</div>
          <div className="text-[16px] font-semibold text-navy mt-1">{c.subject}</div>
          <div className="flex flex-wrap gap-2 mt-2.5">
            <select className="input h-7" value={c.status} disabled={!editable} onChange={(e) => patch.mutate({ status: e.target.value })} aria-label="상담 상태">
              {STATUSES.map((s) => <option key={s} value={s}>{L.convStatus[s]}</option>)}
            </select>
            <select className="input h-7" value={c.assignee?.id || ""} disabled={!editable} onChange={(e) => patch.mutate({ assignee_id: Number(e.target.value) || null })} aria-label="담당자">
              <option value="">담당자 미지정</option>{meta?.users?.map((u: any) => <option key={u.id} value={u.id}>{u.name}</option>)}
            </select>
            <select className="input h-7" value={c.priority} disabled={!editable} onChange={(e) => patch.mutate({ priority: e.target.value })} aria-label="중요도">
              {Object.entries(L.priority).map(([k, v]) => <option key={k} value={k}>중요도 {v}</option>)}
            </select>
            <span className={cx("chip h-7", c.overdue ? "bg-[#F6E7E3] text-[#9A4634]" : "bg-ivory-300 text-charcoal-400")}>
              {c.overdue && <AlertTriangle size={12} className="mr-1" />}응답 기한 {dt(c.due_at)}
            </span>
          </div>
        </div>
        <div className="flex-1 overflow-y-auto px-5 py-4 space-y-3 bg-ivory-100">
          <div className="flex items-center justify-between text-xs text-charcoal-400"><button className="btn-outline" disabled={messagePage*50>=c.message_total} onClick={()=>setMessagePage(p=>p+1)}>이전 메시지</button><span>전체 {c.message_total}건 · {messagePage}페이지</span><button className="btn-outline" disabled={messagePage===1} onClick={()=>setMessagePage(p=>p-1)}>최신 방향</button></div>
          {c.messages.map((m: any) => (
            <div key={m.id} className={cx("max-w-[78%]", m.direction === "out" ? "ml-auto" : m.direction === "note" ? "mx-auto max-w-[90%]" : "")}>
              <div className={cx("rounded-xl px-3.5 py-2.5 text-[13px] leading-relaxed whitespace-pre-wrap",
                m.direction === "in" && "bg-white border border-ivory-400", m.direction === "out" && "bg-navy text-white",
                m.direction === "note" && "bg-gold-50 border border-dashed border-gold-300 text-charcoal")}>
                {m.direction === "note" && <div className="text-[11px] font-semibold text-gold-700 mb-0.5">내부 메모</div>}{m.body}
              </div>
              <div className={cx("text-[11px] text-charcoal-300 mt-1", m.direction === "out" && "text-right")}>{m.sender} · {dt(m.sent_at)}</div>
            </div>
          ))}
        </div>
        {editable && (
          <div className="border-t border-ivory-300 p-3">
            <div className="flex gap-1 mb-2">
              <button className={cx("chip h-6 px-2.5", kind === "note" ? "bg-gold text-white" : "bg-ivory-300 text-charcoal-400")} onClick={() => setKind("note")}>내부 메모</button>
              <button className={cx("chip h-6 px-2.5", kind === "reply_log" ? "bg-navy text-white" : "bg-ivory-300 text-charcoal-400")} onClick={() => setKind("reply_log")}>답변 기록</button>
              {kind === "reply_log" && !c.reply_supported && <span className="text-[11.5px] text-charcoal-400 ml-2 self-center">이 채널은 발송 API 미연동 → 원본 채널에서 답변 후 기록만 저장됩니다.</span>}
            </div>
            <div className="flex gap-2">
              <textarea className="input flex-1 h-16 py-2" value={body} onChange={(e) => setBody(e.target.value)} placeholder={kind === "note" ? "담당자끼리 공유할 메모" : "원본 채널에서 보낸 답변 내용"} />
              <button className="btn-primary self-end" disabled={!body.trim() || send.isPending} onClick={() => send.mutate()}>저장</button>
            </div>
          </div>
        )}
      </div>
      <div className="card p-4 overflow-y-auto hidden xl:block">
        <div className="text-[12px] text-charcoal-400 mb-1">관련 고객</div>
        {c.customer ? (
          <div>
            <Link to={`/customers/${c.customer.id}`} className="text-[15px] font-semibold text-navy hover:underline">{c.customer.name}</Link>
            <div className="flex gap-1 mt-1"><Badge tone={GRADE_TONE[c.customer.grade]}>{c.customer.grade}</Badge>{c.customer.types.map((t: string) => <Badge key={t} tone="navy">{t}</Badge>)}</div>
            <dl className="grid grid-cols-[64px_1fr] gap-y-1 text-[12px] mt-3">
              <dt className="text-charcoal-400">연락처</dt><dd>{c.customer.phone || "-"}</dd>
              <dt className="text-charcoal-400">이메일</dt><dd className="break-all">{c.customer.email || "-"}</dd>
              <dt className="text-charcoal-400">누적</dt><dd>{won(c.customer.total_amount)} · {c.customer.reservation_count}회</dd>
              <dt className="text-charcoal-400">최근 이용</dt><dd>{date(c.customer.last_visit_at)}</dd>
            </dl>
            <div className="text-[12px] font-semibold text-navy mt-4 mb-1.5">최근 예약</div>
            <ul className="space-y-1 text-[12px]">{c.customer.recent_reservations.map((r: any) => (
              <li key={r.id} className="flex justify-between gap-2"><span className="truncate">{r.facility} · {date(r.start_at)}</span><span className="text-charcoal-400">{lbl(L.resStatus, r.status)}</span></li>))}
              {!c.customer.recent_reservations.length && <li className="text-charcoal-300">예약 이력 없음</li>}</ul>
            <div className="text-[12px] font-semibold text-navy mt-4 mb-1.5">다른 상담</div>
            <ul className="space-y-1 text-[12px]">{c.customer.other_conversations.map((o: any) => <li key={o.id} className="truncate text-charcoal-400">{date(o.created_at)} {o.subject}</li>)}</ul>
          </div>
        ) : (
          <div className="text-[12.5px] text-charcoal-400 leading-relaxed">
            <div className="font-medium text-navy">{c.external_profile || "미확인 문의자"}</div>
            확인된 고객 식별정보가 없어 고객 프로필과 연결하지 않았습니다. 문의자가 연락처를 제공하면 고객 검색 후 연결하세요.
            {editable && <LinkCustomer onLink={(cid) => patch.mutate({ customer_id: cid })} />}
          </div>
        )}
        <div className="text-[12px] font-semibold text-navy mt-5 mb-1.5">후속 업무</div>
        <ul className="text-[12px] space-y-1 mb-2">{c.tasks.map((t: any) => <li key={t.id} className="flex gap-1.5"><Badge tone={t.status === "done" ? "forest" : "amber"}>{lbl(L.taskStatus, t.status)}</Badge>{t.title}</li>)}</ul>
        {editable && <div className="flex gap-1.5"><input className="input h-7 flex-1" placeholder="예: 견적서 발송" value={taskTitle} onChange={(e) => setTaskTitle(e.target.value)} />
          <button className="btn-outline h-7 px-2" disabled={!taskTitle} onClick={() => task.mutate()} aria-label="업무 추가"><ListPlus size={14} /></button></div>}
      </div>
    </>
  );
}

function LinkCustomer({ onLink }: { onLink: (id: number) => void }) {
  const [q, setQ] = useState("");
  const { data } = useQuery({ queryKey: ["cust-search", q], queryFn: () => api.get(`/customers${qs({ q, size: 5 })}`), enabled: q.length >= 2 });
  return (
    <div className="mt-3">
      <input className="input w-full h-7" placeholder="고객명/연락처로 검색" value={q} onChange={(e) => setQ(e.target.value)} />
      <ul className="mt-1">{data?.items?.map((c: any) => (
        <li key={c.id}><button className="w-full text-left px-2 py-1 rounded hover:bg-ivory-200 text-[12px]" onClick={() => onLink(c.id)}>{c.name} · {c.phone}</button></li>))}</ul>
    </div>
  );
}
