import { MetricLabel, MetricHint } from "../components/MetricLabel";
import { metricDefinitions } from "../lib/metricDefinitions";
import TaskGantt from "../components/TaskGantt";
import { useMutation,useQuery,useQueryClient } from "@tanstack/react-query";
import { Plus,ChartGantt,Columns3,List } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Badge,Card,ErrorBox,Loading,Modal,PageHeader,cx } from "../components/ui";
import { api,qs } from "../lib/api";
import { useAuth } from "../lib/auth";
import { L,dt,lbl } from "../lib/format";

const COLS=["todo","in_progress","done"];
const TONES:Record<string,string>={low:"gray",normal:"navy",high:"amber",urgent:"red"};
const CAT_COLORS:Record<string,string>={cleaning:"bg-teal-50 text-teal-800",performance:"bg-violet-50 text-violet-800",rental:"bg-blue-50 text-blue-800",customer:"bg-emerald-50 text-emerald-800",facility:"bg-orange-50 text-orange-800",marketing:"bg-pink-50 text-pink-800",admin:"bg-slate-100 text-slate-800",other:"bg-ivory-300 text-charcoal"};
const localInput=(s?:string)=>s?new Date(new Date(s).getTime()+9*3600000).toISOString().slice(0,16):"";
const iso=(s:string)=>s?new Date(s+":00+09:00").toISOString():null;
const dayKey=(s:string)=>new Date(new Date(s).getTime()+9*3600000).toISOString().slice(0,10);
const today=()=>dayKey(new Date().toISOString());
const blank=(category="other")=>({title:"",description:"",category,department:"",assignee_id:"",priority:"normal",status:"todo",start_at:"",due_at:""});
type Form=ReturnType<typeof blank>;

