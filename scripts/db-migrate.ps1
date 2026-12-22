<#
.SYNOPSIS
    Runs Alembic database migration commands safely against Microsoft Azure SQL Database.
    Uses DATABASE_MIGRATION_URL (preferred, Entra auth) or DATABASE_URL from root `.env`.
#>
[CmdletBinding()]
param(
    [ValidateSet('current', 'heads', 'history', 'upgrade', 'check')]
    [string]$Action = 'current',
    [string]$Revision = 'head'
)

$ErrorActionPreference = 'Stop'
$BackendDir = Join-Path (Split-Path -Parent $PSScriptRoot) 'backend'

Push-Location $BackendDir
try {
    switch ($Action) {
        'current' { uv run alembic current }
        'heads'   { uv run alembic heads }
        'history' { uv run alembic history --verbose }
        'check'   { uv run alembic check }
        'upgrade' { uv run alembic upgrade $Revision }
    }
    if ($LASTEXITCODE -ne 0) {
        throw "Alembic command '$Action' failed with exit code $LASTEXITCODE"
    }
}
finally {
    Pop-Location
}
