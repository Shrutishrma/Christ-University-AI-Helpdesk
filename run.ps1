# Starts the helpdesk. Usage:  powershell -ExecutionPolicy Bypass -File .\run.ps1
Set-Location $PSScriptRoot
$venvPython = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPython)) { Write-Host "Run .\setup.ps1 first." -ForegroundColor Red; exit 1 }

# Make sure the Ollama server is reachable; try to start it if it is installed but not running.
function Test-Ollama {
    try { Invoke-RestMethod "http://localhost:11434/api/tags" -TimeoutSec 2 | Out-Null; return $true } catch { return $false }
}
if (-not (Test-Ollama) -and (Get-Command ollama -ErrorAction SilentlyContinue)) {
    Write-Host "Starting Ollama..."
    Start-Process ollama -ArgumentList "serve" -WindowStyle Hidden
    Start-Sleep -Seconds 4
}
if (-not (Test-Ollama)) { Write-Host "Ollama is not running - the app will start but show an error until it is." -ForegroundColor Yellow }

# The backend also serves the built React app (frontend\dist). Build it once if it is missing.
if (-not (Test-Path "frontend\dist\index.html")) {
    if (-not (Get-Command npm -ErrorAction SilentlyContinue)) { Write-Host "Node.js is required to build the interface: https://nodejs.org (LTS)" -ForegroundColor Red; exit 1 }
    Push-Location frontend; npm install; npm run build; Pop-Location
}
Start-Job { Start-Sleep 4; Start-Process "http://localhost:8000" } | Out-Null
Write-Host "Helpdesk running at http://localhost:8000  (Ctrl+C to stop)" -ForegroundColor Green
& $venvPython -m uvicorn api:app --port 8000
