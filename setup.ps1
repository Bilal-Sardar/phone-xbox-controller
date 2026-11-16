# Phone Gamepad - one-time setup for Windows
# Run from the project folder:
#   powershell -ExecutionPolicy Bypass -File setup.ps1

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

function Step($text) { Write-Host "`n==> $text" -ForegroundColor Cyan }

# 1. Python check
Step "Checking Python"
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Host "Python nahi mila. https://www.python.org/downloads/ se Python 3.10+ install karein," -ForegroundColor Yellow
    Write-Host "installer mein 'Add python.exe to PATH' tick karein, phir yeh script dobara chalayein." -ForegroundColor Yellow
    exit 1
}
python --version

# 2. Python packages
Step "Installing Python packages"
python -m pip install --upgrade pip
python -m pip install -r requirements.txt

# 3. Android platform-tools (adb) - needed only for USB cable mode
Step "Setting up Android platform-tools (adb) for USB mode"
$adbPath = Join-Path $PSScriptRoot "platform-tools\adb.exe"
if (Test-Path $adbPath) {
    Write-Host "platform-tools already present, skipping."
} else {
    $zip = Join-Path $env:TEMP "platform-tools-latest-windows.zip"
    Write-Host "Downloading from dl.google.com ..."
    Invoke-WebRequest -Uri "https://dl.google.com/android/repository/platform-tools-latest-windows.zip" -OutFile $zip
    Expand-Archive -Path $zip -DestinationPath $PSScriptRoot -Force
    Remove-Item $zip -Force
    Write-Host "platform-tools ready."
}

# 4. ViGEmBus driver - creates the virtual Xbox 360 controllers
Step "Checking ViGEmBus driver"
$svc = Get-Service -Name "ViGEmBus" -ErrorAction SilentlyContinue
if ($svc) {
    Write-Host "ViGEmBus already installed, skipping."
} else {
    Write-Host "Fetching latest ViGEmBus release info from GitHub ..."
    $headers = @{ "User-Agent" = "phone-gamepad-setup" }
    $rel = Invoke-RestMethod -Uri "https://api.github.com/repos/nefarius/ViGEmBus/releases/latest" -Headers $headers
    $asset = $rel.assets | Where-Object { $_.name -like "*.exe" } | Select-Object -First 1
    if (-not $asset) { throw "ViGEmBus installer not found in latest release. Install it manually from https://github.com/nefarius/ViGEmBus/releases" }

    $installer = Join-Path $env:TEMP $asset.name
    Invoke-WebRequest -Uri $asset.browser_download_url -OutFile $installer -Headers $headers
    Write-Host "Starting ViGEmBus installer (Windows will ask for Administrator permission)..." -ForegroundColor Yellow
    Start-Process -FilePath $installer -Verb RunAs -Wait
    Remove-Item $installer -Force -ErrorAction SilentlyContinue
    Write-Host "ViGEmBus installed. Agar pad kaam na kare to PC restart karein." -ForegroundColor Yellow
}

Step "Setup complete"
Write-Host "Ab yeh command chalayein:  python server.py" -ForegroundColor Green
