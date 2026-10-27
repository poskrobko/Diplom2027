# Восстановление БД из зашифрованной копии. Сервер и ИИ-сервис на время восстановления останавливаются.
# Использование: .\scripts\restore.ps1 -File tourpodbor_20261027_210000.dump.enc
param([Parameter(Mandatory = $true)][string]$File)
. "$PSScriptRoot\lib\common.ps1"
. "$PSScriptRoot\lib\prereq.ps1"
. "$PSScriptRoot\lib\db.ps1"
. "$PSScriptRoot\lib\services.ps1"

try {
    Import-DotEnv -ToProcess | Out-Null
    $path = $File
    if (-not (Test-Path $path)) { $path = Join-Path $Root "backups\$File" }
    if (-not (Test-Path $path)) { throw "Файл копии не найден: $File" }

    Write-Host "Восстановление заменит текущие данные содержимым копии $(Split-Path $path -Leaf)." -ForegroundColor Yellow
    $answer = Read-Host 'Продолжить? (да/нет)'
    if ($answer -notin @('да', 'д', 'yes', 'y')) { Write-Warn2 'Отменено'; exit 0 }

    Stop-Caddy
    Stop-SavedProcess 'backend'
    Stop-SavedProcess 'ai-service'
    Start-PgCluster
    Push-Location (Join-Path $Root 'backend')
    try {
        if ((Invoke-Native (Get-VenvPython 'backend') @('-m', 'app.cli', 'restore', '--file', $path, '--yes')) -ne 0) { throw 'Восстановление завершилось с ошибкой' }
    } finally { Pop-Location }
    Write-Ok 'База восстановлена. Запустите систему: start.cmd'
} catch {
    Write-Fail $_.Exception.Message
    exit 1
}
