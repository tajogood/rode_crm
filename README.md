# RODE CRM — 로데아트센터 통합 고객관리 플랫폼 (Phase 1 데모)

로데아트센터(rodeartscenter.com)의 **기존 홈페이지·예약 시스템을 대체하지 않고**, 흩어진 데이터를 연동·수집해
고객 360°, 통합 상담, 예약/시설 분석, SNS·캠페인 관리, 경영 대시보드를 제공하는 CRM 입니다.

> ⚠️ 현재 버전은 **Demo Mode** 입니다. 화면의 모든 고객·예약·매출·SNS 수치는 **가상 데이터**이며,
> 실제 외부 시스템과는 아직 연결되어 있지 않습니다. 연동되지 않은 채널은 "미연동"으로 표시됩니다.

## 빠른 실행 (Docker Compose)

```bash
cp .env.example .env          # 선택: 기본값으로도 데모 실행 가능
docker compose up --build     # 최초 1회 이미지 빌드 + DB 마이그레이션 + 가상 데이터 생성(약 15초)
```

- 웹: http://localhost:8080
- API 문서(Swagger): http://localhost:8080/api/docs

### 데모 계정 (비밀번호 공통: `rode1234!`)

| 계정 | 역할 | 볼 수 있는 것 |
|---|---|---|
| admin@rode.demo | 시스템 관리자 | 전체 + 사용자/권한/감사로그/연동 설정 |
| ceo@rode.demo | 경영진 | 대시보드·분석 (개인정보 마스킹) |
| ops@rode.demo / rental@rode.demo | 운영 관리자 | 고객·상담·예약·업무·파일 업로드 |
| marketing@rode.demo | 마케팅 | SNS·캠페인·세그먼트 (개인정보 마스킹) |
| cs1@rode.demo / cs2@rode.demo | 상담 담당 | 통합 상담·고객 조회/수정 |

## 기술 스택

- Backend: Python 3.12, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL 16
- Frontend: React 18 + TypeScript, Vite, Tailwind CSS, TanStack Query, Recharts
- 배포: Docker Compose (db / backend / frontend(nginx))

## 로컬 개발 실행 (Docker 없이)

```bash
# DB (예: 로컬 PostgreSQL) 준비 후
cd backend
pip install -r requirements-dev.txt
export DATABASE_URL=postgresql+psycopg://rode:rode@localhost:5432/rode_crm_demo
alembic upgrade head                      # 스키마 생성
python -m app.demo.seed --reset           # 가상 데이터 생성 (--scale 0.1 로 축소 가능)
uvicorn app.main:app --reload --port 8000

cd ../frontend
npm install
npm run dev                               # http://localhost:5173 (/api → :8000 프록시)
```

## 테스트

```bash
createdb rode_crm_test                    # 운영/데모 DB 와 분리된 테스트 DB
cd backend
TEST_DATABASE_URL=postgresql+psycopg://rode:rode@localhost:5432/rode_crm_test python -m pytest -q
```

24개 테스트가 다음 시나리오를 검증합니다: 여러 시스템의 동일 고객 연결, 동명이인 분리, SNS 닉네임 미연결,
예약 변경·취소 이력, 부분 환불, 반복 수집 멱등성, 잘못된 형식, 인증 만료, API 호출 제한 재시도,
체크포인트 재개, 격리(quarantine), 권한 없는 접근, 개인정보 마스킹·삭제, 수신 동의 철회, 미연동 표시,
AI 민감/쓰기 요청 차단, 대시보드 수치와 원천 데이터 일치, 파일 업로드·재업로드·롤백.

## 문서

| 문서 | 내용 |
|---|---|
| [docs/architecture.md](docs/architecture.md) | 시스템 구조, 데이터 흐름, 연동/동기화 설계 |
| [docs/requirements.md](docs/requirements.md) | 요구사항 정의와 Phase 1 구현 범위 |
| [docs/menu.md](docs/menu.md) | 메뉴 구조와 권한 |
| [docs/erd.md](docs/erd.md) | 데이터 모델 (ERD) |
| [docs/api.md](docs/api.md) | API 목록 |
| [docs/integrations.md](docs/integrations.md) | 외부 시스템별 연동 준비 체크리스트 |
| [docs/admin-guide.md](docs/admin-guide.md) | 관리자 가이드 (계정·권한·연동·업로드·백업) |
| [docs/design.md](docs/design.md) | 디자인 컬러·타이포 가이드 |
| [docs/status.md](docs/status.md) | 현재 상태, 미완성 항목, 다음 단계 |

## 보안 원칙

- API 키·실제 고객 데이터는 Git 에 커밋하지 않습니다 (`.env` 는 `.gitignore`).
- 연동 인증정보는 DB 에 암호화(Fernet) 저장하며 API 응답으로 다시 내려주지 않습니다.
- 개인정보 조회·수정·삭제·다운로드는 감사 로그에 남습니다.
- `DEMO_MODE=false` 환경에서는 가상 데이터 생성 명령이 실행되지 않습니다.
