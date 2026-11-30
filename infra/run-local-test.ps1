param([switch]$LocalOnly)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$envFile = Join-Path $repoRoot '.env'
$backendProcess = $null
$tunnelProcess = $null
$apiOrigin = 'http://127.0.0.1:8000'
$python = Get-Command python -ErrorAction SilentlyContinue
if (-not $python) { throw 'Установи Python 3.12 и добавь его в PATH.' }
$pythonExe = $python.Source

function Load-ProjectEnv {
    param([string]$Path)
    if (-not (Test-Path $Path)) { throw 'Скопируй .env.example в .env и задай пароль PostgreSQL.' }
    foreach ($line in Get-Content -LiteralPath $Path -Encoding UTF8) {
        if ($line -match '^\s*#' -or $line -notmatch '^\s*([^=]+)=(.*)$') { continue }
        $name = $matches[1].Trim()
        if ($name -eq 'TELEGRAM_BOT_TOKEN') { continue }
        $value = $matches[2].Trim().Trim('"').Trim("'")
        if ($value) { [Environment]::SetEnvironmentVariable($name, $value, 'Process') }
    }
}

function Read-SecretEnv {
    param([string]$Name, [string]$Prompt)
    $current = [Environment]::GetEnvironmentVariable($Name, 'Process')
    if ($current) { return }
    $secure = Read-Host $Prompt -AsSecureString
    $ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
    try { [Environment]::SetEnvironmentVariable($Name, [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr), 'Process') }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }
}

function Invoke-Checked {
    param([string[]]$Arguments)
    & docker @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Команда docker завершилась с кодом $LASTEXITCODE." }
}

