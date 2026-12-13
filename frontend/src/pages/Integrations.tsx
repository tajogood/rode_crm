import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Circle, KeyRound, Plug, RefreshCw, Unplug, Upload } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Badge, Card, Field, INTEG_KO, IntegStatus, Loading, Modal, PageHeader, Tabs, cx } from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { ago, dt } from "../lib/format";

const METHOD: Record<string, string> = { rest_api: "REST API", webhook: "Webhook", readonly_db: "읽기 전용 DB", file: "파일 업로드", manual: "수동 업로드" };

export default function Integrations() {
  const [sel, setSel] = useState<string | null>(null);
  const { data, isLoading } = useQuery({ queryKey: ["integrations"], queryFn: () => api.get("/integrations") });
  return (
    <div>
      <PageHeader en="Data Integration" title="데이터 연동센터" desc="외부 시스템별 연결 상태·수집 현황·동기화 로그를 관리합니다. 연동하지 않은 시스템을 연결된 것처럼 표시하지 않습니다." />
      <div className="flex flex-wrap gap-1.5 mb-4 text-[11.5px]">{data?.statuses?.map((s: string) => <IntegStatus key={s} status={s} />)}</div>
      {isLoading ? <Loading /> : (
        <div className="grid sm:grid-cols-2 xl:grid-cols-3 gap-4">
          {data.items.map((i: any) => (
            <button key={i.code} onClick={() => setSel(i.code)} className="card p-4 text-left hover:border-gold-300 transition-colors">
              <div className="flex items-start justify-between gap-2">
                <div><div className="font-semibold text-navy">{i.name}</div><div className="text-[11.5px] text-charcoal-400">{i.category} · {METHOD[i.method]}</div></div>
                <IntegStatus status={i.status} />
              </div>
              <ul className="mt-3 space-y-0.5 text-[11.5px] text-charcoal-400">{i.capabilities.slice(0, 3).map((c: string) => <li key={c}>· {c}</li>)}</ul>
              <div className="grid grid-cols-3 gap-2 mt-3 pt-3 border-t border-ivory-300 text-[11.5px]">
                <div><div className="text-charcoal-400">최종 동기화</div><b className="text-navy">{i.last_synced_at ? ago(i.last_synced_at) : "-"}</b></div>
                <div><div className="text-charcoal-400">수집 레코드</div><b className="text-navy">{i.record_count.toLocaleString()}</b></div>
                <div><div className="text-charcoal-400">인증</div><b className={cx(i.status === "Authentication Required" ? "text-[#9A4634]" : "text-navy")}>{i.auth_status}</b></div>
              </div>
              {i.last_job && <div className={cx("mt-2 text-[11px] truncate", i.last_job.status === "failed" ? "text-[#9A4634]" : "text-charcoal-300")}>최근 작업: {i.last_job.message}</div>}
            </button>
          ))}
        </div>
      )}
      {sel && <Detail code={sel} onClose={() => setSel(null)} />}
    </div>
  );
}

