import { useQuery } from "@tanstack/react-query";
import {
  BarChart3, Bell, Bot, CalendarDays, ClipboardList, Database, FileText, Inbox, LayoutDashboard, LogOut, Megaphone,
  Menu, Music2, PieChart, Search, Settings, Share2, ShieldCheck, Upload, Users, UsersRound,
} from "lucide-react";
import { useState, type ReactNode } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { ago } from "../lib/format";
import { cx } from "./ui";

type Item = { to: string; label: string; icon: ReactNode; perm?: string };
const NAV: { group: string; items: Item[] }[] = [
  { group: "Overview", items: [{ to: "/", label: "경영 대시보드", icon: <LayoutDashboard size={15} />, perm: "dashboard.view" }, { to: "/briefing", label: "일일 경영 브리핑", icon: <FileText size={15} />, perm: "dashboard.view" }] },
  { group: "Customer", items: [
    { to: "/customers", label: "통합 고객관리", icon: <Users size={15} />, perm: "customers.view" },
    { to: "/segments", label: "고객 세그먼트", icon: <PieChart size={15} />, perm: "customers.view" },
    { to: "/inbox", label: "통합 상담관리", icon: <Inbox size={15} />, perm: "inbox.view" },
  ] },
  { group: "Operations", items: [
    { to: "/reservations", label: "예약 및 시설 현황", icon: <CalendarDays size={15} />, perm: "reservations.view" },
    { to: "/performances", label: "공연관리", icon: <Music2 size={15} />, perm: "performances.view" },
    { to: "/tasks", label: "업무관리", icon: <ClipboardList size={15} />, perm: "tasks.view" },
  ] },
  { group: "Marketing", items: [
    { to: "/social", label: "SNS 통합관리", icon: <Share2 size={15} />, perm: "social.view" },
    { to: "/contents", label: "콘텐츠 관리", icon: <FileText size={15} />, perm: "social.view" },
    { to: "/campaigns", label: "마케팅 캠페인", icon: <Megaphone size={15} />, perm: "campaigns.view" },
  ] },
  { group: "Intelligence", items: [
    { to: "/analytics", label: "경영분석", icon: <BarChart3 size={15} />, perm: "analytics.view" },
    { to: "/ai", label: "AI Assistant", icon: <Bot size={15} />, perm: "ai.use" },
  ] },
  { group: "Settings", items: [
    { to: "/integrations", label: "데이터 연동센터", icon: <Database size={15} />, perm: "integrations.view" },
    { to: "/imports", label: "데이터 업로드", icon: <Upload size={15} />, perm: "imports.manage" },
    { to: "/admin/users", label: "사용자 및 권한", icon: <UsersRound size={15} />, perm: "admin.users" },
    { to: "/admin/settings", label: "시스템 설정", icon: <Settings size={15} />, perm: "admin.users" },
    { to: "/admin/audit", label: "감사 로그", icon: <ShieldCheck size={15} />, perm: "admin.audit" },
  ] },
];

const CRUMB: Record<string, string> = {
  "": "경영 대시보드", briefing: "일일 경영 브리핑", customers: "통합 고객관리", segments: "고객 세그먼트", inbox: "통합 상담관리",
  reservations: "예약 및 시설 현황", performances: "공연관리", tasks: "업무관리", social: "SNS 통합관리",
  contents: "콘텐츠 관리", campaigns: "마케팅 캠페인", analytics: "경영분석", ai: "AI Assistant",
  integrations: "데이터 연동센터", imports: "데이터 업로드", admin: "관리",
};

