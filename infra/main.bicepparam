using './main.bicep'

param location = 'eastus2'
param playwrightLocation = 'eastus'
param developerPrincipalId = readEnvironmentVariable('AZURE_PRINCIPAL_ID')
param modelName = 'gpt-5.4'
param modelVersion = '2026-03-05'
param modelCapacity = 10
