# Состояние узлов «ТурПодбор».
. "$PSScriptRoot\lib\common.ps1"
. "$PSScriptRoot\lib\prereq.ps1"
. "$PSScriptRoot\lib\db.ps1"
. "$PSScriptRoot\lib\services.ps1"

$vars = Import-DotEnv
function Show([string]$Name, [bool]$Up, [string]$Where) {
    if ($Up) { Write-Host ("  {0,-12} работает   {1}" -f $Name, $Where) -ForegroundColor Green }
    else { Write-Host ("  {0,-12} остановлен" -f $Name) -ForegroundColor DarkGray }
}
Write-Host 'ТурПодбор — состояние' -ForegroundColor White
Show 'PostgreSQL' (Test-PgRunning) "127.0.0.1:$($vars['PG_PORT'])"
Show 'Ollama' (Test-PortOpen 11434) '127.0.0.1:11434'
Show 'ИИ-сервис' (Test-PortOpen ([int]$vars['AI_SERVICE_PORT'])) "127.0.0.1:$($vars['AI_SERVICE_PORT'])"
Show 'Сервер' (Test-PortOpen ([int]$vars['BACKEND_PORT'])) "127.0.0.1:$($vars['BACKEND_PORT'])"
Show 'Caddy' (Test-PortOpen ([int]$vars['CADDY_PORT'])) "https://localhost:$($vars['CADDY_PORT'])"
