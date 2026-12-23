import argparse
import os
from pathlib import Path
from typing import Iterable
from urllib.parse import urlparse

from azure.ai.projects import AIProjectClient
from azure.ai.projects.models import (
    AgentEndpointConfig,
    BrowserAutomationTool,
    BrowserAutomationToolConnectionParameters,
    BrowserAutomationToolParameters,
    FixedRatioVersionSelectionRule,
    PromptAgentDefinition,
    ProtocolConfiguration,
    ResponsesProtocolConfiguration,
    VersionSelector,
)
from azure.identity import DefaultAzureCredential
from dotenv import load_dotenv


ROOT = Path(__file__).resolve().parents[1]


def required_env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise ValueError(f"Set {name} in the environment or {ROOT / '.env'}.")
    return value


def project_endpoint() -> str:
    endpoint = required_env("FOUNDRY_PROJECT_ENDPOINT").rstrip("/")
    parsed = urlparse(endpoint)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or not parsed.hostname.endswith(".services.ai.azure.com")
        or not parsed.path.startswith("/api/projects/")
        or len(parsed.path.split("/")) != 4
        or not parsed.path.split("/")[-1]
        or parsed.query
        or parsed.fragment
        or parsed.username
        or parsed.password
        or parsed.port
    ):
        raise ValueError("FOUNDRY_PROJECT_ENDPOINT must be an Azure Foundry project HTTPS endpoint.")
    return endpoint


def create_agent(client: AIProjectClient, name: str) -> str:
    connection_id = required_env("BROWSER_AUTOMATION_PROJECT_CONNECTION_ID")
    if not connection_id.startswith("/subscriptions/") or "/connections/" not in connection_id:
        raise ValueError("BROWSER_AUTOMATION_PROJECT_CONNECTION_ID must be the full ARM connection ID.")
    definition = PromptAgentDefinition(
        model=required_env("FOUNDRY_MODEL_NAME"),
        instructions=(Path(__file__).with_name("instructions.txt")).read_text(encoding="utf-8"),
        tools=[
            BrowserAutomationTool(
                browser_automation=BrowserAutomationToolParameters(
                    connection=BrowserAutomationToolConnectionParameters(
                        project_connection_id=connection_id,
                    ),
                ),
            ),
        ],
    )
    version = client.agents.create_version(agent_name=name, definition=definition)
    # Persist the endpoint routing too; the SDK sample helper deletes its version on exit.
    client.agents.update_details(
        agent_name=name,
        agent_endpoint=AgentEndpointConfig(
            version_selector=VersionSelector(
                version_selection_rules=[
                    FixedRatioVersionSelectionRule(
                        agent_version=version.version,
                        traffic_percentage=100,
                    ),
                ],
            ),
            protocol_configuration=ProtocolConfiguration(responses=ResponsesProtocolConfiguration()),
        ),
    )
    return version.version


def consume_stream(events: Iterable) -> None:
    completed = False
    for event in events:
        if event.type == "response.output_item.done":
            if event.item.type == "remote_function_call":
                print(f"Browser action: {event.item.name}")
        elif event.type == "response.output_text.done":
            # Text can include sensitive Live View URLs; use a trusted terminal only.
            print(event.text)
        elif event.type in {"error", "response.failed", "response.incomplete"}:
            response = getattr(event, "response", None)
            detail = (
                getattr(event, "message", None)
                or getattr(response, "error", None)
                or getattr(response, "incomplete_details", None)
            )
            raise RuntimeError(f"Agent run failed ({event.type}): {detail}")
        elif event.type == "response.completed":
            completed = True
    if not completed:
        raise RuntimeError("The response stream ended without a completed response.")


def run_agent(client: AIProjectClient, name: str, task: str) -> None:
    with client.get_openai_client(agent_name=name) as openai_client:
        with openai_client.responses.create(
            input=task,
            stream=True,
            tool_choice="required",
        ) as stream:
            consume_stream(stream)


def main() -> None:
    parser = argparse.ArgumentParser(description="Create or invoke a Foundry Browser Automation prompt agent.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("create", help="Persist a new agent version and route its endpoint to it.")
    run = commands.add_parser("run", help="Run a read-only browser task using the persisted agent.")
    run.add_argument("task", help="A public-site browsing task with a URL.")
    args = parser.parse_args()
    load_dotenv(ROOT / ".env")
    name = os.environ.get("FOUNDRY_AGENT_NAME", "browser-assistant").strip()
    if not name:
        parser.error("FOUNDRY_AGENT_NAME must not be blank.")
    with (
        DefaultAzureCredential() as credential,
        AIProjectClient(endpoint=project_endpoint(), credential=credential) as client,
    ):
        if args.command == "create":
            version = create_agent(client, name)
            print(f"Created {name}, version {version}; endpoint routing saved.")
        else:
            run_agent(client, name, args.task)


if __name__ == "__main__":
    main()
