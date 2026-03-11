"""
Tests for ai_receptionist.config.

Covers:
- Settings loading from environment variables
- webhook_base_url and incoming_call_url computed properties
- is_configured() returns correct booleans per integration
- CalendarProvider enum values are correct
- strip_trailing_slash validator on public_url
"""

from __future__ import annotations

import pytest

from ai_receptionist.config import CalendarProvider, LogLevel, Settings, get_settings, reload_settings


class TestCalendarProviderEnum:
    def test_none_value(self):
        assert CalendarProvider.NONE == "none"

    def test_calendly_value(self):
        assert CalendarProvider.CALENDLY == "calendly"

    def test_google_calendar_value(self):
        assert CalendarProvider.GOOGLE_CALENDAR == "google_calendar"

    def test_square_value(self):
        assert CalendarProvider.SQUARE == "square"

    def test_all_four_providers_exist(self):
        assert len(CalendarProvider) == 4

    def test_is_string_enum(self):
        """CalendarProvider values should be string values."""
        assert CalendarProvider.CALENDLY.value == "calendly"


class TestLogLevelEnum:
    def test_values_exist(self):
        for level in ("DEBUG", "INFO", "WARNING", "ERROR"):
            assert LogLevel(level) is not None


class TestSettingsDefaults:
    def test_default_business_name(self):
        s = Settings(
            _env_file=None,  # type: ignore[call-arg]
        )
        assert s.business_name == "My Business"

    def test_default_calendar_provider_is_none(self):
        s = Settings(_env_file=None)  # type: ignore[call-arg]
        assert s.calendar_provider == CalendarProvider.NONE

    def test_default_database_url(self):
        s = Settings(_env_file=None)  # type: ignore[call-arg]
        assert "sqlite" in s.database_url


class TestSettingsFromEnv:
    def test_loads_business_name_from_env(self, monkeypatch):
        monkeypatch.setenv("BUSINESS_NAME", "Acme Plumbing Co.")
        s = Settings(_env_file=None)  # type: ignore[call-arg]
        assert s.business_name == "Acme Plumbing Co."

    def test_loads_anthropic_key_from_env(self, monkeypatch):
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-12345")
        s = Settings(_env_file=None)  # type: ignore[call-arg]
        assert s.anthropic_api_key == "sk-ant-test-12345"

    def test_loads_calendar_provider_from_env(self, monkeypatch):
        monkeypatch.setenv("CALENDAR_PROVIDER", "calendly")
        s = Settings(_env_file=None)  # type: ignore[call-arg]
        assert s.calendar_provider == CalendarProvider.CALENDLY

    def test_loads_port_as_int(self, monkeypatch):
        monkeypatch.setenv("PORT", "9000")
        s = Settings(_env_file=None)  # type: ignore[call-arg]
        assert s.port == 9000

    def test_case_insensitive_env(self, monkeypatch):
        monkeypatch.setenv("business_name", "lowercase env")
        s = Settings(_env_file=None)  # type: ignore[call-arg]
        assert s.business_name == "lowercase env"


class TestStripTrailingSlash:
    def test_trailing_slash_stripped(self):
        s = Settings(public_url="https://example.ngrok.io/", _env_file=None)  # type: ignore[call-arg]
        assert s.public_url == "https://example.ngrok.io"

    def test_multiple_trailing_slashes_stripped(self):
        s = Settings(public_url="https://example.ngrok.io///", _env_file=None)  # type: ignore[call-arg]
        assert s.public_url == "https://example.ngrok.io"

    def test_no_trailing_slash_unchanged(self):
        s = Settings(public_url="https://example.ngrok.io", _env_file=None)  # type: ignore[call-arg]
        assert s.public_url == "https://example.ngrok.io"

    def test_empty_public_url_unchanged(self):
        s = Settings(public_url="", _env_file=None)  # type: ignore[call-arg]
        assert s.public_url == ""


