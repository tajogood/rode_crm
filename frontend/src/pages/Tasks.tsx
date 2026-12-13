import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Badge, Loading, PageHeader, cx } from "../components/ui";
import { api, qs } from "../lib/api";
import { L, date, lbl } from "../lib/format";

const COLS = ["todo", "in_progress", "done"];
const PRI_TONE: Record<string, string> = { low: "gray", normal: "navy", high: "amber", urgent: "red" };

export default function Tasks() {
  const qc = useQueryClient();
  const [mine, setMine] = useState(false);
  const [title, setTitle] = useState("");
  const [due, setDue] = useState("");
  const { data, isLoading } = useQuery({ queryKey: ["tasks", mine], queryFn: () => api.get<any[]>(`/tasks${qs({ mine: mine || undefined })}`) });
  const refresh = () => qc.invalidateQueries({ queryKey: ["tasks"] });
  const create = useMutation({ mutationFn: () => api.post("/tasks", { title, due_at: due ? new Date(due).toISOString() : null }), onSuccess: () => { setTitle(""); setDue(""); refresh(); } });
  const move = useMutation({ mutationFn: ({ id, status }: { id: number; status: string }) => api.patch(`/tasks/${id}`, { status }), onSuccess: refresh });
  return (
    <div>
      <PageHeader en="Tasks" title="업무관리" desc="상담 후속 조치, 마케팅 업무를 담당자·마감일과 함께 관리합니다." />
      <div className="flex flex-wrap gap-2 mb-4">
        <input className="input w-72" placeholder="새 업무 (예: VIP 고객 대관 제안 연락)" value={title} onChange={(e) => setTitle(e.target.value)} />
        <input className="input" type="date" value={due} onChange={(e) => setDue(e.target.value)} aria-label="마감일" />
        <button className="btn-primary" disabled={!title} onClick={() => create.mutate()}><Plus size={14} />추가</button>
        <label className="flex items-center gap-1.5 text-[12.5px] ml-auto"><input type="checkbox" checked={mine} onChange={(e) => setMine(e.target.checked)} />내 업무만</label>
      </div>
      {isLoading ? <Loading /> : (
        <div className="grid md:grid-cols-3 gap-4">
          {COLS.map((col) => (
            <div key={col} className="rounded-xl bg-ivory-300/60 p-3">
              <div className="font-semibold text-navy text-[13px] mb-2 px-1">{L.taskStatus[col]} <span className="text-charcoal-400 font-normal">{data?.filter((t) => t.status === col).length}</span></div>
              <div className="space-y-2">
                {data?.filter((t) => t.status === col).map((t) => (
                  <div key={t.id} className={cx("card p-3", t.overdue && "border-[#E3B8AD]")}>
                    <div className="text-[12.5px] font-medium text-navy">{t.title}</div>
                    <div className="flex flex-wrap items-center gap-1.5 mt-2 text-[11px] text-charcoal-400">
                      <Badge tone={PRI_TONE[t.priority]}>{lbl(L.priority, t.priority)}</Badge>
                      {t.due_at && <span className={cx(t.overdue && "text-[#9A4634] font-medium")}>마감 {date(t.due_at)}</span>}
                      {t.assignee && <span>· {t.assignee.name}</span>}
                    </div>
                    <div className="flex gap-2 mt-2 text-[11.5px]">
                      {t.customer && <Link className="text-gold-700 hover:underline" to={`/customers/${t.customer.id}`}>고객: {t.customer.name}</Link>}
                      {t.conversation_id && <Link className="text-gold-700 hover:underline" to={`/inbox?id=${t.conversation_id}`}>상담 보기</Link>}
                      <select className="ml-auto input h-6 text-[11px] px-1" value={t.status} onChange={(e) => move.mutate({ id: t.id, status: e.target.value })} aria-label="상태 변경">
                        {COLS.map((c) => <option key={c} value={c}>{L.taskStatus[c]}</option>)}
                      </select>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
