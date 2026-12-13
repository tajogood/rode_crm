import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, Download, FileSpreadsheet, Undo2 } from "lucide-react";
import { useState } from "react";
import { Badge, Card, Loading, PageHeader, cx } from "../components/ui";
import { api } from "../lib/api";
import { L, dt, lbl } from "../lib/format";

const STEPS = ["파일·시트·유형 선택", "필드 매핑", "미리보기·검증·중복 확인", "등록 결과"];
const SAMPLES: Record<string, string> = {
  customers: "/samples/customers_sample.csv", reservations: "/samples/naver_booking_sample.csv",
  conversations: "/samples/conversations_sample.csv", social_posts: "/samples/blog_stats_sample.csv",
};

export default function DataUpload() {
  const qc = useQueryClient();
  const [step, setStep] = useState(0);
  const [dataType, setDataType] = useState("reservations");
  const [file, setFile] = useState<File | null>(null);
  const [job, setJob] = useState<any>(null);
  const [mapping, setMapping] = useState<Record<string, string>>({});
  const [saveName, setSaveName] = useState("");
  const [validation, setValidation] = useState<any>(null);
  const [result, setResult] = useState<any>(null);
  const [err, setErr] = useState("");
  const { data: fields } = useQuery({ queryKey: ["import-fields"], queryFn: () => api.get("/imports/fields") });
  const history = useQuery({ queryKey: ["imports"], queryFn: () => api.get<any[]>("/imports") });

  const upload = async (sheet?: string) => {
    if (!file) return;
    setErr("");
    const fd = new FormData();
    fd.append("file", file); fd.append("data_type", dataType); if (sheet) fd.append("sheet", sheet);
    try { const j = await api.upload("/imports/upload", fd); setJob(j); setMapping(j.mapping); setStep(1); } catch (e) { setErr((e as Error).message); }
  };
  const validate = useMutation({ mutationFn: () => api.post(`/imports/${job.id}/validate`, { mapping, save_mapping_name: saveName || null }), onSuccess: (v) => { setValidation(v); setStep(2); } });
  const commit = useMutation({ mutationFn: () => api.post(`/imports/${job.id}/commit`), onSuccess: (r) => { setResult(r); setStep(3); qc.invalidateQueries({ queryKey: ["imports"] }); qc.invalidateQueries({ queryKey: ["customers"] }); } });
  const rollback = useMutation({ mutationFn: (id: number) => api.post(`/imports/${id}/rollback`), onSuccess: () => qc.invalidateQueries({ queryKey: ["imports"] }) });
  const reset = () => { setStep(0); setJob(null); setFile(null); setValidation(null); setResult(null); setSaveName(""); };
  const flds: any[] = fields?.[dataType] ?? [];

  return (
    <div>
      <PageHeader en="Data Import" title="데이터 업로드" desc="API 연동 전에도 Excel·CSV로 고객·예약·상담·SNS 성과를 등록할 수 있습니다. 같은 파일을 다시 올려도 중복 등록되지 않습니다." />
      <ol className="flex flex-wrap gap-2 mb-4">{STEPS.map((s, i) => (
        <li key={s} className={cx("chip h-7 px-3 border", i === step ? "bg-navy text-white border-navy" : i < step ? "bg-forest-50 text-forest-700 border-forest-100" : "bg-white text-charcoal-400 border-ivory-400")}>{i + 1}. {s}</li>))}</ol>

      <Card className="mb-4">
        {step === 0 && (
          <div className="grid md:grid-cols-2 gap-6">
            <div className="space-y-3">
              <div className="label">데이터 유형</div>
              <div className="grid grid-cols-2 gap-2">{Object.keys(L.dataType).map((k) => (
                <button key={k} onClick={() => setDataType(k)} className={cx("rounded-lg border p-3 text-left text-[12.5px]", dataType === k ? "border-gold bg-gold-50 text-navy font-medium" : "border-ivory-400")}>{L.dataType[k]}</button>))}</div>
              <label className="block rounded-xl border-2 border-dashed border-ivory-400 p-6 text-center cursor-pointer hover:border-gold">
                <FileSpreadsheet className="mx-auto text-gold" />
                <div className="mt-2 text-[13px] text-navy font-medium">{file ? file.name : "CSV 또는 Excel(.xlsx) 파일 선택"}</div>
                <div className="text-[11.5px] text-charcoal-400">최대 20MB · UTF-8/CP949 자동 인식</div>
                <input type="file" accept=".csv,.xlsx" className="sr-only" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
              </label>
              {err && <div className="text-[12.5px] text-[#9A4634]">{err}</div>}
              <button className="btn-primary" disabled={!file} onClick={() => upload()}>업로드 및 필드 자동 인식</button>
            </div>
            <div className="rounded-xl bg-ivory-200 p-4 text-[12.5px]">
              <div className="font-semibold text-navy mb-2">{L.dataType[dataType]} — CRM 표준 필드</div>
              <ul className="grid grid-cols-2 gap-x-3 gap-y-1">{flds.map((f) => <li key={f.field}>{f.label}{f.required && <span className="text-[#9A4634]"> *</span>}</li>)}</ul>
              <a href={SAMPLES[dataType]} download className="btn-outline mt-4"><Download size={14} />샘플 파일 받기 (가상 데이터)</a>
              <p className="text-[11.5px] text-charcoal-400 mt-3">네이버 예약 관리자 화면에서 다운로드한 파일도 컬럼명을 자동 인식합니다. 인식되지 않은 컬럼은 다음 단계에서 직접 연결하세요.</p>
            </div>
          </div>
        )}

        {step === 1 && job && (
          <div>
            {job.same_file_warning && <div className="rounded-lg bg-[#FBF0DC] text-[#8A6420] px-3 py-2 text-[12.5px] mb-3 flex gap-2"><AlertTriangle size={14} className="mt-0.5" />{job.same_file_warning}</div>}
            <div className="flex flex-wrap gap-3 items-center text-[12.5px] mb-3">
              <span><b className="text-navy">{job.filename}</b> · {job.total_rows.toLocaleString()}행 · {L.dataType[job.data_type]}</span>
              {job.sheets.length > 1 && <label className="flex items-center gap-1.5">시트<select className="input h-7" value={job.sheet} onChange={(e) => upload(e.target.value)}>{job.sheets.map((s: string) => <option key={s}>{s}</option>)}</select></label>}
              {job.saved_mappings?.length > 0 && <Badge tone="forest">저장된 매핑 규칙 적용 가능</Badge>}
            </div>
            <table className="w-full text-[12.5px]"><thead className="bg-ivory-200"><tr><th className="th">원본 컬럼</th><th className="th">샘플 값</th><th className="th">CRM 필드</th></tr></thead>
              <tbody>{job.headers.map((h: string) => (
                <tr key={h}><td className="td font-medium">{h}</td><td className="td text-charcoal-400 max-w-[260px] truncate">{String(job.sample[0]?.[h] ?? "")}</td>
                  <td className="td"><select className={cx("input h-7 w-56", mapping[h] && "border-forest-300")} value={mapping[h] || ""} onChange={(e) => setMapping({ ...mapping, [h]: e.target.value })}>
                    <option value="">(가져오지 않음)</option>{flds.map((f) => <option key={f.field} value={f.field}>{f.label}{f.required ? " *" : ""}</option>)}</select></td></tr>))}</tbody></table>
            <div className="flex flex-wrap items-center gap-2 mt-4">
              <input className="input w-64" placeholder="매핑 규칙 저장 이름 (선택, 다음 업로드 시 재사용)" value={saveName} onChange={(e) => setSaveName(e.target.value)} />
              <div className="ml-auto flex gap-2"><button className="btn-outline" onClick={reset}>처음으로</button><button className="btn-primary" onClick={() => validate.mutate()}>미리보기 및 검증</button></div>
            </div>
            {validate.error && <div className="text-[12.5px] text-[#9A4634] mt-2">{(validate.error as Error).message}</div>}
          </div>
        )}

        {step === 2 && validation && (
          <div>
            {validation.missing_required.length > 0 && <div className="rounded-lg bg-[#FBF3F1] text-[#9A4634] px-3 py-2 text-[12.5px] mb-3">필수 필드가 매핑되지 않았습니다: {validation.missing_required.join(", ")}</div>}
            <div className="grid grid-cols-3 gap-3 mb-4">
              <div className="rounded-lg bg-ivory-200 p-3"><div className="text-[11.5px] text-charcoal-400">전체 행</div><div className="text-[20px] font-bold text-navy">{validation.total_rows}</div></div>
              <div className="rounded-lg bg-[#FBF3F1] p-3"><div className="text-[11.5px] text-[#9A4634]">오류 행 (등록 제외)</div><div className="text-[20px] font-bold text-[#9A4634]">{validation.error_rows}</div></div>
              <div className="rounded-lg bg-[#FBF0DC] p-3"><div className="text-[11.5px] text-[#8A6420]">중복·기존 고객 연결</div><div className="text-[20px] font-bold text-[#8A6420]">{validation.duplicate_rows}</div></div>
            </div>
            <div className="max-h-[360px] overflow-auto rounded-lg border border-ivory-300">
              <table className="w-full text-[12px]"><thead className="bg-ivory-200 sticky top-0"><tr><th className="th">행</th><th className="th">데이터</th><th className="th">검증</th></tr></thead>
                <tbody>{validation.preview.map((p: any) => (
                  <tr key={p.row_no} className={cx(p.errors.length && "bg-[#FDF7F5]")}><td className="td">{p.row_no}</td>
                    <td className="td max-w-[560px] truncate text-charcoal-400">{Object.entries(p.record).map(([k, v]) => `${k}: ${v}`).join(" · ")}</td>
                    <td className="td">{p.errors.length ? <Badge tone="red">{p.errors.join(", ")}</Badge> : p.duplicate ? <Badge tone="amber">{p.duplicate}</Badge> : <Badge tone="forest">정상</Badge>}</td></tr>))}</tbody></table>
            </div>
            <div className="flex justify-end gap-2 mt-4"><button className="btn-outline" onClick={() => setStep(1)}>매핑 수정</button>
              <button className="btn-primary" disabled={validation.missing_required.length > 0 || commit.isPending} onClick={() => commit.mutate()}>등록 승인</button></div>
            {commit.error && <div className="text-[12.5px] text-[#9A4634] mt-2">{(commit.error as Error).message}</div>}
          </div>
        )}

        {step === 3 && result && (
          <div className="text-center py-6">
            <CheckCircle2 className="mx-auto text-forest" size={36} />
            <div className="text-[16px] font-semibold text-navy mt-2">등록 완료</div>
            <div className="text-[13px] text-charcoal-400 mt-1">신규·변경 {result.success_rows}건 · 변경 없음(중복) {result.duplicate_rows}건 · 오류 {result.error_rows}건</div>
            <div className="flex justify-center gap-2 mt-4">
              {result.error_rows > 0 && <button className="btn-outline" onClick={() => api.download(`/imports/${result.id}/errors.csv`, "errors.csv")}><Download size={14} />오류 행만 다운로드</button>}
              <button className="btn-primary" onClick={reset}>새 파일 업로드</button>
            </div>
          </div>
        )}
      </Card>

      <Card title="업로드 이력">
        {history.isLoading ? <Loading /> : (
          <table className="w-full text-[12.5px]"><thead className="bg-ivory-200"><tr>{["일시", "파일", "유형", "상태", "전체", "성공", "중복", "오류", ""].map((h, i) => <th key={i} className="th">{h}</th>)}</tr></thead>
            <tbody>{history.data?.map((j) => (
              <tr key={j.id}><td className="td">{dt(j.created_at)}</td><td className="td">{j.filename}</td><td className="td">{lbl(L.dataType, j.data_type)}</td>
                <td className="td"><Badge tone={j.status === "committed" ? "forest" : j.status === "rolled_back" ? "red" : "gray"}>{lbl(L.importStatus, j.status)}</Badge></td>
                <td className="td">{j.total_rows}</td><td className="td">{j.success_rows}</td><td className="td">{j.duplicate_rows}</td><td className="td">{j.error_rows}</td>
                <td className="td text-right space-x-1">
                  {j.error_rows > 0 && j.status === "committed" && <button className="btn-ghost h-7" onClick={() => api.download(`/imports/${j.id}/errors.csv`, "errors.csv")}><Download size={13} />오류</button>}
                  {j.status === "committed" && <button className="btn-outline h-7" onClick={() => confirm("이 업로드로 새로 생성된 데이터를 삭제합니다. 계속할까요?") && rollback.mutate(j.id)}><Undo2 size={13} />업로드 취소</button>}
                </td></tr>))}
              {!history.data?.length && <tr><td className="td text-charcoal-400" colSpan={9}>업로드 이력이 없습니다.</td></tr>}</tbody></table>
        )}
      </Card>
    </div>
  );
}
