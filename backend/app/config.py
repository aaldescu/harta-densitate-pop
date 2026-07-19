from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql://harta:harta_dev@localhost:5432/harta"
    # Geocoder pentru căutarea pe stradă. În producție: Photon self-host.
    geocoder_url: str = "https://nominatim.openstreetmap.org"
    # Limităm căutarea pe stradă la România.
    geocoder_countrycodes: str = "ro"
    # User-Agent obligatoriu pentru Nominatim public.
    geocoder_user_agent: str = "harta-densitate-pop/0.1"

    class Config:
        env_file = ".env"


settings = Settings()