class TestWebhookProperties:
    def test_webhook_base_url_uses_public_url_when_set(self):
        s = Settings(public_url="https://my.ngrok.io", _env_file=None)  # type: ignore[call-arg]
        assert s.webhook_base_url == "https://my.ngrok.io"

    def test_webhook_base_url_falls_back_to_host_port(self):
        s = Settings(public_url="", host="0.0.0.0", port=8000, _env_file=None)  # type: ignore[call-arg]
        assert s.webhook_base_url == "http://0.0.0.0:8000"

    def test_incoming_call_url_appends_path(self):
        s = Settings(public_url="https://my.ngrok.io", _env_file=None)  # type: ignore[call-arg]
        assert s.incoming_call_url == "https://my.ngrok.io/incoming-call"

    def test_incoming_call_url_with_fallback_base(self):
        s = Settings(public_url="", host="127.0.0.1", port=8080, _env_file=None)  # type: ignore[call-arg]
        assert s.incoming_call_url == "http://127.0.0.1:8080/incoming-call"

    def test_websocket_url_uses_wss_for_https(self):
        s = Settings(public_url="https://my.ngrok.io", _env_file=None)  # type: ignore[call-arg]
        assert s.websocket_url.startswith("wss://")

    def test_websocket_url_uses_ws_for_http(self):
        s = Settings(public_url="http://localhost:8000", _env_file=None)  # type: ignore[call-arg]
        assert s.websocket_url.startswith("ws://")


class TestIsConfigured:
    def test_all_empty_returns_mostly_false(self):
        s = Settings(_env_file=None)  # type: ignore[call-arg]
        result = s.is_configured()
        assert result["twilio"] is False
        assert result["deepgram"] is False
        assert result["elevenlabs"] is False
        assert result["anthropic"] is False
        assert result["calendar"] is False
        assert result["transfer"] is False

    def test_database_always_true_with_default_url(self):
        s = Settings(_env_file=None)  # type: ignore[call-arg]
        assert s.is_configured()["database"] is True

    def test_twilio_requires_both_sid_and_token(self):
        s = Settings(
            twilio_account_sid="ACtest",
            twilio_auth_token="",
            _env_file=None,  # type: ignore[call-arg]
        )
        assert s.is_configured()["twilio"] is False

        s2 = Settings(
            twilio_account_sid="ACtest",
            twilio_auth_token="token123",
            _env_file=None,  # type: ignore[call-arg]
        )
        assert s2.is_configured()["twilio"] is True

    def test_deepgram_configured_when_key_set(self):
        s = Settings(deepgram_api_key="dg_key", _env_file=None)  # type: ignore[call-arg]
        assert s.is_configured()["deepgram"] is True

    def test_anthropic_configured_when_key_set(self):
        s = Settings(anthropic_api_key="sk-ant-key", _env_file=None)  # type: ignore[call-arg]
        assert s.is_configured()["anthropic"] is True

    def test_calendar_true_when_provider_is_not_none(self):
        s = Settings(calendar_provider=CalendarProvider.CALENDLY, _env_file=None)  # type: ignore[call-arg]
        assert s.is_configured()["calendar"] is True

    def test_transfer_true_when_operator_phone_set(self):
        s = Settings(operator_phone="+15551234567", _env_file=None)  # type: ignore[call-arg]
        assert s.is_configured()["transfer"] is True

    def test_sms_requires_twilio_and_sms_enabled(self):
        s = Settings(
            twilio_account_sid="ACtest",
            twilio_auth_token="token",
            enable_sms_confirmations=True,
            _env_file=None,  # type: ignore[call-arg]
        )
        assert s.is_configured()["sms"] is True

    def test_sms_false_when_disabled(self):
        s = Settings(
            twilio_account_sid="ACtest",
            twilio_auth_token="token",
            enable_sms_confirmations=False,
            _env_file=None,  # type: ignore[call-arg]
        )
        assert s.is_configured()["sms"] is False

    def test_returns_dict_with_expected_keys(self):
        s = Settings(_env_file=None)  # type: ignore[call-arg]
        keys = set(s.is_configured().keys())
        assert keys == {"twilio", "deepgram", "elevenlabs", "anthropic", "database", "sms", "calendar", "transfer"}


class TestGetSettings:
    def test_get_settings_returns_settings_instance(self, monkeypatch):
        # Clear singleton before testing
        monkeypatch.setattr("ai_receptionist.config._settings", None)
        monkeypatch.setenv("BUSINESS_NAME", "Singleton Test")
        s = get_settings()
        assert isinstance(s, Settings)

    def test_reload_settings_creates_fresh_instance(self, monkeypatch):
        monkeypatch.setattr("ai_receptionist.config._settings", None)
        monkeypatch.setenv("BUSINESS_NAME", "Before Reload")
        s1 = get_settings()
        monkeypatch.setenv("BUSINESS_NAME", "After Reload")
        s2 = reload_settings()
        # After reload the singleton is a new object
        assert s2 is not s1
