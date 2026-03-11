# Setup Guide

This guide walks you through a complete installation of AI Receptionist, from zero to answering live calls. If you just want to try it out in five minutes, see [DEMO.md](DEMO.md) first — you only need an Anthropic API key for the text simulator.

---

## Table of Contents

1. [Prerequisites](#prerequisites)
2. [Installation](#installation)
3. [Setting Up Each Service](#setting-up-each-service)
   - [Anthropic (Claude)](#anthropic-claude)
   - [Twilio](#twilio)
   - [Deepgram (Speech-to-Text)](#deepgram-speech-to-text)
   - [ElevenLabs (Text-to-Speech)](#elevenlabs-text-to-speech)
4. [Initial Configuration](#initial-configuration)
5. [Calendar Integration Setup](#calendar-integration-setup)
6. [Running Locally with ngrok](#running-locally-with-ngrok)
7. [Verifying the Setup](#verifying-the-setup)
8. [Production Deployment](#production-deployment)
9. [Troubleshooting](#troubleshooting)

---

## Prerequisites

### Software

| Tool | Minimum Version | How to Install |
|---|---|---|
| Python | 3.11 | [python.org](https://python.org) or `pyenv install 3.12` |
| pip | Any recent | Bundled with Python |
| git | Any recent | Usually pre-installed |
| ngrok | Any recent | [ngrok.com/download](https://ngrok.com/download) |

Verify your Python version before proceeding:

```bash
python --version
# Python 3.12.x  ← must be 3.11 or higher
```

### API Accounts

| Service | Purpose | Free Tier |
|---|---|---|
| [Anthropic](https://console.anthropic.com) | Claude agent brain | Yes (limited) |
| [Twilio](https://twilio.com/try-twilio) | Phone calls and SMS | Yes (~$15 trial credit) |
| [Deepgram](https://console.deepgram.com) | Speech-to-text | Yes ($200 credit ≈ 200+ hours) |
| [ElevenLabs](https://elevenlabs.io) | Text-to-speech | Yes (10,000 chars/month) |

Calendar integrations are optional — see [Calendar Integration Setup](#calendar-integration-setup).

---

## Installation

### 1. Clone the Repository

```bash
git clone https://github.com/your-org/ai-receptionist.git
cd ai-receptionist
```

### 2. Install the Package

Install in editable mode with all development dependencies:

```bash
pip install -e ".[dev]"
```

This registers the `ai-receptionist` command and installs pytest, coverage, and test utilities.

Verify the installation:

```bash
ai-receptionist --version
# AI Receptionist, version 1.0.0
```

### 3. Create Your Configuration File

```bash
cp .env.example .env
```

You can edit `.env` directly, or use the interactive wizard (recommended for first-time setup):

```bash
ai-receptionist init
```

The wizard prompts for every setting in order and writes them to `.env`. You can skip optional sections and fill them in later.

---

## Setting Up Each Service

### Anthropic (Claude)

Claude is the agent's reasoning engine. It processes each caller utterance, decides what to do, and calls tools (book appointment, transfer call, etc.) as needed.

**Step 1: Create an account**

Sign up at [console.anthropic.com](https://console.anthropic.com).

**Step 2: Create an API key**

Go to **API Keys → Create Key**. Give it a descriptive name (e.g., "ai-receptionist-prod").

Add to your `.env`:

```bash
ANTHROPIC_API_KEY=sk-ant-your-key-here
ANTHROPIC_MODEL="claude-sonnet-4-6"
```

**Model recommendations:**
- `claude-sonnet-4-6` — recommended. Strong tool use, good balance of speed and quality.
- `claude-haiku-3-5` — faster and cheaper, but less reliable on complex multi-step conversations.

---

### Twilio

Twilio provides the phone number, routes inbound calls to your server over WebSocket, and sends SMS confirmations.

**Step 1: Create an account**

Sign up at [twilio.com](https://twilio.com). Trial accounts include a free phone number and approximately $15 in credit.

**Step 2: Get your credentials**

From the [Twilio Console](https://console.twilio.com) home page, note:
- **Account SID** — starts with `AC`
- **Auth Token** — click the eye icon to reveal

Add to your `.env`:

```
TWILIO_ACCOUNT_SID=ACxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
TWILIO_AUTH_TOKEN=your_auth_token_here
```

**Step 3: Buy a phone number**

Navigate to **Phone Numbers → Manage → Buy a number**. Search for a number in your area code that supports **Voice**. Purchase it (free with trial credit).

```
TWILIO_PHONE_NUMBER="+15551234567"
```

**Step 4: Configure the webhook**

This tells Twilio where to send calls when someone dials your number. You will need your server's public URL first (see [Running Locally with ngrok](#running-locally-with-ngrok)), but here are the steps:

1. Go to **Phone Numbers → Manage → Active numbers** and click your number
2. Under **Voice & Fax — A Call Comes In**, set:
   - **Webhook**: `https://YOUR_PUBLIC_URL/incoming-call`
   - **HTTP**: `HTTP POST`
3. Under **Call Status Changes**, set:
   - **Webhook**: `https://YOUR_PUBLIC_URL/call-status`
   - **HTTP**: `HTTP POST`
4. Click **Save configuration**

Alternatively, the CLI can do this automatically when you start ngrok:

```bash
ai-receptionist ngrok --update-twilio
```

---

### Deepgram (Speech-to-Text)

Deepgram transcribes the caller's speech to text in real time. The AI Receptionist uses Deepgram's streaming WebSocket API, which provides transcripts with sub-second latency.

**Step 1: Create an account**

Sign up at [console.deepgram.com](https://console.deepgram.com). The free tier includes $200 in credit, which covers roughly 200 hours of transcription.

**Step 2: Create an API key**

Go to **API Keys → Create a New API Key**. Choose **Member** role and give it a name.

Add to your `.env`:

```
DEEPGRAM_API_KEY=your_deepgram_api_key_here
DEEPGRAM_MODEL="nova-2"
DEEPGRAM_LANGUAGE="en-US"
```

**About the nova-2 model:** This is Deepgram's best general-purpose English model. It has excellent accuracy on telephone audio (which is lower quality than microphone audio) and handles accents well.

**Language support:** Deepgram supports 30+ languages. Set `DEEPGRAM_LANGUAGE` to the appropriate BCP-47 code (e.g., `es` for Spanish, `fr` for French).

---

### ElevenLabs (Text-to-Speech)

ElevenLabs converts the AI's text responses into natural-sounding speech and streams it back to the caller.

**Step 1: Create an account**

Sign up at [elevenlabs.io](https://elevenlabs.io). The free tier includes 10,000 characters per month — about 20–30 minutes of speech.

**Step 2: Get your API key**

Click your profile icon (top right) → **Profile + API key**. Copy the API key.

```
ELEVENLABS_API_KEY=your_elevenlabs_api_key_here
```

**Step 3: Choose a voice**

The default voice is Rachel (`21m00Tcm4TlvDq8ikWAM`) — calm and professional. You can browse the [Voice Library](https://elevenlabs.io/voice-library) for alternatives.

To use a different voice:
1. Browse voices at [elevenlabs.io/voice-library](https://elevenlabs.io/voice-library)
2. Click **Add to VoiceLab** for a voice you like
3. In your VoiceLab, click the voice → copy the **Voice ID** (a long string like `21m00Tcm4TlvDq8ikWAM`)

Popular choices for a receptionist:

| Name | Voice ID | Character |
|---|---|---|
| Rachel | `21m00Tcm4TlvDq8ikWAM` | Calm, professional (default) |
| Bella | `EXAVITQu4vr4xnSDxMaL` | Friendly, warm |
| Adam | `pNInz6obpgDQGcFmaJgB` | Clear, authoritative |

```
ELEVENLABS_VOICE_ID="21m00Tcm4TlvDq8ikWAM"
ELEVENLABS_MODEL="eleven_turbo_v2_5"
```

The `eleven_turbo_v2_5` model is optimized for low latency, which is critical for real-time phone conversations. Do not change this unless you have a specific reason.

---

## Initial Configuration

### Business Details

Set your business information — this is used by the AI when answering questions about hours, location, and in the initial greeting:

```bash
ai-receptionist config set BUSINESS_NAME "Acme Auto Repair"
ai-receptionist config set BUSINESS_PHONE "+15551234567"
ai-receptionist config set BUSINESS_ADDRESS "123 Main St, Springfield, IL 62701"
ai-receptionist config set BUSINESS_EMAIL "contact@acmeautorepair.com"
ai-receptionist config set BUSINESS_WEBSITE "https://acmeautorepair.com"
ai-receptionist config set BUSINESS_TIMEZONE "America/New_York"
ai-receptionist config set BUSINESS_HOURS_MON_FRI "8:00 AM - 6:00 PM"
ai-receptionist config set BUSINESS_HOURS_SAT "9:00 AM - 2:00 PM"
ai-receptionist config set BUSINESS_HOURS_SUN "Closed"
```

### Human Operator Transfer

Set the phone number to transfer calls to when a caller requests a human:

```bash
ai-receptionist config set OPERATOR_PHONE "+15559876543"
```

If left empty, the AI will tell callers it cannot transfer and suggest calling back during business hours.

### Verify Configuration

```bash
ai-receptionist config check
```

You should see all required integrations marked as ready:

```
Integration Status
────────────────────────────────────
Twilio       ✓ Ready
Deepgram     ✓ Ready
Elevenlabs   ✓ Ready
Anthropic    ✓ Ready
Database     ✓ Ready
Sms          ✓ Ready
Calendar     ✗ Not configured   (optional)
Transfer     ✓ Ready
```

---

## Calendar Integration Setup

Without a calendar integration, appointments are recorded in the local SQLite database only. The AI can still book, cancel, and reschedule — callers get confirmation numbers, and you can view appointments with `ai-receptionist appointments`. The only difference is there is no sync to an external calendar.

For detailed setup of each provider, see [INTEGRATIONS.md](INTEGRATIONS.md). Quick reference:

### Calendly

```bash
ai-receptionist config set CALENDAR_PROVIDER "calendly"
ai-receptionist config set CALENDLY_ACCESS_TOKEN "your_personal_access_token"
ai-receptionist config set CALENDLY_USER_URI "https://api.calendly.com/users/YOUR_UUID"
ai-receptionist config set CALENDLY_EVENT_TYPE_URI "https://api.calendly.com/event_types/YOUR_UUID"
```

### Google Calendar

```bash
ai-receptionist config set CALENDAR_PROVIDER "google_calendar"
ai-receptionist config set GOOGLE_CALENDAR_ID "primary"
ai-receptionist config set GOOGLE_SERVICE_ACCOUNT_FILE "google-service-account.json"
# Place your downloaded service account JSON at the path above
```

### Square Appointments

```bash
ai-receptionist config set CALENDAR_PROVIDER "square"
ai-receptionist config set SQUARE_ACCESS_TOKEN "your_access_token"
ai-receptionist config set SQUARE_ENVIRONMENT "sandbox"  # or "production"
ai-receptionist config set SQUARE_LOCATION_ID "your_location_id"
ai-receptionist config set SQUARE_SERVICE_ID "your_service_variation_id"
```

---

## Running Locally with ngrok

ngrok creates a temporary public HTTPS URL that tunnels traffic to your local server. This lets Twilio reach your local development machine.

**Terminal 1 — start the server:**

```bash
ai-receptionist serve --reload
```

You should see:

```
Starting Server
────────────────────────────────
Business:    Acme Auto Repair
Listening:   http://0.0.0.0:8000
Public URL:  Not set — use ngrok
```

**Terminal 2 — start ngrok:**

```bash
# Auto-updates your Twilio webhook to the new ngrok URL
ai-receptionist ngrok --update-twilio
```

Or, start ngrok manually and copy the URL to Twilio:

```bash
ngrok http 8000
# Note the https:// URL shown in the ngrok output
# Paste it into your Twilio webhook configuration
```

After ngrok starts, you should see:

```
ngrok URL: https://abc123def.ngrok.io
Incoming call webhook: https://abc123def.ngrok.io/incoming-call
Twilio webhook updated to https://abc123def.ngrok.io/incoming-call
```

Also update `PUBLIC_URL` in your `.env`:

```bash
ai-receptionist config set PUBLIC_URL "https://abc123def.ngrok.io"
```

> **Important:** Free ngrok accounts generate a new URL each time you restart. Re-run `ai-receptionist ngrok --update-twilio` after each restart, or subscribe to ngrok's paid plan for a static domain.

---

## Verifying the Setup

**1. Check the health endpoint:**

```bash
curl http://localhost:8000/health | python -m json.tool
```

Expected:

```json
{
  "status": "ok",
  "business": "Acme Auto Repair",
  "configured": {
    "twilio": true,
    "deepgram": true,
    "elevenlabs": true,
    "anthropic": true,
    "database": true,
    "sms": true,
    "calendar": false,
    "transfer": true
  },
  "active_calls": 0
}
```

**2. Test the text simulator:**

```bash
ai-receptionist simulate
```

Try saying "I'd like to book an appointment" and verify the AI responds correctly.

**3. Test SMS (if Twilio is configured):**

```bash
ai-receptionist test-sms +15551234567  # your own number
```

**4. Make a live call:**

Call your Twilio number from any phone. You should hear a greeting within 2–3 seconds of the call connecting.

After the call, check the logs:

```bash
ai-receptionist calls           # see recent calls
ai-receptionist appointments    # see any booked appointments
```

---

## Production Deployment

### systemd Service (Linux VPS)

**1. Set up the application directory:**

```bash
sudo mkdir -p /opt/ai-receptionist
cd /opt/ai-receptionist
git clone https://github.com/your-org/ai-receptionist.git .
python -m venv venv
venv/bin/pip install -e .
cp .env.example .env
# Edit .env with production values
```

**2. Create the systemd unit file:**

```bash
sudo nano /etc/systemd/system/ai-receptionist.service
```

```ini
[Unit]
Description=AI Receptionist
Documentation=https://github.com/your-org/ai-receptionist
After=network.target

[Service]
Type=simple
User=www-data
Group=www-data
WorkingDirectory=/opt/ai-receptionist
EnvironmentFile=/opt/ai-receptionist/.env
ExecStart=/opt/ai-receptionist/venv/bin/ai-receptionist serve
Restart=on-failure
RestartSec=5
StandardOutput=journal
StandardError=journal
SyslogIdentifier=ai-receptionist

[Install]
WantedBy=multi-user.target
```

**3. Enable and start the service:**

```bash
sudo systemctl daemon-reload
sudo systemctl enable ai-receptionist
sudo systemctl start ai-receptionist
sudo systemctl status ai-receptionist
```

**4. View logs:**

```bash
sudo journalctl -u ai-receptionist -f
```

### Nginx Reverse Proxy

Nginx terminates TLS and proxies requests to the FastAPI server on port 8000.

```nginx
server {
    listen 443 ssl http2;
    server_name receptionist.yourdomain.com;

    ssl_certificate /etc/letsencrypt/live/receptionist.yourdomain.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/receptionist.yourdomain.com/privkey.pem;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;

        # Required for Twilio WebSocket Media Streams
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";

        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        # Calls can last several minutes
        proxy_read_timeout 600s;
        proxy_send_timeout 600s;
    }
}

server {
    listen 80;
    server_name receptionist.yourdomain.com;
    return 301 https://$host$request_uri;
}
```

> **Critical:** The `Upgrade` and `Connection` headers are required for WebSocket support. Without them, Twilio's Media Stream connection will fail silently.

### Production Environment Settings

Update your `.env` for production:

```bash
PUBLIC_URL="https://receptionist.yourdomain.com"
LOG_LEVEL="WARNING"
ENABLE_CALL_RECORDING=false     # set true if you need recordings
MAX_CALL_DURATION_SECONDS=300   # 5 minutes, adjust as needed
```

### Production Checklist

- [ ] `PUBLIC_URL` points to your production domain
- [ ] TLS certificate installed and auto-renewing (use Let's Encrypt / certbot)
- [ ] nginx WebSocket headers configured
- [ ] Twilio webhook updated to production URL
- [ ] All API keys set to production (not trial/sandbox) accounts
- [ ] `LOG_LEVEL` set appropriately
- [ ] systemd service enabled to start on boot
- [ ] Health endpoint monitored (e.g., UptimeRobot on `/health`)
- [ ] SQLite database on a persistent volume (or switched to PostgreSQL)
- [ ] Full end-to-end test call made to production number

---

## Troubleshooting

### Installation Issues

**"No such command: ai-receptionist" after install**

The CLI entry point may not be on your PATH. Check:

```bash
which ai-receptionist
# /home/user/.local/bin/ai-receptionist

# If not found, ensure pip's bin directory is on your PATH:
export PATH="$HOME/.local/bin:$PATH"
```

**Import errors during install**

Make sure you're running Python 3.11+. If you have multiple Python versions, use `python3.12 -m pip install -e ".[dev]"`.

---

### Twilio Issues

**"Application Error" when calling your number**

1. Verify the server is running: `curl http://localhost:8000/health`
2. Verify ngrok is running and the URL is correct: open `http://localhost:4040`
3. Check the Twilio console **Monitor → Logs → Errors** for the specific error message
4. Check server logs for Python exceptions

**Twilio webhook "11200 HTTP retrieval failure"**

This means Twilio cannot reach your server. Check:
- ngrok is running
- The webhook URL in Twilio matches the current ngrok URL
- There are no firewall rules blocking port 8000

---

### Audio Issues

**Caller hears nothing after connecting**

1. Check ElevenLabs API key: `ai-receptionist config check`
2. Look for TTS errors in server logs: `ai-receptionist serve --log-level DEBUG`
3. Verify `ELEVENLABS_VOICE_ID` is valid — test it in the ElevenLabs dashboard

**Transcription not working / AI doesn't respond to speech**

1. Check Deepgram API key is valid
2. Run with `LOG_LEVEL=DEBUG` and look for Deepgram-related log lines
3. Verify Twilio is streaming audio — check for `media` events in debug logs

**High latency between speaking and AI response**

Normal latency is 2–4 seconds. If it's consistently higher:
- Check your server's network latency to Deepgram and ElevenLabs APIs
- Reduce `ANTHROPIC_MODEL` to `claude-haiku-3-5` for faster responses (at the cost of quality)
- Ensure your server is geographically close to your callers

---

### WebSocket Issues

**Calls connect but audio is one-way (caller can hear AI but AI can't hear caller)**

Check nginx WebSocket configuration. The `Upgrade` and `Connection` headers must be set.

**"WebSocket connection failed" in logs**

Make sure your `PUBLIC_URL` uses `https://` (not `http://`). Twilio requires HTTPS for WebSocket streams.

---

### Calendar Issues

**Appointments not appearing in external calendar**

1. Run `ai-receptionist config check` to confirm credentials
2. For Google Calendar: verify the service account email has been granted "Make changes to events" on the target calendar
3. For Calendly: verify your User URI matches the token (call `GET https://api.calendly.com/users/me`)
4. For Square: verify you're using the correct environment (sandbox vs production)

**"Calendar provider not configured" errors**

Check `CALENDAR_PROVIDER` is set to one of `calendly`, `google_calendar`, or `square`. The value is case-sensitive and must match exactly.

---

### Database Issues

**Permission errors on startup**

The SQLite database is created in the working directory. Ensure the user running the process can write there:

```bash
ls -la receptionist.db
chmod 664 receptionist.db
```

**Resetting the database**

```bash
rm receptionist.db
ai-receptionist serve  # database recreated automatically on startup
```

**Warning:** This deletes all call logs, appointments, and customer records. Export anything important first.

---

### Getting More Debug Information

```bash
# Maximum verbosity
ai-receptionist serve --log-level DEBUG

# Or set in .env:
LOG_LEVEL="DEBUG"
```

Debug logs show every STT transcript, every Claude tool call, every TTS request, and every database write.
