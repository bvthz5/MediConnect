<#
.SYNOPSIS
    Idempotent, concurrency-safe Azure SQL Database provisioning & verification workflow.

.DESCRIPTION
    Azure SQL Database provisioning is an Azure resource-management operation (not an ORM
    create_all() operation). This script:
      1. Verifies Azure CLI login and active subscription.
      2. Verifies resource group, Azure SQL logical server, Entra admin, and TLS 1.2+.
      3. Preserves and reuses an existing MediConnect database (NEVER drops/resets/overwrites).
      4. Optionally creates missing Azure SQL resources ONLY when -CreateIfMissing is passed,
         using the approved low-cost General Purpose Serverless Gen5 configuration.
      5. Optionally ensures an explicit single-IP firewall rule for the developer workstation
         (never 0.0.0.0-255.255.255.255).
      6. Verifies database status (Online/Paused) and live backend connectivity via
         `python -m app.cli.check_database`.

.EXAMPLE
    .\infrastructure\scripts\provision-azure-sql.ps1
    Verifies existing Azure SQL resources and connectivity without creating or modifying anything.

.EXAMPLE
    .\infrastructure\scripts\provision-azure-sql.ps1 -CreateIfMissing -EnsureFirewallRule
    Idempotently creates missing resources (preserving existing MediConnect DB) and allowlists
    the current developer public IP.
#>
[CmdletBinding()]
param(
    [string]$SubscriptionId = $env:AZURE_SUBSCRIPTION_ID,
    [string]$ResourceGroup = $(if ($env:AZURE_RESOURCE_GROUP) { $env:AZURE_RESOURCE_GROUP } else { 'rg-mediconnect-dev-india' }),
    [string]$Location = $(if ($env:AZURE_LOCATION) { $env:AZURE_LOCATION } else { 'centralindia' }),
    [string]$ServerName = $(if ($env:AZURE_SQL_SERVER_NAME) { $env:AZURE_SQL_SERVER_NAME } else { 'sql-mediconnect-dev-ci' }),
    [string]$DatabaseName = $(if ($env:AZURE_SQL_DATABASE_NAME) { $env:AZURE_SQL_DATABASE_NAME } else { 'MediConnect' }),
    [switch]$CreateIfMissing,
    [switch]$EnsureFirewallRule,
    [switch]$SkipConnectivityCheck
)

$ErrorActionPreference = 'Continue'
$RepoRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)

# Concurrency guard: prevent multiple parallel terminals from racing Azure provisioning
$mutexName = "Global\MediConnect_AzureSqlProvision_$ServerName`_$DatabaseName"
$createdNew = $false
$mutex = New-Object System.Threading.Mutex($false, $mutexName, [ref]$createdNew)
$lockAcquired = $false

