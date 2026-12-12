"""#80: the API runs web_search and web_fetch itself; their calls and errors must show in the run log."""
import os
import sys
import unittest
from types import SimpleNamespace as NS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))
import ai  # noqa: E402
import jobs  # noqa: E402


class WebEventsTest(unittest.TestCase):
    def test_calls_and_errors_are_logged(self):
        content = [NS(type="text", text="Looking for breakfasts"),
                   NS(type="server_tool_use", name="web_search", input={"query": "oat breakfast"}),
                   NS(type="web_search_tool_result", content={"type": "web_search_tool_result_error", "error_code": "invalid_tool_input"}),
                   NS(type="server_tool_use", name="web_fetch", input={"url": "https://example.org/r"}),
                   NS(type="web_fetch_tool_result", content=NS(type="web_fetch_tool_error", error_code="url_not_accessible")),
                   NS(type="web_search_tool_result", content=[NS(type="web_search_result", url="https://a")])]
        self.assertEqual(ai.web_events(content), [
            ("web", 'web_search {"query": "oat breakfast"}'),
            ("web-error", "web_search: invalid_tool_input"),
            ("web", 'web_fetch {"url": "https://example.org/r"}'),
            ("web-error", "web_fetch: url_not_accessible")])

    def test_prompt_tells_the_model_to_retry(self):
        self.assertIn("three failed tries", jobs.WEB_ANTHROPIC)


if __name__ == "__main__":
    unittest.main()
