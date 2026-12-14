import { MetricLabel } from "../components/MetricLabel";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowDownUp, Columns3, Download, GitMerge, Plus } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { Badge, Card, ErrorBox, Field, GRADE_TONE, Loading, Modal, PageHeader, Pagination, cx } from "../components/ui";
import { api, qs } from "../lib/api";
import { useAuth } from "../lib/auth";
import { L, date, lbl, won } from "../lib/format";

const COLUMNS = [
  { key: "crm_no", label: "고객번호", sort: "crm_no" },
  { key: "name", label: "고객명", sort: "name" },
  { key: "types", label: "고객 유형" },
  { key: "grade", label: "등급" },
  { key: "phone", label: "연락처" },
  { key: "email", label: "이메일" },
  { key: "instrument", label: "악기·전공" },
  { key: "organization_name", label: "소속" },
  { key: "first_channel", label: "유입 채널" },
  { key: "total_amount", label: "누적 이용금액", sort: "total_amount" },
  { key: "reservation_count", label: "이용 횟수", sort: "reservation_count" },
  { key: "last_visit_at", label: "최근 이용일", sort: "last_visit_at" },
  { key: "marketing_consent", label: "수신 동의" },
  { key: "tags", label: "태그" },
] as const;
const DEFAULT_COLS = ["crm_no", "name", "types", "grade", "phone", "instrument", "first_channel", "total_amount", "reservation_count", "last_visit_at", "marketing_consent"];

