"""Dock schema validation tests."""
import unittest
from unittest.mock import patch

from dock_bridge import handle, validate

ID64 = "ab" * 32
OP32 = "ff" * 16


class TestDockSchema(unittest.TestCase):
    def test_notification_no_id_never_calls_transport(self):
        with patch("dock_transport.call") as call:
            handle({"jsonrpc": "2.0", "method": "tools/call", "params": {"name":"dock_capabilities","arguments":{}}})
            call.assert_not_called()

    def test_capabilities_empty_params_ok(self):
        schema = "dock_capabilities"
        validate(schema, {})

    def test_validate_rejects_unknown_and_missing_fields(self):
        schema = "dock_submit_draft"
        with self.assertRaises(ValueError):
            validate(schema, {"goal": "x", "operation": OP32, "extra": 1})
        with self.assertRaises(ValueError):
            validate(schema, {"operation": OP32})

    def test_limit_bool_and_bounds(self):
        schema = "dock_list_jobs"
        validate(schema, {"limit": 1})
        validate(schema, {"limit": 20})
        for bad in (0, 21, True, False):
            with self.assertRaises(ValueError):
                validate(schema, {"limit": bad})
        validate(schema, {"cursor": 1})
        for bad in (0, -3):
            with self.assertRaises(ValueError):
                validate(schema, {"cursor": bad})

    def test_hex_id_64_lowercase(self):
        for method in ("dock_inspect_job", "dock_get_receipt"):
            schema = method
            validate(schema, {"id": ID64})
            with self.assertRaises(ValueError):
                validate(schema, {"id": ID64.upper()})
            with self.assertRaises(ValueError):
                validate(schema, {"id": "ab" * 31})
            with self.assertRaises(ValueError):
                validate(schema, {})

    def test_bad_hex_rejected(self):
        schema = "dock_inspect_job"
        for bad in ("gg" * 32, ID64 + "a", "0G" * 32):
            with self.assertRaises(ValueError):
                validate(schema, {"id": bad})

    def test_submit_draft_goal_operation(self):
        schema = "dock_submit_draft"
        validate(schema, {"goal": "migrate", "operation": OP32})
        for bad in ("", "   ", "x" * 2001):
            with self.assertRaises(ValueError):
                validate(schema, {"goal": bad, "operation": OP32})
        for bad in ("AB" * 32, "ab" * 31, "gg" * 32):
            with self.assertRaises(ValueError):
                validate(schema, {"goal": "x", "operation": bad})


if __name__ == "__main__":
    unittest.main()
