$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$envFile = Join-Path $repoRoot '.env'
$backendProcess = $null
$tunnelProcess = $null
$pythonExe = (Get-Command python -ErrorAction Stop).Source

function Load-ProjectEnv {
    param([string]$Path)
    if (-not (Test-Path $Path)) { throw 'Скопируй .env.example в .env и задай пароль PostgreSQL.' }
    foreach ($line in Get-Content $Path) {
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
    if (-not $env:POSTGRES_DB) { $env:POSTGRES_DB = 'raspisanie' }
    if (-not $env:POSTGRES_USER) { $env:POSTGRES_USER = 'raspisanie' }
    Read-SecretEnv 'POSTGRES_PASSWORD' 'Задай пароль локальной базы PostgreSQL'
    if (-not $env:DATABASE_URL) {
        $escapedPassword = [uri]::EscapeDataString($env:POSTGRES_PASSWORD)
        $env:DATABASE_URL = "postgresql://$($env:POSTGRES_USER):$escapedPassword@localhost:5432/$($env:POSTGRES_DB)"
    }

    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { throw 'Установи и запусти Docker Desktop, затем повтори запуск.' }
    if (-not (Get-Command cloudflared -ErrorAction SilentlyContinue)) { throw 'Установи cloudflared для Windows и добавь его в PATH.' }

    $sqlitePath = $env:SCHEDULE_SQLITE_PATH
    if (-not $sqlitePath) { $sqlitePath = Read-Host 'Укажи полный путь к schedule_ready.db' }
    if (-not [System.IO.Path]::IsPathRooted($sqlitePath)) { $sqlitePath = Join-Path $repoRoot $sqlitePath }
    if (-not (Test-Path $sqlitePath)) { throw "Не найден файл базы: $sqlitePath" }

    Push-Location $repoRoot
    try {
        Write-Host 'Устанавливаю зависимости Python…'
        & $pythonExe -m pip install -e apps/backend -e apps/bot
        if ($LASTEXITCODE -ne 0) { throw 'Не удалось установить зависимости Python.' }

        Write-Host 'Запускаю PostgreSQL…'
        Invoke-Checked @('compose', '-f', 'infra/compose.yaml', 'up', '-d', 'database')
        Invoke-Checked @('compose', '-f', 'infra/compose.yaml', 'cp', 'database/migrations/001_initial.sql', 'database:/tmp/001_initial.sql')
        Invoke-Checked @('compose', '-f', 'infra/compose.yaml', 'exec', '-T', 'database', 'psql', '-U', $env:POSTGRES_USER, '-d', $env:POSTGRES_DB, '-v', 'ON_ERROR_STOP=1', '-f', '/tmp/001_initial.sql')

        Write-Host 'Импортирую расписание в PostgreSQL…'
        & $pythonExe apps/backend/scripts/import_sqlite.py --source $sqlitePath
        if ($LASTEXITCODE -ne 0) { throw 'Не удалось импортировать SQLite-базу.' }

        Write-Host 'Запускаю API и Mini App на http://localhost:8000 …'
        $backendProcess = Start-Process -FilePath $pythonExe -ArgumentList '-m uvicorn src.main:app --app-dir apps/backend --host 0.0.0.0 --port 8000' -WorkingDirectory $repoRoot -PassThru -WindowStyle Normal
        $healthy = $false
        for ($i = 0; $i -lt 30; $i++) {
            Start-Sleep -Seconds 1
            try {
                $response = Invoke-WebRequest -Uri 'http://localhost:8000/health' -UseBasicParsing -TimeoutSec 2
                if ($response.StatusCode -eq 200) { $healthy = $true; break }
            } catch {}
        }
        if (-not $healthy) { throw 'API не запустился. Проверь окно сервера и .env.' }

        Write-Host 'Открываю временный HTTPS-туннель. Скопируй trycloudflare.com адрес из нового окна.'
        $tunnelProcess = Start-Process -FilePath (Get-Command cloudflared).Source -ArgumentList 'tunnel --url http://localhost:8000' -PassThru -WindowStyle Normal
        $miniappUrl = (Read-Host 'Вставь сюда HTTPS-адрес туннеля').Trim()
        if ($miniappUrl -notmatch '^https://[A-Za-z0-9.-]+\.trycloudflare\.com/?$') { throw 'Нужен адрес вида https://....trycloudflare.com' }
        $env:MINIAPP_URL = $miniappUrl.TrimEnd('/')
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
    if (Get-Command docker -ErrorAction SilentlyContinue) {
        Push-Location $repoRoot
        try { & docker compose -f infra/compose.yaml stop database | Out-Null } catch {}
        Pop-Location
    }
}