export default function Customers() {
  const [sp, setSp] = useSearchParams();
  const { can } = useAuth();
  const nav = useNavigate();
  const [cols, setCols] = useState<string[]>(() => JSON.parse(localStorage.getItem("rode_cols") || "null") || DEFAULT_COLS);
  const [colOpen, setColOpen] = useState(false);
  const [createOpen, setCreateOpen] = useState(false);
  const [qInput, setQInput] = useState(sp.get("q") || "");
  useEffect(() => { localStorage.setItem("rode_cols", JSON.stringify(cols)); }, [cols]);
  useEffect(() => { setQInput(sp.get("q") || ""); }, [sp]);
  const params = {
    q: sp.get("q"), type: sp.get("type"), grade: sp.get("grade"), channel: sp.get("channel"), tag: sp.get("tag"),
    kind: sp.get("kind"), consent: sp.get("consent"), segment_id: sp.get("segment_id"), created_within: sp.get("created_within"),
    sort: sp.get("sort") || "last_visit_at", order: sp.get("order") || "desc", page: Number(sp.get("page") || 1), size: 20,
  };
  const set = (k: string, v: string | null) => { const n = new URLSearchParams(sp); v ? n.set(k, v) : n.delete(k); if (k !== "page") n.delete("page"); setSp(n); };
  const { data: meta } = useQuery({ queryKey: ["meta"], queryFn: () => api.get("/meta") });
  const { data: segs } = useQuery({ queryKey: ["segments"], queryFn: () => api.get<any[]>("/segments") });
  const { data, isLoading, error } = useQuery({ queryKey: ["customers", params], queryFn: () => api.get(`/customers${qs(params)}`) });
  const sortBy = (s: string) => { const n = new URLSearchParams(sp); n.set("order", params.sort === s && params.order === "desc" ? "asc" : "desc"); n.set("sort", s); setSp(n); };
  const exportXlsx = () => api.download(`/customers/export${qs({ ...params, page: undefined, size: undefined })}`, "customers.xlsx").catch((e) => alert(e.message));

  const cell = (c: any, key: string) => {
    switch (key) {
      case "name": return <Link to={`/customers/${c.id}`} className="font-medium text-navy hover:underline">{c.name}{c.kind === "group" && <Badge tone="navy" className="ml-1.5">단체</Badge>}</Link>;
      case "types": return <span className="text-charcoal-400">{c.types.join(", ")}</span>;
      case "grade": return <Badge tone={GRADE_TONE[c.grade]}>{c.grade}</Badge>;
      case "first_channel": return lbl(L.channel, c.first_channel);
      case "total_amount": return <span className="tabular-nums">{won(c.total_amount)}</span>;
      case "reservation_count": return <span className="tabular-nums">{c.reservation_count}회</span>;
      case "last_visit_at": return c.last_visit_at ? date(c.last_visit_at) : <span className="text-charcoal-300">이용 없음</span>;
      case "marketing_consent": return c.marketing_consent ? <Badge tone="forest">동의</Badge> : <Badge>미동의</Badge>;
      case "tags": return <div className="flex gap-1">{c.tags.map((t: any) => <Badge key={t.id} tone={t.color}>{t.name}</Badge>)}</div>;
      case "instrument": return c.instrument || "-";
      default: return c[key] ?? "-";
    }
  };

  return (
    <div>
      <PageHeader en="Customers" title="통합 고객관리" desc="홈페이지·네이버 예약·상담 채널에서 수집된 고객을 하나의 프로필로 통합 관리합니다."
        actions={<>
          {can("customers.merge") && <Link to="/customers/duplicates" className="btn-outline"><GitMerge size={14} />중복 고객 통합</Link>}
          {can("customers.export") && <button className="btn-outline" onClick={exportXlsx}><Download size={14} />Excel 내보내기</button>}
          {can("customers.edit") && <button className="btn-primary" onClick={() => setCreateOpen(true)}><Plus size={14} />고객 등록</button>}
        </>} />
      <Card bodyClass="p-4">
        <div className="flex flex-wrap gap-2 items-center mb-3">
          <form onSubmit={(e) => { e.preventDefault(); set("q", qInput.trim() || null); }} className="flex gap-1.5">
            <input className="input w-60" placeholder="이름·연락처·이메일·고객번호·소속" value={qInput} onChange={(e) => setQInput(e.target.value)} aria-label="고객 검색" />
            <button className="btn-primary">검색</button>
          </form>
          <select className="input" value={params.type || ""} onChange={(e) => set("type", e.target.value)} aria-label="고객 유형">
            <option value="">고객 유형</option>{meta?.lookups?.customer_type?.map((t: any) => <option key={t.code}>{t.code}</option>)}
          </select>
          <select className="input" value={params.grade || ""} onChange={(e) => set("grade", e.target.value)} aria-label="등급">
            <option value="">등급</option><option value="VIP">VIP</option><option value="골드">골드</option><option value="실버">실버</option><option value="일반">일반</option><option value="VIP,골드">VIP+골드</option>
          </select>
          <select className="input" value={params.channel || ""} onChange={(e) => set("channel", e.target.value)} aria-label="유입 채널">
            <option value="">유입 채널</option>{meta?.lookups?.channel?.map((t: any) => <option key={t.code} value={t.code}>{lbl(L.channel, t.code)}</option>)}
          </select>
          <select className="input" value={params.kind || ""} onChange={(e) => set("kind", e.target.value)} aria-label="개인/단체">
            <option value="">개인·단체</option><option value="individual">개인</option><option value="group">단체</option>
          </select>
          <select className="input" value={params.consent || ""} onChange={(e) => set("consent", e.target.value)} aria-label="수신 동의">
            <option value="">수신 동의</option><option value="true">동의</option><option value="false">미동의</option>
          </select>
          <select className="input" value={params.tag || ""} onChange={(e) => set("tag", e.target.value)} aria-label="태그">
            <option value="">태그</option>{meta?.tags?.map((t: any) => <option key={t.id}>{t.name}</option>)}
          </select>
          <select className="input max-w-44" value={params.segment_id || ""} onChange={(e) => set("segment_id", e.target.value)} aria-label="세그먼트">
            <option value="">세그먼트</option>{segs?.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select>
          {[...sp.keys()].length > 0 && <button className="btn-ghost text-charcoal-400" onClick={() => setSp(new URLSearchParams())}>필터 초기화</button>}
          <div className="relative ml-auto">
            <button className="btn-outline" onClick={() => setColOpen((v) => !v)} aria-expanded={colOpen}><Columns3 size={14} />컬럼</button>
            {colOpen && (
              <div className="absolute right-0 mt-1 card p-3 z-20 w-48 space-y-1.5">
                {COLUMNS.map((c) => (
                  <label key={c.key} className="flex items-center gap-2 text-[12.5px]">
                    <input type="checkbox" checked={cols.includes(c.key)} onChange={(e) => setCols(e.target.checked ? [...cols, c.key] : cols.filter((x) => x !== c.key))} /><MetricLabel scope="customer" label={c.label}/>
                  </label>
                ))}
              </div>
            )}
          </div>
        </div>
        {data?.items?.[0]?.pii_masked && <div className="text-[11.5px] text-gold-700 mb-2">권한에 따라 연락처·이메일이 마스킹되어 표시됩니다.</div>}
        {isLoading && <Loading />}
        {error && <ErrorBox error={error} />}
        {data && (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-[12.5px]">
                <thead className="bg-ivory-200">
                  <tr>{COLUMNS.filter((c) => cols.includes(c.key)).map((c) => (
                    <th key={c.key} className="th">
                      {"sort" in c ? <button className={cx("inline-flex items-center gap-1 hover:text-navy", params.sort === c.sort && "text-navy")} onClick={() => sortBy(c.sort)}><MetricLabel scope="customer" label={c.label}/><ArrowDownUp size={11} /></button> : c.label}
                    </th>))}</tr>
                </thead>
                <tbody>
                  {data.items.map((c: any) => (
                    <tr key={c.id} className="hover:bg-ivory-100 cursor-pointer" onClick={(e) => { if ((e.target as HTMLElement).tagName !== "A") nav(`/customers/${c.id}`); }}>
                      {COLUMNS.filter((x) => cols.includes(x.key)).map((x) => <td key={x.key} className="td">{cell(c, x.key)}</td>)}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination page={params.page} size={20} total={data.total} onChange={(p) => set("page", String(p))} />
          </>
        )}
      </Card>
      <CreateCustomer open={createOpen} onClose={() => setCreateOpen(false)} meta={meta} />
    </div>
  );
}

function CreateCustomer({ open, onClose, meta }: { open: boolean; onClose: () => void; meta: any }) {
  const qc = useQueryClient();
  const nav = useNavigate();
  const [f, setF] = useState<any>({ name: "", kind: "individual", types: [], phone: "", email: "", instrument: "", organization_name: "", marketing_consent: false });
  const m = useMutation({
    mutationFn: () => api.post("/customers", { ...f, phone: f.phone || null, email: f.email || null }),
    onSuccess: (c: any) => { qc.invalidateQueries({ queryKey: ["customers"] }); onClose(); nav(`/customers/${c.id}`); },
  });
  return (
    <Modal open={open} onClose={onClose} title="고객 직접 등록">
      <div className="grid grid-cols-2 gap-3">
        <Field label="고객명 *"><input className="input" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
        <Field label="개인/단체"><select className="input" value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value })}><option value="individual">개인</option><option value="group">단체</option></select></Field>
        <Field label="연락처"><input className="input" value={f.phone} onChange={(e) => setF({ ...f, phone: e.target.value })} placeholder="010-0000-0000" /></Field>
        <Field label="이메일"><input className="input" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></Field>
        <Field label="고객 유형"><select className="input" value={f.types[0] || ""} onChange={(e) => setF({ ...f, types: e.target.value ? [e.target.value] : [] })}>
          <option value="">선택</option>{meta?.lookups?.customer_type?.map((t: any) => <option key={t.code}>{t.code}</option>)}</select></Field>
        <Field label="악기·전공"><input className="input" value={f.instrument} onChange={(e) => setF({ ...f, instrument: e.target.value })} /></Field>
        <Field label="소속"><input className="input" value={f.organization_name} onChange={(e) => setF({ ...f, organization_name: e.target.value })} /></Field>
        <label className="flex items-center gap-2 mt-5 text-[12.5px]"><input type="checkbox" checked={f.marketing_consent} onChange={(e) => setF({ ...f, marketing_consent: e.target.checked })} />마케팅 수신 동의 (동의서 확인됨)</label>
      </div>
      <p className="text-[11.5px] text-charcoal-400 mt-3">확인되지 않은 항목은 비워두셔도 됩니다. 연락처·이메일이 같은 고객이 있으면 등록되지 않습니다.</p>
      {m.error && <div className="text-[12.5px] text-[#9A4634] mt-2">{(m.error as Error).message}</div>}
      <div className="flex justify-end gap-2 mt-4"><button className="btn-outline" onClick={onClose}>취소</button>
        <button className="btn-primary" disabled={!f.name || m.isPending} onClick={() => m.mutate()}>등록</button></div>
    </Modal>
  );
}
