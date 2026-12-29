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


settings = Settings()
