# SYNAPSE v1.0 — Windows Deployment & Verification Script
param(
    [switch]$LocalOnly,
    [switch]$SkipSmokeTest
)

$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $PSScriptRoot
Set-Location $RootDir

Write-Host "=== SYNAPSE v1.0 Windows Deployment ===" -ForegroundColor Cyan

# 1. Validate prerequisites
$hasPython = Get-Command python -ErrorAction SilentlyContinue
$hasNode = Get-Command node -ErrorAction SilentlyContinue
$hasDocker = Get-Command docker -ErrorAction SilentlyContinue

if (-not $hasPython) { throw "Python 3.11+ is required on PATH." }
if (-not $hasNode) { throw "Node.js 18+ is required on PATH." }
Write-Host "[OK] Python: $(python --version)" -ForegroundColor Green
Write-Host "[OK] Node: $(node --version)" -ForegroundColor Green

# 2. Generate .env secrets if missing
$EnvFile = Join-Path $RootDir ".env"
$EnvExample = Join-Path $RootDir ".env.example"
if (-not (Test-Path $EnvFile)) {
    Write-Host "[INIT] Generating .env with cryptographic secrets..." -ForegroundColor Yellow
    $jwtSecret = python -c "import secrets; print(secrets.token_urlsafe(48))"
    $fernetKey = python -c "import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"
    $agentToken = python -c "import secrets; print(secrets.token_urlsafe(32))"
    $pgPass = python -c "import secrets; print(secrets.token_hex(16))"

    $content = Get-Content $EnvExample -Raw
    $content = $content -replace "replace-with-strong-random-jwt-secret", $jwtSecret
    $content = $content -replace "replace-with-32-byte-url-safe-base64-fernet-key", $fernetKey
    $content = $content -replace "replace-with-shared-local-agent-token", $agentToken
    $content = $content -replace "replace-with-postgres-password", $pgPass
    Set-Content -Path $EnvFile -Value $content -Encoding UTF8
    Write-Host "[OK] Created .env with unique JWT, Fernet, DB, and Local Agent secrets." -ForegroundColor Green
}

# 3. Create / verify Windows local_agent virtual environment
$VenvDir = Join-Path $RootDir ".venv"
if (-not (Test-Path $VenvDir)) {
    Write-Host "[INIT] Creating Python virtual environment..." -ForegroundColor Cyan
    python -m venv $VenvDir
}
$VenvPython = Join-Path $VenvDir "Scripts\python.exe"
& $VenvPython -m pip install --upgrade pip
& $VenvPython -m pip install -r (Join-Path $RootDir "local_agent\requirements.txt")

if ($hasDocker -and -not $LocalOnly) {
    Write-Host "[DOCKER] Building and starting SYNAPSE stack..." -ForegroundColor Cyan
    docker compose up -d --build
    Write-Host "[MIGRATE] Running Alembic database migrations..." -ForegroundColor Cyan
    docker compose exec -T backend alembic -c backend/alembic.ini upgrade head
} else {
    Write-Host "[LOCAL] Docker unavailable or -LocalOnly specified; installing backend deps & running local migrations..." -ForegroundColor Yellow
    & $VenvPython -m pip install -r (Join-Path $RootDir "backend\requirements.txt")
    & $VenvPython -m alembic -c (Join-Path $RootDir "backend\alembic.ini") upgrade head
}

# 4. Start Windows local_agent in background
Write-Host "[AGENT] Starting Windows local_agent on 127.0.0.1:8765..." -ForegroundColor Cyan
$AgentProc = Start-Process -FilePath $VenvPython -ArgumentList "-m uvicorn local_agent.main:app --host 127.0.0.1 --port 8765" -WorkingDirectory $RootDir -PassThru -WindowStyle Hidden
Write-Host "[OK] local_agent PID: $($AgentProc.Id)" -ForegroundColor Green

if (-not $SkipSmokeTest) {
    Start-Sleep -Seconds 3
    Write-Host "[SMOKE] Running scripts/smoke_test.py..." -ForegroundColor Cyan
    & $VenvPython (Join-Path $RootDir "scripts\smoke_test.py")
}

Write-Host "=== SYNAPSE v1.0 Deployment Complete ===" -ForegroundColor Cyan
