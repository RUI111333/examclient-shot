param(
  [int]$Port = 9222,
  [string]$Hotkey = 'ctrl+alt+f9',
  [string]$TypeHotkey = 'ctrl+alt+v',
  [switch]$NoLaunch
)

$py = 'C:\Users\1\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe'
if (-not (Test-Path -LiteralPath $py)) { $py = 'python' }
$s = Join-Path $PSScriptRoot 'hotkey_shot.py'
$a = @($s, '--port', "$Port", '--hotkey', $Hotkey, '--type-hotkey', $TypeHotkey)
if ($NoLaunch) { $a += '--no-launch' }
& $py @a
