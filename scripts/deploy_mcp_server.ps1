# Deploy the MCP server (deadline tool) to Azure Functions.
#
# Usage (from the project folder):
#     .\scripts\deploy_mcp_server.ps1
#
# 1. Copies mcp_server/ + the tested src/deadline_tool.py + data/federal_holidays.csv
#    into build/mcp_server/ (so there is only one copy of the tool's source code)
# 2. Zips it and deploys it; Azure installs requirements.txt (remote build)

$ErrorActionPreference = "Stop"
$az = "C:\Program Files\Microsoft SDKs\Azure\CLI2\wbin\az.cmd"
$rg = "rg-complaint-copilot"
$app = "complaint-copilot-mcp-6406"

$root = Split-Path -Parent $PSScriptRoot
$build = Join-Path $root "build\mcp_server"
$zip = Join-Path $root "build\mcp_server.zip"

# Step 1: build folder
if (Test-Path $build) { Remove-Item -Recurse -Force $build }
New-Item -ItemType Directory -Force $build | Out-Null
Copy-Item (Join-Path $root "mcp_server\*") $build
Copy-Item (Join-Path $root "src\deadline_tool.py") $build
Copy-Item (Join-Path $root "data\federal_holidays.csv") $build
Write-Host "Package contents:"; Get-ChildItem $build | ForEach-Object { Write-Host "  " $_.Name }

# Step 2: zip and deploy
if (Test-Path $zip) { Remove-Item -Force $zip }
Compress-Archive -Path (Join-Path $build "*") -DestinationPath $zip
& $az functionapp deployment source config-zip --resource-group $rg --name $app --src $zip --build-remote true
