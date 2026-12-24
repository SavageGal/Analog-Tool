# Installs the app on a clean Windows machine and checks that it works.
#     powershell packaging/test_installed.ps1 path\to\Analog-Design-Tool-Setup.exe
param([Parameter(Mandatory)] [string] $Installer)
$ErrorActionPreference = "Stop"
$app = "$env:LOCALAPPDATA\Programs\Analog Design Tool"

Write-Host "Installing"
Start-Process $Installer -ArgumentList "/S" -Wait
if (-not (Test-Path "$app\app.py")) { throw "The installer didn't put the app in $app" }

# The sizing tests, with the Python and ngspice that come with the app
Copy-Item "$PSScriptRoot\..\test_*.py" $app
foreach ($test in "test_sizing", "test_diffpair", "test_opamp", "test_filter", "test_cascade", "test_mirror", "test_folded", "test_reference", "test_corners", "test_mismatch", "test_noise", "test_designs", "test_charts", "test_change", "test_tolerance") {
    Write-Host "Running $test"
    # cmd merges the two output streams, so PowerShell doesn't take test results for errors
    cmd /c "`"$app\python\python.exe`" `"$app\$test.py`" 2>&1"
    if ($LASTEXITCODE -ne 0) { throw "$test failed" }
}

Remove-Item "$app\output" -Recurse             # so we can tell the page ran something
Write-Host "Opening the app the way the desktop icon does"
$server = Start-Process "$app\python\pythonw.exe" -ArgumentList "`"$app\app.py`"" -PassThru
function Get-Window {
    Get-CimInstance Win32_Process -Filter "Name = 'msedge.exe'" |
        Where-Object { $_.CommandLine -match "--app=http://127\.0\.0\.1" }
}
foreach ($n in 1..30) { if (Get-Window) { break }; Start-Sleep 1 }
if (-not (Get-Window)) { throw "The app window didn't open" }
Start-Sleep 15
if ($server.HasExited) { throw "The app stopped while its window was open" }
if (-not (Test-Path "$app\output\amplifier.cir")) { throw "No simulation was run" }

# The app stops a few seconds after its window closes. If the page had never loaded, it
# would wait 90 seconds instead.
Write-Host "Closing the window"
Get-Window | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
if (-not $server.WaitForExit(30000)) { throw "The app kept running after its window closed" }

Write-Host "Uninstalling"
Start-Process "$app\Uninstall.exe" -ArgumentList "/S" -Wait
foreach ($n in 1..30) { if (-not (Test-Path "$app\app.py")) { break }; Start-Sleep 1 }
if (Test-Path "$app\app.py") { throw "The uninstaller left the app behind" }
Write-Host "Everything works"
