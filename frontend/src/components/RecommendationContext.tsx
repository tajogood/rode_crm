import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../lib/api";
import { ErrorBox } from "./ui";

export default function RecommendationContext({ id }: { id: string }) {
  const [answer, setAnswer] = useState("");
  const [copied, setCopied] = useState(false);
  const prep = useMutation({ mutationFn: () => api.get("/customers/" + id + "/recommendation-context"),
    onSuccess: () => { setAnswer(""); setCopied(false); } });
  const run = useMutation({ mutationFn: () => api.post("/customers/" + id + "/recommendation"),
    onSuccess: (r) => setAnswer(r.answer) });
  const d = prep.data;
  return <div className="space-y-3 text-[12.5px]">
    <p className="text-charcoal-400">고객의 실제 이용 이력과 유사 고객 집계 패턴을 AI 분석용 데이터로 준비합니다. 고정 규칙으로 추천하지 않습니다.</p>
    <button className="btn-primary" disabled={prep.isPending || run.isPending} onClick={() => prep.mutate()}>{prep.isPending ? "준비 중…" : "AI 분석 데이터 준비"}</button>
    {prep.error && <ErrorBox error={prep.error} />}
    {d && <>
      <div className="rounded bg-ivory-200 p-3">
        <div>{d.provider} {d.model && "· " + d.model} · {d.ai_available ? "설정됨" : "미설정"}</div>
        <div>최근 365일 · {d.context.demo_mode ? "가상 데이터" : "수집 데이터"}</div>
        <div>이용 시설 유형 {d.context.customer.completed_usage.length}개 · 비교 고객 {d.context.peer_patterns.sample_size != null ? d.context.peer_patterns.sample_size + "명" : "5명 미만 / 미공개"}</div>
        <p className="mt-1 text-charcoal-400">이름·연락처·상담 원문 제외. 비교 집계는 상관관계이며 구매 확률이 아닙니다.</p>
      </div>
      <details><summary className="cursor-pointer font-medium text-navy">AI 입력 데이터 및 프롬프트 보기</summary>
        <pre className="mt-2 max-h-80 overflow-auto whitespace-pre-wrap break-words rounded bg-ivory-100 p-3 text-[11px]">{d.prompt}</pre>
      </details>
      <div className="flex flex-wrap gap-2">
        <button className="btn-outline" onClick={async () => { try { await navigator.clipboard.writeText(d.prompt); setCopied(true); } catch { setCopied(false); } }}>{copied ? "복사됨" : "프롬프트 복사"}</button>
        <button className="btn-outline" onClick={() => { const url = URL.createObjectURL(new Blob([JSON.stringify(d.context,null,2)],{type:"application/json"})); const a=document.createElement("a"); a.href=url; a.download="recommendation-context.json"; a.click(); URL.revokeObjectURL(url); }}>JSON 다운로드</button>
        <button className="btn-primary" disabled={!d.ai_available || run.isPending || prep.isPending}
          onClick={() => { if (confirm("최신 이용 데이터로 다시 집계하여 개인 식별정보를 제외한 분석 데이터를 " + d.provider + " API에 전송할까요?")) { setAnswer(""); run.mutate(); } }}>{run.isPending ? "분석 중…" : d.provider + " 추천 받기"}</button>
      </div>
      {!d.gpt_available && <p className="text-charcoal-400">{d.provider} API 미설정 / 운영 데이터 전송 미승인. 데이터 준비 및 복사는 사용 가능합니다.</p>}
      {run.error && <ErrorBox error={run.error} />}
      {answer && <div className="rounded border border-ivory-400 p-3 whitespace-pre-wrap"><b>{run.data?.provider || d.provider} 제안 · 직원 검토 필요</b><div className="mt-2">{answer}</div></div>}
    </>}
  </div>;
}
