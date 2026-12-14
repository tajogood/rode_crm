import { MetricHint } from "./MetricLabel";
import clsx from "clsx";
import { ChevronLeft, ChevronRight, Loader2, X } from "lucide-react";
import { useEffect, type ReactNode } from "react";
import { Link } from "react-router-dom";

export const cx = clsx;

export function PageHeader({ title, en, desc, actions }: { title: string; en?: string; desc?: string; actions?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-3 mb-5">
      <div>
        {en && <div className="text-[11px] tracking-[0.18em] uppercase text-gold-600 font-medium mb-1">{en}</div>}
        <h1 className="text-[22px] font-bold text-navy leading-tight">{title}</h1>
        {desc && <p className="text-[12.5px] text-charcoal-400 mt-1">{desc}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function Card({ title, actions, children, className, bodyClass }: {
  title?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string; bodyClass?: string;
}) {
  return (
    <section className={cx("card", className)}>
      {(title || actions) && (
        <div className="flex items-center justify-between gap-2 px-5 pt-4">
          {title && <h2 className="card-title">{title}</h2>}
          {actions}
        </div>
      )}
      <div className={cx("p-5", title && "pt-3", bodyClass)}>{children}</div>
    </section>
  );
}

export function Kpi({ label, value, sub, tone = "neutral", to, hint, metricHint }: {
  label: string; value: ReactNode; sub?: ReactNode; tone?: "up" | "down" | "neutral" | "muted"; to?: string; hint?: string; metricHint?: string;
}) {
  const body = (
    <div className="card px-4 py-3.5 h-full hover:border-gold-300 transition-colors" title={hint}>
      <div className="text-[12px] text-charcoal-400">{label}{metricHint&&<MetricHint text={metricHint}/>}</div>
      <div className="mt-1 text-[22px] font-bold text-navy tracking-tight leading-tight">{value}</div>
      {sub && (
        <div className={cx("mt-1 text-[11.5px]", tone === "up" && "text-forest", tone === "down" && "text-[#A6533F]",
          tone === "neutral" && "text-charcoal-400", tone === "muted" && "text-charcoal-300")}>{sub}</div>
      )}
    </div>
  );
  return to ? <Link to={to} className="block">{body}</Link> : body;
}

export function Change({ v, suffix = "전월 대비" }: { v: number | null | undefined; suffix?: string }) {
  if (v === null || v === undefined) return <span className="text-charcoal-300">비교 데이터 없음</span>;
  return <span>{v >= 0 ? "+" : ""}{v}% {suffix}</span>;
}

const toneMap: Record<string, string> = {
  navy: "bg-navy-50 text-navy", gold: "bg-gold-50 text-gold-700", forest: "bg-forest-50 text-forest-700",
  gray: "bg-ivory-300 text-charcoal-400", red: "bg-[#F6E7E3] text-[#9A4634]", amber: "bg-[#FBF0DC] text-[#8A6420]",
  blue: "bg-[#E6EEF6] text-[#2F5A80]", charcoal: "bg-charcoal text-white",
};

export function Badge({ children, tone = "gray", className }: { children: ReactNode; tone?: string; className?: string }) {
  return <span className={cx("chip", toneMap[tone] || toneMap.gray, className)}>{children}</span>;
}

export const INTEG_TONE: Record<string, string> = {
  Connected: "forest", "Demo Mode": "blue", "Manual Import": "amber", "Authentication Required": "red",
  "Not Connected": "gray", Error: "red", "Partial Sync": "amber", Synchronizing: "navy",
};
export const INTEG_KO: Record<string, string> = {
  Connected: "연결됨", "Demo Mode": "데모 모드", "Manual Import": "파일 업로드", "Authentication Required": "인증 필요",
  "Not Connected": "미연동", Error: "오류", "Partial Sync": "부분 동기화", Synchronizing: "동기화 중",
};
export function IntegStatus({ status }: { status: string }) {
  return <Badge tone={INTEG_TONE[status]}>{status}<span className="opacity-70 ml-1">· {INTEG_KO[status]}</span></Badge>;
}

export const CONV_TONE: Record<string, string> = {
  new: "red", checking: "amber", in_progress: "blue", waiting_customer: "gold", follow_up: "navy", done: "forest",
};
export const RES_TONE: Record<string, string> = {
  requested: "amber", confirmed: "blue", completed: "forest", cancelled: "red", no_show: "gray",
};
export const GRADE_TONE: Record<string, string> = { VIP: "charcoal", 골드: "gold", 실버: "navy", 일반: "gray" };

export function Loading({ label = "불러오는 중" }: { label?: string }) {
  return <div className="flex items-center justify-center gap-2 py-12 text-charcoal-400"><Loader2 className="animate-spin" size={16} />{label}</div>;
}

export function Empty({ title = "데이터 없음", desc }: { title?: string; desc?: string }) {
  return (
    <div className="py-10 text-center">
      <div className="text-navy font-medium">{title}</div>
      {desc && <div className="text-[12px] text-charcoal-400 mt-1">{desc}</div>}
    </div>
  );
}

export function ErrorBox({ error }: { error: unknown }) {
  return <div className="card p-4 text-[#9A4634] bg-[#FBF3F1]">{(error as Error)?.message || "오류가 발생했습니다."}</div>;
}

export function Pagination({ page, size, total, onChange }: { page: number; size: number; total: number; onChange: (p: number) => void }) {
  const pages = Math.max(1, Math.ceil(total / size));
  return (
    <div className="flex items-center justify-between px-1 pt-3 text-[12px] text-charcoal-400">
      <span>총 {total.toLocaleString()}건 · {page}/{pages} 페이지</span>
      <div className="flex gap-1">
        <button className="btn-outline h-7 px-2" disabled={page <= 1} onClick={() => onChange(page - 1)} aria-label="이전"><ChevronLeft size={14} /></button>
        <button className="btn-outline h-7 px-2" disabled={page >= pages} onClick={() => onChange(page + 1)} aria-label="다음"><ChevronRight size={14} /></button>
      </div>
    </div>
  );
}

export function Tabs<T extends string>({ value, onChange, items }: { value: T; onChange: (v: T) => void; items: { value: T; label: ReactNode }[] }) {
  return (
    <div className="inline-flex rounded-lg bg-ivory-300 p-0.5" role="tablist">
      {items.map((it) => (
        <button key={it.value} role="tab" aria-selected={value === it.value} onClick={() => onChange(it.value)}
          className={cx("px-3 h-7 rounded-md text-[12.5px] font-medium", value === it.value ? "bg-white text-navy shadow-card" : "text-charcoal-400 hover:text-navy")}>
          {it.label}
        </button>
      ))}
    </div>
  );
}

export function Modal({ open, onClose, title, children, wide }: { open: boolean; onClose: () => void; title: string; children: ReactNode; wide?: boolean }) {
  useEffect(() => {
    const h = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    if (open) window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-navy-900/40 p-4" onClick={onClose}>
      <div role="dialog" aria-modal="true" aria-label={title} className={cx("card w-full max-h-[90vh] overflow-auto", wide ? "max-w-4xl" : "max-w-lg")} onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between px-5 py-3.5 border-b border-ivory-300">
          <h3 className="font-semibold text-navy">{title}</h3>
          <button className="btn-ghost h-7 px-1.5" onClick={onClose} aria-label="닫기"><X size={16} /></button>
        </div>
        <div className="p-5">{children}</div>
      </div>
    </div>
  );
}

export function Field({ label, children }: { label: string; children: ReactNode }) {
  return <label className="flex flex-col gap-1"><span className="label">{label}</span>{children}</label>;
}

export function SourceTag({ source, id, at }: { source?: string | null; id?: string | null; at?: string | null }) {
  if (!source) return null;
  return (
    <span className="text-[11px] text-charcoal-300" title={at ? `수집: ${new Date(at).toLocaleString("ko-KR", { timeZone: "Asia/Seoul" })}` : undefined}>
      출처 {source}{id ? ` · ${id}` : ""}
    </span>
  );
}

export function NotConnected({ label = "미연동", desc }: { label?: string; desc?: string }) {
  return (
    <div className="flex flex-col items-start gap-0.5">
      <span className="text-[20px] font-bold text-charcoal-300">{label}</span>
      {desc && <span className="text-[11.5px] text-charcoal-300">{desc}</span>}
    </div>
  );
}

export function Poster({ theme, title, small }: { theme?: string | null; title: string; small?: boolean }) {
  const bg: Record<string, string> = {
    navy: "from-navy to-navy-800 text-gold-100", gold: "from-gold-500 to-gold-700 text-white",
    forest: "from-forest to-forest-700 text-ivory", charcoal: "from-charcoal to-black text-gold-300",
    ivory: "from-ivory-300 to-ivory-400 text-navy",
  };
  return (
    <div className={cx("rounded-lg bg-gradient-to-br flex flex-col justify-between overflow-hidden", bg[theme || "navy"] || bg.navy, small ? "p-2 h-16 w-12" : "p-3 aspect-[3/4]")}>
      <div className={cx("font-serif tracking-[0.2em] opacity-80", small ? "text-[7px]" : "text-[10px]")}>RODE</div>
      {!small && <div className="text-[13px] font-semibold leading-snug line-clamp-3">{title}</div>}
      <div className={cx("h-px bg-current opacity-40", small ? "" : "mt-2")} />
    </div>
  );
}
