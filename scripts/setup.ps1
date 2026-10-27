# Первичная установка «ТурПодбор». Повторный запуск безопасен: выполняется только недостающее.
# Использование: .\scripts\setup.ps1 [-TrustCert] [-ScheduleBackup] [-Edition coursework|diploma]
param(
    [switch]$TrustCert,
    [switch]$ScheduleBackup,
    [ValidateSet('coursework', 'diploma')][string]$Edition
)
. "$PSScriptRoot\lib\common.ps1"
. "$PSScriptRoot\lib\prereq.ps1"
. "$PSScriptRoot\lib\envfile.ps1"
. "$PSScriptRoot\lib\db.ps1"
. "$PSScriptRoot\lib\services.ps1"

function Get-FileHashText([string]$Path) {
    if (-not (Test-Path $Path)) { return '' }
    return (Get-FileHash -Algorithm SHA256 -Path $Path).Hash
}

function Ensure-Venv([string]$Service, [string]$Python) {
    $dir = Join-Path $Root $Service
    $venvPy = Get-VenvPython $Service
    if (-not (Test-Path $venvPy)) {
        Write-Step "Создание окружения Python: $Service"
        if ((Invoke-Native $Python @('-m', 'venv', (Join-Path $dir '.venv'))) -ne 0) { throw "Не удалось создать окружение $Service\.venv" }
    }
    $req = Join-Path $dir 'requirements.txt'
    $stamp = Join-Path $dir '.venv\.requirements.sha256'
    $hash = Get-FileHashText $req
    if ((Test-Path $stamp) -and ((Get-Content $stamp -Raw).Trim() -eq $hash)) { Write-Ok "Зависимости $Service актуальны"; return }
    Write-Step "Установка зависимостей: $Service"
    if ((Invoke-Native $venvPy @('-m', 'pip', 'install', '--disable-pip-version-check', '-q', '-r', $req)) -ne 0) { throw "Не удалось установить зависимости $Service" }
    Set-Content -Path $stamp -Value $hash -Encoding ASCII
    Write-Ok "Зависимости $Service установлены"
}

function Invoke-BackendCli([string[]]$CliArgs) {
    $py = Get-VenvPython 'backend'
    Push-Location (Join-Path $Root 'backend')
    try {
        if ((Invoke-Native $py (@('-m', 'app.cli') + $CliArgs)) -ne 0) { throw "Команда сервера «$($CliArgs -join ' ')» завершилась с ошибкой" }
    } finally { Pop-Location }
}

function Build-Frontend {
    $dir = Join-Path $Root 'frontend'
    $dist = Join-Path $dir 'dist\index.html'
    $stamp = Join-Path $Runtime 'frontend-build.sha256'
    # Отпечаток исходников: package-lock + все файлы src.
    $files = @(Get-ChildItem (Join-Path $dir 'src') -Recurse -File) + @(Get-Item (Join-Path $dir 'package-lock.json'))
    $sig = ($files | Sort-Object FullName | ForEach-Object { "$($_.FullName)|$($_.Length)|$($_.LastWriteTimeUtc.Ticks)" }) -join "`n"
    $sha = [BitConverter]::ToString((New-Object Security.Cryptography.SHA256Managed).ComputeHash([Text.Encoding]::UTF8.GetBytes($sig))).Replace('-', '')
    if ((Test-Path $dist) -and (Test-Path $stamp) -and ((Get-Content $stamp -Raw).Trim() -eq $sha)) { Write-Ok 'Клиент уже собран'; return }
    Push-Location $dir
    try {
        if (-not (Test-Path (Join-Path $dir 'node_modules'))) {
            Write-Step 'Установка зависимостей клиента (npm ci)'
            if ((Invoke-Native 'npm.cmd' @('ci', '--no-audit', '--no-fund')) -ne 0) { throw 'npm ci завершился с ошибкой' }
        }
        Write-Step 'Сборка клиента'
        if ((Invoke-Native 'npm.cmd' @('run', 'build')) -ne 0) { throw 'Сборка клиента завершилась с ошибкой' }
    } finally { Pop-Location }
    Set-Content -Path $stamp -Value $sha -Encoding ASCII
    Write-Ok 'Клиент собран'
}

function Set-EnvValue([string]$Key, [string]$Value) {
    $lines = Get-Content -Path $EnvFile -Encoding UTF8
    $found = $false
    $out = foreach ($l in $lines) { if ($l -match "^$Key=") { $found = $true; "$Key=$Value" } else { $l } }
    if (-not $found) { $out += "$Key=$Value" }
    [System.IO.File]::WriteAllLines($EnvFile, $out, (New-Object System.Text.UTF8Encoding($false)))
}

try {
    Write-Host ''
    Write-Host 'ТурПодбор — установка' -ForegroundColor White
    Write-Host '---------------------'
    Ensure-Dir $Runtime; Ensure-Dir $Logs

    Write-Step 'Проверка программ'
    $python = Ensure-Python
    Ensure-Node
    Ensure-PostgreSQL | Out-Null
    Ensure-OllamaInstalled | Out-Null
    Ensure-Caddy | Out-Null

    Initialize-EnvFile
    if ($Edition) { Set-EnvValue 'EDITION' $Edition; Write-Ok "Редакция: $Edition" }
    Import-DotEnv -ToProcess | Out-Null

    Initialize-PgCluster
    Start-PgCluster
    Initialize-PgDatabases

    Ensure-Venv 'backend' $python
    Ensure-Venv 'ai-service' $python

    Write-Step 'Миграции базы данных'
    Invoke-BackendCli @('migrate')
    Write-Step 'Демонстрационные данные'
    Invoke-BackendCli @('seed', '--path', (Join-Path $Root 'seed'))
    Invoke-BackendCli @('create-demo-users', '--output', (Join-Path $Runtime 'demo-accounts.txt'))

    Start-OllamaIfNeeded
    Ensure-OllamaModels

    Build-Frontend

    if ($TrustCert) { Set-Content -Path (Join-Path $Runtime 'caddy-trust.wanted') -Value '1' -Encoding ASCII }

    if ($ScheduleBackup) {
        Write-Step 'Ежедневное резервное копирование (Планировщик заданий, 21:00)'
        $action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -WindowStyle Hidden -File `"$Root\scripts\backup.ps1`""
        $trigger = New-ScheduledTaskTrigger -Daily -At 21:00
        Register-ScheduledTask -TaskName 'TourPodbor-Backup' -Action $action -Trigger $trigger -Description 'Резервная копия БД ТурПодбор' -Force | Out-Null
        Write-Ok 'Задача TourPodbor-Backup создана'
    }

    Set-Content -Path (Join-Path $Runtime 'setup.done') -Value (Get-Date -Format s) -Encoding ASCII
    Write-Host ''
    Write-Ok 'Установка завершена. Запуск: start.cmd (или .\scripts\start.ps1)'
    exit 0
} catch {
    Write-Fail $_.Exception.Message
    exit 1
}
