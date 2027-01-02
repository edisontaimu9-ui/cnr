from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql://cnr:cnr@localhost:5432/cnr"
    valkey_url: str = "redis://localhost:6379/0"
    # Names the FHIR code systems and extensions. Kept the same as the old API's.
    fhir_base_url: str = "https://api.chakudya.xyz"

    # The root key. Empty means no key is accepted, so protected routes refuse everyone.
    admin_api_key: str = ""
    docs_url: str = "https://edisontaimu9-ui.github.io/Chakudya-docs"

    # AuditEvents are always logged. Storing them needs infra/sql/fhir_audit_events.sql.
    fhir_audit_store: bool = True
    fhir_audit_include_patient: bool = False

    # Account email, sent through the Gmail API. All four are needed to sign people up.
    gmail_client_id: str = ""
    gmail_client_secret: str = ""
    gmail_refresh_token: str = ""
    gmail_sender: str = ""
    email_max_per_day: int = 100  # welcome and new-key emails
    # The daily and weekly summary. Nothing is sent while the address is empty.
    summary_email_to: str = ""
    summary_hour: int = 6  # Malawi time
    # Where emailed links point. Empty means the docs site's account page.
    admin_emails: str = ""  # who may use the admin pages, separated by commas
    account_url: str = ""
    # Where this API is reached, if not fhir_base_url. Used for sign-in redirects.
    public_url: str = ""
    # Social sign-in. A provider is off until both of its values are set.
    google_client_id: str = ""
    google_client_secret: str = ""
    facebook_client_id: str = ""
    facebook_client_secret: str = ""

    # AI: Cohere embeds and reranks, Groq writes, parses and reads photos.
    cohere_api_key: str = ""
    groq_api_key: str = ""
    groq_text_model: str = ""
    groq_vision_model: str = ""  # reads label photos; empty uses the one in foods/scan.py
    # Foods from outside. Each is optional; Open Food Facts needs no key.
    usda_fdc_api_key: str = ""
    fatsecret_consumer_key: str = ""
    fatsecret_consumer_secret: str = ""
    # Anonymised screening records. Groups smaller than the cell size are hidden (5 at least).
    surveillance_store: bool = True
    surveillance_min_cell: int = 10
    surveillance_report_to: str = ""  # empty uses summary_email_to
    # Monthly totals to DHIS2, straight or through OpenHIM. Off: this sends data out.
    dhis2_push: bool = False
    dhis2_mapping: str = ""
    dhis2_push_day: int = 2
    dhis2_push_hour: int = 8
    dhis2_url: str = ""
    dhis2_token: str = ""
    dhis2_username: str = ""
    dhis2_password: str = ""
    openhim_url: str = ""
    openhim_username: str = ""
    openhim_password: str = ""
    # Growth measurements into OpenMRS, for a user there with few rights.
    openmrs_url: str = ""
    openmrs_username: str = ""
    openmrs_password: str = ""
    openmrs_concept_map: str = ""
    # Uploaded documents. The API and the worker share this folder.
    rag_files_dir: str = "/data/rag"
    # For /rag/webhook, which is off while this is empty.
    ingest_webhook_secret: str = ""

    # The ML laboratory. Off until the address and key are set; the webhook needs 32+ characters.
    ml_lab_url: str = ""
    ml_lab_key: str = ""
    ml_lab_webhook_secret: str = ""

    # Contributions. Off until the secret key and ACCOUNT_URL are set.
    paychangu_secret_key: str = ""
    paychangu_webhook_secret: str = ""

    # Failed and slow requests, and calls per route, for the admin monitor. Needs
    # infra/sql/monitoring.sql.
    request_log_store: bool = True
    request_log_slow_ms: int = 1500
    # Where the worker finds the API, and how many bad checks in a row make an alert.
    api_url: str = "http://api:8000"
    alert_confirm_checks: int = 2

    # Security alerts by Telegram: a bot token and chat id, or a sendMessage URL. Off if empty.
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    alert_webhook_url: str = ""
    telegram_max_per_hour: int = 30
    security_auth_fail_threshold: int = 10
    security_rate_limit_threshold: int = 20
    security_window_min: int = 10


settings = Settings()
