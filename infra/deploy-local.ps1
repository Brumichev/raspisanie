param(
    [Parameter(Mandatory)]
    [ValidateSet('Staging', 'Test', 'Production')]
    [string]$Stage
)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true

if ($env:RELEASE_TAG -notmatch '^[a-f0-9]{40}$') { throw 'Нужен SHA версии' }
if (-not $env:DEPLOY_DIR) { throw 'Не задан DEPLOY_DIR' }
$root = Split-Path $PSScriptRoot -Parent
$deployDir = $env:DEPLOY_DIR
$production = $Stage -eq 'Production'
$contour = if ($production) { 'production' } else { 'staging' }
$configFile = Join-Path $deployDir ".env.$contour"
$project = "raspisanie-$contour"
if (-not (Test-Path -LiteralPath $configFile -PathType Leaf)) {
    throw "Отсутствует конфигурация $contour"
}
$compose = @('compose', '--project-name', $project, '--env-file', $configFile,
    '-f', (Join-Path $root 'infra/compose.deploy.yaml'))
$config = docker @compose config --format json | ConvertFrom-Json
$expectedDb = "raspisanie_$contour"
$apiPort = if ($production) { '8200' } else { '8100' }
$adminPort = if ($production) { '8281' } else { '8181' }
if ($config.services.database.environment.POSTGRES_DB -ne $expectedDb -or
    "$($config.services.api.ports[0].published)" -ne $apiPort -or
    "$($config.services.admin.ports[0].published)" -ne $adminPort) {
    throw 'Не совпадают база или порты контура'
}
$api = "http://127.0.0.1:$apiPort"
$admin = "http://127.0.0.1:$adminPort"

if ($Stage -eq 'Staging') {
    # Удаляются только синтетические данные выделенного проекта Staging.
    docker @compose down --volumes
    docker @compose up -d --no-build --wait --wait-timeout 180 database api admin
    Get-Content -Raw -Encoding UTF8 (Join-Path $root 'infra/staging-fixture.sql') |
        docker @compose exec -T database psql -v ON_ERROR_STOP=1 -U raspisanie -d raspisanie_staging
    return
}
if ($Stage -eq 'Test') {
    $env:ADMIN_TEST_URL = $admin
    $env:STUDENT_TEST_URL = $api
    $env:ADMIN_TOKEN = (docker @compose exec -T api printenv ADMIN_TOKEN).Trim()
    Write-Output "::add-mask::$env:ADMIN_TOKEN"
    $schedule = "$api/api/v1/schedule?group_id=1&date_from=2026-09-01&date_to=2026-09-01"
    if (@((Invoke-RestMethod ($schedule + '&subgroup=2')).days[0].lessons).Count -ne 0) {
        throw 'Ошибка фильтрации подгрупп'
    }
    $url = "$api/api/admin/lessons/1/room"
    $payload = '{"room_id":2,"expected_rooms":[1]}'
    $response = Invoke-WebRequest -Uri $url -Method Put -ContentType 'application/json' -Body $payload -SkipHttpErrorCheck
    if ($response.StatusCode -ne 401) { throw 'Ошибка контроля доступа' }
    python (Join-Path $root 'tests/e2e/admin_room.py')
    python (Join-Path $root 'tests/performance.py') --base-url $api --group-id 1 --date 2026-09-01 --room CI-A
    $response = Invoke-WebRequest -Uri $url -Method Put -ContentType 'application/json' -Body $payload -Headers @{Authorization="Bearer $env:ADMIN_TOKEN"} -SkipHttpErrorCheck
    if ($response.StatusCode -ne 409) { throw 'Ошибка проверки конфликта' }
    return
}

# Сохраняем версию только после успешного запуска и проверки данных.
$state = Join-Path $deployDir 'production-release.txt'
$previous = if (Test-Path -LiteralPath $state) { (Get-Content -Raw $state).Trim() } else { '' }
$desired = $env:RELEASE_TAG
$previousState = Join-Path $deployDir 'production-previous.txt'
if ($previous -match '^[a-f0-9]{40}$' -and $previous -ne $desired) {
    $backupDir = Join-Path $deployDir 'backups'
    New-Item -ItemType Directory -Force -Path $backupDir | Out-Null
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
    $backupFile = Join-Path $backupDir "production-$stamp-$($previous.Substring(0, 8)).dump"
    docker @compose exec -T database pg_dump -U raspisanie -d raspisanie_production -Fc -f /tmp/production-backup.dump
    docker @compose exec -T database pg_restore --list /tmp/production-backup.dump | Out-Null
    docker @compose cp database:/tmp/production-backup.dump $backupFile
    if ((Get-Item -LiteralPath $backupFile).Length -le 0) { throw 'Резервная копия пуста' }
    docker @compose exec -T database rm /tmp/production-backup.dump
}
try {
    docker @compose up -d --no-build --wait --wait-timeout 180 database api admin
    if (@((Invoke-RestMethod "$api/api/v1/courses").items).Count -eq 0) {
        $source = Join-Path $deployDir 'schedule_ready.db'
        if (-not (Test-Path -LiteralPath $source -PathType Leaf)) { throw 'Нет исходной базы расписания' }
        docker @compose cp $source api:/tmp/schedule_ready.db
        docker @compose exec -T api python /app/apps/backend/scripts/import_sqlite.py --source /tmp/schedule_ready.db --only-if-empty
    }
    if (@((Invoke-RestMethod "$api/api/v1/courses").items).Count -eq 0) { throw 'Расписание не загружено' }
    if ($previous -match '^[a-f0-9]{40}$' -and $previous -ne $desired) {
        $previous | Set-Content -LiteralPath $previousState -Encoding ascii
    }
    $desired | Set-Content -LiteralPath $state -Encoding ascii
} catch {
    if ($previous -match '^[a-f0-9]{40}$' -and $previous -ne $desired) {
        Write-Warning "Откат образов к $previous"
        $env:RELEASE_TAG = $previous
        docker @compose up -d --no-build --wait --wait-timeout 180 database api admin
    }
    throw
}
