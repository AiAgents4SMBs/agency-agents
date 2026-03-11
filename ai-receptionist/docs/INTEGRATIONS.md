# Calendar Integrations Guide

Detailed setup for each supported calendar provider.

---

## Overview

Set `CALENDAR_PROVIDER` to one of: `none`, `calendly`, `google_calendar`, `square`

When `none`, appointments are tracked in the local SQLite database. The AI can still book, cancel, and reschedule — it just won't sync with an external calendar.

---

## Calendly

Calendly is the easiest integration for most small businesses. It handles all scheduling complexity (buffer times, availability rules, rescheduling links).

### Setup

**Step 1: Get a Personal Access Token**

1. Log in to [calendly.com](https://calendly.com)
2. Go to **Integrations & Apps** → **API & Webhooks**
3. Click **Generate New Token**
4. Give it a name (e.g., "AI Receptionist")
5. Copy the token

**Step 2: Get your User URI**

```bash
curl -H "Authorization: Bearer YOUR_TOKEN" \
     https://api.calendly.com/users/me
```

Note the `uri` field (e.g., `https://api.calendly.com/users/ABCDEFGH`).

**Step 3: Get your Event Type URI**

```bash
curl -H "Authorization: Bearer YOUR_TOKEN" \
     "https://api.calendly.com/event_types?user=https://api.calendly.com/users/ABCDEFGH"
```

Note the `uri` of the event type you want to use for appointments.

**Step 4: Configure**

```bash
ai-receptionist config set CALENDAR_PROVIDER calendly
ai-receptionist config set CALENDLY_ACCESS_TOKEN your_personal_access_token
ai-receptionist config set CALENDLY_USER_URI https://api.calendly.com/users/YOUR_UUID
ai-receptionist config set CALENDLY_EVENT_TYPE_URI https://api.calendly.com/event_types/YOUR_UUID
```

### Limitations

- Calendly's v2 API has limited direct booking support. For full booking capabilities, you may need OAuth 2.0 access (requires Calendly approval for some endpoints).
- Cancellations work fully via API.
- Available slots are fetched directly from event type settings.

---

## Google Calendar

Best for businesses already using Google Workspace. Supports full booking, cancellation, and rescheduling.

### Option A: Service Account (Recommended for Servers)

Service accounts work server-to-server without user OAuth flows. Best for production.

**Step 1: Create a Google Cloud Project**

1. Go to [console.cloud.google.com](https://console.cloud.google.com)
2. Create a new project (or use an existing one)
3. Enable the **Google Calendar API**:
   - APIs & Services → Enable APIs
   - Search "Google Calendar API" → Enable

**Step 2: Create a Service Account**

1. Go to **IAM & Admin** → **Service Accounts**
2. Click **Create Service Account**
3. Give it a name (e.g., "ai-receptionist")
4. Click **Create and Continue**
5. Skip role assignment (we'll handle via calendar sharing)
6. Click **Done**
7. Click the service account → **Keys** tab → **Add Key** → **JSON**
8. Download the JSON file and save as `google-service-account.json`

**Step 3: Share Your Calendar with the Service Account**

1. Open [Google Calendar](https://calendar.google.com)
2. Click the three dots next to your calendar → **Settings and sharing**
3. Under **Share with specific people**, click **Add people**
4. Enter the service account email (from the JSON file, `client_email` field)
5. Set permission to **Make changes to events**
6. Save

**Step 4: Configure**

```bash
ai-receptionist config set CALENDAR_PROVIDER google_calendar
ai-receptionist config set GOOGLE_SERVICE_ACCOUNT_FILE ./google-service-account.json
ai-receptionist config set GOOGLE_CALENDAR_ID primary
# Or use a specific calendar ID (from Calendar settings → Integrate calendar)
```

### Option B: OAuth 2.0 (For User-Delegated Access)

**Step 1: Create OAuth Credentials**

1. Go to **APIs & Services** → **Credentials**
2. Click **Create Credentials** → **OAuth client ID**
3. Application type: **Web application**
4. Add redirect URI: `http://localhost:8000/auth/google/callback`
5. Download the credentials JSON

**Step 2: Configure**

```bash
ai-receptionist config set CALENDAR_PROVIDER google_calendar
ai-receptionist config set GOOGLE_CLIENT_ID your_client_id
ai-receptionist config set GOOGLE_CLIENT_SECRET your_client_secret
ai-receptionist config set GOOGLE_REDIRECT_URI http://localhost:8000/auth/google/callback
```

Then visit `http://localhost:8000/auth/google` to complete the OAuth flow.

### How It Works

- **Available slots**: Uses free/busy API to find open times 9am-5pm
- **Booking**: Creates calendar events with customer name/phone in description
- **Cancellation**: Deletes the calendar event
- **Rescheduling**: Patches the event's start/end time

---

## Square Appointments

Best for businesses already using Square for payments (restaurants, salons, retail).

### Setup

**Step 1: Create a Square Developer Account**

1. Go to [developer.squareup.com](https://developer.squareup.com)
2. Create an account or sign in
3. Create a new Application

**Step 2: Get Your Access Token**

1. In your Square Developer Dashboard, select your app
2. Go to **Credentials**
3. For testing, use the **Sandbox Access Token**
4. For production, use the **Production Access Token**

**Step 3: Get Your Location ID**

```bash
# Sandbox
curl -H "Authorization: Bearer YOUR_SANDBOX_TOKEN" \
     https://connect.squareupsandbox.com/v2/locations

# Production
curl -H "Authorization: Bearer YOUR_PROD_TOKEN" \
     https://connect.squareup.com/v2/locations
```

Note the `id` field from your location.

**Step 4: Get Your Service Variation ID**

1. In Square Dashboard → **Items & Services** → **Services**
2. Click the service you want to book
3. Note the **Service Variation ID** (visible in URL or via API)

Via API:
```bash
curl -H "Authorization: Bearer YOUR_TOKEN" \
     "https://connect.squareupsandbox.com/v2/catalog/list?types=ITEM"
```

**Step 5: Configure**

```bash
ai-receptionist config set CALENDAR_PROVIDER square
ai-receptionist config set SQUARE_ACCESS_TOKEN your_access_token
ai-receptionist config set SQUARE_ENVIRONMENT sandbox  # or "production"
ai-receptionist config set SQUARE_LOCATION_ID your_location_id
ai-receptionist config set SQUARE_SERVICE_ID your_service_variation_id
```

### Testing with Square Sandbox

The sandbox lets you test without real payments or bookings. Use `SQUARE_ENVIRONMENT=sandbox` and the sandbox token.

---

## Building a Custom Integration

Implement the `CalendarIntegration` abstract base class:

```python
# src/ai_receptionist/integrations/my_provider.py
from ai_receptionist.integrations.base import CalendarIntegration, TimeSlot, BookingResult, AppointmentDetails

class MyProviderIntegration(CalendarIntegration):

    @property
    def provider_name(self) -> str:
        return "My Provider"

    async def get_available_slots(
        self, date, service_type="", duration_minutes=60
    ) -> list[TimeSlot]:
        # Call your API and return TimeSlot objects
        ...

    async def book_appointment(
        self, slot, customer_name, customer_phone, **kwargs
    ) -> BookingResult:
        # Book the appointment and return a BookingResult
        ...

    async def cancel_appointment(self, external_id: str) -> bool:
        # Cancel and return True on success
        ...

    async def reschedule_appointment(self, external_id, new_slot) -> BookingResult:
        # Reschedule and return BookingResult
        ...

    async def get_appointment(self, external_id) -> AppointmentDetails | None:
        # Fetch appointment details
        ...
```

Then register it in `src/ai_receptionist/integrations/factory.py`:

```python
elif provider == "my_provider":
    from ai_receptionist.integrations.my_provider import MyProviderIntegration
    return MyProviderIntegration()
```

And add `"my_provider"` to the `CalendarProvider` enum in `config.py`.
