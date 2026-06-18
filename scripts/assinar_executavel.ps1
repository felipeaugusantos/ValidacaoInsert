$ErrorActionPreference = "Stop"

param(
    [Parameter(Mandatory = $true)]
    [string]$CertPath,

    [Parameter(Mandatory = $true)]
    [string]$CertPassword,

    [string]$ExePath = ".\dist\AjusteInsert.exe",
    [string]$TimestampUrl = "http://timestamp.digicert.com"
)

if (-not (Test-Path $ExePath)) {
    Write-Error "Executavel nao encontrado em: $ExePath"
}

if (-not (Test-Path $CertPath)) {
    Write-Error "Certificado nao encontrado em: $CertPath"
}

$signtool = Get-Command signtool.exe -ErrorAction SilentlyContinue
if (-not $signtool) {
    Write-Error "signtool.exe nao encontrado. Instale o Windows SDK ou adicione signtool ao PATH."
}

& $signtool.Source sign `
    /f $CertPath `
    /p $CertPassword `
    /fd SHA256 `
    /tr $TimestampUrl `
    /td SHA256 `
    $ExePath

& $signtool.Source verify /pa /v $ExePath

Write-Host "Executavel assinado: $ExePath"
