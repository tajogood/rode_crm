import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Trash2, Users } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Badge, Card, ErrorBox, GRADE_TONE, Loading, Modal, PageHeader } from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { won } from "../lib/format";

const OP_LABEL: Record<string, string> = { contains: "포함", eq: "=", in: "중 하나", ">=": "이상", "<=": "이하", has: "있음", not_has: "없음" };

export default function Segments() {
  const { can } = useAuth();
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const { data, isLoading, error } = useQuery({ queryKey: ["segments"], queryFn: () => api.get<any[]>("/segments") });
  const { data: fields } = useQuery({ queryKey: ["segment-fields"], queryFn: () => api.get("/segments/fields") });
  const del = useMutation({ mutationFn: (id: number) => api.del(`/segments/${id}`), onSuccess: () => qc.invalidateQueries({ queryKey: ["segments"] }) });
  const describe = (r: any) => r.conditions.map((c: any) => `${fields?.[c.field]?.label ?? c.field} ${Array.isArray(c.value) ? c.value.join("/") : String(c.value)} ${OP_LABEL[c.op] ?? c.op}`).join(r.match === "all" ? " AND " : " OR ");

  return (
    <div>
      <PageHeader en="Segments" title="고객 세그먼트" desc="조건을 조합해 동적 고객 그룹을 만들고 캠페인 대상으로 활용합니다. 인원은 조회 시점에 실시간 계산됩니다."
        actions={can("customers.edit") && <button className="btn-primary" onClick={() => setOpen(true)}><Plus size={14} />세그먼트 만들기</button>} />
      {isLoading && <Loading />}
      {error && <ErrorBox error={error} />}
      <div className="grid sm:grid-cols-2 xl:grid-cols-3 gap-4">
        {data?.map((s) => (
          <div key={s.id} className="card p-4 flex flex-col">
            <div className="flex items-start justify-between gap-2">
              <div>
                <div className="font-semibold text-navy">{s.name}</div>
                <div className="text-[12px] text-charcoal-400">{s.description}</div>
              </div>
              <Badge tone={s.kind === "system" ? "navy" : "gold"}>{s.kind === "system" ? "기본" : "사용자"}</Badge>
            </div>
            <div className="text-[11.5px] text-charcoal-300 mt-2 line-clamp-2">{fields && describe(s.rules)}</div>
            <div className="flex items-end justify-between mt-auto pt-3">
              <div><div className="text-[24px] font-bold text-navy leading-none">{s.count?.toLocaleString() ?? "-"}<span className="text-[13px] font-medium ml-0.5">명</span></div>
                <div className="text-[11.5px] text-forest mt-1">수신 동의 {s.consent_count?.toLocaleString()}명</div></div>
              <div className="flex gap-1">
                {s.kind !== "system" && can("customers.edit") && <button className="btn-ghost h-7 px-1.5" onClick={() => del.mutate(s.id)} aria-label="삭제"><Trash2 size={14} /></button>}
                <Link to={`/customers?segment_id=${s.id}`} className="btn-outline h-7"><Users size={13} />고객 보기</Link>
              </div>
            </div>
          </div>
        ))}
      </div>
      {fields && <Builder key={String(open)} open={open} onClose={() => setOpen(false)} fields={fields} />}
    </div>
  );
}

