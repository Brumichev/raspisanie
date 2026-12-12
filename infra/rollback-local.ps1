param(
    [string]$DeployDir = 'C:\raspisanie-deploy'
)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$root = Split-Path $PSScriptRoot -Parent
$currentPath = Join-Path $DeployDir 'production-release.txt'
$previousPath = Join-Path $DeployDir 'production-previous.txt'
$current = (Get-Content -LiteralPath $currentPath -Raw).Trim()
$previous = (Get-Content -LiteralPath $previousPath -Raw).Trim()
if ($current -notmatch '^[a-f0-9]{40}$' -or $previous -notmatch '^[a-f0-9]{40}$' -or $current -eq $previous) {
    throw 'Нет двух разных подтверждённых версий'
}
$env:RELEASE_TAG = $previous
$compose = @('compose', '--project-name', 'raspisanie-production',
    '--env-file', (Join-Path $DeployDir '.env.production'),
    '-f', (Join-Path $root 'infra/compose.deploy.yaml'))
$config = docker @compose config --format json | ConvertFrom-Json
if ($config.services.database.environment.POSTGRES_DB -ne 'raspisanie_production' -or
    "$($config.services.api.ports[0].published)" -ne '8200') {
    throw 'Неверная конфигурация Production'
}
foreach ($name in @('api', 'admin')) {
    docker image inspect "raspisanie-${name}:$previous" | Out-Null
}
try {
    docker @compose up -d --no-build --wait --wait-timeout 180 database api admin
    if (@((Invoke-RestMethod 'http://127.0.0.1:8200/api/v1/courses').items).Count -eq 0) {
        throw 'Расписание недоступно после отката'
    }
    $current | Set-Content -LiteralPath $previousPath -Encoding ascii
    $previous | Set-Content -LiteralPath $currentPath -Encoding ascii
    Write-Output "Текущая версия: $previous"
} catch {
    $env:RELEASE_TAG = $current
    docker @compose up -d --no-build --wait --wait-timeout 180 database api admin
    throw
}
