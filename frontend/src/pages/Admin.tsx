import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Badge, Card, Loading, PageHeader, ErrorBox } from "../components/ui";
import { api, qs } from "../lib/api";
import { dt } from "../lib/format";

export function UsersPage() {
  const { data, isLoading } = useQuery({ queryKey: ["admin-users"], queryFn: () => api.get("/admin/users") });
  const qc=useQueryClient();
  const change=useMutation({mutationFn:({id,department}:{id:number;department:string})=>api.patch("/admin/users/"+id+"/department",{department}),onSuccess:()=>{qc.invalidateQueries({queryKey:["admin-users"]});qc.invalidateQueries({queryKey:["task-directory"]});}});
  if (isLoading || !data) return <Loading />;
  const perms = Array.from(new Set(Object.values<any>(data.roles).flatMap((r) => r.permissions))).sort();
  return (
    <div>
      <PageHeader en="Users & Roles" title="사용자 및 권한" desc="역할 기반 접근 제어 (경영진 · 운영관리자 · 마케팅 · 상담 · 시스템 관리자)" />
      <Card title="사용자" className="mb-4">
        <table className="w-full text-[12.5px]"><thead className="bg-ivory-200"><tr>{["이름", "이메일", "역할", "부서", "MFA", "최근 로그인", "상태"].map((h) => <th key={h} className="th">{h}</th>)}</tr></thead>
          <tbody>{data.users.map((u: any) => (
            <tr key={u.id}><td className="td font-medium text-navy">{u.name}</td><td className="td">{u.email}</td><td className="td"><Badge tone="navy">{u.role_name}</Badge></td>
              <td className="td"><button className="btn-outline" onClick={()=>{const d=prompt("실제 부서명 입력 (빈 값은 미지정)",u.department||"");if(d!==null)change.mutate({id:u.id,department:d});}}>{u.department||"미지정"} · 변경</button></td><td className="td">{u.mfa_enabled ? <Badge tone="forest">사용</Badge> : <Badge>미사용</Badge>}</td><td className="td">{dt(u.last_login_at)}</td><td className="td">{u.is_active ? "활성" : "비활성"}</td></tr>))}</tbody></table>
        {change.error&&<ErrorBox error={change.error}/>}<p className="text-[11.5px] text-charcoal-400 mt-3">부서명은 직접 지정할 수 있습니다. 데모의 기본 부서는 실제 조직도가 아닙니다. 사용자 추가·비활성화, 관리자 MFA(TOTP) 강제 적용은 운영 전환 단계에서 제공됩니다 (준비 중).</p>
      </Card>
      <Card title="역할별 권한 매트릭스">
        <div className="overflow-x-auto"><table className="text-[12px]"><thead className="bg-ivory-200"><tr><th className="th">권한</th>{Object.entries<any>(data.roles).map(([k, r]) => <th key={k} className="th text-center">{r.name}</th>)}</tr></thead>
          <tbody>{perms.map((p) => <tr key={p}><td className="td font-mono text-[11px]">{p}</td>{Object.entries<any>(data.roles).map(([k, r]) => <td key={k} className="td text-center">{r.permissions.includes(p) ? "●" : <span className="text-charcoal-200">·</span>}</td>)}</tr>)}</tbody></table></div>
      </Card>
    </div>
  );
}

export function AuditLog() {
  const [action, setAction] = useState("");
  const { data, isLoading } = useQuery({ queryKey: ["audit", action], queryFn: () => api.get<any[]>(`/admin/audit-logs${qs({ action, size: 100 })}`) });
  return (
    <div>
      <PageHeader en="Audit Log" title="감사 로그" desc="고객정보 조회·변경·내보내기, 병합, 동기화, AI 질의 등 주요 행위를 기록합니다."
        actions={<select className="input" value={action} onChange={(e) => setAction(e.target.value)} aria-label="행위">
          <option value="">전체 행위</option>{["login", "login_failed", "view", "update", "export", "merge", "merge_undo", "consent_revoke", "delete_personal_data", "sync", "import_commit", "import_rollback", "ai_query", "ai_blocked", "credentials_update"].map((a) => <option key={a}>{a}</option>)}</select>} />
      <Card bodyClass="p-4">
        {isLoading ? <Loading /> : (
          <table className="w-full text-[12.5px]"><thead className="bg-ivory-200"><tr>{["일시", "사용자", "행위", "대상", "상세", "IP"].map((h) => <th key={h} className="th">{h}</th>)}</tr></thead>
            <tbody>{data?.map((a) => <tr key={a.id}><td className="td">{dt(a.created_at)}</td><td className="td">{a.user ?? "-"}</td><td className="td"><Badge tone={a.action.includes("fail") || a.action.includes("blocked") ? "red" : "navy"}>{a.action}</Badge></td>
              <td className="td">{a.entity} {a.entity_id}</td><td className="td max-w-[360px] truncate text-charcoal-400">{a.detail ? JSON.stringify(a.detail) : ""}</td><td className="td">{a.ip}</td></tr>)}</tbody></table>
        )}
      </Card>
    </div>
  );
}

export function SystemSettings() {
  return (
    <div>
      <PageHeader en="Settings" title="시스템 설정" />
      <div className="grid md:grid-cols-2 gap-4">
        {[["시설·서비스 코드 관리", "시설명, 서비스 유형, 고객 유형, 상담 분류를 관리자가 추가·변경 (데이터 모델 lookup_values 구현됨, 편집 화면 준비 중)"],
          ["개인정보 보관기간", "고객 비활성 후 보관기간 및 자동 파기 정책 (준비 중)"],
          ["백업 및 복구", "PostgreSQL 일일 백업 · docs/operations.md 참고 (운영 배포 시 설정)"],
          ["다국어", "한국어 기본, 영어 지원 예정 (준비 중)"]].map(([t, d]) => (
          <Card key={t} title={t}><p className="text-[12.5px] text-charcoal-400">{d}</p><Badge tone="amber" className="mt-3">준비 중</Badge></Card>))}
      </div>
    </div>
  );
}
