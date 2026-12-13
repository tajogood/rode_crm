const TZ = "Asia/Seoul";

export function won(v: number | null | undefined, compact = false): string {
  if (v === null || v === undefined) return "데이터 없음";
  if (compact) {
    if (Math.abs(v) >= 100_000_000) return `${(v / 100_000_000).toFixed(1)}억원`;
    if (Math.abs(v) >= 10_000) return `${Math.round(v / 10_000).toLocaleString()}만원`;
  }
  return `${Math.round(v).toLocaleString()}원`;
}

export function n(v: number | null | undefined, suffix = ""): string {
  if (v === null || v === undefined) return "데이터 없음";
  return `${v.toLocaleString()}${suffix}`;
}

export function compact(v: number | null | undefined): string {
  if (v === null || v === undefined) return "-";
  if (v >= 10000) return `${(v / 1000).toFixed(v >= 100000 ? 0 : 1)}K`;
  return v.toLocaleString();
}

export function dt(v: string | null | undefined, withTime = true): string {
  if (!v) return "-";
  const d = new Date(v);
  return d.toLocaleString("ko-KR", {
    timeZone: TZ, year: "numeric", month: "2-digit", day: "2-digit",
    ...(withTime ? { hour: "2-digit", minute: "2-digit", hour12: false } : {}),
  });
}

export function date(v: string | null | undefined): string {
  return dt(v, false);
}

export function ago(v: string | null | undefined): string {
  if (!v) return "-";
  const diff = (Date.now() - new Date(v).getTime()) / 1000;
  if (diff < 0) {
    const f = -diff;
    if (f < 3600) return `${Math.round(f / 60)}분 후`;
    if (f < 86400) return `${Math.round(f / 3600)}시간 후`;
    return `${Math.round(f / 86400)}일 후`;
  }
  if (diff < 60) return "방금";
  if (diff < 3600) return `${Math.floor(diff / 60)}분 전`;
  if (diff < 86400) return `${Math.floor(diff / 3600)}시간 전`;
  if (diff < 86400 * 30) return `${Math.floor(diff / 86400)}일 전`;
  return date(v);
}

export function kstParts(v: string) {
  const d = new Date(new Date(v).toLocaleString("en-US", { timeZone: TZ }));
  return { y: d.getFullYear(), m: d.getMonth(), d: d.getDate(), h: d.getHours(), mi: d.getMinutes(), dow: d.getDay() };
}

export const L = {
  channel: {
    homepage: "홈페이지", naver: "네이버 예약", naver_booking: "네이버 예약", instagram: "인스타그램",
    naver_blog: "네이버 블로그", kakao: "카카오톡", referral: "지인 추천", phone: "전화", email: "이메일",
    visit: "방문", staff: "직원 등록", csv_import: "파일 업로드", unknown: "미확인", crm: "CRM",
  } as Record<string, string>,
  convChannel: {
    homepage: "홈페이지 문의", instagram_dm: "인스타 DM", instagram_comment: "인스타 댓글", kakao: "카카오톡",
    email: "이메일", phone: "전화", visit: "방문",
  } as Record<string, string>,
  convStatus: {
    new: "신규 접수", checking: "확인 중", in_progress: "상담 진행", waiting_customer: "고객 응답 대기",
    follow_up: "후속 조치", done: "완료",
  } as Record<string, string>,
  resStatus: { requested: "신청", confirmed: "확정", completed: "이용완료", cancelled: "취소", no_show: "노쇼" } as Record<string, string>,
  resType: { rental: "대관", practice: "연습실", stay: "숙박", recording: "녹음·녹화", lesson: "레슨" } as Record<string, string>,
  category: { hall: "공연장", practice: "레슨실", room: "연습·다목적", stay: "로데스테이", studio: "녹음·녹화" } as Record<string, string>,
  priority: { low: "낮음", normal: "보통", high: "높음", urgent: "긴급" } as Record<string, string>,
  platform: { instagram: "Instagram", naver_blog: "네이버 블로그", kakao_channel: "카카오톡 채널", youtube: "YouTube" } as Record<string, string>,
  postType: { reel: "릴스", post: "게시물", carousel: "캐러셀", blog: "블로그", message: "메시지", video: "영상", short: "쇼츠" } as Record<string, string>,
  taskStatus: { todo: "할 일", in_progress: "진행 중", done: "완료" } as Record<string, string>,
  campaignStatus: { draft: "초안", pending_approval: "승인 대기", approved: "승인됨", scheduled: "발송 예약", sent: "발송됨", done: "완료" } as Record<string, string>,
  importStatus: { uploaded: "업로드됨", validated: "검증 완료", committed: "등록 완료", rolled_back: "취소됨", cancelled: "중단" } as Record<string, string>,
  dataType: { customers: "고객 명단", reservations: "예약·대관·결제 내역", conversations: "상담 이력", social_posts: "SNS·블로그 성과" } as Record<string, string>,
  source: { homepage: "기존 홈페이지", naver_booking: "네이버 예약", instagram: "Instagram", email: "이메일", kakao: "카카오톡", csv_import: "파일 업로드", crm: "CRM 직접 입력", naver_blog: "네이버 블로그" } as Record<string, string>,
};

export const lbl = (map: Record<string, string>, k: string | null | undefined) => (k ? map[k] ?? k : "-");
