from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql://cnr:cnr@localhost:5432/cnr"
    valkey_url: str = "redis://localhost:6379/0"
    # Names the FHIR code systems and extensions. Kept the same as the old API's.
    fhir_base_url: str = "https://api.chakudya.xyz"


settings = Settings()
