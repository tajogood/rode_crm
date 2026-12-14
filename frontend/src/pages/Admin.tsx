import DateWindow from "../components/DateWindow";
import { defaultWindow } from "../lib/listWindow";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Badge, Card, Loading, PageHeader, ErrorBox, Modal, Pagination } from "../components/ui";
import { api, qs } from "../lib/api";
import { dt } from "../lib/format";

const PERM_LABEL:Record<string,string>={"dashboard.view":"경영 대시보드·브리핑","analytics.view":"경영분석","ai.use":"AI Assistant","customers.view":"고객 조회","customers.edit":"고객 수정","customers.merge":"고객 병합","customers.export":"고객 내보내기","customers.delete":"개인정보 삭제","pii.view":"개인정보 조회","inbox.view":"상담 조회","inbox.edit":"상담 수정","reservations.view":"예약 조회","performances.view":"공연 조회","social.view":"SNS 조회","campaigns.view":"캠페인 조회","campaigns.edit":"캠페인 수정","campaigns.approve":"캠페인 승인","tasks.view":"업무관리","integrations.view":"연동 조회","integrations.manage":"연동 관리","imports.manage":"데이터 업로드","admin.users":"사용자 관리","admin.audit":"감사·접속 로그"};
const blank=()=>({name:"",email:"",password:"",role:"counselor",department:"",is_active:true});
export function UsersPage(){
 const qc=useQueryClient();
 const q=useQuery({queryKey:["admin-users"],queryFn:()=>api.get("/admin/users")});
 const [tab,setTab]=useState("users"),[modal,setModal]=useState(false),[uid,setUid]=useState<number|null>(null),[form,setForm]=useState(blank),[role,setRole]=useState("counselor"),[draft,setDraft]=useState<string[]|null>(null);
 const refresh=()=>{qc.invalidateQueries({queryKey:["admin-users"]});qc.invalidateQueries({queryKey:["task-directory"]});qc.invalidateQueries({queryKey:["meta"]});};
 const save=useMutation({mutationFn:()=>uid?api.patch("/admin/users/"+uid,{name:form.name,role:form.role,department:form.department,is_active:form.is_active,...(form.password?{password:form.password}:{})}):api.post("/admin/users",form),onSuccess:()=>{setModal(false);setForm(blank());refresh();}});
 const saveRole=useMutation({mutationFn:()=>api.patch("/admin/roles/"+role,{permissions:draft}),onSuccess:()=>{setDraft(null);refresh();}});
 const data=q.data;
 function edit(u?:any){save.reset();setUid(u?.id??null);setForm(u?{name:u.name,email:u.email,role:u.role,department:u.department||"",password:"",is_active:u.is_active}:blank());setModal(true);}
 return <div className="space-y-4"><PageHeader en="Users & Roles" title="사용자 및 권한" desc="직원 계정 · 역할별 권한 · 접속 기록" actions={<button className="btn-primary" onClick={()=>edit()}>+ 사용자 추가</button>}/>
 <div className="flex gap-2">{[["users","사용자 관리"],["roles","역할별 권한"],["logs","접속 로그"]].map(([k,l])=><button key={k} className={"btn-outline "+(tab===k?"bg-navy text-white":"")} onClick={()=>setTab(k)}>{l}</button>)}</div>
 {q.error&&<ErrorBox error={q.error}/>}
 {tab==="logs"?<LoginLogs/>:!data?<Loading/>:tab==="users"?<Card title="직원 계정"><div className="overflow-auto"><table className="w-full text-xs"><thead><tr>{["이름","이메일","부서","역할","최근 로그인","상태","관리"].map(h=><th key={h} className="th">{h}</th>)}</tr></thead><tbody>{data.users.map((u:any)=><tr key={u.id}><td className="td">{u.name}</td><td className="td">{u.email}</td><td className="td">{u.department||"미지정"}</td><td className="td">{u.role_name}</td><td className="td">{dt(u.last_login_at)}</td><td className="td">{u.is_active?"활성":"비활성"}</td><td className="td"><button className="btn-outline" onClick={()=>edit(u)}>수정</button></td></tr>)}</tbody></table></div><p className="text-xs text-charcoal-400 mt-3">퇴사자는 삭제 대신 비활성화하여 업무 및 감사 이력을 보존합니다.</p></Card>:<Card title="역할별 권한 설정"><select className="input mb-3" value={role} onChange={e=>{setRole(e.target.value);setDraft(null);saveRole.reset();}}>{Object.entries<any>(data.roles).map(([k,r])=><option key={k} value={k}>{r.name}</option>)}</select><p className="text-xs mb-3">변경하면 해당 역할의 모든 직원에게 적용됩니다. 최상위 관리자 전용 권한은 잠겨 있습니다.</p><div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-2">{data.all_permissions.map((p:string)=>{const checked=(draft??data.roles[role]?.permissions??[]).includes(p),locked=role==="admin"||data.locked_permissions.includes(p);return <label key={p} className="flex items-center gap-2 border border-ivory-400 rounded p-2 text-xs"><input type="checkbox" disabled={locked} checked={checked} onChange={e=>{const next=draft??data.roles[role]?.permissions??[];setDraft(e.target.checked?[...next,p]:next.filter((x:string)=>x!==p));}}/>{PERM_LABEL[p]||p}{locked&&<span className="text-charcoal-400">잠금</span>}</label>})}</div>{saveRole.error&&<ErrorBox error={saveRole.error}/>}<button className="btn-primary mt-3" disabled={!draft||saveRole.isPending} onClick={()=>saveRole.mutate()}>권한 저장</button></Card>}
 <Modal open={modal} onClose={()=>{setModal(false);setForm(blank());}} title={uid?"사용자 수정":"사용자 추가"}><div className="space-y-3">{[["name","이름"],["email","로그인 이메일"],["department","부서"],["password",uid?"새 비밀번호 (변경 시만)":"초기 비밀번호 (12자 이상)"]].map(([k,l])=><label key={k} className="block text-xs">{l}<input autoComplete={k==="password"?"new-password":"off"} type={k==="password"?"password":k==="email"?"email":"text"} disabled={k==="email"&&!!uid} className="input w-full mt-1" value={String(form[k as keyof typeof form])} onChange={e=>setForm(f=>({...f,[k]:e.target.value}))}/></label>)}<label className="block text-xs">역할<select className="input w-full mt-1" value={form.role} onChange={e=>setForm(f=>({...f,role:e.target.value}))}>{Object.entries<any>(data?.roles||{}).map(([k,r])=><option key={k} value={k}>{r.name}</option>)}</select></label>{uid&&<label className="flex gap-2 text-xs"><input type="checkbox" checked={form.is_active} onChange={e=>setForm(f=>({...f,is_active:e.target.checked}))}/>활성 계정</label>}{save.error&&<ErrorBox error={save.error}/>}<button className="btn-primary" disabled={save.isPending||!form.name.trim()||!form.email||(!uid&&form.password.length<12)} onClick={()=>save.mutate()}>저장</button></div></Modal></div>;
}

function LoginLogs(){
 const [window,setWindow]=useState(defaultWindow),[page,setPage]=useState(1),[action,setAction]=useState("");
 const q=useQuery({queryKey:["login-logs",window,page,action],queryFn:()=>api.get("/admin/login-logs"+qs({...window,page,size:40,action}))});
 return <Card title="사용자 접속 기록"><DateWindow value={window} onChange={v=>{setWindow(v);setPage(1);}}/><select className="input my-2" value={action} onChange={e=>{setAction(e.target.value);setPage(1);}}>{[["","전체"],["login","로그인 성공"],["login_failed","로그인 실패"],["logout","로그아웃"]].map(([k,l])=><option key={k} value={k}>{l}</option>)}</select>{q.error&&<ErrorBox error={q.error}/>}<div className="overflow-auto"><table className="w-full text-xs"><thead><tr>{["일시","사용자","이메일","접속 결과","IP","브라우저 정보"].map(h=><th key={h} className="th">{h}</th>)}</tr></thead><tbody>{q.data?.items?.map((r:any)=><tr key={r.id}><td className="td">{dt(r.created_at)}</td><td className="td">{r.user||"미확인"}</td><td className="td">{r.email||"—"}</td><td className="td">{({login:"로그인 성공",login_failed:"로그인 실패",logout:"로그아웃"} as Record<string,string>)[r.action]}</td><td className="td">{r.ip||"—"}</td><td className="td max-w-[240px] truncate" title={r.user_agent}>{r.user_agent||"—"}</td></tr>)}</tbody></table></div><Pagination page={page} size={40} total={q.data?.total??0} onChange={setPage}/><p className="text-xs text-charcoal-400 mt-3">로그아웃은 명시적으로 버튼을 누른 기록입니다. 접속 IP는 프록시 환경에서 중계 서버 주소일 수 있습니다.</p></Card>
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
