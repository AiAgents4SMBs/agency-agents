# API Reference — AI Receptionist

The server exposes a REST API for Twilio webhooks, WebSocket streams, and administration.

---

## Twilio Endpoints

### POST /incoming-call

Called by Twilio when a new inbound call arrives on your phone number.

**Request:** Twilio form-encoded POST body

| Field | Type | Description |
|-------|------|-------------|
| `CallSid` | string | Unique call identifier |
| `From` | string | Caller's phone number |
| `To` | string | Your Twilio number |
| `CallStatus` | string | `ringing`, `in-progress`, etc. |

**Response:** TwiML XML that connects the call to a media stream.

```xml
<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Connect>
        <Stream url="wss://your-server.com/ws/call/CA123">
            <Parameter name="call_sid" value="CA123"/>
        </Stream>
    </Connect>
</Response>
```

**Configure in Twilio:** Set your phone number's webhook to:
```
https://your-server.com/incoming-call
```

---

### WebSocket /ws/call/{call_sid}

Twilio connects here after receiving the `<Stream>` TwiML. Audio flows bidirectionally.

**Twilio → Server (incoming messages):**

```json
// Connected
{"event": "connected", "protocol": "Call", "version": "1.0.0"}

// Stream started
{"event": "start", "start": {"streamSid": "MZ...", "callSid": "CA...", "customParameters": {}}}

// Audio chunk
{"event": "media", "media": {"payload": "BASE64_MULAW_AUDIO"}}

// Call ended
{"event": "stop", "stop": {}}
```

**Server → Twilio (outgoing messages):**

```json
// Send audio to caller
{"event": "media", "streamSid": "MZ...", "media": {"payload": "BASE64_MULAW_AUDIO"}}

// Interrupt playback
{"event": "clear", "streamSid": "MZ..."}

// Mark position
{"event": "mark", "streamSid": "MZ...", "mark": {"name": "my-mark"}}
```

---

### POST /call-status

Twilio status callback for call state changes. Configure in your Twilio number settings as the "Call Status Callback URL".

**Request:** Twilio form-encoded

| Field | Description |
|-------|-------------|
| `CallSid` | Call identifier |
| `CallStatus` | `completed`, `busy`, `no-answer`, `failed` |
| `CallDuration` | Duration in seconds |

**Response:** `200 OK` plain text

---

### POST /transfer/{call_sid}

Trigger a call transfer for the given call SID. Returns TwiML to dial the operator.

**Parameters:**
- `call_sid` (path): The Twilio call SID

**Response:** TwiML XML

```xml
<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Say>Please hold while I connect you with a team member.</Say>
    <Dial callerId="+15550000001">
        <Number>+15559876543</Number>
    </Dial>
</Response>
```

---

## Administration Endpoints

### GET /health

Health check and configuration status.

**Response:**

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

---

### GET /calls

Return recent call logs.

**Query Parameters:**
- `limit` (optional, default: 20): Number of calls to return

**Response:**

```json
{
  "calls": [
    {
      "id": "uuid",
      "call_sid": "CA1234567890abcdef",
      "from_number": "+15551234567",
      "status": "completed",
      "duration_seconds": 87,
      "started_at": "2026-03-11T14:32:00+00:00",
      "summary": "Booked oil change appointment for March 15 at 10 AM"
    }
  ]
}
```

**Call statuses:** `active`, `completed`, `transferred`, `failed`, `voicemail`

---

### GET /calls/{call_id}

Return full details for a single call.

**Response:**

```json
{
  "id": "uuid",
  "call_sid": "CA1234567890abcdef",
  "from_number": "+15551234567",
  "status": "completed",
  "duration_seconds": 87,
  "started_at": "2026-03-11T14:32:00+00:00",
  "ended_at": "2026-03-11T14:33:27+00:00",
  "summary": "Booked oil change appointment",
  "transcript": "Caller: I need to book an oil change\nReceptionist: I'd be happy to help..."
}
```

**Errors:**
- `404 Not Found` — Call ID does not exist

---

### GET /appointments

List upcoming appointments.

**Query Parameters:**
- `phone` (optional): Filter by customer phone number (E.164 format)

**Response:**

```json
{
  "appointments": [
    {
      "id": "uuid",
      "service_type": "Oil Change",
      "scheduled_at": "2026-03-15T15:00:00+00:00",
      "status": "scheduled",
      "notes": "Synthetic oil requested"
    }
  ]
}
```

**Appointment statuses:** `scheduled`, `confirmed`, `cancelled`, `completed`, `no_show`, `rescheduled`

---

## Error Responses

All errors return JSON with an `error` or `detail` field:

```json
{"detail": "Call not found"}
```

| Status Code | Meaning |
|-------------|---------|
| 200 | Success |
| 400 | Bad request (missing config, invalid parameters) |
| 404 | Resource not found |
| 422 | Validation error |
| 500 | Internal server error (check logs) |
