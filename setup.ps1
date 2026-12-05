# One-time setup: virtual environment, Python packages and Ollama models.
# Usage:  powershell -ExecutionPolicy Bypass -File .\setup.ps1          (add -SkipModels to skip model downloads)
param([switch]$SkipModels)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

# 1. Find Python. Prefer the Windows launcher 'py' because 'python' is often not on PATH.
$pythonCommand = $null
foreach ($candidate in @("py", "python")) {
    if (Get-Command $candidate -ErrorAction SilentlyContinue) { $pythonCommand = $candidate; break }
}
if (-not $pythonCommand) {
    Write-Host "Python was not found. Install Python 3.10-3.13 from https://www.python.org/downloads/" -ForegroundColor Red
    Write-Host "Tick 'Add python.exe to PATH' and 'py launcher' in the installer, then run this script again."
    exit 1
}
Write-Host "Using Python launcher: $pythonCommand"

# 2. Create the virtual environment (.venv) and use its python.exe directly (no activation needed).
$venvPython = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPython)) {
    & $pythonCommand -m venv .venv
}
if (-not (Test-Path $venvPython)) { Write-Host "Could not create the virtual environment." -ForegroundColor Red; exit 1 }

# 3. Install dependencies. SSL verification stays ON. If this fails behind a proxy, see README > Troubleshooting.
& $venvPython -m pip install --upgrade pip
& $venvPython -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { Write-Host "Package installation failed. See README > Troubleshooting." -ForegroundColor Red; exit 1 }

# 4. Build the React interface (needs Node.js, https://nodejs.org).
if (Get-Command npm -ErrorAction SilentlyContinue) {
    Push-Location frontend
    npm install --no-audit --no-fund
    npm run build
    Pop-Location
} else {
    Write-Host "Node.js was not found. Install the LTS version from https://nodejs.org, then run this script again." -ForegroundColor Yellow
}

# 5. Ollama and models.
if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
    Write-Host "Ollama is not installed. Download it from https://ollama.com/download/windows, install it, then run this script again." -ForegroundColor Yellow
    exit 1
}
if (-not $SkipModels) {
    foreach ($model in @("embeddinggemma", "llama3.2:3b", "qwen2.5:3b", "gemma3:1b")) {
        Write-Host "Downloading $model ..."
        ollama pull $model
        if ($LASTEXITCODE -ne 0) { Write-Host "Could not download $model. Check your internet connection and that Ollama is running." -ForegroundColor Yellow }
    }
}
Write-Host "`nSetup finished. Start the app with:  .\run.ps1" -ForegroundColor Green
