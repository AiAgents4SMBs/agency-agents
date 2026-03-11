# AI Receptionist

> An always-on, voice-first AI receptionist for small businesses — answers every call, books appointments, logs requests, and transfers to a human when needed.

---

## What It Does

**AI Receptionist** is a Python application that answers your business phone line 24/7. When a customer calls, the AI greets them by name (if they've called before), understands what they need, and takes action — booking appointments directly into your calendar, logging warranty claims, answering questions about business hours, and more. If a customer wants a human, it transfers the call immediately.

No more missed calls. No more voicemail. No more after-hours appointment requests going unanswered.

---

## Architecture

```
                         Inbound Call
                              │
                              ▼
                       ┌─────────────┐
                       │   Twilio    │  telephony + WebSocket
                       │  (PSTN/VoIP)│  Media Streams
                       └──────┬──────┘
                              │  audio (mulaw, base64)
                              ▼
                    ┌──────────────────┐
                    │   FastAPI App    │  POST /incoming-call
                    │   (uvicorn)      │  WS   /ws/call/{sid}
                    └────────┬─────────┘
                             │
               ┌─────────────┼──────────────┐
               ▼             ▼              ▼
      ┌──────────────┐ ┌──────────┐ ┌────────────────┐
      │  Deepgram    │ │ Claude   │ │  ElevenLabs    │
      │  nova-2 STT  │ │ Sonnet   │ │  eleven_turbo  │
      │  (streaming) │ │ (agent + │ │  _v2_5 TTS     │
      └──────────────┘ │ tool use)│ └────────────────┘
                       └────┬─────┘
                            │  tool calls
             ┌──────────────┼───────────────┐
             ▼              ▼               ▼
      ┌─────────────┐ ┌──────────┐ ┌──────────────┐
      │  SQLite DB  │ │ Calendar │ │  Twilio SMS  │
      │ (SQLAlchemy │ │ Provider │ │ (confirmations│
      │   async)    │ │ Calendly │ │  & transfers) │
      └─────────────┘ │ Google   │ └──────────────┘
                      │ Square   │
                      └──────────┘
```

---

## Features

- 📞 **Always-on inbound call handling** — answers every call via Twilio Media Streams over WebSocket
- 🎙️ **Real-time speech recognition** — Deepgram nova-2 streaming STT with sub-second latency
- 🔊 **Natural voice responses** — ElevenLabs eleven_turbo_v2_5 with your choice of voice
- 🧠 **Intelligent agent** — Claude claude-sonnet-4-6 with tool use for multi-step tasks
- 📅 **Appointment booking** — book, cancel, and reschedule directly into your calendar
- 📋 **Request logging** — warranty claims, complaints, and general inquiries logged to database
- 📲 **SMS confirmations** — sends confirmation texts after bookings/cancellations
- 👤 **Human transfer** — seamlessly hands off to a live operator when requested
- ⏰ **Business hours info** — answers questions about hours, location, services
- 🔌 **Pluggable calendar backends** — Calendly, Google Calendar, Square, or none
- 💾 **Persistent records** — every call, appointment, and customer stored in SQLite
- 🛠️ **CLI tooling** — manage everything from the terminal

---

## Quick Start

**1. Install**

```bash
git clone https://github.com/your-org/ai-receptionist.git
cd ai-receptionist
pip install -e ".[dev]"
```

**2. Configure**

```bash
ai-receptionist init
```

Follow the interactive prompts to enter your business details and API keys. At minimum, provide your Anthropic API key to use text simulation mode.

**3. Verify**

```bash
ai-receptionist config check
```

**4. Simulate (no phone required)**

```bash
ai-receptionist simulate
```

Type messages as if you were a caller. The AI responds in text — no Twilio, Deepgram, or ElevenLabs required.

**5. Go live**

```bash
ai-receptionist ngrok --update-twilio   # starts ngrok and wires up Twilio webhook
ai-receptionist serve                   # in a second terminal
```

Call your Twilio number. The AI picks up.

> See [docs/DEMO.md](docs/DEMO.md) for a full walkthrough, and [docs/SETUP.md](docs/SETUP.md) for detailed setup instructions.

---

## Requirements

| Requirement | Notes |
|---|---|
| Python 3.11+ | 3.12 also supported |
| [Anthropic account](https://console.anthropic.com) | Required — the agent brain |
| [Twilio account](https://twilio.com) | Required for live calls; not needed for `simulate` |
| [Deepgram account](https://deepgram.com) | Required for live calls (speech-to-text) |
| [ElevenLabs account](https://elevenlabs.io) | Required for live calls (text-to-speech) |
| [ngrok](https://ngrok.com) | Required for local development |
| Calendar provider | Optional — Calendly, Google Calendar, or Square |

---

## CLI Command Reference

All commands are accessed via the `ai-receptionist` entry point installed with the package.

| Command | Description |
|---|---|
| `ai-receptionist init` | Interactive setup wizard — creates your `.env` file |
| `ai-receptionist serve` | Start the FastAPI server |
| `ai-receptionist serve --reload` | Start with auto-reload (development) |
| `ai-receptionist serve --port 9000` | Start on a custom port |
| `ai-receptionist simulate` | Text-based call simulation (no audio services needed) |
| `ai-receptionist simulate --phone +15551234567` | Simulate with a specific caller number |
| `ai-receptionist calls` | View recent call logs |
| `ai-receptionist calls <call_id>` | View full details for a specific call |
| `ai-receptionist appointments` | List upcoming appointments |
| `ai-receptionist appointments --phone +15551234567` | Filter appointments by customer phone |
| `ai-receptionist config show` | Show current configuration (API keys masked) |
| `ai-receptionist config show --secrets` | Show configuration including secret values |
| `ai-receptionist config check` | Check which integrations are configured and ready |
| `ai-receptionist config set KEY value` | Set a single config value in `.env` |
| `ai-receptionist ngrok` | Start ngrok tunnel |
| `ai-receptionist ngrok --update-twilio` | Start ngrok and automatically update Twilio webhook |
| `ai-receptionist test-sms +15551234567` | Send a test SMS to verify Twilio SMS is working |

---

## Configuration Reference

Copy `.env.example` to `.env` and fill in your values. All settings can also be set as environment variables.

### Business Settings

| Variable | Default | Description |
|---|---|---|
| `BUSINESS_NAME` | `"My Business"` | Your business name (used in greetings) |
| `BUSINESS_PHONE` | `""` | Your business phone number (E.164 format) |
| `BUSINESS_ADDRESS` | `""` | Physical address (for caller queries) |
| `BUSINESS_EMAIL` | `""` | Business email |
| `BUSINESS_WEBSITE` | `""` | Business website URL |
| `BUSINESS_TIMEZONE` | `"America/New_York"` | IANA timezone name |
| `BUSINESS_HOURS_MON_FRI` | `"9:00 AM - 5:00 PM"` | Weekday hours string |
| `BUSINESS_HOURS_SAT` | `"Closed"` | Saturday hours string |
| `BUSINESS_HOURS_SUN` | `"Closed"` | Sunday hours string |
| `OPERATOR_PHONE` | `""` | Phone number to transfer calls to (E.164) |
| `OPERATOR_EXTENSION` | `""` | Extension number if applicable |

### Twilio

| Variable | Description |
|---|---|
| `TWILIO_ACCOUNT_SID` | Account SID from [console.twilio.com](https://console.twilio.com) |
| `TWILIO_AUTH_TOKEN` | Auth token from Twilio console |
| `TWILIO_PHONE_NUMBER` | Your Twilio phone number in E.164 format |

### Deepgram (Speech-to-Text)

| Variable | Default | Description |
|---|---|---|
| `DEEPGRAM_API_KEY` | — | API key from [console.deepgram.com](https://console.deepgram.com) |
| `DEEPGRAM_MODEL` | `"nova-2"` | Deepgram model to use |
| `DEEPGRAM_LANGUAGE` | `"en-US"` | Language/locale code |

### ElevenLabs (Text-to-Speech)

| Variable | Default | Description |
|---|---|---|
| `ELEVENLABS_API_KEY` | — | API key from [elevenlabs.io](https://elevenlabs.io) |
| `ELEVENLABS_VOICE_ID` | `"21m00Tcm4TlvDq8ikWAM"` | Voice ID (Rachel by default) |
| `ELEVENLABS_MODEL` | `"eleven_turbo_v2_5"` | TTS model |

Popular voice IDs:
- `21m00Tcm4TlvDq8ikWAM` — Rachel (calm, professional)
- `EXAVITQu4vr4xnSDxMaL` — Bella (friendly, warm)

### Anthropic (LLM)

| Variable | Default | Description |
|---|---|---|
| `ANTHROPIC_API_KEY` | — | API key from [console.anthropic.com](https://console.anthropic.com) |
| `ANTHROPIC_MODEL` | `"claude-sonnet-4-6"` | Claude model to use |

### Database

| Variable | Default | Description |
|---|---|---|
| `DATABASE_URL` | `"sqlite+aiosqlite:///./receptionist.db"` | SQLAlchemy async database URL |

### Server

| Variable | Default | Description |
|---|---|---|
| `HOST` | `"0.0.0.0"` | Interface to bind to |
| `PORT` | `8000` | Port to listen on |
| `PUBLIC_URL` | `""` | Public HTTPS URL for Twilio callbacks (ngrok URL in dev) |

### Calendar Integration

| Variable | Default | Description |
|---|---|---|
| `CALENDAR_PROVIDER` | `"none"` | One of: `none`, `calendly`, `google_calendar`, `square` |
| `CALENDLY_ACCESS_TOKEN` | `""` | Calendly personal access token |
| `CALENDLY_USER_URI` | `""` | Your Calendly user URI |
| `CALENDLY_EVENT_TYPE_URI` | `""` | The event type URI to book |
| `GOOGLE_CALENDAR_ID` | `"primary"` | Google Calendar ID |
| `GOOGLE_SERVICE_ACCOUNT_FILE` | `""` | Path to service account JSON (recommended) |
| `GOOGLE_CLIENT_ID` | `""` | OAuth2 client ID (alternative auth) |
| `GOOGLE_CLIENT_SECRET` | `""` | OAuth2 client secret (alternative auth) |
| `SQUARE_ACCESS_TOKEN` | `""` | Square access token |
| `SQUARE_ENVIRONMENT` | `"sandbox"` | `sandbox` or `production` |
| `SQUARE_LOCATION_ID` | `""` | Your Square location ID |
| `SQUARE_SERVICE_ID` | `""` | Square service variation ID |

### Feature Flags

| Variable | Default | Description |
|---|---|---|
| `ENABLE_SMS_CONFIRMATIONS` | `true` | Send SMS after bookings/cancellations |
| `ENABLE_CALL_RECORDING` | `false` | Enable Twilio call recording |
| `MAX_CALL_DURATION_SECONDS` | `300` | Auto-end calls after this duration |
| `SILENCE_TIMEOUT_SECONDS` | `5` | Seconds of silence before prompting |
| `LOG_LEVEL` | `"INFO"` | Logging verbosity: `DEBUG`, `INFO`, `WARNING`, `ERROR` |

---

## How It Works

### Call Flow

```
1. Customer dials your Twilio number
        │
        ▼
2. Twilio POSTs to POST /incoming-call
   └─ FastAPI creates a ReceptionistAgent for this call
   └─ Returns TwiML <Connect><Stream> to start media streaming
        │
        ▼
3. Twilio opens WebSocket to /ws/call/{call_sid}
   └─ Bidirectional audio stream (mulaw, 8kHz, base64-encoded)
        │
        ▼
4. AI Receptionist speaks greeting via ElevenLabs TTS
        │
        ▼
5. Customer speaks → audio chunks stream from Twilio
   └─ Chunks forwarded to Deepgram STT (streaming WebSocket)
   └─ Deepgram returns interim + final transcripts
        │
        ▼
6. On each final transcript:
   └─ Claude claude-sonnet-4-6 called with conversation history + tool definitions
   └─ Claude may call tools: book_appointment, get_available_slots, cancel_appointment,
      log_warranty_request, transfer_to_human, send_sms_confirmation, etc.
   └─ Tools execute against SQLite DB and/or calendar provider
   └─ Tool results fed back to Claude
   └─ Claude produces final text response
        │
        ▼
7. Response text → ElevenLabs TTS → base64 audio → Twilio → caller hears it
        │
        ▼
8. Loop continues until:
   - Caller says goodbye (Claude calls end_call)
   - Caller requests human (Claude calls transfer_to_human → Twilio dials operator)
   - Max duration reached
   - Call dropped
        │
        ▼
9. On call end:
   └─ Full transcript saved to SQLite
   └─ Call summary generated
   └─ Deepgram connection closed
```

### Agent Tool Use

The agent has 13 tools available:

| Tool | Purpose |
|---|---|
| `get_customer_info` | Look up returning customer by phone number |
| `update_customer_info` | Create or update a customer record |
| `get_available_slots` | Query calendar for open appointment times |
| `book_appointment` | Create a new appointment |
| `get_upcoming_appointments` | List a customer's upcoming bookings |
| `cancel_appointment` | Cancel an existing appointment |
| `reschedule_appointment` | Move an appointment to a new time |
| `log_warranty_request` | Record a warranty claim with details |
| `log_general_request` | Record an inquiry, complaint, or feedback |
| `transfer_to_human` | Trigger call transfer to operator |
| `send_sms_confirmation` | Send an SMS to the caller |
| `get_business_info` | Retrieve hours, address, contact info |
| `end_call` | Close the call gracefully |

---

## Integrations

[![Twilio](https://img.shields.io/badge/Twilio-F22F46?logo=twilio&logoColor=white)](https://twilio.com)
[![Deepgram](https://img.shields.io/badge/Deepgram-nova--2-101010?logo=data:image/svg+xml;base64,)](https://deepgram.com)
[![ElevenLabs](https://img.shields.io/badge/ElevenLabs-TTS-000000)](https://elevenlabs.io)
[![Anthropic](https://img.shields.io/badge/Anthropic-Claude-orange)](https://anthropic.com)
[![Calendly](https://img.shields.io/badge/Calendly-v2_API-006BFF)](https://calendly.com)
[![Google Calendar](https://img.shields.io/badge/Google_Calendar-API_v3-4285F4?logo=google-calendar&logoColor=white)](https://calendar.google.com)
[![Square](https://img.shields.io/badge/Square-Appointments-3E4348?logo=square&logoColor=white)](https://squareup.com)

---

## Project Structure

```
ai-receptionist/
├── src/ai_receptionist/
│   ├── agent/
│   │   ├── receptionist.py     # Core ReceptionistAgent (one per call)
│   │   ├── tools.py            # Claude tool definitions (13 tools)
│   │   ├── tool_executor.py    # Tool implementation & DB/calendar calls
│   │   └── prompts.py          # System prompt builder
│   ├── audio/
│   │   ├── deepgram_stt.py     # Deepgram streaming STT
│   │   └── elevenlabs_tts.py   # ElevenLabs TTS synthesizer
│   ├── db/
│   │   ├── models.py           # SQLAlchemy models (Call, Appointment, Customer, Request)
│   │   └── repository.py       # Async repository classes
│   ├── integrations/
│   │   ├── base.py             # CalendarIntegration ABC + data classes
│   │   ├── calendly.py         # Calendly v2 integration
│   │   ├── google_calendar.py  # Google Calendar API v3 integration
│   │   ├── square.py           # Square Appointments integration
│   │   └── factory.py          # Integration factory from config
│   ├── telephony/
│   │   └── twilio_handler.py   # Twilio WebSocket Media Stream handler
│   ├── cli.py                  # Click CLI (ai-receptionist command)
│   ├── config.py               # Pydantic settings
│   └── main.py                 # FastAPI app + routes
├── docs/
│   ├── SETUP.md                # Detailed setup guide
│   ├── DEMO.md                 # Demo walkthrough
│   ├── INTEGRATIONS.md         # Calendar integration guide
│   └── API.md                  # HTTP/WebSocket API reference
├── tests/
├── .env.example
├── pyproject.toml
└── Makefile
```

---

## Contributing

Contributions are welcome. The most useful areas for improvement:

- **New calendar integrations** — implement `CalendarIntegration` ABC in `src/ai_receptionist/integrations/`
- **New agent tools** — add a tool definition to `tools.py` and its implementation to `tool_executor.py`
- **Language support** — the Deepgram model and ElevenLabs voice can be swapped; the system prompt in `prompts.py` can be translated
- **Tests** — unit tests for tool executor, integration tests for API routes

**Development setup:**

```bash
pip install -e ".[dev]"
pytest                      # run all tests
pytest tests/unit           # unit tests only
```

Please open an issue before submitting large changes.

---

## License

MIT — see LICENSE file.
