targetScope = 'resourceGroup'

@description('Region supporting the selected model and Foundry Browser Automation.')
param location string = resourceGroup().location

@description('Supported Playwright Workspaces region; may differ from the Foundry region.')
param playwrightLocation string = 'eastus'

@description('Object ID of the developer or service principal that will create and invoke the agent.')
param developerPrincipalId string

@allowed([
  'User'
  'ServicePrincipal'
  'Group'
])
param developerPrincipalType string = 'User'

param projectName string = 'browser-project'
param modelDeploymentName string = 'browser-model'
param modelName string = 'gpt-5.4'
param modelVersion string = '2026-03-05'
param modelSku string = 'GlobalStandard'

@minValue(1)
@description('Model quota capacity units; verify availability before deployment.')
param modelCapacity int = 10

param tags object = {
  application: 'foundry-browser-agent'
}

var suffix = uniqueString(resourceGroup().id)
var openAiUserRole = subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '5e0bd9bd-7b93-4f28-af87-19fc36ad61bd')
var foundryUserRole = subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '53ca6127-db72-4b80-b1b0-d745d6d5456d')
var playwrightRole = subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '78cf819f-0969-4ebe-8759-015c6efcd5bf')

resource account 'Microsoft.CognitiveServices/accounts@2025-06-01' = {
  name: 'foundry-${suffix}'
  location: location
  tags: tags
  kind: 'AIServices'
  sku: {
    name: 'S0'
  }
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    allowProjectManagement: true
    customSubDomainName: 'foundry-${suffix}'
    disableLocalAuth: true
    publicNetworkAccess: 'Enabled'
  }
}

resource project 'Microsoft.CognitiveServices/accounts/projects@2025-06-01' = {
  parent: account
  name: projectName
  location: location
  tags: tags
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    displayName: 'Browser automation project'
    description: 'Ordinary prompt agent with managed Browser Automation.'
  }
}

resource model 'Microsoft.CognitiveServices/accounts/deployments@2025-06-01' = {
  parent: account
  name: modelDeploymentName
  sku: {
    name: modelSku
    capacity: modelCapacity
  }
  properties: {
    model: {
      format: 'OpenAI'
      name: modelName
      version: modelVersion
    }
    versionUpgradeOption: 'NoAutoUpgrade'
  }
}

resource playwright 'Microsoft.LoadTestService/playwrightWorkspaces@2025-09-01' = {
  name: 'pw-${suffix}'
  location: playwrightLocation
  tags: tags
  properties: {
    localAuth: 'Disabled'
    regionalAffinity: 'Disabled'
  }
}

resource browserAccess 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(playwright.id, project.id, playwrightRole)
  scope: playwright
  properties: {
    principalId: project.identity.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: playwrightRole
  }
}

resource projectModelAccess 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(account.id, project.id, openAiUserRole)
  scope: account
  properties: {
    principalId: project.identity.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: openAiUserRole
  }
}

resource developerProjectAccess 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(project.id, developerPrincipalId, foundryUserRole)
  scope: project
  properties: {
    principalId: developerPrincipalId
    principalType: developerPrincipalType
    roleDefinitionId: foundryUserRole
  }
}

resource developerModelAccess 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(account.id, developerPrincipalId, openAiUserRole)
  scope: account
  properties: {
    principalId: developerPrincipalId
    principalType: developerPrincipalType
    roleDefinitionId: openAiUserRole
  }
}

var browserMcpEndpoint = '${replace(playwright.properties.dataplaneUri, '.api.playwright.microsoft.com', '.mcp.playwright.microsoft.com')}/mcp'

resource browserConnection 'Microsoft.CognitiveServices/accounts/projects/connections@2025-04-01-preview' = {
  parent: project
  name: 'browser-automation'
  // The service supports these fields; the ARM type catalog lags the connections API.
  properties: any({
    category: 'PlaywrightWorkspace'
    target: browserMcpEndpoint
    authType: 'ProjectManagedIdentity'
    audience: 'https://mcp.playwright.microsoft.com'
    metadata: {
      ResourceId: playwright.id
    }
  })
  dependsOn: [
    browserAccess
  ]
}

output FOUNDRY_PROJECT_ENDPOINT string = uri(account.properties.endpoints['AI Foundry API'], '/api/projects/${project.name}')
output FOUNDRY_MODEL_NAME string = model.name
output BROWSER_AUTOMATION_PROJECT_CONNECTION_ID string = browserConnection.id
output PLAYWRIGHT_WORKSPACE_ID string = playwright.id
