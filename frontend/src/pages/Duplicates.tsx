import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { GitMerge, Undo2 } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Badge, Card, Empty, ErrorBox, Loading, PageHeader, Tabs } from "../components/ui";
import { api } from "../lib/api";
import { L, date, dt, lbl, won } from "../lib/format";

const REASON: Record<string, string> = { phone: "전화번호 일치", email: "이메일 일치" };

export default function Duplicates() {
  const qc = useQueryClient();
  const [tab, setTab] = useState<"candidates" | "history">("candidates");
  const cands = useQuery({ queryKey: ["duplicates"], queryFn: () => api.get<any[]>("/customers/duplicates") });
  const hist = useQuery({ queryKey: ["merge-history"], queryFn: () => api.get<any[]>("/customers/merge-history"), enabled: tab === "history" });
  const refresh = () => { qc.invalidateQueries({ queryKey: ["duplicates"] }); qc.invalidateQueries({ queryKey: ["merge-history"] }); qc.invalidateQueries({ queryKey: ["customers"] }); };
  const merge = useMutation({ mutationFn: (b: any) => api.post("/customers/merge", b), onSuccess: refresh });
  const undo = useMutation({ mutationFn: (id: number) => api.post(`/customers/merge/${id}/undo`), onSuccess: refresh });

  return (
    <div>
      <PageHeader en="Identity Resolution" title="중복 고객 통합"
        desc="정규화된 전화번호·이메일·확인된 외부 ID로만 후보를 찾습니다. 이름이나 SNS 닉네임만 같은 경우는 병합 후보가 아닙니다."
        actions={<Link to="/customers" className="btn-outline">고객 목록</Link>} />
      <div className="mb-4"><Tabs value={tab} onChange={setTab} items={[{ value: "candidates", label: `병합 후보 ${cands.data?.length ?? ""}` }, { value: "history", label: "병합 이력" }]} /></div>
      {tab === "candidates" && (
        <div className="space-y-4">
          {cands.isLoading && <Loading />}
          {cands.error && <ErrorBox error={cands.error} />}
          {cands.data?.length === 0 && <Card><Empty title="중복 의심 고객이 없습니다." /></Card>}
          {cands.data?.map((c) => (
            <Card key={c.customer_ids.join("-")} title={<span className="flex items-center gap-2">{c.reasons.map((r: string) => <Badge key={r} tone="gold">{REASON[r]}</Badge>)}
              <Badge tone={c.mode === "auto" ? "forest" : "amber"}>{c.mode === "auto" ? "자동 병합 가능 (신뢰도 높음)" : "관리자 승인 필요"}</Badge></span>}>
              <div className="grid md:grid-cols-2 gap-3">
                {c.customers.map((x: any, i: number) => (
                  <div key={x.id} className="rounded-lg border border-ivory-400 p-3.5 text-[12.5px]">
                    <div className="flex items-center justify-between mb-2">
                      <Link to={`/customers/${x.id}`} className="font-semibold text-navy hover:underline">{x.name}</Link>
                      <span className="text-charcoal-400">{x.crm_no}</span>
                    </div>
                    <dl className="grid grid-cols-[72px_1fr] gap-y-1">
                      <dt className="text-charcoal-400">연락처</dt><dd>{x.phone || "-"}</dd>
                      <dt className="text-charcoal-400">이메일</dt><dd>{x.email || "-"}</dd>
                      <dt className="text-charcoal-400">출처</dt><dd>{lbl(L.source, x.source_system)} · {x.external_ids.map((e: any) => e.external_id).join(", ")}</dd>
                      <dt className="text-charcoal-400">등록일</dt><dd>{date(x.created_at)}</dd>
                      <dt className="text-charcoal-400">이용</dt><dd>{x.reservation_count}회 · {won(x.total_amount)}</dd>
                    </dl>
                    <button className="btn-primary mt-3 w-full" disabled={merge.isPending}
                      onClick={() => confirm(`${x.name}(${x.crm_no})을 기준으로 병합합니다. 병합 이력에서 취소할 수 있습니다.`) &&
                        merge.mutate({ primary_id: x.id, secondary_id: c.customer_ids.find((y: number) => y !== x.id), reason: c.reasons.map((r: string) => REASON[r]).join(", "), mode: "manual" })}>
                      <GitMerge size={14} />이 프로필로 병합{i === 0 ? " (기존 고객)" : ""}
                    </button>
                  </div>
                ))}
              </div>
            </Card>
          ))}
        </div>
      )}
      {tab === "history" && (
        <Card>
          {hist.isLoading && <Loading />}
          {hist.data?.length === 0 && <Empty title="병합 이력이 없습니다." />}
          <table className="w-full text-[12.5px]">
            <thead className="bg-ivory-200"><tr><th className="th">병합일시</th><th className="th">기준 고객</th><th className="th">병합된 고객</th><th className="th">방식</th><th className="th">사유</th><th className="th"></th></tr></thead>
            <tbody>{hist.data?.map((h) => (
              <tr key={h.id}>
                <td className="td">{dt(h.merged_at)}</td>
                <td className="td"><Link className="text-navy hover:underline" to={`/customers/${h.primary.id}`}>{h.primary.name} {h.primary.crm_no}</Link></td>
                <td className="td">{h.merged.name} {h.merged.crm_no}</td>
                <td className="td">{h.mode === "auto" ? "자동" : "관리자 승인"}</td>
                <td className="td">{h.reason}</td>
                <td className="td text-right">{h.undone_at ? <Badge>취소됨 {date(h.undone_at)}</Badge> :
                  <button className="btn-outline h-7" onClick={() => undo.mutate(h.id)}><Undo2 size={13} />병합 취소</button>}</td>
              </tr>))}
            </tbody>
          </table>
        </Card>
      )}
    </div>
  );
}
