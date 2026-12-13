import { useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, ExternalLink, Info } from "lucide-react";
import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Bar, BarChart, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Badge, Card, Loading, Modal, PageHeader, Pagination, RES_TONE, Tabs, cx } from "../components/ui";
import { api, qs } from "../lib/api";
import { L, dt, kstParts, lbl, won } from "../lib/format";

const CAT_COLOR: Record<string, string> = { hall: "#24394B", practice: "#506E62", room: "#5B7389", studio: "#B39A6B", stay: "#8FA99E" };
const DOW = ["월", "화", "수", "목", "금", "토", "일"];
const pad = (x: number) => String(x).padStart(2, "0");

export default function Reservations() {
  const today = new Date();
  const [ym, setYm] = useState({ y: today.getFullYear(), m: today.getMonth() });
  const [tab, setTab] = useState<"calendar" | "list" | "analysis">("calendar");
  const [category, setCategory] = useState("");
  const [facility, setFacility] = useState("");
  const [focusDay, setFocusDay] = useState<number | null>(null);
  const [detail, setDetail] = useState<number | null>(null);
  const [page, setPage] = useState(1);
  const [status, setStatus] = useState("");
  const start = `${ym.y}-${pad(ym.m + 1)}-01`;
  const nextM = new Date(ym.y, ym.m + 1, 1);
  const end = `${nextM.getFullYear()}-${pad(nextM.getMonth() + 1)}-01`;
  const filters = { start, end, category, facility_id: facility };
  const { data: meta } = useQuery({ queryKey: ["meta"], queryFn: () => api.get("/meta") });
  const cal = useQuery({ queryKey: ["res-cal", filters], queryFn: () => api.get<any[]>(`/reservations/calendar${qs(filters)}`), enabled: tab === "calendar" });
  const list = useQuery({ queryKey: ["res-list", filters, page, status], queryFn: () => api.get(`/reservations${qs({ ...filters, page, status })}`), enabled: tab === "list" });
  const stats = useQuery({ queryKey: ["res-stats", start, end], queryFn: () => api.get(`/reservations/stats${qs({ start, end })}`) });

  const byDay = useMemo(() => {
    const m: Record<number, any[]> = {};
    (cal.data ?? []).forEach((r) => { const p = kstParts(r.start_at); (m[p.d] ||= []).push(r); });
    return m;
  }, [cal.data]);
  const firstDow = (new Date(ym.y, ym.m, 1).getDay() + 6) % 7;
  const days = new Date(ym.y, ym.m + 1, 0).getDate();
  const move = (d: number) => { const n = new Date(ym.y, ym.m + d, 1); setYm({ y: n.getFullYear(), m: n.getMonth() }); setFocusDay(null); setPage(1); };
  const s = stats.data;

  return (
    <div>
      <PageHeader en="Reservations" title="예약 및 시설 현황" desc="기존 예약 시스템(홈페이지·네이버 예약)에서 수집한 데이터의 조회·분석 화면입니다."
        actions={<a href="https://www.rodeartscenter.com/main/" target="_blank" rel="noreferrer" className="btn-outline">예약 등록·변경은 기존 시스템에서 <ExternalLink size={13} /></a>} />
      <div className="grid grid-cols-2 md:grid-cols-5 gap-3 mb-4">
        {[["예약 (취소 포함)", s?.total], ["확정", s?.status?.confirmed], ["이용완료", s?.status?.completed], ["신청 대기", s?.status?.requested], ["취소율", s?.cancel_rate !== undefined && s?.cancel_rate !== null ? `${s.cancel_rate}%` : "-"]].map(([l, v]) => (
          <div key={l as string} className="card px-4 py-3"><div className="text-[11.5px] text-charcoal-400">{l} · {ym.m + 1}월</div><div className="text-[20px] font-bold text-navy">{typeof v === "number" ? v.toLocaleString() : v ?? "-"}</div></div>
        ))}
      </div>
      <div className="flex flex-wrap items-center gap-2 mb-3">
        <div className="flex items-center gap-1">
          <button className="btn-outline h-8 px-2" onClick={() => move(-1)} aria-label="이전 달"><ChevronLeft size={15} /></button>
          <div className="w-28 text-center font-semibold text-navy">{ym.y}년 {ym.m + 1}월</div>
          <button className="btn-outline h-8 px-2" onClick={() => move(1)} aria-label="다음 달"><ChevronRight size={15} /></button>
        </div>
        <Tabs value={tab} onChange={setTab} items={[{ value: "calendar", label: "통합 캘린더" }, { value: "list", label: "예약 목록" }, { value: "analysis", label: "가동률·분석" }]} />
        <select className="input" value={category} onChange={(e) => { setCategory(e.target.value); setFacility(""); }} aria-label="시설 유형">
          <option value="">전체 시설 유형</option>{Object.entries(L.category).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <select className="input" value={facility} onChange={(e) => setFacility(e.target.value)} aria-label="시설">
          <option value="">전체 시설</option>{meta?.facilities?.filter((f: any) => !category || f.category === category).map((f: any) => <option key={f.id} value={f.id}>{f.name}</option>)}
        </select>
        <div className="flex gap-2 ml-auto text-[11.5px] text-charcoal-400">{Object.entries(CAT_COLOR).map(([k, c]) => <span key={k} className="flex items-center gap-1"><span className="h-2 w-2 rounded-full" style={{ background: c }} />{L.category[k]}</span>)}</div>
      </div>

      {tab === "calendar" && (
        <div className="grid grid-cols-1 xl:grid-cols-[1fr_320px] gap-4">
          <div className="card p-3">
            {cal.isLoading ? <Loading /> : (
              <div className="grid grid-cols-7 gap-px bg-ivory-300 rounded-lg overflow-hidden">
                {DOW.map((d, i) => <div key={d} className={cx("bg-ivory-200 text-center text-[11.5px] py-1.5 font-medium", i >= 5 ? "text-gold-700" : "text-charcoal-400")}>{d}</div>)}
                {Array.from({ length: firstDow }).map((_, i) => <div key={`e${i}`} className="bg-ivory-100 min-h-[104px]" />)}
                {Array.from({ length: days }).map((_, i) => {
                  const d = i + 1, items = byDay[d] ?? [];
                  const isToday = ym.y === today.getFullYear() && ym.m === today.getMonth() && d === today.getDate();
                  const halls = items.filter((r) => r.category === "hall" || r.category === "room" || r.category === "studio");
                  return (
                    <button key={d} onClick={() => setFocusDay(d)} className={cx("bg-white min-h-[104px] p-1.5 text-left align-top hover:bg-gold-50", focusDay === d && "ring-2 ring-inset ring-gold")}>
                      <div className="flex justify-between items-center">
                        <span className={cx("text-[12px] font-semibold", isToday ? "bg-navy text-white rounded-full h-5 w-5 grid place-items-center" : "text-navy")}>{d}</span>
                        {items.length > 0 && <span className="text-[10.5px] text-charcoal-400">{items.length}건</span>}
                      </div>
                      <div className="mt-1 space-y-0.5">
                        {halls.slice(0, 3).map((r) => (
                          <div key={r.id} className="truncate text-[10.5px] rounded px-1 py-px text-white" style={{ background: CAT_COLOR[r.category] }}>
                            {kstParts(r.start_at).h}시 {r.facility}
                          </div>
                        ))}
                        {items.filter((r) => r.category === "practice").length > 0 && (
                          <div className="text-[10.5px] text-forest">레슨실 {items.filter((r) => r.category === "practice").length}건</div>
                        )}
                        {halls.length > 3 && <div className="text-[10.5px] text-charcoal-300">+{halls.length - 3}</div>}
                      </div>
                    </button>
                  );
                })}
              </div>
            )}
          </div>
          <Card title={focusDay ? `${ym.m + 1}월 ${focusDay}일 예약` : "날짜를 선택하세요"} bodyClass="max-h-[640px] overflow-y-auto">
            <ul className="space-y-2">
              {(focusDay ? byDay[focusDay] ?? [] : []).map((r) => (
                <li key={r.id}>
                  <button className="w-full text-left rounded-lg border border-ivory-300 p-2.5 hover:border-gold-300" onClick={() => setDetail(r.id)}>
                    <div className="flex items-center gap-1.5 text-[12px]">
                      <span className="h-2 w-2 rounded-full" style={{ background: CAT_COLOR[r.category] }} />
                      <b className="text-navy">{r.facility}</b><Badge tone={RES_TONE[r.status]} className="ml-auto">{lbl(L.resStatus, r.status)}</Badge>
                    </div>
                    <div className="text-[12px] text-charcoal-400 mt-1">{dt(r.start_at).slice(-5)}~{dt(r.end_at).slice(-5)} · {r.customer_name ?? "고객 미연결"} · {lbl(L.channel, r.channel)}</div>
                  </button>
                </li>
              ))}
              {focusDay && !(byDay[focusDay] ?? []).length && <li className="text-charcoal-400 text-[12.5px]">예약이 없습니다 (유휴).</li>}
            </ul>
          </Card>
        </div>
      )}

      {tab === "list" && (
        <Card bodyClass="p-4">
          <div className="mb-3"><select className="input" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }} aria-label="상태">
            <option value="">전체 상태</option>{Object.entries(L.resStatus).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></div>
          {list.isLoading ? <Loading /> : (
            <>
              <div className="overflow-x-auto"><table className="w-full text-[12.5px]">
                <thead className="bg-ivory-200"><tr>{["예약번호", "이용일시", "시설", "유형", "예약자", "채널", "예약금액", "상태", "출처"].map((h) => <th key={h} className="th">{h}</th>)}</tr></thead>
                <tbody>{list.data?.items.map((r: any) => (
                  <tr key={r.id} className="hover:bg-ivory-100 cursor-pointer" onClick={() => setDetail(r.id)}>
                    <td className="td font-mono text-[11.5px]">{r.external_id}</td><td className="td">{dt(r.start_at)}</td><td className="td">{r.facility}</td>
                    <td className="td">{lbl(L.resType, r.type)}</td><td className="td">{r.customer_id ? <Link to={`/customers/${r.customer_id}`} className="text-navy hover:underline" onClick={(e) => e.stopPropagation()}>{r.customer_name}</Link> : "-"}</td>
                    <td className="td">{lbl(L.channel, r.channel)}</td><td className="td text-right tabular-nums">{won(r.amount)}</td>
                    <td className="td"><Badge tone={RES_TONE[r.status]}>{lbl(L.resStatus, r.status)}</Badge></td><td className="td text-charcoal-400">{lbl(L.source, r.source)}</td>
                  </tr>))}</tbody>
              </table></div>
              <Pagination page={page} size={50} total={list.data?.total ?? 0} onChange={setPage} />
            </>
          )}
        </Card>
      )}

      {tab === "analysis" && s && (
        <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
          <Card title="시설별 가동률" actions={<span className="text-[11px] text-charcoal-400 flex items-center gap-1"><Info size={12} />운영시간 − 휴관·점검 시간 기준</span>}>
            <div className="h-[380px]"><ResponsiveContainer>
              <BarChart data={s.utilization} layout="vertical" margin={{ left: 20 }}>
                <XAxis type="number" domain={[0, 100]} tickFormatter={(v) => `${v}%`} tick={{ fontSize: 11 }} />
                <YAxis type="category" dataKey="name" width={110} tick={{ fontSize: 11.5 }} />
                <Tooltip formatter={(v: number, _n, p: any) => [`${v}% (${p.payload.booked}h / ${p.payload.available}h)`, "가동률"]} />
                <Bar dataKey="rate" radius={[0, 4, 4, 0]} barSize={14}>{s.utilization.map((u: any) => <Cell key={u.id} fill={CAT_COLOR[u.category]} />)}</Bar>
              </BarChart>
            </ResponsiveContainer></div>
          </Card>
          <Card title="요일·시간대별 이용 (최근 6개월, 숙박 제외)" actions={<span className="text-[11px] text-charcoal-400">유휴 시간대 파악</span>}>
            <Heatmap cells={s.heatmap} />
          </Card>
          <Card title="예약 유입 채널">
            <div className="flex items-center gap-6">
              <div className="h-[180px] w-[180px]"><ResponsiveContainer><PieChart>
                <Pie data={s.channel} dataKey="cnt" nameKey="channel" innerRadius={50} outerRadius={80} stroke="none">
                  {s.channel.map((_: any, i: number) => <Cell key={i} fill={["#24394B", "#B39A6B", "#506E62", "#8FA99E", "#CDB991"][i % 5]} />)}
                </Pie><Tooltip formatter={(v: number, n: string) => [`${v}건`, lbl(L.channel, n)]} /></PieChart></ResponsiveContainer></div>
              <ul className="text-[12.5px] space-y-1.5">{s.channel.map((c: any, i: number) => <li key={c.channel} className="flex gap-2 items-center"><span className="h-2.5 w-2.5 rounded-full" style={{ background: ["#24394B", "#B39A6B", "#506E62", "#8FA99E", "#CDB991"][i % 5] }} />{lbl(L.channel, c.channel)} <b className="text-navy">{c.cnt}</b></li>)}</ul>
            </div>
          </Card>
          <Card title="대관 진행 현황 (이번 달 ~ 향후 90일)">
            <div className="grid grid-cols-5 gap-2 text-center">
              {["requested", "confirmed", "completed", "cancelled", "no_show"].map((k) => (
                <div key={k} className="rounded-lg bg-ivory-200 py-3"><div className="text-[11.5px] text-charcoal-400">{L.resStatus[k]}</div>
                  <div className="text-[20px] font-bold text-navy">{s.rental_pipeline.find((x: any) => x.status === k)?.cnt ?? 0}</div></div>
              ))}
            </div>
          </Card>
        </div>
      )}
      <ReservationDetail id={detail} onClose={() => setDetail(null)} />
    </div>
  );
}

