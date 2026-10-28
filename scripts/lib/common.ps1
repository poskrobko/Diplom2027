# Общие функции скриптов «ТурПодбор». Совместимо с Windows PowerShell 5.1 и PowerShell 7.
# Подключение: . "$PSScriptRoot\lib\common.ps1"

$ErrorActionPreference = 'Stop'
# Вывод Python-команд в UTF-8, чтобы русский текст не искажался в консоли и журналах.
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONUTF8 = '1'
$script:Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$script:Runtime = Join-Path $Root 'runtime'
$script:Logs = Join-Path $Runtime 'logs'
$script:Pids = Join-Path $Runtime 'pids'
$script:PgData = Join-Path $Runtime 'pgdata'
$script:EnvFile = Join-Path $Root '.env'

function Write-Step([string]$Text) { Write-Host "==> $Text" -ForegroundColor Cyan }
function Write-Ok([string]$Text) { Write-Host "    [OK] $Text" -ForegroundColor Green }
function Write-Warn2([string]$Text) { Write-Host "    [!] $Text" -ForegroundColor Yellow }
function Write-Fail([string]$Text) { Write-Host "    [ОШИБКА] $Text" -ForegroundColor Red }

# Запуск внешней программы с выводом в консоль. Успех определяется только кодом возврата:
# Windows PowerShell 5.1 при ErrorActionPreference=Stop считает ошибкой любую строку в stderr
# (так пишут журналы alembic, pip, npm), поэтому stderr превращается в обычный текст.
function Invoke-Native([string]$Exe, [string[]]$ArgList, [switch]$Quiet) {
    $ErrorActionPreference = 'Continue'
    if ($Quiet) {
        & $Exe @ArgList *> $null
    } else {
        & $Exe @ArgList 2>&1 | ForEach-Object {
            if ($_ -is [System.Management.Automation.ErrorRecord]) { Write-Host "    $($_.Exception.Message)" -ForegroundColor DarkGray }
            else { Write-Host "    $_" -ForegroundColor DarkGray }
        }
    }
    return $LASTEXITCODE
}

function Ensure-Dir([string]$Path) {
    if (-not (Test-Path $Path)) { New-Item -ItemType Directory -Force -Path $Path | Out-Null }
}

function Refresh-Path {
    $machine = [Environment]::GetEnvironmentVariable('Path', 'Machine')
    $user = [Environment]::GetEnvironmentVariable('Path', 'User')
    $env:Path = "$machine;$user"
}

function New-Secret([int]$Bytes = 32) {
    $buf = New-Object byte[] $Bytes
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($buf)
    return [Convert]::ToBase64String($buf)
}

function New-Password([int]$Length = 24) {
    $chars = [char[]]'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789'
    $buf = New-Object byte[] $Length
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($buf)
    return -join ($buf | ForEach-Object { $chars[$_ % $chars.Length] })
}

# Читает .env в хеш-таблицу и (по желанию) в переменные окружения процесса.
function Import-DotEnv([switch]$ToProcess) {
    $vars = @{}
    if (-not (Test-Path $EnvFile)) { return $vars }
    foreach ($line in Get-Content -Path $EnvFile -Encoding UTF8) {
        $t = $line.Trim()
        if ($t -eq '' -or $t.StartsWith('#')) { continue }
        $idx = $t.IndexOf('=')
        if ($idx -lt 1) { continue }
        $k = $t.Substring(0, $idx).Trim()
        $v = $t.Substring($idx + 1).Trim()
        $vars[$k] = $v
        if ($ToProcess) { [Environment]::SetEnvironmentVariable($k, $v, 'Process') }
    }
    return $vars
}

# Записывает (или заменяет) значение в .env, сохраняя остальные строки.
function Set-EnvValue([string]$Key, [string]$Value) {
    $lines = Get-Content -Path $EnvFile -Encoding UTF8
    $found = $false
    $out = @(foreach ($l in $lines) { if ($l -match "^$Key=") { $found = $true; "$Key=$Value" } else { $l } })
    if (-not $found) { $out += "$Key=$Value" }
    [System.IO.File]::WriteAllLines($EnvFile, $out, (New-Object System.Text.UTF8Encoding($false)))
}

function Find-PgBin {
    $candidates = @()
    if ($env:PG_BIN) { $candidates += $env:PG_BIN }
    $candidates += 'C:\Program Files\PostgreSQL\17\bin'
    $candidates += 'C:\Program Files\PostgreSQL\18\bin'
    foreach ($c in $candidates) {
        if (Test-Path (Join-Path $c 'pg_ctl.exe')) { return $c }
    }
    $cmd = Get-Command pg_ctl.exe -ErrorAction SilentlyContinue
    if ($cmd) { return (Split-Path $cmd.Source) }
    return $null
}

function Find-Ollama {
    $p = Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe'
    if (Test-Path $p) { return $p }
    $cmd = Get-Command ollama.exe -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    return $null
}

function Find-Python {
    $cmd = Get-Command python.exe -All -ErrorAction SilentlyContinue | Where-Object { $_.Source -notlike '*WindowsApps*' } | Select-Object -First 1
    if ($cmd) { return $cmd.Source }
    $py = Get-Command py.exe -ErrorAction SilentlyContinue
    if ($py) { return $py.Source }
    return $null
}

# Ожидание ответа HTTP-эндпоинта.
function Wait-Http([string]$Url, [int]$TimeoutSec = 60) {
    $deadline = (Get-Date).AddSeconds($TimeoutSec)
    while ((Get-Date) -lt $deadline) {
        try {
            $r = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 3
            if ($r.StatusCode -ge 200 -and $r.StatusCode -lt 500) { return $true }
        } catch { }
        Start-Sleep -Milliseconds 700
    }
    return $false
}

function Test-PortOpen([int]$Port) {
    $c = New-Object System.Net.Sockets.TcpClient
    try { $c.Connect('127.0.0.1', $Port); return $true } catch { return $false } finally { $c.Close() }
}

# PID-файлы фоновых процессов проекта.
function Save-Pid([string]$Name, [int]$ProcessId) {
    Ensure-Dir $Pids
    Set-Content -Path (Join-Path $Pids "$Name.pid") -Value $ProcessId -Encoding ASCII
}
function Get-SavedPid([string]$Name) {
    $f = Join-Path $Pids "$Name.pid"
    if (Test-Path $f) { return [int](Get-Content $f -Raw).Trim() }
    return $null
}
function Remove-SavedPid([string]$Name) {
    $f = Join-Path $Pids "$Name.pid"
    if (Test-Path $f) { Remove-Item $f -Force }
}
