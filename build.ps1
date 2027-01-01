param(
    [string]$Mihomo,
    [string]$Relay,
    [string]$Go = 'go',
    [string]$Python = "$PSScriptRoot\.venv\Scripts\python.exe",
    [switch]$ReuseBinaries
)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
function Confirm-Success {
    if ($LASTEXITCODE -ne 0) { throw "Build step failed ($LASTEXITCODE)" }
}
$env:PYTHONUTF8 = '1'
$env:PYINSTALLER_CONFIG_DIR = "$PSScriptRoot\build\pyinstaller"
New-Item -ItemType Directory -Force -Path bin,build,dist | Out-Null
$version = & $Python -c "import sys; sys.path.insert(0,'src'); from astral_windows import __version__;print(__version__)"
Confirm-Success
if (!$ReuseBinaries) {
    if (!$Mihomo -or !$Relay) { throw 'Specify -Mihomo and -Relay source directories' }
    $env:GOOS = 'windows'
    $env:GOARCH = 'amd64'
    $env:CGO_ENABLED = '0'
    & $Go -C $Mihomo build -mod=readonly -tags with_gvisor -trimpath -ldflags "-s -w -X github.com/metacubex/mihomo/constant.Version=v$version-astral" -o "$PSScriptRoot\bin\mihomo.exe" "$PSScriptRoot\native\main.go"
    Confirm-Success
    & $Go -C $Relay build -mod=readonly -trimpath -ldflags '-s -w' -o "$PSScriptRoot\bin\astral-relay.exe" .
    Confirm-Success
}
& $Python -m unittest discover -s tests
Confirm-Success
$coreHash = (Get-FileHash bin\mihomo.exe -Algorithm SHA256).Hash.ToLowerInvariant()
"SHA256 = '$coreHash'" | Set-Content -Encoding ascii build\_astral_core_hash.py
& $Python -m PyInstaller --noconfirm --onefile --windowed --runtime-tmpdir '.' --noupx --hidden-import win32timezone --log-level WARN --name Astral-Windows-x64 --icon "$PSScriptRoot\share\astral.png" --specpath build --paths "$PSScriptRoot\src" --paths "$PSScriptRoot\build" --add-data "$PSScriptRoot\share;share" --add-data "$PSScriptRoot\licenses;licenses" --add-binary "$PSScriptRoot\bin\mihomo.exe;bin" --add-binary "$PSScriptRoot\bin\astral-relay.exe;bin" src/launcher.py
Confirm-Success
$file = Get-Item dist\Astral-Windows-x64.exe
# pywin32 loads win32timezone dynamically only when a shortcut exists.
& $Python -c "import subprocess,sys; subprocess.run([sys.argv[1], '--self-test-autostart'], check=True, timeout=60)" $file.FullName
Confirm-Success
$hash = (Get-FileHash $file.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
"$hash  $($file.Name)" | Set-Content -Encoding ascii dist\SHA256SUMS.txt
Write-Host "Astral $version $hash"
