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
. "$PSScriptRoot\lib\build.ps1"

function Invoke-BackendCli([string[]]$CliArgs) {
    $py = Get-VenvPython 'backend'
    Push-Location (Join-Path $Root 'backend')
    try {
        if ((Invoke-Native $py (@('-m', 'app.cli') + $CliArgs)) -ne 0) { throw "Команда сервера «$($CliArgs -join ' ')» завершилась с ошибкой" }
    } finally { Pop-Location }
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
