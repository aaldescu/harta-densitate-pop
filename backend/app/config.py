from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# .env din rădăcina proiectului (backend/app/config.py → parents[2]).
_ROOT_ENV = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    database_url: str = ""
    # Geocoder pentru căutarea pe stradă. În producție: Photon self-host.
    geocoder_url: str = "https://nominatim.openstreetmap.org"
    # Limităm căutarea pe stradă la România.
    geocoder_countrycodes: str = "ro"
    # User-Agent obligatoriu pentru Nominatim public.
    geocoder_user_agent: str = "harta-densitate-pop/0.1"

    class Config:
        env_file = ".env"


settings = Settings()