export default function Layout() {
  const { me, can, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const [bell, setBell] = useState(false);
  const nav = useNavigate();
  const loc = useLocation();
  const { data: meta } = useQuery({ queryKey: ["meta"], queryFn: () => api.get("/meta"), staleTime: 600_000 });
  const { data: notis } = useQuery({ queryKey: ["notifications"], queryFn: () => api.get<any[]>("/notifications"), refetchInterval: 60_000 });
  const seg = loc.pathname.split("/")[1] || "";
  const unread = notis?.filter((x) => !x.read).length ?? 0;

  return (
    <div className="min-h-screen flex">
      <aside className={cx("fixed z-40 inset-y-0 left-0 w-[232px] bg-navy text-ivory flex flex-col transition-transform lg:translate-x-0",
        open ? "translate-x-0" : "-translate-x-full")}>
        <Link to={me?.role === "admin" ? "/" : "/tasks"} className="px-6 pt-6 pb-5 block">
          <div className="font-serif text-[28px] leading-none text-gold-300 tracking-wide">RODE</div>
          <div className="text-[9.5px] tracking-[0.32em] text-ivory/70 mt-1.5">ARTS CENTER CRM</div>
        </Link>
        <nav className="flex-1 overflow-y-auto px-3 pb-4" aria-label="주 메뉴">
          {NAV.map((g) => {
            const items = g.items.filter((i) => (!i.perm || can(i.perm)) && (!["dashboard.view","analytics.view","ai.use"].includes(i.perm || "") || me?.role === "admin"));
            if (!items.length) return null;
            return (
              <div key={g.group} className="mb-3">
                <div className="px-3 py-1.5 text-[10.5px] tracking-[0.16em] uppercase text-ivory/50">{g.group}</div>
                {items.map((i) => (
                  <NavLink key={i.to} to={i.to} end={i.to === "/"} onClick={() => setOpen(false)}
                    className={({ isActive }) => cx("flex items-center gap-2.5 px-3 py-[7px] rounded-md text-[13px] mb-0.5",
                      isActive ? "bg-white/10 text-white font-semibold shadow-[inset_2px_0_0_#B39A6B]" : "text-ivory/80 hover:bg-white/5 hover:text-white")}>
                    <span className="opacity-80">{i.icon}</span>{i.label}
                  </NavLink>
                ))}
              </div>
            );
          })}
        </nav>
        {meta?.demo_mode && (
          <div className="mx-3 mb-3 rounded-md border border-gold/40 bg-gold/10 px-3 py-2 text-[11px] text-gold-100 leading-snug">
            <b className="text-gold-300">DEMO MODE</b><br />모든 고객·예약·매출은 가상 데이터입니다.
          </div>
        )}
      </aside>
      {open && <div className="fixed inset-0 z-30 bg-black/30 lg:hidden" onClick={() => setOpen(false)} />}

      <div className="flex-1 lg:ml-[232px] min-w-0">
        <header className="sticky top-0 z-20 bg-white/95 backdrop-blur border-b border-ivory-400/70">
          <div className="flex items-center gap-3 px-4 lg:px-7 h-14">
            <button className="btn-ghost lg:hidden px-1.5" onClick={() => setOpen(true)} aria-label="메뉴 열기"><Menu size={18} /></button>
            <div className="text-[13px] text-charcoal-400 hidden md:block whitespace-nowrap">
              {seg === "" ? "Overview" : seg.charAt(0).toUpperCase() + seg.slice(1)} / <span className="text-navy font-medium">{CRUMB[seg] ?? ""}</span>
            </div>
            <form className="flex-1 max-w-md ml-auto md:ml-6" onSubmit={(e) => { e.preventDefault(); if (q.trim()) nav(`/customers?q=${encodeURIComponent(q.trim())}`); }}>
              <label className="relative block">
                <span className="sr-only">고객 통합 검색</span>
                <Search size={15} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-charcoal-300" />
                <input className="input w-full pl-8 bg-ivory-100" placeholder="고객명 · 연락처 · 고객번호 검색" value={q} onChange={(e) => setQ(e.target.value)} />
              </label>
            </form>
            {meta?.demo_mode && <span className="chip bg-gold-50 text-gold-700 border border-gold-100 hidden sm:inline-flex">가상 데이터</span>}
            <div className="relative">
              <button className="btn-ghost px-2 relative" onClick={() => setBell((v) => !v)} aria-label={`알림 ${unread}건`}>
                <Bell size={17} />
                {unread > 0 && <span className="absolute top-1 right-1 h-2 w-2 rounded-full bg-[#B5523C]" />}
              </button>
              {bell && (
                <div className="absolute right-0 mt-2 w-80 card p-2 z-50">
                  <div className="px-2 py-1.5 text-[12px] font-semibold text-navy">알림</div>
                  {(notis ?? []).slice(0, 8).map((x) => (
                    <button key={x.id} className="w-full text-left px-2 py-2 rounded-md hover:bg-ivory-200"
                      onClick={() => { setBell(false); api.post(`/notifications/${x.id}/read`); if (x.link) nav(x.link); }}>
                      <div className={cx("text-[12.5px]", x.read ? "text-charcoal-400" : "text-navy font-medium")}>{x.title}</div>
                      <div className="text-[11px] text-charcoal-300">{x.body ? `${x.body} · ` : ""}{ago(x.created_at)}</div>
                    </button>
                  ))}
                </div>
              )}
            </div>
            <div className="flex items-center gap-2 pl-1">
              <div className="h-8 w-8 rounded-full bg-gold-100 text-gold-700 grid place-items-center text-[12px] font-semibold" aria-hidden>{me?.name?.[0]}</div>
              <div className="hidden xl:block leading-tight">
                <div className="text-[12.5px] font-medium text-navy">{me?.name}</div>
                <div className="text-[11px] text-charcoal-400">{me?.role_name}</div>
              </div>
              <button className="btn-ghost px-1.5" onClick={logout} aria-label="로그아웃" title="로그아웃"><LogOut size={15} /></button>
            </div>
          </div>
        </header>
        <main className="px-4 lg:px-7 py-6 max-w-[1500px]">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
