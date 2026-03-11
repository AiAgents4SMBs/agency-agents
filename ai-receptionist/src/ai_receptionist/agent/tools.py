"""Tool definitions for the Claude receptionist agent.

All tools are defined as Anthropic tool schemas. The actual implementation
lives in the ToolExecutor class, which has access to the DB session and
calendar integration.
"""

from __future__ import annotations

# ── Tool schemas (passed to Claude's API) ─────────────────────────────────────

TOOL_DEFINITIONS = [
    {
        "name": "get_customer_info",
        "description": (
            "Look up a customer by their phone number. Returns their name, "
            "email, and any notes. Call this early in the conversation to "
            "personalize the interaction."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "phone_number": {
                    "type": "string",
                    "description": "The caller's phone number in E.164 format (e.g. +15551234567)",
                }
            },
            "required": ["phone_number"],
        },
    },
    {
        "name": "update_customer_info",
        "description": "Update or create a customer record with their name, email, or notes.",
        "input_schema": {
            "type": "object",
            "properties": {
                "phone_number": {"type": "string"},
                "name": {"type": "string"},
                "email": {"type": "string"},
                "notes": {"type": "string"},
            },
            "required": ["phone_number"],
        },
    },
    {
        "name": "get_available_slots",
        "description": (
            "Get available appointment slots for a specific date. "
            "Returns a list of available times the customer can choose from."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "date": {
                    "type": "string",
                    "description": "Date to check in YYYY-MM-DD format",
                },
                "service_type": {
                    "type": "string",
                    "description": "Type of service/appointment (e.g. 'oil change', 'haircut')",
                },
                "duration_minutes": {
                    "type": "integer",
                    "description": "Expected duration of the appointment in minutes",
                    "default": 60,
                },
            },
            "required": ["date"],
        },
    },
    {
        "name": "book_appointment",
        "description": (
            "Book an appointment for a customer. Only call this after confirming "
            "the date, time, and service type with the caller."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "customer_phone": {"type": "string", "description": "Customer's phone number"},
                "customer_name": {"type": "string", "description": "Customer's full name"},
                "customer_email": {"type": "string", "description": "Customer's email (optional)"},
                "service_type": {"type": "string", "description": "Service to be performed"},
                "date": {"type": "string", "description": "Date in YYYY-MM-DD format"},
                "time": {"type": "string", "description": "Time in HH:MM format (24h)"},
                "duration_minutes": {"type": "integer", "default": 60},
                "notes": {"type": "string", "description": "Any special notes or requests"},
            },
            "required": ["customer_phone", "customer_name", "service_type", "date", "time"],
        },
    },
    {
        "name": "get_upcoming_appointments",
        "description": "Get a customer's upcoming appointments by their phone number.",
        "input_schema": {
            "type": "object",
            "properties": {
                "phone_number": {"type": "string"},
            },
            "required": ["phone_number"],
        },
    },
    {
        "name": "cancel_appointment",
        "description": (
            "Cancel an appointment. Only call this after the caller has "
            "confirmed they want to cancel."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "appointment_id": {
                    "type": "string",
                    "description": "The appointment ID to cancel",
                },
                "reason": {
                    "type": "string",
                    "description": "Reason for cancellation (optional)",
                },
            },
            "required": ["appointment_id"],
        },
    },
    {
        "name": "reschedule_appointment",
        "description": (
            "Reschedule an existing appointment to a new date and time. "
            "Confirm the new time with the caller before calling this."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "appointment_id": {"type": "string"},
                "new_date": {"type": "string", "description": "New date in YYYY-MM-DD format"},
                "new_time": {"type": "string", "description": "New time in HH:MM format (24h)"},
            },
            "required": ["appointment_id", "new_date", "new_time"],
        },
    },
    {
        "name": "log_warranty_request",
        "description": (
            "Log a warranty request or claim. Collect all relevant details from "
            "the caller before submitting."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "customer_phone": {"type": "string"},
                "customer_name": {"type": "string"},
                "product_name": {"type": "string", "description": "Name/model of the product"},
                "purchase_date": {"type": "string", "description": "When the product was purchased"},
                "serial_number": {"type": "string", "description": "Product serial number if available"},
                "issue_description": {"type": "string", "description": "Detailed description of the problem"},
                "priority": {
                    "type": "string",
                    "enum": ["low", "normal", "high", "urgent"],
                    "default": "normal",
                },
            },
            "required": ["customer_phone", "product_name", "issue_description"],
        },
    },
    {
        "name": "log_general_request",
        "description": (
            "Log any general request, inquiry, complaint, or feedback that "
            "doesn't fit other categories."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "customer_phone": {"type": "string"},
                "customer_name": {"type": "string"},
                "request_type": {
                    "type": "string",
                    "enum": [
                        "general_inquiry",
                        "complaint",
                        "feedback",
                        "price_inquiry",
                        "service_info",
                        "other",
                    ],
                },
                "title": {"type": "string", "description": "Brief title/subject"},
                "description": {"type": "string", "description": "Full description of the request"},
                "priority": {
                    "type": "string",
                    "enum": ["low", "normal", "high", "urgent"],
                    "default": "normal",
                },
            },
            "required": ["customer_phone", "request_type", "title", "description"],
        },
    },
    {
        "name": "transfer_to_human",
        "description": (
            "Transfer the call to a human team member. Use this when: "
            "(1) the caller explicitly asks to speak to a person, "
            "(2) the request is too complex for the AI to handle, "
            "(3) the caller is upset or frustrated, "
            "(4) there's an emergency."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "reason": {
                    "type": "string",
                    "description": "Why the call is being transferred",
                },
                "summary": {
                    "type": "string",
                    "description": "Brief summary of what the caller needs, for the human agent",
                },
            },
            "required": ["reason"],
        },
    },
    {
        "name": "send_sms_confirmation",
        "description": "Send an SMS confirmation to the caller's phone number.",
        "input_schema": {
            "type": "object",
            "properties": {
                "to_number": {"type": "string", "description": "Phone number to send SMS to"},
                "message": {"type": "string", "description": "The SMS message content"},
            },
            "required": ["to_number", "message"],
        },
    },
    {
        "name": "get_business_info",
        "description": (
            "Get business hours, address, or other information. "
            "Use this when a caller asks about hours, location, or services."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "info_type": {
                    "type": "string",
                    "enum": ["hours", "address", "contact", "all"],
                    "description": "Type of information to retrieve",
                }
            },
            "required": ["info_type"],
        },
    },
    {
        "name": "end_call",
        "description": (
            "End the call gracefully after the caller's needs have been met. "
            "Only call this when the conversation is naturally complete."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "summary": {
                    "type": "string",
                    "description": "Brief summary of what was accomplished on this call",
                }
            },
            "required": ["summary"],
        },
    },
]
