param([int]$Port = 9222)

# Empirical ExamClient is a PyQt6 / Qt 6.11.2 QtWebEngine app.
# Qt WebEngine reads QTWEBENGINE_REMOTE_DEBUGGING at startup and exposes a
# Chrome DevTools Protocol endpoint on the loopback interface.
$exe = 'C:\Program Files\ExamClient\ExamClient.exe'
if (-not (Test-Path -LiteralPath $exe)) { throw "Not found: $exe" }

$env:QTWEBENGINE_REMOTE_DEBUGGING = "$Port"
Start-Process -FilePath $exe -WorkingDirectory (Split-Path $exe)
Write-Host "ExamClient started with QTWEBENGINE_REMOTE_DEBUGGING=$Port"
Write-Host "Check: Invoke-RestMethod http://127.0.0.1:$Port/json/list"
Write-Host "Shot : node `"$PSScriptRoot\shot.mjs`" --port $Port   (默认存到 $env:USERPROFILE\Desktop)"
