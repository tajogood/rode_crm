# 데이터 모델 (ERD)

원본: `backend/app/models.py`, 마이그레이션: `backend/alembic/versions/0001_initial_schema.py`. 금액은 `NUMERIC(14,0)`, 시각은 `TIMESTAMPTZ`(UTC).

## 핵심 관계

```mermaid
erDiagram
  campaigns ||--o{ social_posts : "campaign_id"
  campaigns ||--o{ tracking_links : "campaign_id"
  conversations ||--o{ messages : "conversation_id"
  conversations ||--o{ tasks : "conversation_id"
  customer_segments ||--o{ campaigns : "segment_id"
  customer_segments ||--o{ segment_members : "segment_id"
  customers ||--o{ conversations : "customer_id"
  customers ||--o{ customer_activities : "customer_id"
  customers ||--o{ customer_consents : "customer_id"
  customers ||--o{ customer_external_ids : "customer_id"
  customers ||--o{ customer_merge_history : "merged_customer_id"
  customers ||--o{ customer_merge_history : "primary_customer_id"
  customers ||--o{ customer_notes : "customer_id"
  customers ||--o{ customer_relationships : "customer_id"
  customers ||--o{ customer_relationships : "related_customer_id"
  customers ||--o{ customer_tags : "customer_id"
  customers ||--o{ customers : "merged_into_id"
  customers ||--o{ payments : "customer_id"
  customers ||--o{ performances : "rental_customer_id"
  customers ||--o{ reservations : "customer_id"
  customers ||--o{ segment_members : "customer_id"
  customers ||--o{ tasks : "customer_id"
  facilities ||--o{ facility_closures : "facility_id"
  facilities ||--o{ performances : "facility_id"
  facilities ||--o{ reservations : "facility_id"
  import_jobs ||--o{ contracts : "import_job_id"
  import_jobs ||--o{ conversations : "import_job_id"
  import_jobs ||--o{ customers : "import_job_id"
  import_jobs ||--o{ external_record_mappings : "import_job_id"
  import_jobs ||--o{ import_errors : "job_id"
  import_jobs ||--o{ payments : "import_job_id"
  import_jobs ||--o{ performances : "import_job_id"
  import_jobs ||--o{ refunds : "import_job_id"
  import_jobs ||--o{ reservations : "import_job_id"
  import_jobs ||--o{ social_posts : "import_job_id"
  integrations ||--o{ integration_credentials : "integration_id"
  integrations ||--o{ quarantined_records : "integration_id"
  integrations ||--o{ sync_checkpoints : "integration_id"
  integrations ||--o{ sync_jobs : "integration_id"
  payments ||--o{ refunds : "payment_id"
  performances ||--o{ campaigns : "performance_id"
  performances ||--o{ conversations : "performance_id"
  performances ||--o{ social_posts : "performance_id"
  performances ||--o{ tasks : "performance_id"
  reservations ||--o{ contracts : "reservation_id"
  reservations ||--o{ conversations : "reservation_id"
  reservations ||--o{ payments : "reservation_id"
  reservations ||--o{ reservation_status_history : "reservation_id"
  roles ||--o{ users : "role_code"
  services ||--o{ reservations : "service_id"
  social_accounts ||--o{ social_daily_metrics : "account_id"
  social_accounts ||--o{ social_posts : "account_id"
  sync_jobs ||--o{ quarantined_records : "job_id"
  sync_jobs ||--o{ sync_logs : "job_id"
  tags ||--o{ customer_tags : "tag_id"
```

## 조직·사용자·권한

- **organizations** — `id`, `name`, `slug`, `created_at`, `updated_at`
- **roles** — `code`, `name`, `permissions`
- **users** — `id`, `organization_id`, `email`, `name`, `password_hash`, `role_code`, `is_active`, `mfa_enabled`, `last_login_at`, `created_at`, `updated_at`
- **audit_logs** — `id`, `user_id`, `action`, `entity`, `entity_id`, `detail`, `ip`, `created_at`
- **notifications** — `id`, `user_id`, `kind`, `title`, `body`, `link`, `created_at`, `read_at`

## 시설·서비스

- **facilities** — `id`, `code`, `name`, `category`, `capacity`, `hourly_rate`, `open_hour`, `close_hour`, `is_active`, `sort_order`, `booking_url`, `created_at`, `updated_at`
- **facility_closures** — `id`, `facility_id`, `start_at`, `end_at`, `reason`
- **services** — `id`, `code`, `name`, `category`, `is_active`
- **lookup_values** — `id`, `group`, `code`, `label`, `sort_order`, `is_active`

## 고객

- **customers** — `id`, `crm_no`, `name`, `kind`, `types`, `phone`, `phone_normalized`, `email`, `email_normalized`, `country`, `region`, `organization_name`, `major`, `instrument`, `job`, `first_channel`, `first_visit_at`, `last_visit_at`, `owner_user_id`, `grade`, `interests`, `marketing_consent`, `source_system`, `status`, `merged_into_id`, `deleted_at`, `import_job_id`, `total_amount`, `reservation_count`, `created_at`, `updated_at`
- **customer_external_ids** — `id`, `customer_id`, `source`, `account`, `external_id`, `verified`, `linked_at`
- **customer_relationships** — `id`, `customer_id`, `related_customer_id`, `relation`
- **customer_consents** — `id`, `customer_id`, `channel`, `granted`, `granted_at`, `revoked_at`, `source`
- **customer_activities** — `id`, `customer_id`, `occurred_at`, `kind`, `title`, `detail`, `source_system`, `source_record_id`
- **customer_notes** — `id`, `customer_id`, `user_id`, `body`, `created_at`
- **customer_merge_history** — `id`, `primary_customer_id`, `merged_customer_id`, `mode`, `reason`, `snapshot`, `merged_by`, `merged_at`, `undone_at`
- **tags** — `id`, `name`, `color`
- **customer_tags** — `customer_id`, `tag_id`
- **customer_segments** — `id`, `name`, `description`, `kind`, `rules`, `created_by`, `created_at`, `updated_at`
- **segment_members** — `segment_id`, `customer_id`

