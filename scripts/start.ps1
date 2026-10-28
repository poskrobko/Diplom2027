# Запуск всех узлов «ТурПодбор». При первом запуске автоматически выполняет setup.ps1.
# Использование: .\scripts\start.ps1 [-NoBrowser] [-Edition coursework|diploma]
param([switch]$NoBrowser, [ValidateSet('coursework', 'diploma')][string]$Edition)
. "$PSScriptRoot\lib\common.ps1"
. "$PSScriptRoot\lib\prereq.ps1"
. "$PSScriptRoot\lib\db.ps1"
. "$PSScriptRoot\lib\services.ps1"
. "$PSScriptRoot\lib\build.ps1"

try {
    $needSetup = -not (Test-Path (Join-Path $Runtime 'setup.done')) -or -not (Test-Path $EnvFile)
    if ($needSetup) {
        Write-Host 'Первый запуск — выполняю установку...' -ForegroundColor White
        & "$PSScriptRoot\setup.ps1"
        if ($LASTEXITCODE -ne 0) { throw 'Установка не завершена, запуск невозможен.' }
    }

    Write-Host ''
    Write-Host 'ТурПодбор — запуск' -ForegroundColor White
    Write-Host '------------------'
    if ($Edition) { Set-EnvValue 'EDITION' $Edition }
    $vars = Import-DotEnv -ToProcess
    Refresh-Path
    $edition = $vars['EDITION']
    if (-not $edition) { $edition = 'coursework' }
    if ($edition -eq 'diploma') { Write-Ok 'Редакция: дипломный проект' } else { Write-Ok 'Редакция: курсовой проект' }
    if ((Test-ProcessAlive 'backend') -or (Test-ProcessAlive 'ai-service')) {
        $running = Get-Content (Join-Path $Runtime 'edition.running') -ErrorAction SilentlyContinue
        if ($running -and $running.Trim() -ne $edition) { throw "Система уже запущена в другой редакции ($running). Сначала выполните stop.cmd." }
    }

    # Обновления кода: зависимости и сборка клиента (быстро, если ничего не менялось).
    Ensure-Venv 'backend' $null
    Ensure-Venv 'ai-service' $null
    Build-Frontend

    Start-PgCluster

    # При смене редакции применяем её миграции (дипломная ветка добавляет таблицы поверх курсовой).
    $appliedFile = Join-Path $Runtime 'edition.applied'
    $applied = Get-Content $appliedFile -ErrorAction SilentlyContinue
    if (-not $applied -or $applied.Trim() -ne $edition) {
        Write-Step "Миграции базы данных для редакции $edition"
        Push-Location (Join-Path $Root 'backend')
        try {
            if ((Invoke-Native (Get-VenvPython 'backend') @('-m', 'app.cli', 'migrate')) -ne 0) { throw 'Миграции не применены' }
        } finally { Pop-Location }
        Set-Content -Path $appliedFile -Value $edition -Encoding ASCII
    }
    Start-OllamaIfNeeded
    Start-PythonService 'ai-service' 'ai-service' ([int]$vars['AI_SERVICE_PORT']) "http://127.0.0.1:$($vars['AI_SERVICE_PORT'])/v1/health"
    Start-PythonService 'backend' 'backend' ([int]$vars['BACKEND_PORT']) "http://127.0.0.1:$($vars['BACKEND_PORT'])/api/health"

    # Векторы достопримечательностей: досчитать отсутствующие/устаревшие (быстро, если всё актуально).
    Write-Step 'Проверка векторов базы знаний'
    Push-Location (Join-Path $Root 'backend')
    try {
        if ((Invoke-Native (Get-VenvPython 'backend') @('-m', 'app.cli', 'embeddings-rebuild', '--only-stale')) -ne 0) { Write-Warn2 'Векторы не пересчитаны — подбор будет работать в упрощённом режиме сопоставления интересов' }
    } finally { Pop-Location }

    Start-Caddy

    $trustWanted = Join-Path $Runtime 'caddy-trust.wanted'
    $trusted = Join-Path $Runtime 'caddy-trust.done'
    if ((Test-Path $trustWanted) -and -not (Test-Path $trusted)) {
        Write-Step 'Установка сертификата Caddy в хранилище пользователя (подтвердите в окне Windows)'
        $env:XDG_DATA_HOME = (Join-Path $Runtime 'caddy-data')
        if ((Invoke-Native (Find-Caddy) @('trust', '--address', '127.0.0.1:2019')) -eq 0) { Set-Content -Path $trusted -Value '1' -Encoding ASCII; Write-Ok 'Сертификат установлен' }
    }

    Set-Content -Path (Join-Path $Runtime 'edition.running') -Value $edition -Encoding ASCII
    $url = "https://localhost:$($vars['CADDY_PORT'])"
    Write-Host ''
    Write-Ok "Система запущена: $url"
    Write-Host "    Демо-аккаунты: runtime\demo-accounts.txt" -ForegroundColor Gray
    Write-Host "    Журналы:       runtime\logs\" -ForegroundColor Gray
    Write-Host "    Остановка:     stop.cmd (или .\scripts\stop.ps1)" -ForegroundColor Gray
    if (-not $NoBrowser) { Start-Process $url }
    exit 0
} catch {
    Write-Fail $_.Exception.Message
    Write-Host '    Частично запущенные узлы можно остановить: .\scripts\stop.ps1' -ForegroundColor Gray
    exit 1
}
