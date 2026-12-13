# API 명세 (자동 생성 요약)

전체 스키마는 실행 후 `http://localhost:8080/api/docs` (Swagger UI) 에서 확인합니다. 모든 API 는 `Authorization: Bearer <token>` 이 필요합니다 (로그인·헬스체크·웹훅 제외).


## admin

| Method | Path | 권한 | 함수 |
|---|---|---|---|
| GET | `/api/admin/users` | - | users |
| GET | `/api/admin/audit-logs` | - | audit_logs |

## auth

| Method | Path | 권한 | 함수 |
|---|---|---|---|
| POST | `/api/auth/login` | - | login |
| GET | `/api/auth/me` | 로그인 | me |
| GET | `/api/meta` | 로그인 | meta |
| GET | `/api/notifications` | 로그인 | notifications |
| POST | `/api/notifications/{nid}/read` | 로그인 | read_notification |

## customers

| Method | Path | 권한 | 함수 |
|---|---|---|---|
| GET | `/api/customers` | - | list_customers |
| GET | `/api/customers/export` | - | export_customers |
| GET | `/api/customers/duplicates` | - | duplicates |
| POST | `/api/customers/merge` | - | merge |
| GET | `/api/customers/merge-history` | - | merge_history |
| POST | `/api/customers/merge/{hid}/undo` | - | merge_undo |
| POST | `/api/customers` | - | create_customer |
| GET | `/api/customers/{cid}` | - | customer_360 |
| PATCH | `/api/customers/{cid}` | - | update_customer |
| POST | `/api/customers/{cid}/notes` | - | add_note |
| PUT | `/api/customers/{cid}/tags` | - | set_tags |
| POST | `/api/customers/{cid}/consent/revoke` | - | consent_revoke |
| DELETE | `/api/customers/{cid}` | - | delete_personal_data |

## dashboard

| Method | Path | 권한 | 함수 |
|---|---|---|---|
| GET | `/api/dashboard` | - | dashboard |
| GET | `/api/dashboard/kpi/{key}` | - | kpi_drilldown |

## inbox

| Method | Path | 권한 | 함수 |
|---|---|---|---|
| GET | `/api/inbox` | - | list_conversations |
| GET | `/api/inbox/{cid}` | - | get_conversation |
| PATCH | `/api/inbox/{cid}` | - | update_conversation |
| POST | `/api/inbox/{cid}/messages` | - | add_message |
| POST | `/api/inbox/{cid}/tasks` | - | create_task |

## integrations

| Method | Path | 권한 | 함수 |
|---|---|---|---|
| GET | `/api/integrations` | - | list_integrations |
| GET | `/api/integrations/{code}` | - | integration_detail |
| POST | `/api/integrations/{code}/sync` | - | manual_sync |
| PATCH | `/api/integrations/{code}` | - | update_integration |
| PUT | `/api/integrations/{code}/credentials` | - | set_credentials |
| POST | `/api/integrations/{code}/disconnect` | - | disconnect |
| POST | `/api/webhooks/{code}` | - | webhook |
| GET | `/api/imports/fields` | - | import_fields |
| GET | `/api/imports` | - | list_imports |
| POST | `/api/imports/upload` | - | upload |
| POST | `/api/imports/{jid}/validate` | - | validate |
| POST | `/api/imports/{jid}/commit` | - | commit |
| POST | `/api/imports/{jid}/rollback` | - | rollback |
| POST | `/api/imports/{jid}/cancel` | - | cancel |
| GET | `/api/imports/{jid}/errors.csv` | - | error_rows |
| GET | `/api/imports/{jid}/errors` | - | error_list |

## intelligence

| Method | Path | 권한 | 함수 |
|---|---|---|---|
| GET | `/api/analytics` | - | analytics |
| POST | `/api/ai/ask` | - | ask |
| GET | `/api/ai/suggestions` | - | suggestions |

## marketing

| Method | Path | 권한 | 함수 |
|---|---|---|---|
| GET | `/api/performances` | - | list_performances |
| GET | `/api/performances/{pid}` | - | get_performance |
| GET | `/api/social/overview` | - | social_overview |
| GET | `/api/social/posts` | - | social_posts |
| PATCH | `/api/social/posts/{pid}` | - | link_post |
| GET | `/api/campaigns` | - | list_campaigns |
| POST | `/api/campaigns` | - | create_campaign |
| POST | `/api/campaigns/{cid}/request-approval` | - | request_approval |
| POST | `/api/campaigns/{cid}/approve` | - | approve |
| POST | `/api/utm` | - | build_utm |
| GET | `/api/tasks` | - | list_tasks |
| POST | `/api/tasks` | - | create_task |
| PATCH | `/api/tasks/{tid}` | - | update_task |

## reservations

| Method | Path | 권한 | 함수 |
|---|---|---|---|
| GET | `/api/reservations` | - | list_reservations |
| GET | `/api/reservations/calendar` | - | calendar |
| GET | `/api/reservations/stats` | - | stats |
| GET | `/api/reservations/{rid}` | - | get_reservation |

## segments

| Method | Path | 권한 | 함수 |
|---|---|---|---|
| GET | `/api/segments/fields` | - | fields |
| GET | `/api/segments` | - | list_segments |
| POST | `/api/segments/preview` | - | preview |
| POST | `/api/segments` | - | create_segment |
| DELETE | `/api/segments/{sid}` | - | delete_segment |
