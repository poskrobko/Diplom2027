# Управление собственным кластером PostgreSQL проекта (runtime\pgdata).
# Требует предварительно подключённого common.ps1.

function Get-PgEnv {
    $vars = Import-DotEnv
    return @{
        Port = [int]$vars['PG_PORT']
        Db = $vars['PG_DB']
        TestDb = $vars['PG_TEST_DB']
        Super = $vars['PG_SUPERUSER']
        SuperPassword = $vars['PG_SUPERUSER_PASSWORD']
        App = $vars['PG_APP_USER']
        AppPassword = $vars['PG_APP_PASSWORD']
    }
}

function Test-PgRunning {
    $ErrorActionPreference = 'Continue'
    $bin = Find-PgBin
    if (-not $bin -or -not (Test-Path (Join-Path $PgData 'PG_VERSION'))) { return $false }
    & (Join-Path $bin 'pg_ctl.exe') status -D $PgData *> $null
    return ($LASTEXITCODE -eq 0)
}

function Invoke-PgSql([string]$Sql, [string]$Database = 'postgres') {
    $ErrorActionPreference = 'Continue'
    $bin = Find-PgBin
    $pg = Get-PgEnv
    $env:PGPASSWORD = $pg.SuperPassword
    try {
        $out = & (Join-Path $bin 'psql.exe') -h 127.0.0.1 -p $pg.Port -U $pg.Super -d $Database -v ON_ERROR_STOP=1 -tAc $Sql 2>&1
        if ($LASTEXITCODE -ne 0) { throw "psql: $out" }
        return $out
    } finally { Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue }
}

function Initialize-PgCluster {
    $ErrorActionPreference = 'Continue'
    $bin = Find-PgBin
    if (-not $bin) { throw 'Не найдены программы PostgreSQL (pg_ctl.exe). Установите PostgreSQL 17.' }
    if (Test-Path (Join-Path $PgData 'PG_VERSION')) { Write-Ok 'Кластер БД уже создан'; return }
    $pg = Get-PgEnv
    Ensure-Dir $Runtime
    $pwFile = Join-Path $Runtime 'pwfile.tmp'
    Set-Content -Path $pwFile -Value $pg.SuperPassword -Encoding ASCII -NoNewline
    try {
        Write-Step 'Создание кластера PostgreSQL проекта'
        & (Join-Path $bin 'initdb.exe') -D $PgData -U $pg.Super --pwfile=$pwFile --auth=scram-sha-256 --encoding=UTF8 --locale-provider=icu --icu-locale=ru-RU --locale=C *> (Join-Path $Runtime 'initdb.log')
        if ($LASTEXITCODE -ne 0) {
            Write-Warn2 'ICU-локаль недоступна, создаю кластер с локалью C'
            if (Test-Path $PgData) { Remove-Item -Recurse -Force $PgData }
            & (Join-Path $bin 'initdb.exe') -D $PgData -U $pg.Super --pwfile=$pwFile --auth=scram-sha-256 --encoding=UTF8 --locale=C *> (Join-Path $Runtime 'initdb.log')
            if ($LASTEXITCODE -ne 0) { throw "initdb завершился с ошибкой, см. runtime\initdb.log" }
        }
    } finally { Remove-Item $pwFile -Force -ErrorAction SilentlyContinue }

    # Настройки: только localhost, свой порт, умеренная память.
    $conf = @"

# --- Настройки проекта ТурПодбор ---
listen_addresses = '127.0.0.1'
port = $($pg.Port)
max_connections = 50
shared_buffers = 256MB
work_mem = 8MB
password_encryption = 'scram-sha-256'
logging_collector = off
"@
    Add-Content -Path (Join-Path $PgData 'postgresql.conf') -Value $conf -Encoding ASCII
    Write-Ok 'Кластер создан'
}

function Start-PgCluster {
    if (Test-PgRunning) { Write-Ok 'PostgreSQL уже запущен'; return }
    $bin = Find-PgBin
    Ensure-Dir $Logs
    Write-Step 'Запуск PostgreSQL'
    # pg_ctl запускается отдельным скрытым процессом: иначе PowerShell ждёт закрытия потоков вывода,
    # которые наследует сервер, и зависает.
    $argList = @('start', '-D', "`"$PgData`"", '-l', "`"$(Join-Path $Logs 'postgres.log')`"", '-w', '-t', '60')
    $p = Start-Process -FilePath (Join-Path $bin 'pg_ctl.exe') -ArgumentList $argList -WindowStyle Hidden -PassThru
    if (-not $p.WaitForExit(90000) -or $p.ExitCode -ne 0) {
        if (-not (Test-PgRunning)) { throw 'Не удалось запустить PostgreSQL, см. runtime\logs\postgres.log' }
    }
    Write-Ok "PostgreSQL слушает 127.0.0.1:$((Get-PgEnv).Port)"
}

# Безопасная остановка: smart (ждём отключения клиентов), затем fast (корректное завершение с контрольной точкой).
# Режим immediate и принудительное завершение процесса не используются.
function Stop-PgCluster {
    $ErrorActionPreference = 'Continue'
    if (-not (Test-PgRunning)) { Write-Ok 'PostgreSQL не запущен'; return }
    $bin = Find-PgBin
    $ctl = Join-Path $bin 'pg_ctl.exe'
    Write-Step 'Безопасная остановка PostgreSQL'
    try { Invoke-PgSql 'CHECKPOINT;' | Out-Null } catch { }
    & $ctl stop -D $PgData -m smart -w -t 30 *> $null
    if ($LASTEXITCODE -ne 0) {
        Write-Warn2 'Остались активные подключения — завершаю их корректно (режим fast)'
        & $ctl stop -D $PgData -m fast -w -t 60 *> $null
    }
    if (Test-PgRunning) { throw 'PostgreSQL не остановился. Повторите stop.ps1 позже.' }
    Write-Ok 'PostgreSQL остановлен корректно'
}

function Initialize-PgDatabases {
    $pg = Get-PgEnv
    Write-Step 'Проверка ролей и баз данных'
    $exists = Invoke-PgSql "SELECT 1 FROM pg_roles WHERE rolname = '$($pg.App)'"
    if (-not $exists) {
        Invoke-PgSql "CREATE ROLE $($pg.App) LOGIN PASSWORD '$($pg.AppPassword)' NOSUPERUSER NOCREATEROLE NOCREATEDB" | Out-Null
        Write-Ok "Создана роль приложения $($pg.App)"
    }
    foreach ($db in @($pg.Db, $pg.TestDb)) {
        $dbExists = Invoke-PgSql "SELECT 1 FROM pg_database WHERE datname = '$db'"
        if (-not $dbExists) {
            Invoke-PgSql "CREATE DATABASE $db OWNER $($pg.App) ENCODING 'UTF8' TEMPLATE template0" | Out-Null
            Invoke-PgSql "REVOKE ALL ON DATABASE $db FROM PUBLIC" | Out-Null
            Write-Ok "Создана база $db"
        }
    }
}