function Builder({ open, onClose, fields }: { open: boolean; onClose: () => void; fields: any }) {
  const qc = useQueryClient();
  const [name, setName] = useState("");
  const [match, setMatch] = useState("all");
  const [conds, setConds] = useState<any[]>([{ field: "types", op: "contains", value: "아티스트" }, { field: "last_visit_days", op: ">=", value: 180 }]);
  const rules = { match, conditions: conds };
  const preview = useMutation({ mutationFn: () => api.post("/segments/preview", { rules }) });
  const save = useMutation({ mutationFn: () => api.post("/segments", { name, rules }), onSuccess: () => { qc.invalidateQueries({ queryKey: ["segments"] }); onClose(); } });
  const upd = (i: number, patch: any) => setConds(conds.map((c, j) => (j === i ? { ...c, ...patch } : c)));
  return (
    <Modal open={open} onClose={onClose} title="동적 세그먼트 만들기" wide>
      <div className="flex gap-2 mb-4">
        <input className="input flex-1" placeholder="세그먼트 이름 (예: 6개월 미방문 아티스트)" value={name} onChange={(e) => setName(e.target.value)} />
        <select className="input" value={match} onChange={(e) => setMatch(e.target.value)}><option value="all">모든 조건 충족 (AND)</option><option value="any">하나 이상 충족 (OR)</option></select>
      </div>
      <div className="space-y-2">
        {conds.map((c, i) => {
          const f = fields[c.field];
          return (
            <div key={i} className="flex flex-wrap gap-2 items-center">
              <select className="input w-52" value={c.field} onChange={(e) => { const nf = fields[e.target.value]; upd(i, { field: e.target.value, op: nf.ops[0], value: nf.type === "bool" ? true : nf.options?.[0] ?? "" }); }}>
                {Object.entries(fields).map(([k, v]: any) => <option key={k} value={k}>{v.label}</option>)}
              </select>
              <select className="input w-28" value={c.op} onChange={(e) => upd(i, { op: e.target.value })}>{f.ops.map((o: string) => <option key={o} value={o}>{OP_LABEL[o]}</option>)}</select>
              {f.type === "bool" ? (
                <select className="input w-28" value={String(c.value)} onChange={(e) => upd(i, { value: e.target.value === "true" })}><option value="true">예</option><option value="false">아니오</option></select>
              ) : f.options ? (
                <select className="input w-40" value={c.value} onChange={(e) => upd(i, { value: e.target.value })}>{f.options.map((o: string) => <option key={o}>{o}</option>)}</select>
              ) : (
                <input className="input w-40" type={f.type === "number" ? "number" : "text"} value={c.value} onChange={(e) => upd(i, { value: f.type === "number" ? Number(e.target.value) : e.target.value })} />
              )}
              <button className="btn-ghost h-7 px-1.5" onClick={() => setConds(conds.filter((_, j) => j !== i))} aria-label="조건 삭제"><Trash2 size={14} /></button>
            </div>
          );
        })}
        <button className="btn-ghost text-gold-700" onClick={() => setConds([...conds, { field: "grade", op: "eq", value: "VIP" }])}><Plus size={14} />조건 추가</button>
      </div>
      <div className="flex justify-between items-center mt-4 pt-4 border-t border-ivory-300">
        <button className="btn-outline" onClick={() => preview.mutate()}>대상 고객 미리보기</button>
        <div className="flex gap-2"><button className="btn-outline" onClick={onClose}>취소</button><button className="btn-primary" disabled={!name || save.isPending} onClick={() => save.mutate()}>저장</button></div>
      </div>
      {(preview.error || save.error) && <div className="text-[12.5px] text-[#9A4634] mt-2">{((preview.error || save.error) as Error).message}</div>}
      {preview.data && (
        <div className="mt-4">
          <div className="text-[13px] mb-2"><b className="text-navy text-[18px]">{preview.data.count.toLocaleString()}</b>명 · 마케팅 수신 동의 <b className="text-forest">{preview.data.consent_count.toLocaleString()}</b>명</div>
          <table className="w-full text-[12px]"><tbody>{preview.data.sample.slice(0, 8).map((c: any) => (
            <tr key={c.id}><td className="td">{c.crm_no}</td><td className="td">{c.name}</td><td className="td"><Badge tone={GRADE_TONE[c.grade]}>{c.grade}</Badge></td><td className="td">{c.types.join(", ")}</td><td className="td text-right">{won(c.total_amount)}</td></tr>
          ))}</tbody></table>
        </div>
      )}
    </Modal>
  );
}
