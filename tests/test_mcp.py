"""Transport-level checks: app functions must be reached through MCP clients."""
import unittest

from mcp_lab.client import invoke, parsed_result, sanitize_arguments


class MCPIntegrationTests(unittest.TestCase):
    def test_stdio_calculation_and_protocol_trace(self):
        result = invoke("stdio", "calculate_bmi", {"weight_kg": 70, "height_cm": 170})
        self.assertEqual(parsed_result(result["answer"])["value"], 24.2)
        methods = [entry["packet"].get("method") for entry in result["trace"]]
        self.assertIn("initialize", methods)
        self.assertIn("tools/list", methods)
        self.assertIn("tools/call", methods)

    def test_http_calculation(self):
        result = invoke("network", "network_gcs", {"eye": 4, "verbal": 5, "motor": 6})
        self.assertEqual(parsed_result(result["answer"])["value"], 15)
        self.assertGreaterEqual(len(result["tools"]), 5)

    def test_sanitizer_converts_and_rejects_out_of_bounds(self):
        schema = {"properties": {"weight_kg": {"type": "number", "exclusiveMinimum": 0, "maximum": 500}}}
        clean, warnings = sanitize_arguments(schema, {"weight_kg": "70,5"})
        self.assertEqual(clean["weight_kg"], 70.5)
        self.assertEqual(warnings, [])
        _, warnings = sanitize_arguments(schema, {"weight_kg": "-1"})
        self.assertTrue(warnings)


if __name__ == "__main__":
    unittest.main()
