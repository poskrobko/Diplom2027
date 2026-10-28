# Остановка всех узлов «ТурПодбор» в безопасном порядке:
# прокси → сервер → ИИ-сервис → Ollama (если запускали мы) → PostgreSQL (smart, затем fast).
# Использование: .\scripts\stop.ps1 [-Backup] [-KeepOllama]
param([switch]$Backup, [switch]$KeepOllama)
. "$PSScriptRoot\lib\common.ps1"
. "$PSScriptRoot\lib\prereq.ps1"
. "$PSScriptRoot\lib\db.ps1"
. "$PSScriptRoot\lib\services.ps1"

try {
    Write-Host ''
    Write-Host 'ТурПодбор — остановка' -ForegroundColor White
    Write-Host '---------------------'
    Stop-Caddy
    Stop-SavedProcess 'backend'
    Stop-SavedProcess 'ai-service'

    if ($Backup -and (Test-PgRunning)) {
        Write-Step 'Резервная копия перед остановкой'
        & "$PSScriptRoot\backup.ps1" -KeepRunning
    }

    if (-not $KeepOllama) { Stop-SavedProcess 'ollama' }
    Stop-PgCluster
    Remove-Item (Join-Path $Runtime 'edition.running') -ErrorAction SilentlyContinue
    Write-Host ''
    Write-Ok 'Все узлы остановлены'
    exit 0
} catch {
    Write-Fail $_.Exception.Message
    exit 1
}
