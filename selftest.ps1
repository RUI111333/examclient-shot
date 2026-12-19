param([int]$Port = 9222)

$ErrorActionPreference = 'Stop'
$dir = $PSScriptRoot
$py = 'C:\Users\1\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe'
if (-not (Test-Path -LiteralPath $py)) { $py = 'python' }
$node = 'node'
$shotDir = [Environment]::GetFolderPath('Desktop')

New-Item -ItemType Directory -Force -Path (Join-Path $dir 'logs'), $shotDir | Out-Null
$out = Join-Path $dir 'logs\selftest.mock.out.log'
$err = Join-Path $dir 'logs\selftest.mock.err.log'
$env:QTWEBENGINE_REMOTE_DEBUGGING = "$Port"
$p = Start-Process -FilePath $py -ArgumentList ('"' + (Join-Path $dir 'mock\examclient_mock.py') + '"') `
  -WorkingDirectory (Join-Path $dir 'mock') -PassThru -RedirectStandardOutput $out -RedirectStandardError $err -WindowStyle Normal

try {
  $ok = $false
  for ($i = 0; $i -lt 40; $i++) {
    Start-Sleep -Milliseconds 500
    try { $null = Invoke-WebRequest "http://127.0.0.1:$Port/json/list" -UseBasicParsing -TimeoutSec 2; $ok = $true; break } catch {}
  }
  if (-not $ok) { throw "CDP endpoint did not come up on port $Port" }

  & $node (Join-Path $dir 'shot.mjs') --port $Port --out (Join-Path $shotDir 'selftest-off.png')
  & $node (Join-Path $dir 'shot.mjs') --port $Port --eval "window.setAntiScreenshot(true); 'toggled on'"
  Start-Sleep -Milliseconds 800
  & $node (Join-Path $dir 'shot.mjs') --port $Port --out (Join-Path $shotDir 'selftest-on.png')
  Write-Host '--- mock log tail'
  Get-Content $out -Tail 8
} finally {
  Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
}
