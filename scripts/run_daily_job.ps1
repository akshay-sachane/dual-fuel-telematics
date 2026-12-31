# Automated daily runner for Dual-Fuel Vehicle Telematics ETL & Alerts
$ErrorActionPreference = "Continue"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$PythonExe   = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$LogDir      = Join-Path $ProjectRoot "logs"
$LogFile     = Join-Path $LogDir ("pipeline_{0}.log" -f (Get-Date -Format "yyyy-MM"))

if (-not (Test-Path $LogDir)) {
    New-Item -ItemType Directory -Path $LogDir -Force | Out-Null
}

function Write-Log([string]$Message) {
    $stamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    "$stamp | RUNNER  | $Message" | Add-Content -Path $LogFile -Encoding UTF8
}

Set-Location $ProjectRoot
Write-Log "=== Starting scheduled telematics job ==="

if (-not (Test-Path $PythonExe)) {
    Write-Log "ERROR: Virtual environment Python not found at $PythonExe"
    exit 1
}

# Step 1: Run ETL pipeline (0 = SUCCESS, 2 = PARTIAL, 1 = FAILED)
& $PythonExe -m src.etl_pipeline 2>&1 | ForEach-Object { "$_" } | Add-Content -Path $LogFile -Encoding UTF8
$etlExit = $LASTEXITCODE
Write-Log "ETL finished with exit code $etlExit"

if ($etlExit -eq 1) {
    Write-Log "Skipping alerts because ETL failed fatally."
    exit 1
}

# Step 2: Run stateful alerts (monthly summary + 7-day throttled service reminders)
& $PythonExe -m src.alerts 2>&1 | ForEach-Object { "$_" } | Add-Content -Path $LogFile -Encoding UTF8
$alertExit = $LASTEXITCODE
Write-Log "Alerts finished with exit code $alertExit"

Write-Log "=== Job completed ==="
if ($alertExit -ne 0) { exit $alertExit }
exit $etlExit
