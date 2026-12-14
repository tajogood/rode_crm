import { useMutation, useQuery } from "@tanstack/react-query";
import { Bot, Send, ShieldAlert } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Badge, PageHeader, cx } from "../components/ui";
import { api } from "../lib/api";

type Msg = { role: "user" | "ai"; text: string; res?: any };

export default function AIAssistant() {
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [q, setQ] = useState("");
  const end = useRef<HTMLDivElement>(null);
  const { data: sugg } = useQuery({ queryKey: ["ai-sugg"], queryFn: () => api.get<string[]>("/ai/suggestions") });
  const { data: status } = useQuery({queryKey:["ai-status"],queryFn:()=>api.get("/ai/status")});
  const ask = useMutation({
    mutationFn: (question: string) => api.post("/ai/ask", { question }),
    onSuccess: (res) => setMsgs((m) => [...m, { role: "ai", text: res.answer, res }]),
    onError: (e) => setMsgs((m) => [...m, { role: "ai", text: (e as Error).message }]),
  });
  const submit = (text: string) => { if (!text.trim() || ask.isPending) return; setMsgs((m) => [...m, { role: "user", text }]); setQ(""); ask.mutate(text); };
  useEffect(() => { end.current?.scrollIntoView({ behavior: "smooth" }); }, [msgs]);

  return (
    <div>
      <PageHeader en="AI Assistant" title="AI 경영·마케팅 비서" desc="질문에 필요한 CRM 집계 데이터를 Gemini 등 설정된 AI에 전달하여 분석합니다. 고객에게 직접 연락하거나 데이터를 수정하지 않습니다."
        actions={<Badge tone={status?.available?"forest":"amber"}>{status?.available?status.provider+" · "+status.model+" · 설정됨":"AI 미설정 · 기존 분석"}</Badge>} />
      <div className="grid grid-cols-1 xl:grid-cols-[1fr_300px] gap-4">
        <div className="card flex flex-col h-[calc(100vh-200px)] min-h-[520px]">
          <div className="flex-1 overflow-y-auto p-5 space-y-4">
            {msgs.length === 0 && (
              <div className="text-center py-16">
                <div className="mx-auto h-12 w-12 rounded-full bg-navy text-gold-300 grid place-items-center"><Bot size={22} /></div>
                <div className="mt-3 font-semibold text-navy">무엇을 분석해 드릴까요?</div>
                <div className="text-[12.5px] text-charcoal-400 mt-1">오른쪽 예시 질문을 눌러 시작해 보세요.</div>
              </div>
            )}
            {msgs.map((m, i) => (
              <div key={i} className={cx("max-w-[92%]", m.role === "user" && "ml-auto")}>
                {m.role === "user" ? (
                  <div className="rounded-xl bg-navy text-white px-4 py-2.5 text-[13px]">{m.text}</div>
                ) : (
                  <div className="rounded-xl border border-ivory-400 bg-white px-4 py-3 text-[13px] leading-relaxed">
                    {m.res?.blocked && <div className="flex items-center gap-1.5 text-[#9A4634] font-medium mb-1"><ShieldAlert size={14} />요청 차단</div>}
                    <div className="whitespace-pre-wrap">{m.text}</div>
                    {m.res?.draft && <pre className="mt-3 whitespace-pre-wrap rounded-lg bg-ivory-200 p-3 font-sans text-[12.5px]">{m.res.draft}</pre>}
                    {m.res?.table && m.res.table.rows.length > 0 && (
                      <div className="mt-3 max-h-72 overflow-auto rounded-lg border border-ivory-300">
                        <table className="w-full text-[12px]"><thead className="bg-ivory-200 sticky top-0"><tr>{m.res.table.columns.map((c: string) => <th key={c} className="th">{c}</th>)}</tr></thead>
                          <tbody>{m.res.table.rows.slice(0, 30).map((r: any[], j: number) => <tr key={j}>{r.map((v, k) => <td key={k} className="td">{v}</td>)}</tr>)}</tbody></table>
                      </div>
                    )}
                    {m.res?.suggestions && <ul className="mt-2 list-disc ml-5 text-[12.5px] text-charcoal-400">{m.res.suggestions.slice(0, 5).map((s: string) => <li key={s}>{s}</li>)}</ul>}
                    {(m.res?.period || m.res?.basis) && (
                      <div className="mt-3 pt-2 border-t border-ivory-300 text-[11.5px] text-charcoal-400 space-y-0.5">
                        {m.res.period && <div>데이터 기간: {m.res.period}</div>}
                        {m.res.basis && <div>분석 근거: {m.res.basis}</div>}
                        {m.res.mode && <div>방식: {m.res.mode}</div>}
                        {m.res.links?.length > 0 && <div className="flex gap-2 flex-wrap">관련 화면: {m.res.links.map((l: any) => <Link key={l.href} to={l.href} className="text-gold-700 underline">{l.label}</Link>)}</div>}
                      </div>
                    )}
                  </div>
                )}
              </div>
            ))}
            {ask.isPending && <div className="text-[12.5px] text-charcoal-400">분석 중…</div>}
            <div ref={end} />
          </div>
          <form className="border-t border-ivory-300 p-3 flex gap-2" onSubmit={(e) => { e.preventDefault(); submit(q); }}>
            <input className="input flex-1 h-10" placeholder="예: 지난달 시설별 매출을 비교해줘" value={q} onChange={(e) => setQ(e.target.value)} />
            <button className="btn-primary h-10 px-4" disabled={ask.isPending}><Send size={15} /></button>
          </form>
        </div>
        <div className="card p-4">
          <div className="font-semibold text-navy text-[13px] mb-2">예시 질문</div>
          <ul className="space-y-1.5">{sugg?.map((s) => <li key={s}><button className="text-left text-[12.5px] text-charcoal hover:text-navy hover:bg-ivory-200 rounded-md px-2 py-1.5 w-full" onClick={() => submit(s)}>{s}</button></li>)}</ul>
          <div className="mt-4 rounded-lg bg-ivory-200 p-3 text-[11.5px] text-charcoal-400 leading-relaxed">
            · 주민번호·비밀번호·결제수단 등 민감정보 조회는 차단됩니다.<br />· 답변에는 데이터 기간과 근거가 표시됩니다.<br />· 승인된 집계만 AI로 전달하며 AI가 생성한 SQL은 실행하지 않습니다.<br />· 고객 이름·연락처 등 개인정보를 질문에 입력하지 마세요.<br />· 개별 고객 명단은 기존 고객관리 메뉴에서 조회하세요.
          </div>
        </div>
      </div>
    </div>
  );
}
