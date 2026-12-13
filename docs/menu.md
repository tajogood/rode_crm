# 메뉴 구조와 권한

| 그룹 | 메뉴 | 경로 | 필요 권한 |
|---|---|---|---|
| OVERVIEW | 경영 대시보드 | `/` | dashboard.view |
| CUSTOMER | 통합 고객관리 | `/customers`, `/customers/:id` | customers.view |
| | 중복 고객 병합 | `/customers/duplicates` | customers.merge |
| | 고객 세그먼트 | `/segments` | customers.view |
| | 통합 상담관리 | `/inbox` | inbox.view |
| OPERATIONS | 예약 및 시설 현황 | `/reservations` | reservations.view |
| | 공연관리 | `/performances` | performances.view |
| | 업무관리 | `/tasks` | tasks.view |
| MARKETING | SNS 통합관리 | `/social` | social.view |
| | 콘텐츠 관리 | `/contents` | social.view |
| | 마케팅 캠페인 | `/campaigns` | campaigns.view |
| INTELLIGENCE | 경영분석 | `/analytics` | analytics.view |
| | AI Assistant | `/ai` | ai.use |
| SETTINGS | 데이터 연동센터 | `/integrations` | integrations.view |
| | 데이터 업로드 | `/imports` | imports.manage |
| | 사용자 및 권한 | `/admin/users` | admin.users |
| | 감사 로그 | `/admin/audit` | admin.audit |
| | 시스템 설정 | `/admin/settings` | admin.users |

## 역할별 기본 권한

| 역할 | 요약 |
|---|---|
| 시스템 관리자 (admin) | 전체 권한 |
| 경영진 (executive) | 대시보드·분석·조회 중심, 개인정보 마스킹 |
| 운영 관리자 (ops_manager) | 고객·상담·예약·업무·업로드, 개인정보 열람 |
| 마케팅 담당자 (marketing) | SNS·캠페인·세그먼트·분석, 개인정보 마스킹 |
| 상담 담당자 (counselor) | 상담·고객 조회/수정, 개인정보 열람 |

권한 정의는 `backend/app/core/security.py` 의 `ROLE_DEFINITIONS` 에 있습니다.
