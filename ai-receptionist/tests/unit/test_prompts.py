"""
Tests for ai_receptionist.agent.prompts.build_system_prompt().

Covers:
- The returned prompt includes the configured business name
- The prompt contains expected section headers (Capabilities, Guidelines, etc.)
- Business contact details from settings appear in the prompt
- The prompt is a non-empty string
"""

from __future__ import annotations

import pytest

from ai_receptionist.agent.prompts import build_system_prompt


class TestBuildSystemPrompt:
    def test_returns_non_empty_string(self, mock_settings):
        prompt = build_system_prompt()
        assert isinstance(prompt, str)
        assert len(prompt) > 100

    def test_includes_business_name(self, mock_settings):
        prompt = build_system_prompt()
        assert mock_settings.business_name in prompt

    def test_includes_business_phone(self, mock_settings):
        prompt = build_system_prompt()
        assert mock_settings.business_phone in prompt

    def test_includes_business_address(self, mock_settings):
        prompt = build_system_prompt()
        assert mock_settings.business_address in prompt

    def test_includes_business_email(self, mock_settings):
        prompt = build_system_prompt()
        assert mock_settings.business_email in prompt

    def test_includes_business_website(self, mock_settings):
        prompt = build_system_prompt()
        assert mock_settings.business_website in prompt

    def test_includes_weekday_hours(self, mock_settings):
        prompt = build_system_prompt()
        assert mock_settings.business_hours_mon_fri in prompt

    def test_includes_saturday_hours(self, mock_settings):
        prompt = build_system_prompt()
        assert mock_settings.business_hours_sat in prompt

    def test_includes_sunday_hours(self, mock_settings):
        prompt = build_system_prompt()
        assert mock_settings.business_hours_sun in prompt

    def test_includes_timezone(self, mock_settings):
        prompt = build_system_prompt()
        assert mock_settings.business_timezone in prompt


class TestBuildSystemPromptKeywords:
    def test_contains_capabilities_section(self, mock_settings):
        prompt = build_system_prompt()
        assert "Capabilities" in prompt

    def test_contains_guidelines_section(self, mock_settings):
        prompt = build_system_prompt()
        assert "Guidelines" in prompt

    def test_contains_booking_capability(self, mock_settings):
        prompt = build_system_prompt()
        assert "appointment" in prompt.lower()

    def test_contains_warranty_capability(self, mock_settings):
        prompt = build_system_prompt()
        assert "warranty" in prompt.lower() or "Warranty" in prompt

    def test_contains_transfer_capability(self, mock_settings):
        prompt = build_system_prompt()
        assert "transfer" in prompt.lower() or "Transfer" in prompt

    def test_contains_rules_section(self, mock_settings):
        prompt = build_system_prompt()
        # The prompt has an "Important Rules" section
        assert "Rules" in prompt or "Important" in prompt

    def test_prompt_uses_business_name_in_intro(self, mock_settings):
        prompt = build_system_prompt()
        # The opening line should reference the business name
        first_line = prompt.strip().split("\n")[0]
        assert mock_settings.business_name in first_line

    def test_different_business_names_produce_different_prompts(self, monkeypatch):
        from ai_receptionist.config import Settings

        s1 = Settings(business_name="Acme Corp", _env_file=None)  # type: ignore[call-arg]
        s2 = Settings(business_name="XYZ Plumbing", _env_file=None)  # type: ignore[call-arg]

        monkeypatch.setattr("ai_receptionist.agent.prompts.get_settings", lambda: s1)
        prompt1 = build_system_prompt()

        monkeypatch.setattr("ai_receptionist.agent.prompts.get_settings", lambda: s2)
        prompt2 = build_system_prompt()

        assert "Acme Corp" in prompt1
        assert "XYZ Plumbing" in prompt2
        assert prompt1 != prompt2