function Detail({ code, onClose }: { code: string; onClose: () => void }) {
  const qc = useQueryClient();
  const { can } = useAuth();
  const [tab, setTab] = useState<"overview" | "logs" | "mapping" | "settings">("overview");
  const { data: d, isLoading } = useQuery({ queryKey: ["integration", code], queryFn: () => api.get(`/integrations/${code}`) });
  const refresh = () => { qc.invalidateQueries({ queryKey: ["integration", code] }); qc.invalidateQueries({ queryKey: ["integrations"] }); qc.invalidateQueries({ queryKey: ["dashboard"] }); };
  const sync = useMutation({ mutationFn: () => api.post(`/integrations/${code}/sync`), onSuccess: refresh });
  const patch = useMutation({ mutationFn: (b: any) => api.patch(`/integrations/${code}`, b), onSuccess: refresh });
  const disconnect = useMutation({ mutationFn: () => api.post(`/integrations/${code}/disconnect`), onSuccess: refresh });
  const [cred, setCred] = useState({ key: "access_token", value: "" });
  const saveCred = useMutation({ mutationFn: () => api.put(`/integrations/${code}/credentials`, { values: { [cred.key]: cred.value } }), onSuccess: () => { setCred({ ...cred, value: "" }); refresh(); } });
  return (
    <Modal open onClose={onClose} title={d?.name ?? "연동 상세"} wide>
      {isLoading || !d ? <Loading /> : (
        <div>
          <div className="flex flex-wrap items-center gap-2 mb-4">
            <IntegStatus status={d.status} /><Badge>{METHOD[d.method]}</Badge><Badge>인증: {d.auth_status}</Badge>
            <div className="ml-auto flex gap-2">
              {d.method === "file" || d.method === "manual" ? <Link to="/imports" className="btn-primary"><Upload size={14} />파일 업로드로 수집</Link> : (
                <button className="btn-primary" disabled={sync.isPending || !d.can_sync} onClick={() => sync.mutate()}><RefreshCw size={14} className={cx(sync.isPending && "animate-spin")} />수동 동기화</button>
              )}
            </div>
          </div>
          {sync.data && <div className={cx("rounded-lg px-3 py-2 mb-3 text-[12.5px]", sync.data.status === "failed" ? "bg-[#FBF3F1] text-[#9A4634]" : "bg-forest-50 text-forest-700")}>동기화 {sync.data.status === "failed" ? "실패" : "완료"}: {sync.data.message}</div>}
          <Tabs value={tab} onChange={setTab} items={[{ value: "overview", label: "개요" }, { value: "logs", label: "동기화 로그" }, { value: "mapping", label: "원본 데이터 매핑" }, { value: "settings", label: "설정·인증" }]} />
          <div className="mt-4">
            {tab === "overview" && (
              <div className="grid md:grid-cols-2 gap-4 text-[12.5px]">
                <div>
                  <div className="font-semibold text-navy mb-2">수집 가능한 데이터</div>
                  <ul className="space-y-1.5">{d.capabilities_detail.map((c: any) => (
                    <li key={c.resource} className="flex items-start gap-2">{c.available ? <CheckCircle2 size={14} className="text-forest mt-0.5" /> : <Circle size={14} className="text-charcoal-300 mt-0.5" />}
                      <span>{c.label}{c.note && <span className="text-charcoal-400"> — {c.note}</span>}</span></li>))}</ul>
                  <div className="grid grid-cols-2 gap-2 mt-4">
                    {[["최종 동기화", dt(d.last_synced_at)], ["마지막 정상 동기화", dt(d.last_success_at)], ["다음 동기화 예정", d.next_sync_at ? dt(d.next_sync_at) : "자동 수집 꺼짐"], ["누적 수집 / 오류", `${d.record_count.toLocaleString()} / ${d.error_count}`]].map(([l, v]) => (
                      <div key={l} className="rounded-lg bg-ivory-200 p-2.5"><div className="text-[11px] text-charcoal-400">{l}</div><div className="text-navy font-medium">{v}</div></div>))}
                  </div>
                  {d.notes && <p className="text-[11.5px] text-charcoal-400 mt-3">{d.notes}</p>}
                </div>
                <div>
                  <div className="font-semibold text-navy mb-2">실제 연동 준비사항</div>
                  {d.readiness.length ? <ul className="space-y-1.5">{d.readiness.map((r: string) => <li key={r} className="flex gap-2"><Circle size={12} className="mt-1 text-gold" />{r}</li>)}</ul> : <div className="text-charcoal-400">별도 준비사항 없음</div>}
                  {d.quarantined.length > 0 && (<>
                    <div className="font-semibold text-navy mt-4 mb-2">격리된 오류 데이터</div>
                    <ul className="space-y-1 text-[11.5px] text-[#9A4634]">{d.quarantined.slice(0, 5).map((q: any, i: number) => <li key={i}>[{q.resource}] {q.error}</li>)}</ul></>)}
                </div>
              </div>
            )}
            {tab === "logs" && (
              <div className="max-h-[420px] overflow-y-auto">
                <table className="w-full text-[12px]"><thead className="bg-ivory-200 sticky top-0"><tr>{["시작", "트리거", "상태", "수집", "신규", "변경", "중복 건너뜀", "오류", "메시지"].map((h) => <th key={h} className="th">{h}</th>)}</tr></thead>
                  <tbody>{d.jobs.map((j: any) => (
                    <tr key={j.id}><td className="td">{dt(j.started_at)}</td><td className="td">{j.trigger === "manual" ? "수동" : "스케줄"}</td>
                      <td className="td"><Badge tone={j.status === "success" ? "forest" : j.status === "partial" ? "amber" : "red"}>{j.status}</Badge></td>
                      <td className="td">{j.fetched}</td><td className="td">{j.created}</td><td className="td">{j.updated}</td><td className="td">{j.skipped}</td><td className="td">{j.errors}</td>
                      <td className="td max-w-[280px] truncate" title={j.message}>{j.message}</td></tr>))}</tbody></table>
                {!d.jobs.length && <div className="text-charcoal-400 py-6 text-center">동기화 이력이 없습니다.</div>}
              </div>
            )}
            {tab === "mapping" && (
              <div className="text-[12.5px]">
                <p className="text-charcoal-400 mb-3">원본 시스템의 테이블·API 필드명은 기존 개발사 자료 확인 후 연결합니다. 아래는 CRM 표준 필드입니다. 파일 업로드 시에는 업로드 화면에서 매핑을 저장해 재사용할 수 있습니다.</p>
                <div className="grid md:grid-cols-2 gap-4">{Object.entries(d.mapping_fields).map(([res, fields]: any) => (
                  <div key={res}><div className="font-semibold text-navy mb-1.5">{res}</div>
                    <table className="w-full text-[12px]"><thead className="bg-ivory-200"><tr><th className="th">CRM 필드</th><th className="th">설명</th><th className="th">원본 필드</th></tr></thead>
                      <tbody>{fields.map((f: any) => <tr key={f.field}><td className="td font-mono text-[11px]">{f.field}{f.required && <span className="text-[#9A4634]"> *</span>}</td><td className="td">{f.label}</td><td className="td text-charcoal-300">명세 확인 전</td></tr>)}</tbody></table></div>))}
                  {!Object.keys(d.mapping_fields).length && <div className="text-charcoal-400">매핑 대상 리소스가 없습니다.</div>}
                </div>
              </div>
            )}
            {tab === "settings" && (
              <div className="grid md:grid-cols-2 gap-5 text-[12.5px]">
                <div className="space-y-3">
                  <div className="font-semibold text-navy">자동 동기화</div>
                  <label className="flex items-center gap-2"><input type="checkbox" checked={d.auto_sync} disabled={!can("integrations.manage")} onChange={(e) => patch.mutate({ auto_sync: e.target.checked })} />주기적으로 자동 수집</label>
                  <Field label="수집 주기 (분, 최소 5분 · 외부 API 정책 준수)">
                    <select className="input w-40" value={d.sync_interval_minutes} disabled={!can("integrations.manage")} onChange={(e) => patch.mutate({ sync_interval_minutes: Number(e.target.value) })}>
                      {[15, 30, 60, 180, 360, 720, 1440].map((m) => <option key={m} value={m}>{m >= 60 ? `${m / 60}시간` : `${m}분`}</option>)}</select>
                  </Field>
                  {patch.error && <div className="text-[#9A4634]">{(patch.error as Error).message}</div>}
                </div>
                <div className="space-y-3">
                  <div className="font-semibold text-navy flex items-center gap-1.5"><KeyRound size={14} />API 인증 설정</div>
                  <div className="text-charcoal-400">상태: {d.credential.configured ? `등록됨 (${dt(d.credential.updated_at)})` : "미등록"} · 인증정보는 암호화 저장되며 화면·로그에 표시되지 않습니다.</div>
                  {can("integrations.manage") ? (<>
                    <div className="flex gap-2"><input className="input w-36" value={cred.key} onChange={(e) => setCred({ ...cred, key: e.target.value })} aria-label="키 이름" />
                      <input className="input flex-1" type="password" placeholder="값" value={cred.value} onChange={(e) => setCred({ ...cred, value: e.target.value })} aria-label="값" /></div>
                    <div className="flex gap-2">
                      <button className="btn-outline" disabled={!cred.value} onClick={() => saveCred.mutate()}><Plug size={14} />저장</button>
                      <button className="btn-outline text-[#9A4634]" onClick={() => confirm("연결을 해제하고 인증정보를 삭제할까요?") && disconnect.mutate()}><Unplug size={14} />연결 해제</button>
                    </div>
                    {saveCred.data && <div className="text-charcoal-400">점검 결과: {saveCred.data.health.message}</div>}
                  </>) : <div className="text-charcoal-400">시스템 관리자만 변경할 수 있습니다.</div>}
                </div>
              </div>
            )}
          </div>
          <p className="text-[11px] text-charcoal-300 mt-4">상태 정의: {Object.entries(INTEG_KO).map(([k, v]) => `${k}=${v}`).join(" · ")}</p>
        </div>
      )}
    </Modal>
  );
}