export default function Tasks(){
 const qc=useQueryClient();
 const {me}=useAuth();
 const [cat,setCat]=useState("all"),[department,setDepartment]=useState(""),[person,setPerson]=useState(""),[scope,setScope]=useState("mine"),[status,setStatus]=useState("active"),[search,setSearch]=useState(""),[view,setView]=useState("list"),[sort,setSort]=useState("due");
 const [editing,setEditing]=useState<number|null>(null),[open,setOpen]=useState(false),[form,setForm]=useState<Form>(blank());
 const q=useQuery({queryKey:["tasks",me?.id],queryFn:()=>api.get<any[]>("/tasks"),enabled:!!me});
 const dir=useQuery({queryKey:["task-directory",me?.id],queryFn:()=>api.get("/tasks/directory")});
 const refresh=()=>{qc.invalidateQueries({queryKey:["tasks"]});qc.invalidateQueries({queryKey:["task-suggest"]});};
 const suggest=useQuery({queryKey:["task-suggest",form.category,form.department],queryFn:()=>api.get("/tasks/suggest"+qs({category:form.category,department:form.department})),enabled:open});
 const save=useMutation({mutationFn:()=>{const payload={...form,department:form.department||null,assignee_id:form.assignee_id?Number(form.assignee_id):null,start_at:iso(form.start_at),due_at:iso(form.due_at)};return editing?api.patch("/tasks/"+editing,payload):api.post("/tasks",payload);},onSuccess:()=>{setOpen(false);refresh();}});
 const move=useMutation({mutationFn:({id,status}:{id:number;status:string})=>api.patch("/tasks/"+id,{status}),onSuccess:refresh});
 const cats:Record<string,string>=dir.data?.categories||{};
 const everyone=q.data||[];
 const myDepartment=(dir.data?.staff||[]).find((u:any)=>u.id===me?.id)?.department||"";
 const myTasks=everyone.filter(t=>t.assignee?.id===me?.id);
 const teamTasks=myDepartment?everyone.filter(t=>t.department===myDepartment):[];
 const all=scope==="mine"?myTasks:scope==="team"?teamTasks:everyone;
 function switchScope(next:string){setScope(next);setCat("all");setDepartment("");setPerson("");setSearch("");setStatus(next==="mine"?"active":"all");}
 const base=all.filter(t=>(!department||t.department===department)&&(!person||String(t.assignee?.id||"none")===person)&&(!search||(t.title+" "+(t.description||"")).toLowerCase().includes(search.toLowerCase())));
 const filtered=base.filter(t=>(cat==="all"||t.category===cat)&&(status==="all"||status==="overdue"&&t.overdue||status==="active"&&t.status!=="done"||status==="today"&&t.status!=="done"&&t.due_at&&dayKey(t.due_at)===today()||status===t.status));
 const ranks:Record<string,number>={urgent:0,high:1,normal:2,low:3};
 const time=(s:string|null)=>s?Date.parse(s):Infinity;
 const rows=[...filtered].sort((a,b)=>sort==="priority"?(ranks[a.priority]-ranks[b.priority]||time(a.due_at)-time(b.due_at)):sort==="new"?Date.parse(b.created_at)-Date.parse(a.created_at):sort==="start"?time(a.start_at)-time(b.start_at):time(a.due_at)-time(b.due_at));
 function edit(t?:any,day?:string){save.reset();setEditing(t?.id||null);setForm(t?{title:t.title,description:t.description||"",category:t.category||"other",department:t.department||"",assignee_id:String(t.assignee?.id||""),priority:t.priority,status:t.status,start_at:localInput(t.start_at),due_at:localInput(t.due_at)}:{...blank(cat==="all"?"other":cat),due_at:day?day+"T18:00":""});setOpen(true);}
 const update=(k:keyof Form,v:string)=>setForm(f=>({...f,[k]:v}));
 const staff=(dir.data?.staff||[]).filter((u:any)=>!form.department||u.department===form.department);
 const categoryBadge=(t:any)=><span className={cx("rounded px-2 py-1 text-[11px] font-medium",CAT_COLORS[t.category]||CAT_COLORS.other)}>{cats[t.category]||"기타"}</span>;
 const changeStatus=(t:any)=><select className="input text-[11px] h-7" aria-label="업무 상태" value={t.status} onChange={e=>move.mutate({id:t.id,status:e.target.value})}>{COLS.map(s=><option key={s} value={s}>{lbl(L.taskStatus,s)}</option>)}</select>;
 const taskCard=(t:any)=><div key={t.id} className={cx("card p-3 space-y-2",t.overdue&&"border-red-300")}><div className="flex items-center justify-between gap-2">{categoryBadge(t)}<Badge tone={TONES[t.priority]}>{lbl(L.priority,t.priority)}</Badge></div><button className="text-left font-semibold text-navy text-[13px] break-words" onClick={()=>edit(t)}>{t.title}</button>{t.description&&<p className="text-xs text-charcoal-400 line-clamp-2">{t.description}</p>}<div className="text-xs text-charcoal-400">{t.department||"부서 미지정"} · {t.assignee?.name||"미배정"}</div><div className={cx("text-xs",t.overdue?"text-red-700 font-semibold":"text-charcoal-400")}>{t.due_at?dt(t.due_at):"마감 미정"} {t.overdue&&"· 기한 초과"}</div>{changeStatus(t)}</div>;
 return <div className="space-y-4">
  <PageHeader en="Work Management" title="업무관리" desc="부서별 업무 배정 · 일정 및 마감 관리 · 담당자 추천" actions={<button className="btn-primary" onClick={()=>edit()}><Plus size={15}/> 새 업무</button>}/>
  <div className="card p-3 flex flex-wrap items-center gap-2"><div className="mr-2"><div className="text-[12px] font-semibold text-navy">{me?.name}님의 업무</div><div className="text-[11px] text-charcoal-400">{myDepartment||"부서 미지정"} · {me?.role_name}</div></div>{[["mine","내 업무",myTasks],["team","우리 부서",teamTasks],["all","전체 업무",everyone]].map(([k,l,items])=><button key={String(k)} type="button" disabled={k==="team"&&!myDepartment} aria-pressed={scope===k} onClick={()=>switchScope(String(k))} className={cx("rounded-lg border px-4 py-2 text-sm font-medium disabled:opacity-40",scope===k?"bg-navy text-white border-navy":"bg-white text-navy border-ivory-400")}>{String(l)} <span className="text-[11px] opacity-80">{(items as any[]).filter(t=>t.status!=="done").length}건 미완료</span></button>)}</div>
  <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">{[["진행할 업무",all.filter(t=>t.status!=="done").length,"active"],["오늘 마감",all.filter(t=>t.status!=="done"&&t.due_at&&dayKey(t.due_at)===today()).length,"today"],["기한 초과",all.filter(t=>t.overdue).length,"overdue"],["완료",all.filter(t=>t.status==="done").length,"done"]].map(([label,n,key])=><div key={String(key)} className="card p-4 text-left"><div className="text-xs text-charcoal-400"><MetricLabel scope="tasks" label={String(label)}/></div><div className={cx("text-2xl font-bold mt-1",key==="overdue"?"text-red-700":"text-navy")}><button type="button" className="hover:underline" onClick={()=>{setCat("all");setStatus(String(key));setDepartment("");setPerson("");setSearch("");}}>{n}</button></div></div>)}</div>
  <Card bodyClass="space-y-3">
   <div className="flex flex-wrap gap-2">{[["all","전체"],...Object.entries(cats)].map(([k,l])=><button key={k} onClick={()=>setCat(k)} className={cx("rounded-md border px-3 py-2 text-xs font-medium",cat===k?"bg-navy text-white border-navy":"bg-white border-ivory-400 text-charcoal")}>{l} <span className="opacity-70">{base.filter(t=>k==="all"||t.category===k).length}</span></button>)}</div>
   <div className="flex flex-wrap gap-2 items-center">
    <select className="input" disabled={scope!=="all"} value={department} onChange={e=>{setDepartment(e.target.value);setPerson("");}}><option value="">전체 부서</option>{dir.data?.departments?.map((d:string)=><option key={d}>{d}</option>)}</select>
    <select className="input" disabled={scope==="mine"} value={person} onChange={e=>setPerson(e.target.value)}><option value="">전체 담당자</option><option value="none">미배정</option>{dir.data?.staff?.filter((u:any)=>(!department||u.department===department)&&(scope!=="team"||u.department===myDepartment)).map((u:any)=><option key={u.id} value={u.id}>{u.name}</option>)}</select>
    <select className="input" value={status} onChange={e=>setStatus(e.target.value)}>{[["all","전체 상태"],["active","미완료 전체"],["todo","할 일"],["in_progress","진행 중"],["done","완료"],["today","오늘 마감"],["overdue","기한 초과"]].map(([k,l])=><option key={k} value={k}>{l}</option>)}</select>
    <select className="input" value={sort} onChange={e=>setSort(e.target.value)}><option value="due">마감 빠른 순</option><option value="start">시작 빠른 순</option><option value="priority">우선순위</option><option value="new">최근 등록순</option></select>
    <input className="input flex-1 min-w-[120px]" placeholder="업무 검색" value={search} onChange={e=>setSearch(e.target.value)}/>
    
   </div>
   <div className="flex gap-2 items-center"><span className="text-xs text-charcoal-400 mr-auto">{rows.length}건</span>{[["list","목록",<List size={14}/>],["board","보드",<Columns3 size={14}/>],["gantt","일정표 (간트)",<ChartGantt size={14}/>]].map(([k,l,i])=><button key={String(k)} className={cx("btn-outline",view===k&&"bg-navy text-white")} onClick={()=>setView(String(k))}>{i}{l}</button>)}</div>
  </Card>
  {q.error&&<ErrorBox error={q.error}/>}{dir.error&&<ErrorBox error={dir.error}/>}{move.error&&<ErrorBox error={move.error}/>}
  {q.isLoading?<Loading/>:view==="board"?<div className="grid md:grid-cols-3 gap-4">{COLS.map(s=><section key={s} className="bg-ivory-300/60 rounded-xl p-3"><h3 className="font-semibold text-navy mb-3">{lbl(L.taskStatus,s)} · {rows.filter(t=>t.status===s).length}</h3><div className="space-y-2">{rows.filter(t=>t.status===s).map(taskCard)}</div></section>)}</div>:view==="gantt"?<TaskGantt tasks={rows} categories={cats} onEdit={edit}/>:<Card bodyClass="overflow-x-auto"><table className="w-full min-w-[800px] text-[12px]"><thead><tr>{["업무","분류","부서 / 담당자","시작","마감","우선순위","상태"].map(h=><th key={h} className="th">{h}</th>)}</tr></thead><tbody>{rows.map(t=><tr key={t.id}><td className="td"><button className="font-semibold text-navy text-left hover:underline" onClick={()=>edit(t)}>{t.title}</button>{t.customer&&<Link className="block text-gold-700" to={"/customers/"+t.customer.id}>{t.customer.name}</Link>}{t.conversation_id&&<Link className="block text-gold-700" to={"/inbox?id="+t.conversation_id}>상담 보기</Link>}</td><td className="td">{categoryBadge(t)}</td><td className="td">{t.department||"미지정"}<div className="text-charcoal-400">{t.assignee?.name||"미배정"}</div></td><td className="td">{dt(t.start_at)}</td><td className={cx("td",t.overdue&&"text-red-700 font-semibold")}>{dt(t.due_at)}{t.overdue&&<div>기한 초과</div>}</td><td className="td"><Badge tone={TONES[t.priority]}>{lbl(L.priority,t.priority)}</Badge></td><td className="td">{changeStatus(t)}</td></tr>)}</tbody></table>{!rows.length&&<p className="p-6 text-center text-charcoal-400">{scope==="mine"?"조건에 맞는 내 업무가 없습니다. 전체 업무 탭에서 다른 직원 업무를 확인할 수 있습니다.":"해당 업무가 없습니다."}</p>}</Card>}
  <Modal open={open} onClose={()=>setOpen(false)} title={editing?"업무 상세 / 수정":"새 업무 등록"}>
   <div className="space-y-3">
    <label className="block text-xs font-medium">업무 제목<input className="input w-full mt-1" value={form.title} onChange={e=>update("title",e.target.value)} maxLength={200}/></label>
    <label className="block text-xs font-medium">상세 내용<textarea className="input w-full mt-1 min-h-[80px] py-2" value={form.description} onChange={e=>update("description",e.target.value)}/></label>
    <div className="grid grid-cols-2 gap-2">
     <label className="text-xs">업무 분류<select className="input w-full mt-1" value={form.category} onChange={e=>setForm(f=>({...f,category:e.target.value,department:"",assignee_id:""}))}>{Object.entries(cats).map(([k,l])=><option key={k} value={k}>{l}</option>)}</select></label>
     <label className="text-xs">우선순위<select className="input w-full mt-1" value={form.priority} onChange={e=>update("priority",e.target.value)}>{Object.entries(L.priority).map(([k,l])=><option key={k} value={k}>{l}</option>)}</select></label>
     <label className="text-xs">부서<select className="input w-full mt-1" value={form.department} onChange={e=>setForm(f=>({...f,department:e.target.value,assignee_id:""}))}><option value="">부서 미지정</option>{Array.from(new Set([...(dir.data?.departments||[]),...(form.department?[form.department]:[])])).map(d=><option key={String(d)}>{String(d)}</option>)}</select></label>
     <label className="text-xs">담당 직원<select className="input w-full mt-1" value={form.assignee_id} onChange={e=>{const u=staff.find((x:any)=>String(x.id)===e.target.value);setForm(f=>({...f,assignee_id:e.target.value,department:u?.department||f.department}));}}><option value="">미배정</option>{staff.map((u:any)=><option key={u.id} value={u.id}>{u.name} · {u.department||"미지정"}</option>)}</select></label>
     <label className="text-xs">시작 일시 (한국시간)<input className="input w-full mt-1" type="datetime-local" value={form.start_at} onChange={e=>update("start_at",e.target.value)}/></label>
     <label className="text-xs">마감 일시 (한국시간)<input className="input w-full mt-1" type="datetime-local" value={form.due_at} onChange={e=>update("due_at",e.target.value)}/></label>
    </div>
    <div className="rounded-lg bg-ivory-200 p-3"><b className="text-xs text-navy">반자동 배정 추천 · AI 미사용</b><p className="text-[11px] text-charcoal-400 mt-1">추천 부서: {suggest.data?.department||"전체"} · {suggest.data?.basis||"집계 중"} · 미완료 업무가 적은 직원 우선, 동률은 유사 완료 업무 기준</p>{suggest.error&&<ErrorBox error={suggest.error}/>}{(suggest.data?.candidates||[]).slice(0,3).map((u:any)=><button key={u.id} className="mt-2 w-full rounded border border-ivory-400 bg-white p-2 text-left text-xs flex justify-between gap-2" onClick={()=>setForm(f=>({...f,department:u.department||"",assignee_id:String(u.id)}))}><span>{u.name} · {u.department||"미지정"}</span><span>진행 {u.open_tasks} · 유사 완료 {u.similar_completed} · 선택</span></button>)}{!suggest.data?.candidates?.length&&<p className="text-xs mt-2">후보 없음. 부서를 선택하거나 직원 정보를 설정하세요.</p>}</div>
    <label className="block text-xs">상태<select className="input w-full mt-1" value={form.status} onChange={e=>update("status",e.target.value)}>{COLS.map(s=><option key={s} value={s}>{lbl(L.taskStatus,s)}</option>)}</select></label>
    {save.error&&<ErrorBox error={save.error}/>}<div className="flex justify-end gap-2"><button className="btn-outline" onClick={()=>setOpen(false)}>취소</button><button className="btn-primary" disabled={!form.title.trim()||save.isPending||!!(form.start_at&&form.due_at&&form.start_at>form.due_at)} onClick={()=>save.mutate()}>{save.isPending?"저장 중":"저장"}</button></div>
   </div>
  </Modal>
 </div>;
}
