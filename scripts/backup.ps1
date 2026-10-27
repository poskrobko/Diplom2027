# Зашифрованная резервная копия БД в каталог backups\ (хранятся 14 последних).
# Если БД не была запущена — запускается на время копирования и затем безопасно останавливается.
# Использование: .\scripts\backup.ps1 [-KeepRunning]
param([switch]$KeepRunning)
. "$PSScriptRoot\lib\common.ps1"
. "$PSScriptRoot\lib\db.ps1"

try {
    Import-DotEnv -ToProcess | Out-Null
    $wasRunning = Test-PgRunning
    if (-not $wasRunning) { Start-PgCluster }
    Write-Step 'Резервное копирование БД'
    Push-Location (Join-Path $Root 'backend')
    try {
        if ((Invoke-Native (Join-Path $Root 'backend\.venv\Scripts\python.exe') @('-m', 'app.cli', 'backup')) -ne 0) { throw 'Резервное копирование завершилось с ошибкой' }
    } finally { Pop-Location }
    Write-Ok 'Копия сохранена в каталоге backups\'
    if (-not $wasRunning -and -not $KeepRunning) { Stop-PgCluster }
    exit 0
} catch {
    Write-Fail $_.Exception.Message
    exit 1
}
