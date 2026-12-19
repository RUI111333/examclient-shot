param([string]$WindowsMcpRoot = 'D:\LocalAI\Windows-MCP')

# Install the ExamClient CDP screenshot fallback into a Windows-MCP checkout/venv.
$ErrorActionPreference = 'Stop'
$vendor = Join-Path $WindowsMcpRoot '.venv\Lib\site-packages\windows_mcp\desktop'
if (-not (Test-Path -LiteralPath $vendor)) { throw "windows_mcp desktop dir not found: $vendor" }

Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'examclient_cdp.py') -Destination (Join-Path $vendor 'examclient_cdp.py') -Force
$target = Join-Path $vendor 'screenshot.py'
if (-not (Test-Path -LiteralPath (Join-Path $vendor 'screenshot.py.bak-20261215-examcdp'))) {
    Copy-Item -LiteralPath $target -Destination (Join-Path $vendor 'screenshot.py.bak-20261215-examcdp')
}
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'screenshot.py') -Destination $target -Force
Write-Host 'Windows-MCP ExamClient-CDP patch installed. Restart Windows-MCP / Cherry Studio.'
