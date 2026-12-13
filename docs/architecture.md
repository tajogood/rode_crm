# 시스템 아키텍처

## 원칙

1. **기존 시스템을 대체하지 않는다.** 예약 엔진·홈페이지·결제는 기존 시스템이 원본(Source of Truth)이고, CRM 은 수집·통합·분석·업무 편의를 담당한다. CRM 화면에서 예약을 직접 등록·변경하지 않으며 "기존 시스템에서 열기" 링크를 제공한다.
2. **연결되지 않은 것은 연결된 것처럼 보이지 않는다.** 연동 상태는 8단계(Connected / Not Connected / Synchronizing / Partial Sync / Authentication Required / Error / Manual Import / Demo Mode)로만 표시하고, 데이터가 없으면 0 대신 "미연동"·"데이터 없음"으로 표시한다.
3. **외부 장애가 CRM 전체를 멈추지 않는다.** 동기화 오류는 해당 연동 카드와 알림으로만 표시된다.

## 구성

```
[기존 홈페이지/대관]  [네이버 예약]  [Instagram]  [카카오]  [이메일]  [GA4]  [CSV/XLSX]
        │ REST/Webhook   │ 파일        │ Graph API   │        │ IMAP   │       │ 업로드
        └──────────────┬─┴────────────┴─────────────┴────────┴────────┴───────┘
                  Connector 계층 (app/connectors)  ← 공통 인터페이스 BaseConnector
                       │ fetch_data → normalize_data
                  동기화 엔진 (app/services/sync.py)
                  · 페이지 단위 체크포인트 · Rate limit 지수 백오프 · 인증 만료 감지
                  · 검증 실패 레코드 격리(quarantined_records)
                       │
                  Ingest (app/services/ingest.py)
                  · ExternalRecordMapping (source, account, resource, external_id) + payload hash → 멱등
                  · 고객 식별: 외부 ID → 정규화 전화번호 → 이메일 (이름·닉네임만으로 연결 금지)
                       │
                  PostgreSQL (UTC 저장, 금액 Numeric)
                       │
                  FastAPI (RBAC, 개인정보 마스킹, 감사 로그) ── React SPA (Asia/Seoul 표시)
```

## 주요 모듈

| 경로 | 역할 |
|---|---|
| `backend/app/connectors/base.py` | connect / validate_credentials / get_capabilities / fetch_data / normalize_data / synchronize / health_check / disconnect |
| `backend/app/connectors/providers.py` | 시스템별 실제 Connector(인증정보 없으면 NotConfigured) + Demo Connector |
| `backend/app/services/sync.py` | 동기화 실행, 상태 전이, 로그·알림 |
| `backend/app/services/ingest.py` | 고객·예약·결제·환불·상담·SNS 게시물 upsert |
| `backend/app/services/importer.py` | 파일 업로드 → 자동 매핑 → 검증 → 등록 → 롤백 |
| `backend/app/services/dedup.py` | 중복 후보 탐지, 병합(스냅샷 저장)·병합 취소, 수신 동의 철회 |
| `backend/app/services/segments.py` | 화이트리스트 기반 동적 세그먼트 규칙 엔진 |
| `backend/app/services/ai.py` | 규칙 기반 질의 응답, 읽기 전용 SQL 검증기, 민감/쓰기 요청 차단 |
| `backend/app/demo/seed.py` | 가상 데이터 생성 (DEMO_MODE=false 에서는 실행 거부) |

## 스케줄러

`SCHEDULER_ENABLED=true` 이면 백엔드가 1분마다 `auto_sync` 가 켜진 연동 중 `next_sync_at` 이 지난 것을 동기화한다. 최소 간격은 5분. 운영 확장 시 별도 워커(Celery/RQ 등)로 분리할 수 있도록 동기화 로직은 서비스 함수로 분리되어 있다.

## Demo Mode 와 운영 분리

- 데모는 별도 DB(`rode_crm_demo`)를 사용하고 운영은 다른 DB 와 `DEMO_MODE=false` 로 구동한다.
- 데모 데이터는 화면 상단 "가상 데이터" 배지와 사이드바 DEMO MODE 안내로 항상 표시된다.
