"""
Tests for ai_receptionist.agent.tools.TOOL_DEFINITIONS.

Covers:
- All expected tool names are present
- Every tool has the required top-level keys: name, description, input_schema
- Each input_schema has type="object" and a properties dict
- Required fields declared in each schema are present in properties
- Specific schema checks: transfer_to_human requires "reason", book_appointment
  requires customer_phone/customer_name/service_type/date/time
"""

from __future__ import annotations

import pytest

from ai_receptionist.agent.tools import TOOL_DEFINITIONS


# ---------------------------------------------------------------------------
# Expected tool set
# ---------------------------------------------------------------------------

EXPECTED_TOOL_NAMES = {
    "get_customer_info",
    "update_customer_info",
    "get_available_slots",
    "book_appointment",
    "get_upcoming_appointments",
    "cancel_appointment",
    "reschedule_appointment",
    "log_warranty_request",
    "log_general_request",
    "transfer_to_human",
    "send_sms_confirmation",
    "get_business_info",
    "end_call",
}


class TestToolDefinitionsCompleteness:
    def test_tool_definitions_is_a_list(self):
        assert isinstance(TOOL_DEFINITIONS, list)

    def test_all_expected_tools_present(self):
        names = {t["name"] for t in TOOL_DEFINITIONS}
        for expected in EXPECTED_TOOL_NAMES:
            assert expected in names, f"Missing tool: {expected}"

    def test_no_extra_unexpected_tools(self):
        """Ensure we haven't accidentally defined tools outside the expected set."""
        names = {t["name"] for t in TOOL_DEFINITIONS}
        for name in names:
            assert name in EXPECTED_TOOL_NAMES, f"Unexpected tool found: {name}"

    def test_tool_count_matches_expected(self):
        assert len(TOOL_DEFINITIONS) == len(EXPECTED_TOOL_NAMES)


class TestEachToolStructure:
    @pytest.mark.parametrize("tool", TOOL_DEFINITIONS, ids=lambda t: t.get("name", "unknown"))
    def test_tool_has_name(self, tool):
        assert "name" in tool
        assert isinstance(tool["name"], str)
        assert len(tool["name"]) > 0

    @pytest.mark.parametrize("tool", TOOL_DEFINITIONS, ids=lambda t: t.get("name", "unknown"))
    def test_tool_has_description(self, tool):
        assert "description" in tool
        assert isinstance(tool["description"], str)
        assert len(tool["description"]) > 0

    @pytest.mark.parametrize("tool", TOOL_DEFINITIONS, ids=lambda t: t.get("name", "unknown"))
    def test_tool_has_input_schema(self, tool):
        assert "input_schema" in tool
        schema = tool["input_schema"]
        assert isinstance(schema, dict)

    @pytest.mark.parametrize("tool", TOOL_DEFINITIONS, ids=lambda t: t.get("name", "unknown"))
    def test_input_schema_type_is_object(self, tool):
        assert tool["input_schema"]["type"] == "object"

    @pytest.mark.parametrize("tool", TOOL_DEFINITIONS, ids=lambda t: t.get("name", "unknown"))
    def test_input_schema_has_properties(self, tool):
        schema = tool["input_schema"]
        assert "properties" in schema
        assert isinstance(schema["properties"], dict)

    @pytest.mark.parametrize("tool", TOOL_DEFINITIONS, ids=lambda t: t.get("name", "unknown"))
    def test_required_fields_are_in_properties(self, tool):
        schema = tool["input_schema"]
        required = schema.get("required", [])
        properties = schema.get("properties", {})
        for field in required:
            assert field in properties, (
                f"Tool '{tool['name']}': required field '{field}' not in properties"
            )


class TestSpecificToolSchemas:
    def _get_tool(self, name: str) -> dict:
        for t in TOOL_DEFINITIONS:
            if t["name"] == name:
                return t
        pytest.fail(f"Tool '{name}' not found in TOOL_DEFINITIONS")

    def test_transfer_to_human_requires_reason(self):
        tool = self._get_tool("transfer_to_human")
        required = tool["input_schema"].get("required", [])
        assert "reason" in required

    def test_transfer_to_human_has_summary_property(self):
        tool = self._get_tool("transfer_to_human")
        assert "summary" in tool["input_schema"]["properties"]

    def test_book_appointment_required_fields(self):
        tool = self._get_tool("book_appointment")
        required = tool["input_schema"].get("required", [])
        for field in ("customer_phone", "customer_name", "service_type", "date", "time"):
            assert field in required, f"book_appointment should require '{field}'"

    def test_get_customer_info_requires_phone_number(self):
        tool = self._get_tool("get_customer_info")
        required = tool["input_schema"].get("required", [])
        assert "phone_number" in required

    def test_cancel_appointment_requires_appointment_id(self):
        tool = self._get_tool("cancel_appointment")
        required = tool["input_schema"].get("required", [])
        assert "appointment_id" in required

    def test_reschedule_appointment_required_fields(self):
        tool = self._get_tool("reschedule_appointment")
        required = tool["input_schema"].get("required", [])
        for field in ("appointment_id", "new_date", "new_time"):
            assert field in required

    def test_log_warranty_request_required_fields(self):
        tool = self._get_tool("log_warranty_request")
        required = tool["input_schema"].get("required", [])
        for field in ("customer_phone", "product_name", "issue_description"):
            assert field in required

    def test_log_general_request_required_fields(self):
        tool = self._get_tool("log_general_request")
        required = tool["input_schema"].get("required", [])
        for field in ("customer_phone", "request_type", "title", "description"):
            assert field in required

    def test_get_business_info_requires_info_type(self):
        tool = self._get_tool("get_business_info")
        required = tool["input_schema"].get("required", [])
        assert "info_type" in required

    def test_get_business_info_info_type_has_enum(self):
        tool = self._get_tool("get_business_info")
        props = tool["input_schema"]["properties"]
        assert "enum" in props["info_type"]
        assert "all" in props["info_type"]["enum"]
        assert "hours" in props["info_type"]["enum"]

    def test_end_call_requires_summary(self):
        tool = self._get_tool("end_call")
        required = tool["input_schema"].get("required", [])
        assert "summary" in required

    def test_send_sms_required_fields(self):
        tool = self._get_tool("send_sms_confirmation")
        required = tool["input_schema"].get("required", [])
        assert "to_number" in required
        assert "message" in required

    def test_get_available_slots_required_date(self):
        tool = self._get_tool("get_available_slots")
        required = tool["input_schema"].get("required", [])
        assert "date" in required

    def test_get_upcoming_appointments_requires_phone(self):
        tool = self._get_tool("get_upcoming_appointments")
        required = tool["input_schema"].get("required", [])
        assert "phone_number" in required

    def test_log_warranty_priority_has_enum(self):
        tool = self._get_tool("log_warranty_request")
        props = tool["input_schema"]["properties"]
        assert "enum" in props["priority"]
        for level in ("low", "normal", "high", "urgent"):
            assert level in props["priority"]["enum"]
