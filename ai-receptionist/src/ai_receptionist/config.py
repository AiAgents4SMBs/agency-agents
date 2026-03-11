"""Configuration management using Pydantic Settings."""

from __future__ import annotations

from enum import Enum
from pathlib import Path
from typing import Optional

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class CalendarProvider(str, Enum):
    NONE = "none"
    CALENDLY = "calendly"
    GOOGLE_CALENDAR = "google_calendar"
    SQUARE = "square"


class LogLevel(str, Enum):
    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── Business ─────────────────────────────────────────────────────────────
    business_name: str = Field("My Business", description="Your business name")
    business_phone: str = Field("", description="Your business phone number")
    business_hours_mon_fri: str = Field("9:00 AM - 5:00 PM")
    business_hours_sat: str = Field("Closed")
    business_hours_sun: str = Field("Closed")
    business_timezone: str = Field("America/New_York")
    business_address: str = Field("")
    business_email: str = Field("")
    business_website: str = Field("")

    # Human operator for call transfers
    operator_phone: str = Field("", description="Phone number to transfer calls to")
    operator_extension: str = Field("", description="Extension if any")

    # ── Twilio ────────────────────────────────────────────────────────────────
    twilio_account_sid: str = Field("", description="Twilio Account SID")
    twilio_auth_token: str = Field("", description="Twilio Auth Token")
    twilio_phone_number: str = Field("", description="Your Twilio phone number")

    # ── Deepgram ──────────────────────────────────────────────────────────────
    deepgram_api_key: str = Field("", description="Deepgram API key")
    deepgram_model: str = Field("nova-2")
    deepgram_language: str = Field("en-US")

    # ── ElevenLabs ────────────────────────────────────────────────────────────
    elevenlabs_api_key: str = Field("", description="ElevenLabs API key")
    elevenlabs_voice_id: str = Field(
        "21m00Tcm4TlvDq8ikWAM",
        description="ElevenLabs voice ID",
    )
    elevenlabs_model: str = Field("eleven_turbo_v2_5")

    # ── Anthropic ─────────────────────────────────────────────────────────────
    anthropic_api_key: str = Field("", description="Anthropic API key")
    anthropic_model: str = Field("claude-sonnet-4-6")

    # ── Database ──────────────────────────────────────────────────────────────
    database_url: str = Field("sqlite+aiosqlite:///./receptionist.db")

    # ── Server ────────────────────────────────────────────────────────────────
    host: str = Field("0.0.0.0")
    port: int = Field(8000)
    public_url: str = Field("", description="Public URL for Twilio callbacks (ngrok in dev)")

    # ── Calendar ──────────────────────────────────────────────────────────────
    calendar_provider: CalendarProvider = Field(CalendarProvider.NONE)

    # Calendly
    calendly_access_token: str = Field("")
    calendly_user_uri: str = Field("")
    calendly_event_type_uri: str = Field("")

    # Google Calendar
    google_calendar_id: str = Field("primary")
    google_service_account_file: str = Field("")
    google_client_id: str = Field("")
    google_client_secret: str = Field("")
    google_redirect_uri: str = Field("http://localhost:8000/auth/google/callback")

    # Square
    square_access_token: str = Field("")
    square_environment: str = Field("sandbox")
    square_location_id: str = Field("")
    square_service_id: str = Field("")

    # ── Features ──────────────────────────────────────────────────────────────
    enable_sms_confirmations: bool = Field(True)
    enable_call_recording: bool = Field(False)
    max_call_duration_seconds: int = Field(300)
    silence_timeout_seconds: int = Field(5)
    log_level: LogLevel = Field(LogLevel.INFO)

    @field_validator("public_url")
    @classmethod
    def strip_trailing_slash(cls, v: str) -> str:
        return v.rstrip("/")

    @property
    def webhook_base_url(self) -> str:
        return self.public_url or f"http://{self.host}:{self.port}"

    @property
    def incoming_call_url(self) -> str:
        return f"{self.webhook_base_url}/incoming-call"

    @property
    def websocket_url(self) -> str:
        base = self.webhook_base_url.replace("https://", "wss://").replace("http://", "ws://")
        return f"{base}/ws/call"

    def is_configured(self) -> dict[str, bool]:
        """Return a dict of which integrations are configured."""
        return {
            "twilio": bool(self.twilio_account_sid and self.twilio_auth_token),
            "deepgram": bool(self.deepgram_api_key),
            "elevenlabs": bool(self.elevenlabs_api_key),
            "anthropic": bool(self.anthropic_api_key),
            "database": bool(self.database_url),
            "sms": bool(self.twilio_account_sid and self.enable_sms_confirmations),
            "calendar": self.calendar_provider != CalendarProvider.NONE,
            "transfer": bool(self.operator_phone),
        }


# Singleton
_settings: Optional[Settings] = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings


def reload_settings() -> Settings:
    global _settings
    _settings = Settings()
    return _settings
