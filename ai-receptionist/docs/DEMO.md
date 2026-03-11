# AI Receptionist — Demo Guide

Get the AI receptionist running and fielding calls in under 10 minutes.

---

## Option A: Text Simulation (No phone, no API keys except Anthropic)

The fastest way to experience the AI receptionist is through the built-in text simulator. You "type" what a caller would say and see exactly how the AI responds — including tool calls, database writes, and logic.

### Prerequisites

- Python 3.11+
- An Anthropic API key (free trial available at console.anthropic.com)

### Steps

```bash
# 1. Clone and install
git clone https://github.com/your-org/ai-receptionist
cd ai-receptionist
pip install -e ".[dev]"

# 2. Set up minimal config
cat > .env << 'EOF'
BUSINESS_NAME="Acme Auto Repair"
BUSINESS_PHONE="+15551234567"
BUSINESS_HOURS_MON_FRI="8:00 AM - 6:00 PM"
BUSINESS_HOURS_SAT="9:00 AM - 2:00 PM"
BUSINESS_HOURS_SUN="Closed"
BUSINESS_TIMEZONE="America/New_York"
BUSINESS_ADDRESS="123 Main St, Springfield, IL"
OPERATOR_PHONE="+15559876543"
ANTHROPIC_API_KEY="sk-ant-your-key-here"
CALENDAR_PROVIDER="none"
DATABASE_URL="sqlite+aiosqlite:///./demo.db"
EOF

# 3. Run the simulator
ai-receptionist simulate
```

### Demo Conversation Scripts

Try these scenarios to see each feature in action:

---

#### Scenario 1: Book an Appointment

```
You:           I need to book an oil change
Receptionist:  I'd be happy to schedule an oil change! Could I get your name?
You:           Sarah Johnson
Receptionist:  Thanks Sarah! What day works best for you?
You:           How about this Friday?
Receptionist:  Let me check availability for Friday... [checks slots]
               I have 10:00 AM or 2:00 PM available. Which works for you?
You:           10 AM please
Receptionist:  Perfect! To confirm — an oil change for Sarah Johnson on Friday
               at 10:00 AM. Shall I book that?
You:           Yes please
Receptionist:  Done! Your confirmation number is ABCD1234. Is there anything else?
```

---

#### Scenario 2: Check Appointment Status

```
You:           I want to check my upcoming appointments
Receptionist:  Of course! I can look those up for you. What's your phone number?
You:           555-111-1111
Receptionist:  I found your upcoming appointment: Oil Change on Friday, March 15
               at 10:00 AM. Is there anything you'd like to change?
```

---

#### Scenario 3: Cancel an Appointment

```
You:           I need to cancel my appointment
Receptionist:  I can help with that. May I have your name or phone number?
You:           Sarah Johnson, 555-111-1111
Receptionist:  I found your oil change appointment for Friday at 10 AM.
               Are you sure you'd like to cancel?
You:           Yes
Receptionist:  Done, your appointment has been cancelled. Would you like to rebook
               for another time?
You:           No thank you
Receptionist:  No problem! Is there anything else I can help you with?
```

---

#### Scenario 4: Warranty Request

```
You:           I have a warranty issue with a product I bought
Receptionist:  I'm sorry to hear that! I'll get that logged for you.
               What product is having issues?
You:           My dishwasher, model DW-2000
Receptionist:  Got it. When did you purchase it?
You:           About 6 months ago, in September
Receptionist:  And what issue are you experiencing?
You:           It's leaking water from the door
Receptionist:  Understood. Do you have a serial number handy?
You:           It's SN-456789
Receptionist:  Thank you Sarah. I've logged your warranty request for the DW-2000
               dishwasher (door leak, SN-456789). Reference number: WR-ABCD1234.
               A team member will follow up with you soon. Anything else?
```

---

#### Scenario 5: Business Hours

```
You:           What are your hours?
Receptionist:  We're open Monday through Friday 8:00 AM to 6:00 PM,
               and Saturdays 9:00 AM to 2:00 PM. We're closed Sundays.
               Is there anything else I can help you with?
```

---

#### Scenario 6: Transfer to Human

```
You:           I want to speak to a real person
Receptionist:  Of course! Let me connect you with a team member.
               Please hold for just a moment.
               [Call would transfer to +15559876543]
```

---

#### Scenario 7: Rescheduling

