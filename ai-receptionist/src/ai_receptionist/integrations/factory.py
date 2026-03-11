"""Factory for creating the configured calendar integration."""

from __future__ import annotations

import logging
from typing import Optional

from ai_receptionist.config import CalendarProvider, get_settings
from ai_receptionist.integrations.base import CalendarIntegration

logger = logging.getLogger(__name__)


def get_calendar_integration() -> Optional[CalendarIntegration]:
    """
    Return the configured calendar integration, or None if not configured.

    The provider is selected via CALENDAR_PROVIDER env var.
    """
    settings = get_settings()
    provider = settings.calendar_provider

    if provider == CalendarProvider.CALENDLY:
        from ai_receptionist.integrations.calendly import CalendlyIntegration
        logger.info("Using Calendly calendar integration")
        return CalendlyIntegration()

    elif provider == CalendarProvider.GOOGLE_CALENDAR:
        from ai_receptionist.integrations.google_calendar import GoogleCalendarIntegration
        logger.info("Using Google Calendar integration")
        return GoogleCalendarIntegration()

    elif provider == CalendarProvider.SQUARE:
        from ai_receptionist.integrations.square import SquareIntegration
        logger.info("Using Square Appointments integration")
        return SquareIntegration()

    elif provider == CalendarProvider.NONE:
        logger.warning(
            "No calendar integration configured. "
            "Appointments will be tracked in local DB only. "
            "Set CALENDAR_PROVIDER to 'calendly', 'google_calendar', or 'square'."
        )
        return None

    logger.error("Unknown calendar provider: %s", provider)
    return None