## 예약·결제

- **reservations** — `id`, `customer_id`, `facility_id`, `service_id`, `reservation_type`, `status`, `channel`, `requested_at`, `start_at`, `end_at`, `amount`, `request_note`, `cancelled_at`, `source`, `source_account`, `external_id`, `source_url`, `source_updated_at`, `collected_at`, `import_job_id`
- **reservation_status_history** — `id`, `reservation_id`, `status`, `changed_at`
- **contracts** — `id`, `reservation_id`, `contract_amount`, `signed_at`, `source`, `source_account`, `external_id`, `source_url`, `source_updated_at`, `collected_at`, `import_job_id`
- **payments** — `id`, `reservation_id`, `customer_id`, `amount`, `paid_at`, `method`, `status`, `source`, `source_account`, `external_id`, `source_url`, `source_updated_at`, `collected_at`, `import_job_id`
- **refunds** — `id`, `payment_id`, `amount`, `refunded_at`, `reason`, `source`, `source_account`, `external_id`, `source_url`, `source_updated_at`, `collected_at`, `import_job_id`

## 공연·상담

- **performances** — `id`, `title`, `starts_at`, `perf_type`, `genre`, `facility_id`, `artists`, `organizer`, `rental_customer_id`, `detail_url`, `ticket_url`, `poster_theme`, `tickets_sold`, `seats`, `source`, `source_account`, `external_id`, `source_url`, `source_updated_at`, `collected_at`, `import_job_id`
- **conversations** — `id`, `channel`, `status`, `priority`, `category`, `subject`, `customer_id`, `external_profile`, `reservation_id`, `performance_id`, `assignee_id`, `due_at`, `last_message_at`, `created_at`, `closed_at`, `source`, `source_account`, `external_id`, `source_url`, `source_updated_at`, `collected_at`, `import_job_id`
- **messages** — `id`, `conversation_id`, `direction`, `sender`, `body`, `sent_at`
- **tasks** — `id`, `title`, `status`, `priority`, `due_at`, `assignee_id`, `customer_id`, `conversation_id`, `performance_id`, `completed_at`, `created_at`, `updated_at`

## SNS·마케팅

- **social_accounts** — `id`, `platform`, `handle`, `display_name`, `url`, `integration_code`
- **social_posts** — `id`, `account_id`, `post_type`, `title`, `posted_at`, `thumbnail_theme`, `performance_id`, `campaign_id`, `content_tags`, `views`, `reach`, `likes`, `comments`, `saves`, `shares`, `source`, `source_account`, `external_id`, `source_url`, `source_updated_at`, `collected_at`, `import_job_id`
- **social_daily_metrics** — `id`, `account_id`, `date`, `followers`, `reach`, `views`, `profile_visits`, `website_clicks`
- **campaigns** — `id`, `name`, `objective`, `channel`, `segment_id`, `performance_id`, `status`, `message`, `scheduled_at`, `audience_count`, `sent_count`, `click_count`, `inquiry_count`, `reservation_count`, `attributed_revenue`, `utm_campaign`, `approved_by`, `created_at`, `updated_at`
- **tracking_links** — `id`, `campaign_id`, `target_url`, `utm_source`, `utm_medium`, `utm_campaign`, `utm_content`, `full_url`, `created_at`

## 연동·수집

- **integrations** — `id`, `code`, `name`, `category`, `method`, `status`, `auth_status`, `capabilities`, `sync_interval_minutes`, `auto_sync`, `last_synced_at`, `last_success_at`, `next_sync_at`, `record_count`, `error_count`, `notes`, `readiness`, `created_at`, `updated_at`
- **integration_credentials** — `id`, `integration_id`, `encrypted_payload`, `expires_at`, `updated_at`
- **sync_jobs** — `id`, `integration_id`, `trigger`, `status`, `started_at`, `finished_at`, `fetched`, `created`, `updated`, `skipped`, `errors`, `message`
- **sync_logs** — `id`, `job_id`, `level`, `message`, `created_at`
- **sync_checkpoints** — `integration_id`, `resource`, `cursor`, `updated_at`
- **quarantined_records** — `id`, `integration_id`, `job_id`, `resource`, `payload`, `error`, `created_at`
- **field_mappings** — `id`, `name`, `data_type`, `source_system`, `mapping`, `created_at`, `updated_at`
- **import_jobs** — `id`, `filename`, `file_hash`, `data_type`, `sheet`, `status`, `total_rows`, `success_rows`, `error_rows`, `duplicate_rows`, `mapping`, `rows`, `headers`, `created_by`, `created_at`, `committed_at`, `rolled_back_at`
- **import_errors** — `id`, `job_id`, `row_no`, `raw`, `error`
- **external_record_mappings** — `id`, `source`, `account`, `resource`, `external_id`, `entity_id`, `payload_hash`, `import_job_id`, `first_seen_at`, `last_seen_at`