try {
    try {
        $lockAcquired = $mutex.WaitOne([TimeSpan]::FromSeconds(15))
    } catch [System.Threading.AbandonedMutexException] {
        $lockAcquired = $true
    }
    if (-not $lockAcquired) {
        throw "Another MediConnect Azure SQL provisioning run is currently in progress. Retry shortly."
    }

    Write-Host "`n=== MediConnect Azure SQL Provisioning & Verification ===" -ForegroundColor Cyan

    # 1. Verify Azure CLI login
    $accountJson = az account show --output json 2>$null
    if ($LASTEXITCODE -ne 0 -or -not $accountJson) {
        throw "Azure CLI is not signed in. Run 'az login' and retry. Local SQL Server fallback is disabled."
    }
    $account = $accountJson | ConvertFrom-Json

    # 2. Verify/select subscription
    if ($SubscriptionId) {
        az account set --subscription $SubscriptionId 2>$null
        if ($LASTEXITCODE -ne 0) {
            throw "Unable to select Azure subscription '$SubscriptionId'. Verify access via 'az account list'."
        }
        $account = (az account show --output json) | ConvertFrom-Json
    }
    if ($account.name -like 'N/A*' -or -not $account.id) {
        throw "Active Azure CLI context is a tenant-only account without a subscription. Run 'az account set --subscription <SUBSCRIPTION_ID>'."
    }
    Write-Host "[OK] Azure CLI signed in: subscription='$($account.name)' (tenant=$($account.tenantId))" -ForegroundColor Green

    # 3. Verify resource group
    $rgJson = az group show --name $ResourceGroup --output json 2>$null
    if ($LASTEXITCODE -ne 0 -or -not $rgJson) {
        if (-not $CreateIfMissing) {
            throw "Resource group '$ResourceGroup' does not exist. Re-run with -CreateIfMissing to provision."
        }
        Write-Host "Creating resource group '$ResourceGroup' in '$Location'..." -ForegroundColor Yellow
        az provider register --namespace Microsoft.Sql --wait | Out-Null
        az group create --name $ResourceGroup --location $Location --tags project=MediConnect environment=dev -o none
        if ($LASTEXITCODE -ne 0) { throw "Failed to create resource group '$ResourceGroup'." }
    }
    Write-Host "[OK] Resource group verified: $ResourceGroup ($Location)" -ForegroundColor Green

    # 4. Verify Azure SQL logical server
    $srvJson = az sql server show --resource-group $ResourceGroup --name $ServerName --output json 2>$null
    if ($LASTEXITCODE -ne 0 -or -not $srvJson) {
        if (-not $CreateIfMissing) {
            throw "Azure SQL logical server '$ServerName' not found in '$ResourceGroup'. Re-run with -CreateIfMissing to provision."
        }
        Write-Host "Creating Azure SQL logical server '$ServerName' in '$Location' (Entra-only admin, TLS 1.2)..." -ForegroundColor Yellow
        $signedIn = (az ad signed-in-user show --query "{id:id, upn:userPrincipalName}" -o json) | ConvertFrom-Json
        if ($LASTEXITCODE -ne 0 -or -not $signedIn.id) {
            throw "Unable to resolve signed-in Entra user OID for Azure SQL administrator setup."
        }
        az sql server create `
            --name $ServerName `
            --resource-group $ResourceGroup `
            --location $Location `
            --minimal-tls-version 1.2 `
            --enable-ad-only-auth `
            --external-admin-principal-type User `
            --external-admin-name $signedIn.upn `
            --external-admin-sid $signedIn.id `
            -o none
        if ($LASTEXITCODE -ne 0) { throw "Failed to create Azure SQL logical server '$ServerName'." }
        $srvJson = az sql server show --resource-group $ResourceGroup --name $ServerName --output json
    }
    $srv = $srvJson | ConvertFrom-Json

    # 5. Verify server admin & TLS 1.2+
    if ([double]$srv.minimalTlsVersion -lt 1.2) {
        throw "Azure SQL server '$ServerName' minimalTlsVersion ($($srv.minimalTlsVersion)) is below 1.2."
    }
    $adAdminJson = az sql server ad-admin list --resource-group $ResourceGroup --server-name $ServerName --output json 2>$null
    $adAdmins = if ($adAdminJson) { $adAdminJson | ConvertFrom-Json } else { @() }
    if (-not $adAdmins -or $adAdmins.Count -eq 0) {
        throw "Azure SQL server '$ServerName' has no Microsoft Entra administrator configured."
    }
    Write-Host "[OK] Logical server verified: $($srv.fullyQualifiedDomainName) (TLS>=$($srv.minimalTlsVersion), EntraAdmin=$($adAdmins[0].login))" -ForegroundColor Green

    # 6 & 7. Check whether database exists (NEVER drop/reset/overwrite existing database)
    $dbJson = az sql db show --resource-group $ResourceGroup --server $ServerName --name $DatabaseName --output json 2>$null
    if ($LASTEXITCODE -eq 0 -and $dbJson) {
        $db = $dbJson | ConvertFrom-Json
        Write-Host "[OK] Preserving existing Azure SQL database '$DatabaseName' (SKU=$($db.currentSku.name), Status=$($db.status), FreeLimit=$($db.useFreeLimit))" -ForegroundColor Green
    } else {
        if (-not $CreateIfMissing) {
            throw "Azure SQL database '$DatabaseName' does not exist on '$ServerName'. Re-run with -CreateIfMissing to provision."
        }
        # 8. Create database using approved cost-efficient GP Serverless Gen5 configuration
        Write-Host "Provisioning Azure SQL database '$DatabaseName' (GP Serverless Gen5, Free Offer if eligible)..." -ForegroundColor Yellow
        az sql db create `
            --resource-group $ResourceGroup `
            --server $ServerName `
            --name $DatabaseName `
            --edition GeneralPurpose `
            --compute-model Serverless `
            --family Gen5 `
            --capacity 1 `
            --min-capacity 0.5 `
            --auto-pause-delay 60 `
            --max-size 32GB `
            --collation Latin1_General_CI_AS `
            --backup-storage-redundancy Local `
            --use-free-limit `
            --free-limit-exhaustion-behavior AutoPause `
            -o none 2>$null
        if ($LASTEXITCODE -ne 0) {
            Write-Host "Free Offer not eligible on this subscription; provisioning standard GP Serverless Gen5..." -ForegroundColor Yellow
            az sql db create `
                --resource-group $ResourceGroup `
                --server $ServerName `
                --name $DatabaseName `
                --edition GeneralPurpose `
                --compute-model Serverless `
                --family Gen5 `
                --capacity 1 `
                --min-capacity 0.5 `
                --auto-pause-delay 60 `
                --max-size 32GB `
                --collation Latin1_General_CI_AS `
                --backup-storage-redundancy Local `
                -o none
            if ($LASTEXITCODE -ne 0) { throw "Failed to provision Azure SQL database '$DatabaseName'." }
        }
        az sql db str-policy set --resource-group $ResourceGroup --server $ServerName --name $DatabaseName --retention-days 7 -o none
        $db = (az sql db show --resource-group $ResourceGroup --server $ServerName --name $DatabaseName --output json) | ConvertFrom-Json
        Write-Host "[OK] Provisioned Azure SQL database '$DatabaseName' (SKU=$($db.currentSku.name), Status=$($db.status))" -ForegroundColor Green
    }

    # 9. Firewall verification / optional single-IP update (never 0.0.0.0-255.255.255.255)
    $fwRules = (az sql server firewall-rule list --resource-group $ResourceGroup --server $ServerName --output json) | ConvertFrom-Json
    foreach ($rule in $fwRules) {
        if ($rule.startIpAddress -eq '0.0.0.0' -and $rule.endIpAddress -eq '255.255.255.255') {
            throw "Unsafe unrestricted firewall rule '$($rule.name)' (0.0.0.0-255.255.255.255) detected on '$ServerName'."
        }
    }
    if ($EnsureFirewallRule) {
        $myIp = (Invoke-RestMethod -Uri 'https://api.ipify.org?format=json' -TimeoutSec 10).ip
        if (-not $myIp) { throw "Unable to determine current developer public IP address." }
        az sql server firewall-rule create `
            --resource-group $ResourceGroup `
            --server $ServerName `
            --name 'AllowDeveloperWorkstation' `
            --start-ip-address $myIp `
            --end-ip-address $myIp `
            -o none
        if ($LASTEXITCODE -ne 0) { throw "Failed to configure developer IP firewall rule ($myIp)." }
        Write-Host "[OK] Developer IP allowlisted on Azure SQL firewall: $myIp/32" -ForegroundColor Green
    } else {
        Write-Host "[OK] Firewall verified: $($fwRules.Count) explicit rule(s), zero unrestricted rules." -ForegroundColor Green
    }

    # 10. Verify database reaches Online (or Paused for Serverless auto-pause)
    if ($db.status -notin @('Online', 'Paused')) {
        throw "Azure SQL database '$DatabaseName' is in unexpected state '$($db.status)'."
    }
    Write-Host "[OK] Database state: $($db.status) (earliestRestoreDate=$($db.earliestRestoreDate))" -ForegroundColor Green

    # 11. Verify configured authentication & connectivity via backend CLI
    if (-not $SkipConnectivityCheck) {
        Write-Host "Running backend Azure SQL diagnostic check (python -m app.cli.check_database)..." -ForegroundColor Cyan
        Push-Location (Join-Path $RepoRoot 'backend')
        try {
            $pyExe = Join-Path (Get-Location) '.venv\Scripts\python.exe'
            if (Test-Path $pyExe) {
                & $pyExe -m app.cli.check_database
            } else {
                uv run python -m app.cli.check_database
            }
            if ($LASTEXITCODE -ne 0) {
                throw "Azure SQL connectivity/schema diagnostic failed (exit code $LASTEXITCODE)."
            }
        } finally {
            Pop-Location
        }
    }

    Write-Host "`nAzure SQL provisioning & verification complete." -ForegroundColor Green
}
finally {
    if ($lockAcquired) {
        $mutex.ReleaseMutex() | Out-Null
    }
    $mutex.Dispose()
}
