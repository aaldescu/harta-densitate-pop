from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

_ROOT = Path(__file__).resolve().parents[2]
_ROOT_ENV = _ROOT / ".env"


class Settings(BaseSettings):
    # Fișiere (arhitectură fără server DB).
    duckdb_path: str = str(_ROOT / "data" / "harta.duckdb")
    pmtiles_path: str = str(_ROOT / "data" / "tiles.pmtiles")

    # Valhalla (rutare/izocrone) — self-host, vezi docker-compose.
    valhalla_url: str = "http://localhost:8002"

    # Geocoder pentru căutarea pe stradă (în producție: Photon self-host).
    geocoder_url: str = "https://nominatim.openstreetmap.org"
    geocoder_countrycodes: str = "ro"
    geocoder_user_agent: str = "harta-densitate-pop/0.1"

    model_config = SettingsConfigDict(env_file=str(_ROOT_ENV), extra="ignore")


settings = Settings()
