<#
.SYNOPSIS
    Compiles and lints all MediConnect Bicep templates locally without deploying to Azure.
#>
[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$RepoRoot = Split-Path -Parent $PSScriptRoot
$BicepRoot = Join-Path $RepoRoot 'infrastructure\bicep'
$TempOut = Join-Path ([System.IO.Path]::GetTempPath()) 'mediconnect-bicep-check'
New-Item -ItemType Directory -Force -Path $TempOut | Out-Null

Write-Host 'Validating infrastructure/bicep/main.bicep...' -ForegroundColor Cyan
az bicep build --file (Join-Path $BicepRoot 'main.bicep') --outfile (Join-Path $TempOut 'main.json')
if ($LASTEXITCODE -ne 0) {
    throw 'Bicep build failed for main.bicep'
}

foreach ($envName in @('dev', 'test', 'prod')) {
    $paramFile = Join-Path $BicepRoot "parameters\$envName.bicepparam"
    Write-Host "Validating parameter file $envName.bicepparam..." -ForegroundColor Cyan
    az bicep build-params --file $paramFile --outfile (Join-Path $TempOut "$envName.parameters.json")
    if ($LASTEXITCODE -ne 0) {
        throw "Bicep build-params failed for $envName.bicepparam"
    }
}

Remove-Item -Recurse -Force $TempOut -ErrorAction SilentlyContinue
Write-Host 'All Bicep templates and parameter files validated cleanly.' -ForegroundColor Green
