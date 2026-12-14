from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """환경변수 기반 설정. 실제 값은 .env 에 두고 Git 에는 .env.example 만 커밋한다."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "RODE CRM"
    environment: str = "demo"  # demo | production | test
    demo_mode: bool = True

    database_url: str = "postgresql+psycopg://rode:rode@localhost:5432/rode_crm_demo"

    secret_key: str = "change-me-in-production-please-32b"
    # Fernet key (urlsafe base64 32 bytes). 비워두면 secret_key 에서 파생한다.
    credentials_encryption_key: str = ""
    access_token_minutes: int = 60 * 8

    cors_origins: str = "http://localhost:5173,http://localhost:8080"

    scheduler_enabled: bool = True
    scheduler_tick_seconds: int = 60

    # 외부 연동 인증정보 (없으면 해당 Connector 는 미연동/데모로 동작)
    homepage_api_base_url: str = ""
    homepage_api_token: str = ""
    instagram_access_token: str = ""
    instagram_business_account_id: str = ""
    kakao_channel_api_key: str = ""
    youtube_api_key: str = ""
    email_imap_host: str = ""
    ga4_property_id: str = ""

    # AI (LLM) — 기본은 규칙 기반 분석만 사용
    llm_provider: str = "none"  # none | gemini | openai
    llm_api_key: str = ""
    llm_model: str = "gpt-4.1-mini"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.8-flash"
    gemini_max_output_tokens: int = 8192
    llm_allow_customer_data: bool = False

    # 시드 데이터 규모
    demo_customers: int = 3000
    demo_reservations: int = 10000
    demo_performances: int = 300
    demo_conversations: int = 2000
    demo_social_posts: int = 500
    demo_campaigns: int = 30
    demo_seed: int = 20261213


@lru_cache
def get_settings() -> Settings:
    return Settings()
