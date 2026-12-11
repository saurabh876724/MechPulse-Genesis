# MechPulse AI - one-command local development launcher.
# Starts ONLY the processes it owns (backend + frontend) and stops them on Ctrl+C.
# It never terminates other applications, even if they occupy the expected ports.
param(
    [int]$BackendPort = 8000,
    [int]$FrontendPort = 5173
)

$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot
$Backend = Join-Path $Root "backend"
$Frontend = Join-Path $Root "frontend"
$script:BackendProcess = $null
$script:FrontendProcess = $null

function Write-Step($Message) { Write-Host "[mechpulse] $Message" -ForegroundColor Cyan }
function Write-Fail($Message) { Write-Host "[mechpulse] $Message" -ForegroundColor Red }

function Get-PortOwners([int]$Port) {
    try {
        return @(Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction Stop |
            Select-Object -ExpandProperty OwningProcess -Unique)
    } catch {
        return @()
    }
}

function Assert-PortFree([int]$Port, [string]$Label) {
    $owners = Get-PortOwners $Port
    if ($owners.Count -gt 0) {
        $details = $owners | ForEach-Object {
            $process = Get-Process -Id $_ -ErrorAction SilentlyContinue
            if ($process) { "PID $($process.Id) ($($process.ProcessName))" } else { "PID $_" }
        }
        Write-Fail "$Label port $Port is already in use by: $($details -join ', ')."
        Write-Fail "MechPulse will not terminate that process. Free the port or pass a different one (e.g. .\run.ps1 -BackendPort 8001)."
        exit 1
    }
}

function Stop-OwnedProcess($ProcessRef, [string]$Name) {
    if ($null -eq $ProcessRef) { return }
    try {
        $ProcessRef.Refresh()
        if ($ProcessRef.HasExited) { return }
        Write-Step "Stopping $Name (PID $($ProcessRef.Id))…"
        if ($IsWindows -or $env:OS -eq "Windows_NT") {
            & taskkill /PID $ProcessRef.Id /T /F | Out-Null
        } else {
            Stop-Process -Id $ProcessRef.Id -Force -ErrorAction SilentlyContinue
        }
    } catch {
        Write-Host "[mechpulse] Could not stop $Name cleanly: $($_.Exception.Message)" -ForegroundColor Yellow
    }
}

function Cleanup {
    Stop-OwnedProcess $script:FrontendProcess "frontend"
    Stop-OwnedProcess $script:BackendProcess "backend"
}

# --- 1. Python interpreter -----------------------------------------------
$Python = $null
foreach ($candidate in @((Join-Path $Root ".venv\Scripts\python.exe"), (Join-Path $Root "venv\Scripts\python.exe"))) {
    if (Test-Path $candidate) { $Python = $candidate; break }
}
if (-not $Python) {
    $command = Get-Command python -ErrorAction SilentlyContinue
    if ($command) { $Python = $command.Source }
}
if (-not $Python) { Write-Fail "No Python found (.venv, venv, or python on PATH)."; exit 1 }

# --- 2. Port checks (report conflicts, never kill) --------------------------
Assert-PortFree $BackendPort "Backend"
Assert-PortFree $FrontendPort "Frontend"

# --- 3. Database migrations (safe: never resets data) ----------------------
Write-Step "Applying database migrations (alembic upgrade head)…"
Push-Location $Backend
try {
    & $Python -m alembic upgrade head
    if ($LASTEXITCODE -ne 0) { Write-Fail "Migration failed - aborting."; exit 1 }
} finally {
    Pop-Location
}

# --- 4. Backend -------------------------------------------------------------
Write-Step "Starting FastAPI backend on http://127.0.0.1:$BackendPort …"
Push-Location $Backend
try {
    $script:BackendProcess = Start-Process -FilePath $Python `
        -ArgumentList @("-m", "uvicorn", "app.main:app", "--workers", "1", "--port", "$BackendPort") `
        -WorkingDirectory $Backend -NoNewWindow -PassThru
} finally {
    Pop-Location
}

# --- 5. Wait for backend health --------------------------------------------
$deadline = (Get-Date).AddSeconds(90)
$healthy = $false
while ((Get-Date) -lt $deadline) {
    if ($script:BackendProcess.HasExited) { break }
    try {
        $response = Invoke-WebRequest -Uri "http://127.0.0.1:$BackendPort/api/v1/health" -UseBasicParsing -TimeoutSec 2
        if ($response.StatusCode -eq 200) { $healthy = $true; break }
    } catch { Start-Sleep -Milliseconds 800 }
}
if (-not $healthy) {
    Write-Fail "Backend did not become healthy in time."
    Cleanup
    exit 1
}

# --- 6. Frontend -------------------------------------------------------------
Write-Step "Starting Vite frontend on http://localhost:$FrontendPort …"
$script:FrontendProcess = Start-Process -FilePath "npm.cmd" `
    -ArgumentList @("run", "dev", "--", "--port", "$FrontendPort") `
    -WorkingDirectory $Frontend -NoNewWindow -PassThru

# --- 7. Summary -----------------------------------------------------------------
Write-Host ""
Write-Host "  MechPulse AI is running" -ForegroundColor Green
Write-Host "  ------------------------------"
Write-Host "  Frontend Dashboard : http://localhost:$FrontendPort"
Write-Host "  Backend API & Docs : http://127.0.0.1:$BackendPort/docs"
Write-Host "  Press Ctrl+C to stop both."
Write-Host ""

# --- 8. Ctrl+C handling ------------------------------------------------------
try {
    while ($true) {
        Start-Sleep -Seconds 1
        if ($script:BackendProcess.HasExited) { Write-Fail "Backend exited."; break }
        if ($script:FrontendProcess.HasExited) { Write-Fail "Frontend exited."; break }
    }
} finally {
    Write-Host ""
    Write-Step "Shutting down MechPulse services…"
    Cleanup
}
