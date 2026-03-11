# AI Receptionist — Automated Inbound Calls for Small Businesses

An open-source AI phone receptionist that handles inbound calls so owner-operators can focus on work. Powered by Claude, Deepgram, ElevenLabs, and Twilio.

## Architecture

```
Caller ──calls──► Twilio Phone Number
                       │
                       ▼
              POST /incoming-call
              (FastAPI webhook)
                       │
              Returns TwiML <Stream>
                       │
                       ▼
         WebSocket /ws/call/{call_sid}
                       │
              ┌────────┴────────┐
              │                 │
         Audio in           Audio out
              │                 │
              ▼                 ▲
         Deepgram STT      ElevenLabs TTS
         (nova-2 model)    (streaming)
              │                 │
              ▼                 │
       Full Utterance       Response Text
              │                 │
              └────────┬────────┘
                       │
                       ▼
              Claude claude-sonnet-4-6
              (with tool use)
                       │
              ┌────────┴────────────────────────┐
              │                                  │
         Tool Calls                        Text Response
              │
    ┌─────────┼─────────────────────┐
    │         │                     │
    ▼         ▼                     ▼
 Calendar   SQLite DB          Twilio SMS
 (Calendly/ (appointments,    (confirmations)
  Google/    calls, requests)
  Square)
```

## Features

- **Book appointments** — Find slots, confirm details, create bookings
- **Cancel appointments** — Look up and cancel with confirmation
- **Reschedule** — Move appointments to new time slots
- **Status checks** — Look up upcoming appointments by phone number
- **Warranty requests** — Log with product, date, serial number, issue
- **General requests** — Log inquiries, complaints, feedback
- **Transfer to human** — Warm transfer to your team when needed
- **SMS confirmations** — Automatic confirmation texts
- **Business hours** — Answer hours/location/contact questions
- **Call logging** — Full transcripts and summaries stored in DB

## Quick Start

### 1. Install

```bash
git clone https://github.com/your-org/ai-receptionist
cd ai-receptionist
pip install -e ".[dev]"
```

### 2. Configure

```bash
ai-receptionist init
```

### 3. Verify

```bash
ai-receptionist config check
```

### 4. Test locally (text-only, no phone needed)

```bash
ai-receptionist simulate
```

### 5. Start the server

```bash
# In one terminal — start the server
ai-receptionist serve --reload

# In another terminal — expose it with ngrok
ai-receptionist ngrok --update-twilio
```

## CLI Reference

| Command | Description |
|---------|-------------|
| `ai-receptionist init` | Interactive setup wizard |
| `ai-receptionist serve` | Start the server |
| `ai-receptionist serve --reload` | Start with auto-reload (dev) |
| `ai-receptionist config show` | Show current config |
| `ai-receptionist config show --secrets` | Show with API keys |
| `ai-receptionist config check` | Verify all integrations |
| `ai-receptionist config set KEY value` | Set a config value |
| `ai-receptionist calls` | View recent calls |
| `ai-receptionist calls <id>` | View call details |
| `ai-receptionist appointments` | List upcoming appointments |
| `ai-receptionist appointments --phone +1555...` | Filter by phone |
| `ai-receptionist simulate` | Text-only call simulation |
| `ai-receptionist simulate --phone +1555... --name "Jane"` | Simulate specific caller |
| `ai-receptionist test-sms +1555...` | Send test SMS |
| `ai-receptionist ngrok` | Start ngrok tunnel |
| `ai-receptionist ngrok --update-twilio` | Start ngrok + update webhook |

## Configuration Reference

All settings can be set via environment variables or in a `.env` file.

| Variable | Required | Description |
|----------|----------|-------------|
| `BUSINESS_NAME` | Yes | Your business name (used in greetings) |
| `BUSINESS_PHONE` | Yes | Your business phone number |
| `BUSINESS_HOURS_MON_FRI` | No | e.g. "9:00 AM - 5:00 PM" |
| `BUSINESS_HOURS_SAT` | No | e.g. "Closed" |
| `BUSINESS_TIMEZONE` | No | e.g. "America/New_York" |
| `BUSINESS_ADDRESS` | No | Physical address |
| `OPERATOR_PHONE` | No | Phone to transfer calls to |
| `TWILIO_ACCOUNT_SID` | Yes | From console.twilio.com |
| `TWILIO_AUTH_TOKEN` | Yes | From console.twilio.com |
| `TWILIO_PHONE_NUMBER` | Yes | Your Twilio number |
| `DEEPGRAM_API_KEY` | Yes | From deepgram.com |
| `ELEVENLABS_API_KEY` | Yes | From elevenlabs.io |
| `ELEVENLABS_VOICE_ID` | No | Default: Rachel voice |
| `ANTHROPIC_API_KEY` | Yes | From console.anthropic.com |
| `ANTHROPIC_MODEL` | No | Default: claude-sonnet-4-6 |
| `DATABASE_URL` | No | Default: SQLite file |
| `PUBLIC_URL` | Yes | Your public URL (ngrok or domain) |
| `CALENDAR_PROVIDER` | No | none/calendly/google_calendar/square |
| `ENABLE_SMS_CONFIRMATIONS` | No | Default: true |
| `LOG_LEVEL` | No | Default: INFO |

## Calendar Integrations

Set `CALENDAR_PROVIDER` to one of:

- `none` — Appointments tracked locally in SQLite only
- `calendly` — Calendly v2 API (requires access token + event type URI)
- `google_calendar` — Google Calendar API (service account or OAuth)
- `square` — Square Appointments API (access token + location ID)

See `docs/INTEGRATIONS.md` for detailed setup guides.

## License

MIT License — use freely for commercial or personal projects.
