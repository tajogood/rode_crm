import { useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { useAuth } from "../lib/auth";

const DEMO_ACCOUNTS = [
  ["admin@rode.demo", "시스템 관리자"], ["ceo@rode.demo", "경영진"], ["ops@rode.demo", "운영 관리자"],
  ["marketing@rode.demo", "마케팅 담당자"], ["cs1@rode.demo", "상담 담당자"],
];

export default function Login() {
  const { me, login } = useAuth();
  const nav = useNavigate();
  const [email, setEmail] = useState("admin@rode.demo");
  const [pw, setPw] = useState("rode1234!");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  if (me) return <Navigate to="/" replace />;
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true); setErr("");
    try { await login(email, pw); nav("/"); } catch (x) { setErr((x as Error).message); } finally { setBusy(false); }
  };
  return (
    <div className="min-h-screen grid lg:grid-cols-[1.1fr_1fr]">
      <div className="hidden lg:flex flex-col justify-between bg-navy text-ivory p-14 relative overflow-hidden">
        <div>
          <div className="font-serif text-[46px] text-gold-300 leading-none tracking-wide">RODE</div>
          <div className="text-[11px] tracking-[0.4em] text-ivory/70 mt-2">ARTS CENTER CRM</div>
        </div>
        <div className="max-w-md">
          <div className="h-px w-16 bg-gold mb-6" />
          <p className="text-[22px] leading-relaxed font-light">흩어진 예약·상담·SNS 데이터를<br />하나의 고객 이야기로.</p>
          <p className="text-[13px] text-ivory/60 mt-4">기존 홈페이지와 예약 시스템은 그대로, 데이터만 연동해 고객을 더 깊이 이해합니다.</p>
        </div>
        <div className="text-[11px] text-ivory/40">© LARIX · RODE Arts Center</div>
        <div className="absolute -right-24 -bottom-24 h-80 w-80 rounded-full border border-gold/20" />
        <div className="absolute -right-10 -bottom-10 h-52 w-52 rounded-full border border-gold/30" />
      </div>
      <div className="flex items-center justify-center p-6 bg-ivory">
        <form onSubmit={submit} className="card w-full max-w-sm p-8">
          <div className="lg:hidden font-serif text-[32px] text-navy mb-4">RODE</div>
          <h1 className="text-[20px] font-bold text-navy">로그인</h1>
          <p className="text-[12.5px] text-charcoal-400 mt-1 mb-6">관리자 계정으로 로그인하세요.</p>
          <label className="block mb-3"><span className="label">이메일</span>
            <input className="input w-full mt-1 h-10" type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="username" /></label>
          <label className="block mb-4"><span className="label">비밀번호</span>
            <input className="input w-full mt-1 h-10" type="password" value={pw} onChange={(e) => setPw(e.target.value)} autoComplete="current-password" /></label>
          {err && <div className="text-[12.5px] text-[#9A4634] mb-3" role="alert">{err}</div>}
          <button className="btn-primary w-full h-10" disabled={busy}>{busy ? "확인 중…" : "로그인"}</button>
          <div className="mt-6 rounded-lg bg-ivory-200 p-3 text-[11.5px] text-charcoal-400">
            <div className="font-semibold text-navy mb-1">데모 계정 (비밀번호 rode1234!)</div>
            {DEMO_ACCOUNTS.map(([e, r]) => (
              <button type="button" key={e} className="block hover:text-navy" onClick={() => setEmail(e)}>{e} · {r}</button>
            ))}
          </div>
        </form>
      </div>
    </div>
  );
}
