<#
.SYNOPSIS
    Unified cloud-only local development startup workflow for MediConnect (Azure SQL).

.DESCRIPTION
    Executes the ordered cloud-only startup sequence without ever falling back to local SQL Server:
      1. Azure CLI login & subscription verification
      2. Azure SQL resource existence check (optional -ProvisionIfMissing)
      3. Azure SQL connectivity & schema diagnostics (python -m app.cli.check_database)
      4. Alembic migration status check (optional -ApplyMigrations)
      5. Starts FastAPI backend and (optionally) frontend portals unless -CheckOnly is passed.

.EXAMPLE
    .\scripts\dev-cloud.ps1 -CheckOnly
    Runs full cloud preflight (Azure CLI, SQL resource, connectivity, Alembic head) and exits.

.EXAMPLE
    .\scripts\dev-cloud.ps1 -ApplyMigrations
    Runs preflight, applies pending Alembic migrations via Entra auth, then starts FastAPI.
#>
[CmdletBinding()]
param(
    [switch]$ProvisionIfMissing,
    [switch]$EnsureFirewallRule,
    [switch]$ApplyMigrations,
    [switch]$StartPortals,
    [switch]$CheckOnly
)

$ErrorActionPreference = 'Stop'
$RepoRoot = Split-Path -Parent $PSScriptRoot
$BackendDir = Join-Path $RepoRoot 'backend'
$FrontendDir = Join-Path $RepoRoot 'frontend'
$ProvisionScript = Join-Path $RepoRoot 'infrastructure\scripts\provision-azure-sql.ps1'

Write-Host "=== MediConnect Cloud-Only Startup Workflow ===" -ForegroundColor Cyan

# Step 1-3: Azure login, subscription, Azure SQL resource check, and connectivity probe
$provArgs = @{}
if ($ProvisionIfMissing) { $provArgs['CreateIfMissing'] = $true }
if ($EnsureFirewallRule) { $provArgs['EnsureFirewallRule'] = $true }
if ($ApplyMigrations) { $provArgs['SkipConnectivityCheck'] = $true }

& $ProvisionScript @provArgs
if ($LASTEXITCODE -ne 0) {
    throw "Azure SQL preflight/provisioning failed. Resolve Azure connectivity before starting MediConnect."
}

# Step 4: Alembic revision check & optional approved migration apply
Push-Location $BackendDir
try {
    $alembicExe = Join-Path $BackendDir '.venv\Scripts\alembic.exe'
    $pyExe = Join-Path $BackendDir '.venv\Scripts\python.exe'

    Write-Host "`n=== Checking Alembic Migration Revision on Azure SQL ===" -ForegroundColor Cyan
    if (Test-Path $alembicExe) {
        & $alembicExe current
    } else {
        uv run alembic current
    }
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to inspect Alembic revision on Azure SQL."
    }

    if ($ApplyMigrations) {
        Write-Host "`n=== Applying Approved Alembic Migrations to Azure SQL ===" -ForegroundColor Cyan
        if (Test-Path $alembicExe) {
            & $alembicExe upgrade head
        } else {
            uv run alembic upgrade head
        }
        if ($LASTEXITCODE -ne 0) {
            throw "Alembic upgrade head failed; aborting startup."
        }
        if (Test-Path $pyExe) {
            & $pyExe -m app.cli.check_database
        } else {
            uv run python -m app.cli.check_database
        }
        if ($LASTEXITCODE -ne 0) {
            throw "Post-migration Azure SQL verification failed."
        }
    }
} finally {
    Pop-Location
}

if ($CheckOnly) {
    Write-Host "`n[OK] Cloud-only Azure SQL preflight passed (-CheckOnly). Ready to start services." -ForegroundColor Green
    exit 0
}

# Step 5: Start Frontend Portals (optional new terminals) & FastAPI Backend
if ($StartPortals) {
    Write-Host "`nStarting frontend portals in separate PowerShell windows..." -ForegroundColor Cyan
    foreach ($scriptName in @('dev:patient', 'dev:doctor', 'dev:admin')) {
        Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$FrontendDir'; pnpm $scriptName"
    }
}

Write-Host "`nStarting FastAPI backend connected to Azure SQL (http://127.0.0.1:8000)..." -ForegroundColor Green
Push-Location $BackendDir
try {
    $uvicornExe = Join-Path $BackendDir '.venv\Scripts\uvicorn.exe'
    if (Test-Path $uvicornExe) {
        & $uvicornExe app.main:app --reload --host 127.0.0.1 --port 8000
    } else {
        uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
    }
} finally {
    Pop-Location
}