```
You:           I need to move my appointment to next Monday
Receptionist:  I can help reschedule your appointment. What's your phone number?
You:           555-111-1111
Receptionist:  I see your oil change on Friday March 15 at 10 AM.
               You'd like to move it to Monday March 18?
You:           Yes
Receptionist:  Let me check Monday availability... I have 9 AM, 11 AM, or 2 PM
               open. Which works?
You:           11 AM
Receptionist:  To confirm — moving your oil change from Friday at 10 AM to
               Monday at 11 AM. Correct?
You:           Yes
Receptionist:  Done! Your appointment is now Monday March 18 at 11:00 AM.
               Anything else?
```

---

## Option B: Full Voice Demo (Requires Twilio + all API keys)

### Prerequisites

- All API keys configured (Twilio, Deepgram, ElevenLabs, Anthropic)
- ngrok installed: https://ngrok.com/download
- A Twilio phone number

### Steps

```bash
# 1. Configure everything
ai-receptionist init

# 2. Verify all integrations
ai-receptionist config check

# 3. Start the server (Terminal 1)
ai-receptionist serve --reload

# 4. Start ngrok (Terminal 2)
ai-receptionist ngrok --update-twilio
# This automatically updates your Twilio webhook URL

# 5. Call your Twilio phone number!
# The AI will answer and handle your call.
```

### What to Expect on a Live Call

1. Call connects — you hear the greeting within 2-3 seconds
2. Speak naturally — the AI transcribes your speech in real-time
3. Responses come back as natural speech (ElevenLabs voice)
4. The AI uses tools (database, calendar) in the background
5. At the end, everything is logged in the database

### Check Call Logs After

```bash
# See recent calls
ai-receptionist calls

# See full details for a call
ai-receptionist calls <call-id>

# See appointments
ai-receptionist appointments
```

---

## Option C: Demo with Calendar Integration

### Calendly Demo

```bash
# 1. Get your Calendly access token from:
#    https://calendly.com/integrations/api_webhooks

# 2. Get your user URI:
curl -H "Authorization: Bearer YOUR_TOKEN" \
     https://api.calendly.com/users/me

# 3. Get your event type URI:
curl -H "Authorization: Bearer YOUR_TOKEN" \
     https://api.calendly.com/event_types?user=YOUR_USER_URI

# 4. Configure
ai-receptionist config set CALENDAR_PROVIDER calendly
ai-receptionist config set CALENDLY_ACCESS_TOKEN your_token
ai-receptionist config set CALENDLY_USER_URI https://api.calendly.com/users/YOUR_UUID
ai-receptionist config set CALENDLY_EVENT_TYPE_URI https://api.calendly.com/event_types/YOUR_UUID

# 5. Test
ai-receptionist simulate
# Say: "I'd like to book an appointment for tomorrow at 2pm"
```

---

## Customization Quick Tips

### Change the voice

```bash
# Browse voices at https://elevenlabs.io/voice-library
# Find the Voice ID and set it:
ai-receptionist config set ELEVENLABS_VOICE_ID YOUR_VOICE_ID
```

### Change business info

```bash
ai-receptionist config set BUSINESS_NAME "Jane's Hair Salon"
ai-receptionist config set BUSINESS_HOURS_MON_FRI "10:00 AM - 7:00 PM"
ai-receptionist config set BUSINESS_ADDRESS "456 Oak Ave, Portland, OR"
```

### Enable SMS confirmations

```bash
ai-receptionist config set ENABLE_SMS_CONFIRMATIONS true
# (Requires Twilio configured)
```

---

## FAQ

**Q: Does the AI sound robotic?**
A: No — ElevenLabs produces near-human voice quality. The default Rachel voice is warm and professional.

**Q: How long until the AI responds after I speak?**
A: Typically 1-3 seconds. Deepgram detects end-of-speech, then Claude processes, then ElevenLabs synthesizes.

**Q: What if the caller says something unexpected?**
A: Claude handles open-ended conversation well. For truly unusual requests, it will offer to transfer to a human.

**Q: Can I customize what the AI says?**
A: Yes — edit `src/ai_receptionist/agent/prompts.py` to change the system prompt and personality.

**Q: Does it work in languages other than English?**
A: Deepgram supports 30+ languages. Set `DEEPGRAM_LANGUAGE` to your target language code (e.g., `es` for Spanish).

**Q: Can multiple calls happen simultaneously?**
A: Yes — each call gets its own agent instance and conversation state.
