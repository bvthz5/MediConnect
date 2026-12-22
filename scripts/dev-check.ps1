<#
.SYNOPSIS
    Runs all local Phase 1 validation checks on Windows without requiring GNU make.
#>
[CmdletBinding()]
param(
    [switch]$SkipBicep
)

$ErrorActionPreference = 'Stop'
$RepoRoot = Split-Path -Parent $PSScriptRoot

function Invoke-Step {
    param([string]$Name, [scriptblock]$Action)
    Write-Host "`n=== $Name ===" -ForegroundColor Cyan
    & $Action
    if ($LASTEXITCODE -ne 0) {
        throw "Step failed: $Name (exit code $LASTEXITCODE)"
    }
}

Push-Location $RepoRoot
try {
    Invoke-Step 'Backend Ruff Lint & Format Check' {
        Push-Location 'backend'
        try {
            uv run ruff check app tests migrations
            if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
            uv run ruff format --check app tests migrations
        } finally { Pop-Location }
    }

    Invoke-Step 'Backend Mypy Type Check' {
        Push-Location 'backend'
        try { uv run mypy app } finally { Pop-Location }
    }

    Invoke-Step 'Backend Pytest Suite' {
        Push-Location 'backend'
        try { uv run pytest -m "not integration" } finally { Pop-Location }
    }

    Invoke-Step 'Azure Functions Worker Tests' {
        Push-Location 'functions'
        try { uv run pytest } finally { Pop-Location }
    }

    Invoke-Step 'Frontend TypeScript Strict Check' {
        Push-Location 'frontend'
        try { pnpm -r typecheck } finally { Pop-Location }
    }

    Invoke-Step 'Frontend ESLint Check' {
        Push-Location 'frontend'
        try { pnpm -r lint } finally { Pop-Location }
    }

    Invoke-Step 'Frontend Component Tests' {
        Push-Location 'frontend'
        try { pnpm -r test } finally { Pop-Location }
    }

    Invoke-Step 'Frontend Production Build (All 3 Portals)' {
        Push-Location 'frontend'
        try { pnpm -r build } finally { Pop-Location }
    }

    Invoke-Step 'Docker Compose Validation' {
        docker compose config -q
    }

    if (-not $SkipBicep) {
        Invoke-Step 'Azure Bicep Template Validation' {
            & "$PSScriptRoot\validate-bicep.ps1"
        }
    }

    Write-Host "`nAll MediConnect validation checks passed." -ForegroundColor Green
}
finally {
    Pop-Location
}
