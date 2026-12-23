# Foundry Browser Automation prompt agent

An ordinary Microsoft Foundry **prompt agent** using the managed **Browser
Automation** tool, backed by Azure Playwright Workspaces. There is no custom
hosted-agent runtime, container, Copilot harness, or local browser installation.

`infra\main.bicep` creates a Foundry account and project, a model deployment, a
Playwright workspace, a Browser Automation project connection, and scoped RBAC.
`agent\main.py` creates a persistent agent version, configures its Responses
endpoint, and invokes it. Running `create` again creates another version and
routes the agent endpoint to it; running `run` does not create or delete agents.

## Prerequisites

- Python 3.10+ and Azure CLI with Bicep installed.
- An Azure subscription with model quota. The deployer needs resource creation
  permissions plus role-assignment write permissions (for example, Contributor
  and Role Based Access Control Administrator) on the target resource group.
- Registered `Microsoft.CognitiveServices` and `Microsoft.LoadTestService`
  resource providers.
- Regions supporting Foundry Browser Automation, your model/version/SKU, and
  Playwright Workspaces. The parameter file uses `eastus2` for Foundry and
  `eastus` for Playwright. Confirm availability and quota before deploying.

The model defaults to `gpt-5.4`, version `2026-03-05`, GlobalStandard capacity 10.
Change the parameters to a model/version supported by Browser Automation in
your subscription. Capacity units depend on the model; they are not browser
concurrency limits. GlobalStandard may process inference outside the resource's
region; use an appropriate supported SKU if data residency is required.

## 1. Deploy infrastructure

Run these commands from the workspace root in PowerShell. Deployment is manual;
generating this project does not create Azure resources or incur Azure charges.

```powershell
az login
az account set --subscription '<subscription-id>'
$env:AZURE_PRINCIPAL_ID = az ad signed-in-user show --query id -o tsv

az group create --name rg-foundry-browser --location eastus2
az deployment group what-if --resource-group rg-foundry-browser --template-file .\infra\main.bicep --parameters .\infra\main.bicepparam
az deployment group create --name browser-agent --resource-group rg-foundry-browser --template-file .\infra\main.bicep --parameters .\infra\main.bicepparam
```

For service-principal deployments, set `AZURE_PRINCIPAL_ID` to its **object ID**,
not application/client ID, and set `developerPrincipalType = 'ServicePrincipal'`
in the parameter file. Group assignments are also supported.

The project identity receives Playwright Workspace Contributor **only on its
workspace**, and OpenAI User on the Foundry account. The developer receives
Foundry User on the project and OpenAI User on the account. Local/API-key
authentication is disabled for both services. The connection uses the project
managed identity with the Playwright MCP audience, not a Playwright access token.
Allow time for RBAC propagation before creating or running the agent.

The connections API supports `ProjectManagedIdentity` and `audience`, but its
published ARM type catalog does not yet describe them. The Bicep connection
properties use `any()` specifically for this schema gap, following the service
configuration used by Microsoft's Browser Automation sample.

## 2. Configure Python

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r .\requirements.txt
Copy-Item .env.example .env

$outputs = az deployment group show --name browser-agent --resource-group rg-foundry-browser --query properties.outputs -o json | ConvertFrom-Json
$env:FOUNDRY_PROJECT_ENDPOINT = $outputs.FOUNDRY_PROJECT_ENDPOINT.value
$env:FOUNDRY_MODEL_NAME = $outputs.FOUNDRY_MODEL_NAME.value
$env:BROWSER_AUTOMATION_PROJECT_CONNECTION_ID = $outputs.BROWSER_AUTOMATION_PROJECT_CONNECTION_ID.value
```

Alternatively, copy these three output values into `.env` for future terminals.
`FOUNDRY_AGENT_NAME` defaults to `browser-assistant`. `.env` is ignored by Git.
`DefaultAzureCredential` uses your Azure login locally and supports managed
identity in deployed applications; the runtime identity needs the same scoped
Foundry/model permissions as the developer.

## 3. Create and run

```powershell
.\.venv\Scripts\python.exe .\agent\main.py create
.\.venv\Scripts\python.exe .\agent\main.py run "Visit https://example.com and report its page title and visible description. Use the browser results."
```

The agent and endpoint remain in Foundry after the process exits. The CLI
requires tool use and reports browser action names, response text, and failures.
Browser runs may take several minutes. Failed or incomplete responses and
interrupted streams cause a nonzero exit; SDK/authentication errors are not hidden.

F5 configurations in `.vscode\launch.json` debug the Python client with the
workspace virtual environment. Install the VS Code Python Debugger extension.
This is a remotely executed prompt agent, not a local hosted server; local Agent
Inspector hosting does not apply.

## Safety and scope

- Default instructions allow read-only public-site browsing. They prohibit
  sign-in, form submission, purchases, uploads/downloads, arbitrary browser code,
  and other consequential actions. These are **model instructions, not a
  security boundary**. Do not use this starter for untrusted users, sensitive
  websites, or write operations without enforced tool restrictions and approval.
- Pages are treated as untrusted data. The agent should cite observed URLs,
  report failures, and close browser sessions. Verify results and session cleanup;
  instructions cannot guarantee either.
- Output can contain a sensitive **Live View URL**, even though final-answer
  instructions prohibit it. Run only in a trusted terminal. Do not persist,
  share, or paste raw output into logs or tickets.
- This is a public-endpoint development setup with Entra authentication.
  Private networking, restricted browser egress, session recording, and
  production monitoring are not configured.
- Model inference and managed browser sessions incur charges. Use a dedicated
  resource group; removing the generated files does not remove Azure resources.
  Delete the dedicated resource group in Azure when finished, after reviewing
  its contents. This removes its agents and other resources.

## Local checks

```powershell
az bicep build --file .\infra\main.bicep --stdout > $null
.\.venv\Scripts\python.exe -m unittest discover -s .\tests -v
```

Offline checks do not prove Azure region/model availability, permissions,
connection readiness, or successful browser execution. After deployment,
run the example task and verify actual browser actions and page-derived results.

## References

- [Browser Automation overview](https://learn.microsoft.com/azure/foundry/agents/how-to/tools/browser-automation)
- [Prompt-agent quickstart](https://learn.microsoft.com/azure/foundry/agents/how-to/tools/browser-automation-prompt-agent-quickstart)
- [Microsoft's identity-based Browser Automation infrastructure sample](https://github.com/microsoft-foundry/foundry-samples/tree/main/samples/cli/prompt-agents/microsoft-copilot-harness/browser-automation-blog-research)
