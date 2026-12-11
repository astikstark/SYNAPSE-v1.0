# SYNAPSE v1.0 — One-Click Website HUD Launcher (Windows)
$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $PSScriptRoot
Set-Location $RootDir

$VenvPython = Join-Path $RootDir ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
    Write-Host "[SETUP] Creating Python environment and installing dependencies..." -ForegroundColor Cyan
    python -m venv (Join-Path $RootDir ".venv")
    & $VenvPython -m pip install -r (Join-Path $RootDir "backend\requirements.txt") -r (Join-Path $RootDir "local_agent\requirements.txt")
}

# Build HUD bundle if frontend/dist is missing
$DistIndex = Join-Path $RootDir "frontend\dist\index.html"
if (-not (Test-Path $DistIndex)) {
    Write-Host "[BUILD] Building SYNAPSE HUD web bundle..." -ForegroundColor Cyan
    Push-Location (Join-Path $RootDir "frontend")
    if (-not (Test-Path "node_modules")) { npm.cmd install }
    npm.cmd run build
    Pop-Location
}

# Ensure .env exists with strong local secrets
$EnvFile = Join-Path $RootDir ".env"
if (-not (Test-Path $EnvFile)) {
    $jwtSecret = & $VenvPython -c "import secrets; print(secrets.token_urlsafe(48))"
    $fernetKey = & $VenvPython -c "import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"
    $agentToken = & $VenvPython -c "import secrets; print(secrets.token_urlsafe(32))"
    $content = Get-Content (Join-Path $RootDir ".env.example") -Raw
    $content = $content -replace "replace-with-strong-random-jwt-secret", $jwtSecret
    $content = $content -replace "replace-with-32-byte-url-safe-base64-fernet-key", $fernetKey
    $content = $content -replace "replace-with-shared-local-agent-token", $agentToken
    Set-Content -Path $EnvFile -Value $content -Encoding UTF8
}

function Test-PortOpen([int]$Port) {
    try {
        $tcp = New-Object System.Net.Sockets.TcpClient("127.0.0.1", $Port)
        $tcp.Close()
        return $true
    } catch {
        return $false
    }
}

if (-not (Test-PortOpen 8765)) {
    Write-Host "[AGENT] Starting Windows local_agent on http://127.0.0.1:8765 ..." -ForegroundColor Cyan
    Start-Process -FilePath $VenvPython -ArgumentList "-m uvicorn local_agent.main:app --host 127.0.0.1 --port 8765" -WorkingDirectory $RootDir -WindowStyle Minimized
}

if (-not (Test-PortOpen 8000)) {
    Write-Host "[SERVER] Starting SYNAPSE Web HUD + API on http://127.0.0.1:8000 ..." -ForegroundColor Cyan
    Start-Process -FilePath $VenvPython -ArgumentList "-m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000" -WorkingDirectory $RootDir -WindowStyle Minimized
}

# Wait briefly for health endpoint before opening browser
for ($i = 0; $i -lt 30; $i++) {
    try {
        $resp = Invoke-WebRequest -Uri "http://127.0.0.1:8000/api/system/health" -UseBasicParsing -TimeoutSec 2
        if ($resp.StatusCode -eq 200) { break }
    } catch {
        Start-Sleep -Milliseconds 400
    }
}

Write-Host "[OPEN] Launching SYNAPSE HUD at http://127.0.0.1:8000" -ForegroundColor Green
Start-Process "http://127.0.0.1:8000"