try {
    Load-ProjectEnv $envFile
    & $pythonExe --version
    if ($LASTEXITCODE -ne 0) { throw 'Python не запускается. Проверь установку и PATH.' }
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { throw 'Установи Docker Desktop.' }
    & docker info --format '{{.ServerVersion}}' | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Запусти Docker Desktop и дождись готовности Docker Engine.' }
    if (-not $LocalOnly -and -not (Get-Command cloudflared -ErrorAction SilentlyContinue)) { throw 'Установи cloudflared для Windows и добавь его в PATH.' }

    if (-not $env:POSTGRES_DB) { $env:POSTGRES_DB = 'raspisanie' }
    if (-not $env:POSTGRES_USER) { $env:POSTGRES_USER = 'raspisanie' }
    Read-SecretEnv 'POSTGRES_PASSWORD' 'Задай пароль локальной базы PostgreSQL'
    # Этот сценарий работает только с локальной БД из Compose.
    $dbUser = [uri]::EscapeDataString($env:POSTGRES_USER)
    $dbPassword = [uri]::EscapeDataString($env:POSTGRES_PASSWORD)
    $dbName = [uri]::EscapeDataString($env:POSTGRES_DB)
    $env:DATABASE_URL = "postgresql://${dbUser}:${dbPassword}@127.0.0.1:5432/$dbName"

    $sqlitePath = $env:SCHEDULE_SQLITE_PATH
    if (-not $sqlitePath) { $sqlitePath = Read-Host 'Укажи полный путь к schedule_ready.db' }
    if (-not [System.IO.Path]::IsPathRooted($sqlitePath)) { $sqlitePath = Join-Path $repoRoot $sqlitePath }
    if (-not (Test-Path -LiteralPath $sqlitePath -PathType Leaf)) { throw "Не найден файл базы: $sqlitePath" }

    Push-Location $repoRoot
    try {
        Write-Host 'Устанавливаю зависимости Python…'
        $pipArguments = @('-m', 'pip', 'install', '-e', 'apps/backend')
        if (-not $LocalOnly) { $pipArguments += @('-e', 'apps/bot') }
        & $pythonExe @pipArguments
        if ($LASTEXITCODE -ne 0) { throw 'Не удалось установить зависимости Python.' }

        Write-Host 'Запускаю PostgreSQL…'
        Invoke-Checked @('compose', '-f', 'infra/compose.yaml', 'up', '-d', '--wait', '--wait-timeout', '60', 'database')
        & $pythonExe apps/backend/scripts/apply_migrations.py
        if ($LASTEXITCODE -ne 0) { throw 'Не удалось применить миграции. Для существующего тома используй пароль, с которым создана БД.' }

        Write-Host 'Импортирую расписание в PostgreSQL…'
        & $pythonExe apps/backend/scripts/import_sqlite.py --source $sqlitePath --only-if-empty
        if ($LASTEXITCODE -ne 0) { throw 'Не удалось импортировать SQLite-базу.' }

        Write-Host "Запускаю API и Mini App на $apiOrigin …"
        $apiLog = Join-Path $repoRoot 'backend.log'
        $backendProcess = Start-Process -FilePath $pythonExe -ArgumentList '-m uvicorn src.main:app --app-dir apps/backend --host 127.0.0.1 --port 8000' -WorkingDirectory $repoRoot -PassThru -WindowStyle Hidden -RedirectStandardError $apiLog -RedirectStandardOutput (Join-Path $repoRoot 'backend-access.log')
        $healthy = $false
        for ($i = 0; $i -lt 30; $i++) {
            Start-Sleep -Seconds 1
            try {
                if ($backendProcess.HasExited) { break }
                $health = Invoke-RestMethod -Uri "$apiOrigin/health" -TimeoutSec 2
                if ($health.status -eq 'ok') { $healthy = $true; break }
            } catch {}
        }
        if (-not $healthy) { throw "API не готов. Проверь $apiLog и настройки PostgreSQL." }
        $courses = Invoke-RestMethod -Uri "$apiOrigin/api/v1/courses" -TimeoutSec 5
        if (-not $courses.items) { throw 'В PostgreSQL нет учебных групп. Проверь импорт и выбранную базу.' }
        if ($LocalOnly) {
            Write-Host "Открой $apiOrigin в браузере. Для остановки нажми Ctrl+C."
            Wait-Process -Id $backendProcess.Id
            return
        }

        Write-Host 'Открываю временный HTTPS-туннель. Скопируй trycloudflare.com адрес из нового окна.'
        $tunnelLog = Join-Path $repoRoot 'cloudflared.log'
        $tunnelProcess = Start-Process -FilePath (Get-Command cloudflared).Source -ArgumentList "tunnel --url $apiOrigin --logfile `"$tunnelLog`"" -PassThru -WindowStyle Normal
        $miniappUrl = (Read-Host 'Вставь сюда HTTPS-адрес туннеля').Trim()
        if ($miniappUrl -notmatch '^https://[A-Za-z0-9.-]+\.trycloudflare\.com/?$') { throw 'Нужен адрес вида https://....trycloudflare.com' }
        $env:MINIAPP_URL = $miniappUrl.TrimEnd('/')
        $publicReady = $false
        for ($i = 0; $i -lt 10 -and -not $tunnelProcess.HasExited; $i++) {
            try {
                $publicCourses = Invoke-RestMethod -Uri "$env:MINIAPP_URL/api/v1/courses" -TimeoutSec 3
                if ($publicCourses.items) { $publicReady = $true; break }
            } catch {}
            Start-Sleep -Seconds 2
        }
        if (-not $publicReady) { throw "Локальный API работает, но запрос через туннель не прошёл. Проверь текущий URL и $tunnelLog." }
        $env:TELEGRAM_BOT_TOKEN = $null
        Read-SecretEnv 'TELEGRAM_BOT_TOKEN' 'Вставь новый токен BotFather (ввод скрыт)'

        Write-Host 'Запускаю бота. Теперь открой его в Telegram и отправь /start. Для остановки нажми Ctrl+C.'
        & $pythonExe apps/bot/src/main.py
    }
    finally {
        Pop-Location
    }
}
catch {
    Write-Error $_
    throw
}
finally {
    if ($tunnelProcess -and -not $tunnelProcess.HasExited) { Stop-Process -Id $tunnelProcess.Id -Force -ErrorAction SilentlyContinue }
    if ($backendProcess -and -not $backendProcess.HasExited) { Stop-Process -Id $backendProcess.Id -Force -ErrorAction SilentlyContinue }
}
