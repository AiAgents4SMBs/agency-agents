# Demo Guide

Get the AI Receptionist up and running — and handling calls — in 10 minutes.

This guide is written for anyone, technical or not. You do not need to understand Python or APIs to complete the text simulation demo. The full voice demo requires a few API accounts.

---

## Demo in 10 Minutes

There are three ways to demo, in order of complexity:

| Mode | Time | What You Need |
|---|---|---|
| [Text Simulation](#step-2-run-text-simulation) | 5 min | Anthropic API key only |
| [Full Voice Demo](#step-3-full-voice-demo) | 20 min | All API keys + Twilio number + ngrok |
| [With Calendar](#step-4-configure-a-calendar-integration) | +10 min | One of: Calendly, Google Calendar, Square |

Start with text simulation — it shows every feature of the AI without requiring any phone or audio setup.

---

## Prerequisites

What you need before starting:

**For text simulation (minimum):**
- Python 3.11 or higher installed on your computer
- An Anthropic API key — sign up free at [console.anthropic.com](https://console.anthropic.com)

**For full voice demo (additional):**
- A Twilio account with a phone number — [twilio.com](https://twilio.com) (free trial available)
- A Deepgram API key — [console.deepgram.com](https://console.deepgram.com) (free $200 credit)
- An ElevenLabs API key — [elevenlabs.io](https://elevenlabs.io) (free 10k chars/month)
- ngrok installed — [ngrok.com/download](https://ngrok.com/download)

---

## Step 1: Quick Install

Open a terminal and run:

```bash
git clone https://github.com/your-org/ai-receptionist.git
cd ai-receptionist
pip install -e ".[dev]"
```

Create a minimal configuration file with just your Anthropic key:

```bash
cat > .env << 'EOF'
BUSINESS_NAME="Acme Auto Repair"
BUSINESS_PHONE="+15551234567"
BUSINESS_HOURS_MON_FRI="8:00 AM - 6:00 PM"
BUSINESS_HOURS_SAT="9:00 AM - 2:00 PM"
BUSINESS_HOURS_SUN="Closed"
BUSINESS_TIMEZONE="America/New_York"
BUSINESS_ADDRESS="123 Main St, Springfield, IL 62701"
OPERATOR_PHONE="+15559876543"
ANTHROPIC_API_KEY="sk-ant-your-key-here"
CALENDAR_PROVIDER="none"
DATABASE_URL="sqlite+aiosqlite:///./demo.db"
EOF
```

Replace `sk-ant-your-key-here` with your actual Anthropic API key.

---

## Step 2: Run Text Simulation

Launch the text simulator:

```bash
ai-receptionist simulate
```

You'll see a welcome panel and an initial greeting from the AI:

```
╭─ AI Receptionist Simulator ──────────────────────────╮
│  Call Simulation                                      │
│  Simulated caller: Test Caller (+15559999999)         │
│  Type your messages. Press Ctrl+C to end.             │
╰───────────────────────────────────────────────────────╯

Receptionist: Thank you for calling Acme Auto Repair!
              This is our automated assistant.
              How can I help you today?

[Test Caller]>
```

Type your message and press Enter. The AI responds. Use Ctrl+C to end the session.

In simulation mode, tool calls are shown in dim text so you can see exactly what the AI is doing behind the scenes:

```
  → Tool: get_customer_info({"phone_number": "+15559999999"})
  ← Result: {"found": false}
  → Tool: get_available_slots({"date": "2024-03-15", "service_type": "oil change"})
  ← Result: ["10:00 AM", "2:00 PM", "4:00 PM"]
```

---

## Demo Scenarios

Copy and paste these conversation starters, then continue naturally. Each scenario demonstrates a different capability.

---

### Scenario 1: Book an Appointment

**What it demonstrates:** The full booking flow — collecting caller info, checking availability, confirming details, creating the appointment, and offering an SMS confirmation.

**Conversation starter:**
> "I'd like to book an appointment for next Monday at 2pm for an oil change"

**What to expect:**
1. The AI asks for your name (and possibly phone/email)
2. It checks availability for that day and time
3. It confirms the details before booking
4. It creates the appointment in the database (and external calendar if configured)
5. It offers to send an SMS confirmation
6. It provides a confirmation number

**Example exchange:**
```
You:           I'd like to book an appointment for next Monday at 2pm for an oil change
Receptionist:  I'd be happy to schedule that for you! Could I get your name?
You:           Sarah Johnson
Receptionist:  Thanks, Sarah. Let me check Monday's availability...
               I have 2:00 PM available. Does that work for an oil change?
You:           Yes, that's perfect
Receptionist:  Great! To confirm: an oil change for Sarah Johnson this Monday
               at 2:00 PM. Shall I book that?
You:           Yes please
Receptionist:  Done! Your confirmation number is A1B2C3D4. Would you like
               me to text that to you?
```

---

### Scenario 2: Cancel an Appointment

**What it demonstrates:** Looking up a customer's appointment by phone number, confirming the cancellation, and updating the record.

**Conversation starter:**
> "I need to cancel my appointment"

**What to expect:**
1. The AI asks for your name or phone number to find your appointment
2. It reads back the appointment details
3. It asks you to confirm the cancellation
4. It cancels and confirms

**Example exchange:**
```
You:           I need to cancel my appointment
Receptionist:  I can help with that. What's your name or phone number?
You:           Sarah Johnson
Receptionist:  I found your oil change appointment for Monday at 2:00 PM.
               Are you sure you'd like to cancel?
You:           Yes
Receptionist:  Done — your appointment has been cancelled.
               Is there anything else I can help you with?
You:           No, that's all
Receptionist:  No problem! Have a great day. Goodbye!
```

---

### Scenario 3: Log a Warranty Request

**What it demonstrates:** Collecting structured information (product, purchase date, serial number, issue description) and logging a warranty claim.

**Conversation starter:**
> "I have a warranty claim for my dishwasher — it stopped working completely"

**What to expect:**
1. The AI asks for details: product model, purchase date, serial number, description of the problem
2. It collects all required info before submitting
3. It logs the claim and provides a reference number
4. It lets you know someone will follow up

**Example exchange:**
```
You:           I have a warranty claim for my dishwasher, it stopped working completely
Receptionist:  I'm sorry to hear that! I'll log that for you.
               What's the model of the dishwasher?
You:           It's a Bosch Series 800, model SHPM88Z75N
Receptionist:  Got it. When did you purchase it?
You:           About 8 months ago, in July
Receptionist:  And can you describe the issue in more detail?
You:           It just doesn't turn on at all. No lights, nothing.
Receptionist:  Do you have a serial number on the unit?
You:           SN-78234567
Receptionist:  Thank you. I've logged your warranty request for the
               Bosch Series 800 (SN-78234567, purchased July 2024,
               does not power on). Reference number: WR-ABCD1234.
               A team member will contact you soon.
               Is there anything else?
```

---

### Scenario 4: Ask About Business Hours

**What it demonstrates:** Simple information retrieval — the AI looks up the configured business hours and answers naturally.

**Conversation starter:**
> "What are your business hours?"

**What to expect:**
The AI responds with your configured hours immediately.

**Example exchange:**
```
You:           What are your business hours?
Receptionist:  We're open Monday through Friday from 8:00 AM to 6:00 PM,
               and Saturdays from 9:00 AM to 2:00 PM.
               We're closed on Sundays.
               Is there anything else I can help you with?
```

**Try also:**
- "Are you open on Saturday?"
- "What time do you close today?"
- "Where are you located?"

---

### Scenario 5: Transfer to a Human

**What it demonstrates:** The AI gracefully hands off to a human operator when requested.

**Conversation starter:**
> "Can I speak to someone please? I have a complicated question"

**What to expect:**
1. The AI acknowledges the request immediately
2. It prepares a handoff summary
3. In simulation mode, it shows the number it would transfer to
4. On a live call, Twilio dials the `OPERATOR_PHONE` number

**Example exchange:**
```
You:           Can I speak to someone please? I have a complicated question
Receptionist:  Of course! Let me connect you with a team member right away.
               Please hold for just a moment.
               [Call would be transferred to +15559876543]
```

**Note:** The AI also proactively transfers when it detects frustration, complex issues it can't resolve, or emergency situations — without the caller having to ask.

---

### Scenario 6: Check Upcoming Appointments

**What it demonstrates:** Looking up a customer's existing appointments by phone number.

**Conversation starter:**
> "What appointments do I have coming up?"

**What to expect:**
1. The AI asks for your phone number to look you up
2. It reads back any upcoming appointments
3. It offers to cancel or reschedule

**Example exchange:**
```
You:           What appointments do I have coming up?
Receptionist:  I can look that up for you. What's your phone number?
You:           555-111-2222
Receptionist:  I found one upcoming appointment: an oil change for
               Monday March 18 at 2:00 PM. Would you like to make
               any changes to that?
You:           No, just wanted to confirm. Thanks!
Receptionist:  Great! Is there anything else I can help you with?
```

---

## Step 3: Full Voice Demo

This requires Twilio, Deepgram, ElevenLabs, and ngrok configured. See [SETUP.md](SETUP.md) for API key setup.

### Configure All Keys

Run the interactive setup wizard:

```bash
ai-receptionist init
```

Or set keys directly:

```bash
ai-receptionist config set TWILIO_ACCOUNT_SID ACxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
ai-receptionist config set TWILIO_AUTH_TOKEN your_auth_token
ai-receptionist config set TWILIO_PHONE_NUMBER "+15551234567"
ai-receptionist config set DEEPGRAM_API_KEY your_deepgram_key
ai-receptionist config set ELEVENLABS_API_KEY your_elevenlabs_key
```

Verify all keys are set:

```bash
ai-receptionist config check
```

All integrations should show "✓ Ready" (except Calendar and Transfer if you skipped those).

### Start the Server

**Terminal 1:**
```bash
ai-receptionist serve --reload
```

### Start ngrok and Connect Twilio

**Terminal 2:**
```bash
ai-receptionist ngrok --update-twilio
```

This starts ngrok and automatically updates your Twilio phone number's webhook to point to your local server.

You'll see:
```
ngrok URL: https://abc123def.ngrok.io
Twilio webhook updated to https://abc123def.ngrok.io/incoming-call
```

### Make the Call

Call your Twilio phone number from your mobile phone. You should hear:

> "Thank you for calling Acme Auto Repair! This is our automated assistant. How can I help you today?"

Speak naturally. Try any of the scenarios above. The AI understands normal speech, not just specific commands.

### What to Expect on a Live Call

| Stage | What Happens |
|---|---|
| Call connects | Greeting spoken within 2–3 seconds |
| You speak | Deepgram transcribes in real time |
| You pause | AI processes your utterance |
| AI thinks | Claude runs (with tool calls if needed) |
| AI responds | ElevenLabs generates speech and streams it |
| Call ends | Full transcript and summary saved to database |

Typical response time (pause to first word of AI response): **1.5–3 seconds**

### Check the Call Logs

After your call:

```bash
# See the call in the log
ai-receptionist calls

# See full details including transcript
ai-receptionist calls <call-id>

# See any appointments booked
ai-receptionist appointments
```

---

## Step 4: Configure a Calendar Integration

Without a calendar integration, appointments are recorded in the local database. To sync with an external calendar:

### Quick Calendly Setup

```bash
# 1. Get your access token from https://calendly.com/integrations/api_webhooks

# 2. Get your User URI
curl -H "Authorization: Bearer YOUR_TOKEN" https://api.calendly.com/users/me
# Note the "uri" field

# 3. Get your Event Type URI
curl -H "Authorization: Bearer YOUR_TOKEN" \
     "https://api.calendly.com/event_types?user=YOUR_USER_URI"
# Note the "uri" of the event type to use

# 4. Configure
ai-receptionist config set CALENDAR_PROVIDER calendly
ai-receptionist config set CALENDLY_ACCESS_TOKEN your_token
ai-receptionist config set CALENDLY_USER_URI https://api.calendly.com/users/YOUR_UUID
ai-receptionist config set CALENDLY_EVENT_TYPE_URI https://api.calendly.com/event_types/YOUR_UUID
```

Now when the AI books an appointment, it creates a real Calendly event. Availability is pulled from your Calendly scheduling settings.

See [INTEGRATIONS.md](INTEGRATIONS.md) for full setup guides for Google Calendar and Square Appointments.

---

## Expected Results for Each Demo Scenario

| Scenario | Database Record | External Calendar | SMS |
|---|---|---|---|
| Book appointment | Appointment created | Event created (if configured) | Sent (if Twilio configured) |
| Cancel appointment | Appointment status → Cancelled | Event deleted (if configured) | Sent (if Twilio configured) |
| Warranty request | WarrantyRequest created | — | Not sent |
| Business hours | — | — | — |
| Transfer to human | Call status → Transferred | — | — |
| Check appointments | Customer looked up | — | — |

---

## Customization Tips

### Change the Business Name and Hours

```bash
ai-receptionist config set BUSINESS_NAME "Jane's Hair Salon"
ai-receptionist config set BUSINESS_HOURS_MON_FRI "10:00 AM - 7:00 PM"
ai-receptionist config set BUSINESS_HOURS_SAT "9:00 AM - 5:00 PM"
ai-receptionist config set BUSINESS_ADDRESS "456 Oak Ave, Portland, OR 97201"
```

The AI's greeting and all responses automatically use the new values.

### Change the Voice

```bash
# Browse voices at https://elevenlabs.io/voice-library
# Find the Voice ID and set it:
ai-receptionist config set ELEVENLABS_VOICE_ID EXAVITQu4vr4xnSDxMaL  # Bella: warm, friendly
```

Popular voice IDs:
- `21m00Tcm4TlvDq8ikWAM` — Rachel (calm, professional — default)
- `EXAVITQu4vr4xnSDxMaL` — Bella (warm, friendly)
- `pNInz6obpgDQGcFmaJgB` — Adam (clear, authoritative)

### Simulate a Specific Caller

```bash
# Simulate with a known customer's phone number
ai-receptionist simulate --phone "+15551112222" --name "Sarah Johnson"

# The AI will look up this phone number in the database
# If you've booked appointments in a prior session, they'll appear
```

### Enable or Disable SMS Confirmations

```bash
ai-receptionist config set ENABLE_SMS_CONFIRMATIONS true   # on (default)
ai-receptionist config set ENABLE_SMS_CONFIRMATIONS false  # off
```

SMS confirmations require Twilio to be configured.

---

## FAQ

**Q: How realistic does the voice sound?**

ElevenLabs produces near-human voice quality. Most callers cannot tell it's AI. The default Rachel voice is clear, warm, and professional.

**Q: How long until the AI responds after I stop speaking?**

Typically 1.5–3 seconds. Deepgram detects the end of your speech (about 0.5s silence), Claude then processes the request (~0.5–1s), and ElevenLabs begins streaming audio (~0.5s). The AI can handle brief pauses mid-sentence without interrupting.

**Q: What if the caller says something unexpected or off-topic?**

Claude handles open-ended conversation well. For requests outside the AI's capabilities (very complex complaints, legal questions, emergencies), it transfers to a human. It will not make up information.

**Q: Can the AI handle accents?**

Deepgram nova-2 is trained on diverse accents and performs well on most English accents. Non-native English speakers are generally well-supported. For non-English languages, set `DEEPGRAM_LANGUAGE` to the appropriate code.

**Q: Can multiple people call at the same time?**

Yes — each inbound call gets its own independent agent instance with separate conversation state. The server handles concurrent calls up to your hardware limits. There is no per-call concurrency cap in the code.

**Q: What happens if the AI doesn't understand something?**

Claude will ask for clarification ("I'm sorry, could you repeat that?") or offer to transfer to a human. It will not pretend to understand something it did not.

**Q: Is the conversation recorded?**

A full text transcript is saved to the SQLite database after every call. Audio recording is disabled by default. To enable call recording (stores audio in Twilio): set `ENABLE_CALL_RECORDING=true`. Note this may have compliance implications in your jurisdiction.

**Q: Can I change what the AI says in its greeting?**

Yes — edit the `_speak_greeting` method in `src/ai_receptionist/agent/receptionist.py` for the greeting text, or modify the system prompt in `src/ai_receptionist/agent/prompts.py` to adjust the AI's overall personality and instructions.

**Q: Does it work for languages other than English?**

Change `DEEPGRAM_LANGUAGE` to your target language code (e.g., `es` for Spanish, `fr` for French). You will also need an ElevenLabs voice in that language and should translate the system prompt in `prompts.py`. Note that the business name, hours, and other config values are used verbatim in the AI's responses.

**Q: How much does it cost to run?**

Approximate costs per call-minute (at standard rates as of early 2025):
- Twilio: ~$0.0085/min (inbound voice) + $0.0075/SMS
- Deepgram nova-2: ~$0.0043/min
- ElevenLabs eleven_turbo_v2_5: ~$0.30/1,000 characters spoken (~1–2 min of conversation)
- Anthropic claude-sonnet-4-6: ~$0.003–0.015 per conversation turn

A typical 3-minute call costs roughly $0.05–0.15 in API fees.
