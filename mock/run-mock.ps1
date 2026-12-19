param([int]$Port = 9222)

$py = 'C:\Users\1\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe'
if (-not (Test-Path -LiteralPath $py)) { $py = 'python' }
$env:QTWEBENGINE_REMOTE_DEBUGGING = "$Port"
$script = Join-Path $PSScriptRoot 'examclient_mock.py'
Write-Host "Starting mock with QTWEBENGINE_REMOTE_DEBUGGING=$Port ..."
& $py $script @args