function Heatmap({ cells }: { cells: any[] }) {
  const max = Math.max(1, ...cells.map((c) => c.cnt));
  const hours = Array.from({ length: 16 }, (_, i) => i + 8);
  const get = (d: number, h: number) => cells.find((c) => c.dow === d && c.hour === h)?.cnt ?? 0;
  return (
    <div className="overflow-x-auto">
      <table className="text-[10.5px] border-separate border-spacing-[2px]">
        <thead><tr><th />{hours.map((h) => <th key={h} className="font-normal text-charcoal-400 w-7">{h}</th>)}</tr></thead>
        <tbody>{DOW.map((d, i) => (
          <tr key={d}><td className="pr-1.5 text-charcoal-400">{d}</td>{hours.map((h) => {
            const v = get(i + 1, h);
            return <td key={h} title={`${d} ${h}시 · ${v}건`} className="h-6 w-7 rounded" style={{ background: v ? `rgba(36,57,75,${0.08 + (v / max) * 0.85})` : "#F7F5EF" }} />;
          })}</tr>))}</tbody>
      </table>
    </div>
  );
}

function ReservationDetail({ id, onClose }: { id: number | null; onClose: () => void }) {
  const { data } = useQuery({ queryKey: ["res", id], queryFn: () => api.get(`/reservations/${id}`), enabled: !!id });
  return (
    <Modal open={!!id} onClose={onClose} title={`예약 상세 ${data?.external_id ?? ""}`}>
      {!data ? <Loading /> : (
        <div className="text-[12.5px] space-y-3">
          <div className="grid grid-cols-[80px_1fr] gap-y-1.5">
            <span className="text-charcoal-400">시설</span><span>{data.facility} · {lbl(L.resType, data.type)}</span>
            <span className="text-charcoal-400">이용일시</span><span>{dt(data.start_at)} ~ {dt(data.end_at)}</span>
            <span className="text-charcoal-400">예약자</span><span>{data.customer_id ? <Link className="text-navy underline" to={`/customers/${data.customer_id}`}>{data.customer_name}</Link> : "-"}</span>
            <span className="text-charcoal-400">상태</span><span><Badge tone={RES_TONE[data.status]}>{lbl(L.resStatus, data.status)}</Badge></span>
            <span className="text-charcoal-400">예약금액</span><span>{won(data.amount)}</span>
            <span className="text-charcoal-400">결제</span><span>{data.payments.map((p: any) => `${won(p.amount)} (${p.method})`).join(", ") || "결제 정보 없음"}</span>
            {data.refunds.length > 0 && <><span className="text-charcoal-400">환불</span><span>{data.refunds.map((r: any) => `${won(r.amount)} · ${r.reason}`).join(", ")}</span></>}
            <span className="text-charcoal-400">요청사항</span><span>{data.note || "-"}</span>
            <span className="text-charcoal-400">원본</span><span>{lbl(L.source, data.source)} · 수집 {dt(data.collected_at)}</span>
          </div>
          <div><div className="font-semibold text-navy mb-1">상태 이력</div>
            <ol className="flex flex-wrap gap-1.5">{data.history.map((h: any, i: number) => <li key={i}><Badge tone={RES_TONE[h.status]}>{lbl(L.resStatus, h.status)} {dt(h.changed_at)}</Badge></li>)}</ol></div>
          <div className="rounded-lg bg-ivory-200 p-3 text-charcoal-400 flex items-start gap-2"><Info size={14} className="mt-0.5 shrink-0" />{data.origin_notice}</div>
        </div>
      )}
    </Modal>
  );
}
