# Проверка и установка необходимых программ через winget.
# Требует предварительно подключённого common.ps1.

function Test-Winget {
    return [bool](Get-Command winget.exe -ErrorAction SilentlyContinue)
}

function Install-WithWinget([string]$Id, [string]$Title, [string]$Override = $null) {
    $ErrorActionPreference = 'Continue'
    if (-not (Test-Winget)) { throw "Не найден winget. Установите «$Title» вручную и повторите запуск." }
    Write-Step "Установка: $Title (winget, может потребоваться подтверждение администратора)"
    $argList = @('install', '--id', $Id, '--exact', '--silent', '--accept-package-agreements', '--accept-source-agreements')
    if ($Override) { $argList += @('--override', $Override) }
    & winget.exe @argList
    if ($LASTEXITCODE -ne 0 -and $LASTEXITCODE -ne -1978335189) {
        # -1978335189 (0x8A15002B) — «уже установлено, обновлений нет»
        throw "Не удалось установить «$Title» (код $LASTEXITCODE)."
    }
    Refresh-Path
    Write-Ok "$Title установлен"
}

function Get-PythonVersion([string]$Exe) {
    $ErrorActionPreference = 'Continue'
    $v = & $Exe -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null
    if ($LASTEXITCODE -ne 0 -or -not $v) { return $null }
    return [version]$v.Trim()
}

function Ensure-Python {
    $py = Find-Python
    if ($py) {
        $ver = Get-PythonVersion $py
        if ($ver -and $ver -ge [version]'3.12') { Write-Ok "Python $ver"; return $py }
    }
    Install-WithWinget 'Python.Python.3.13' 'Python 3.13'
    $py = Find-Python
    if (-not $py) { throw 'Python установлен, но не найден в PATH. Перезапустите окно PowerShell и повторите.' }
    return $py
}

function Ensure-Node {
    $ErrorActionPreference = 'Continue'
    $node = Get-Command node.exe -ErrorAction SilentlyContinue
    if ($node) {
        $v = (& node.exe --version).TrimStart('v')
        if ([version]$v -ge [version]'20.0') { Write-Ok "Node.js $v"; return }
    }
    Install-WithWinget 'OpenJS.NodeJS.LTS' 'Node.js LTS'
}

function Ensure-PostgreSQL {
    $bin = Find-PgBin
    if ($bin) { Write-Ok "PostgreSQL: $bin"; return $bin }
    # Системная служба, которую создаёт установщик, проектом не используется: у проекта свой кластер.
    $pw = New-Password 24
    Ensure-Dir $Runtime
    Set-Content -Path (Join-Path $Runtime 'postgres-service-superuser.txt') -Encoding UTF8 -Value "Пароль суперпользователя postgres системной службы postgresql-x64-17 (проект её не использует): $pw"
    Install-WithWinget 'PostgreSQL.PostgreSQL.17' 'PostgreSQL 17' "--mode unattended --unattendedmodeui none --disable-components stackbuilder,pgAdmin --superpassword $pw --serverport 5432"
    $bin = Find-PgBin
    if (-not $bin) { throw 'PostgreSQL установлен, но pg_ctl.exe не найден.' }
    return $bin
}

function Ensure-OllamaInstalled {
    $o = Find-Ollama
    if ($o) { Write-Ok 'Ollama установлена'; return $o }
    Install-WithWinget 'Ollama.Ollama' 'Ollama'
    $o = Find-Ollama
    if (-not $o) { throw 'Ollama установлена, но ollama.exe не найден.' }
    return $o
}

function Find-Caddy {
    $local = Join-Path $Runtime 'bin\caddy.exe'
    if (Test-Path $local) { return $local }
    $cmd = Get-Command caddy.exe -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $links = Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Links\caddy.exe'
    if (Test-Path $links) { return $links }
    $pkg = Get-ChildItem (Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Packages') -Filter 'caddy.exe' -Recurse -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($pkg) { return $pkg.FullName }
    return $null
}

function Ensure-Caddy {
    $c = Find-Caddy
    if ($c) { Write-Ok 'Caddy установлен'; return $c }
    Install-WithWinget 'CaddyServer.Caddy' 'Caddy (веб-сервер с HTTPS)'
    $c = Find-Caddy
    if (-not $c) { throw 'Caddy установлен, но caddy.exe не найден. Перезапустите окно PowerShell и повторите.' }
    return $c
}
