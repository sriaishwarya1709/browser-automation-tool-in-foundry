import importlib.util
import os
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch


spec = importlib.util.spec_from_file_location(
    "browser_agent", Path(__file__).resolve().parents[1] / "agent" / "main.py"
)
agent = importlib.util.module_from_spec(spec)
spec.loader.exec_module(agent)


class AgentTests(unittest.TestCase):
    @patch.dict(os.environ, {
        "FOUNDRY_MODEL_NAME": "test-model",
        "BROWSER_AUTOMATION_PROJECT_CONNECTION_ID":
            "/subscriptions/sub/resourceGroups/rg/providers/Microsoft.CognitiveServices/"
            "accounts/account/projects/project/connections/browser",
    })
    def test_create_persists_browser_tool_and_endpoint(self):
        client = MagicMock()
        client.agents.create_version.return_value.version = "7"
        self.assertEqual(agent.create_agent(client, "browser-assistant"), "7")
        definition = client.agents.create_version.call_args.kwargs["definition"]
        wire = definition.as_dict()
        self.assertEqual(wire["model"], "test-model")
        self.assertEqual(wire["tools"][0]["type"], "browser_automation")
        self.assertEqual(
            wire["tools"][0]["browser_automation"]["connection"]["project_connection_id"],
            os.environ["BROWSER_AUTOMATION_PROJECT_CONNECTION_ID"],
        )
        endpoint = client.agents.update_details.call_args.kwargs["agent_endpoint"].as_dict()
        rule = endpoint["version_selector"]["version_selection_rules"][0]
        self.assertEqual(rule["agent_version"], "7")
        self.assertEqual(rule["traffic_percentage"], 100)
        client.agents.delete_version.assert_not_called()

    def test_run_requires_browser_tool(self):
        client = MagicMock()
        openai = client.get_openai_client.return_value.__enter__.return_value
        stream = openai.responses.create.return_value.__enter__.return_value
        stream.__iter__.return_value = iter([SimpleNamespace(type="response.completed")])
        agent.run_agent(client, "browser-assistant", "Visit https://example.com")
        client.get_openai_client.assert_called_once_with(agent_name="browser-assistant")
        self.assertEqual(openai.responses.create.call_args.kwargs["tool_choice"], "required")

    def test_stream_failures_and_truncation_are_not_success(self):
        for event_type in ("error", "response.failed", "response.incomplete"):
            with self.subTest(event_type=event_type), self.assertRaises(RuntimeError):
                agent.consume_stream([SimpleNamespace(type=event_type, message="test failure")])
        with self.assertRaisesRegex(RuntimeError, "without a completed"):
            agent.consume_stream([])

    @patch("builtins.print")
    def test_action_logs_omit_arguments_and_session_secrets(self, output):
        agent.consume_stream([
            SimpleNamespace(
                type="response.output_item.done",
                item=SimpleNamespace(
                    type="remote_function_call", name="browser_navigate",
                    arguments='{"browserSessionId": "secret", "url": "sensitive"}',
                ),
            ),
            SimpleNamespace(type="response.completed"),
        ])
        output.assert_called_once_with("Browser action: browser_navigate")

    def test_endpoint_rejects_non_foundry_destinations(self):
        for endpoint in (
            "http://account.services.ai.azure.com/api/projects/project",
            "https://example.com/api/projects/project",
            "https://account.services.ai.azure.com/api/projects/",
            "https://account.services.ai.azure.com/api/projects/project?redirect=example.com",
        ):
            with self.subTest(endpoint=endpoint), patch.dict(
                os.environ, {"FOUNDRY_PROJECT_ENDPOINT": endpoint}
            ), self.assertRaises(ValueError):
                agent.project_endpoint()


if __name__ == "__main__":
    unittest.main()
