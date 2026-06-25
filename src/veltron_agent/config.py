from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # OpenAI — gpt-4o-mini em todos os componentes (configurável por componente)
    openai_api_key: str
    openai_model_updater: str = "gpt-4o-mini"
    openai_model_vera: str = "gpt-4o-mini"  # responder (persona sem nome exposto)
    openai_model_editor: str = "gpt-4o-mini"  # editor de estilo (polimento humano)
    openai_model_modelo_expert: str = "gpt-4o-mini"  # especialista de inventário
    openai_model_whisper: str = "whisper-1"

    # GHL (Private Integration Token, single-tenant)
    ghl_pit_token: str
    ghl_location_id: str
    ghl_base_url: str = "https://services.leadconnectorhq.com"
    ghl_api_version: str = "2021-07-28"

    # GHL — Custom Values (inventário de modelos + FAQ)
    ghl_stock_custom_value_id: str
    ghl_faq_custom_value_id: str

    # GHL — Workflows / Tags
    ghl_handoff_workflow_id: str
    ghl_tag_agent_gate: str = "agente-ia"

    # Server
    webhook_secret: str
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    app_timezone: str = "America/Sao_Paulo"

    # Postgres
    database_url: str = (
        "postgresql+asyncpg://veltron:veltron@localhost:5433/veltron_agent"
    )

    # Cache TTL
    faq_cache_ttl_seconds: int = 300
    stock_cache_ttl_seconds: int = 300

    # Câmbio p/ custo de eventos (USD→BRL). Configurável por env.
    usd_to_brl: float = 5.40

    # Limits
    conversation_history_limit: int = 100
    responder_max_bubbles: int = 3
    responder_sleep_min: float = 0.6
    responder_sleep_max: float = 1.2
    human_request_threshold: int = 2
    ai_identity_admit_at: int = 2

    # Logging
    log_level: str = "INFO"
    log_format: str = "json"

    # Metrics
    metrics_enabled: bool = True
    metrics_port: int = 9090

    # Telemetria
    client: str = "veltron"
    agent_name: str = "vera-veltron"
    telemetry_events_enabled: bool = True


settings = Settings()
