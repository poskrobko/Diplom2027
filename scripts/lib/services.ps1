# Запуск и остановка узлов: ИИ-сервис, сервер, Ollama, Caddy.
# Требует предварительно подключённых common.ps1 и prereq.ps1.

function Get-VenvPython([string]$Service) {
    return (Join-Path $Root "$Service\.venv\Scripts\python.exe")
}

function Test-ProcessAlive([string]$Name) {
    $procId = Get-SavedPid $Name
    if (-not $procId) { return $false }
    $p = Get-Process -Id $procId -ErrorAction SilentlyContinue
    if (-not $p) { Remove-SavedPid $Name; return $false }
    return $true
}

function Start-PythonService([string]$Name, [string]$Service, [int]$Port, [string]$HealthUrl) {
    if (Test-ProcessAlive $Name) { Write-Ok "$Name уже запущен"; return }
    if (Test-PortOpen $Port) { throw "Порт $Port занят другой программой — $Name не может быть запущен." }
    $py = Get-VenvPython $Service
    if (-not (Test-Path $py)) { throw "Не найдено окружение $Service\.venv. Запустите setup.ps1." }
    Ensure-Dir $Logs
    Write-Step "Запуск: $Name (порт $Port)"
    $p = Start-Process -FilePath $py `
        -ArgumentList @('-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', "$Port", '--no-access-log') `
        -WorkingDirectory (Join-Path $Root $Service) -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput (Join-Path $Logs "$Name.out.log") -RedirectStandardError (Join-Path $Logs "$Name.err.log")
    Save-Pid $Name $p.Id
    if (-not (Wait-Http $HealthUrl 90)) {
        throw "$Name не ответил за 90 с. См. runtime\logs\$Name.err.log"
    }
    Write-Ok "$Name работает"
}

# HTTP-серверы без собственного состояния: процесс завершается, незавершённые запросы обрываются.
# Соединения с БД закрываются, PostgreSQL корректно освобождает их сам.
function Stop-SavedProcess([string]$Name) {
    $procId = Get-SavedPid $Name
    if (-not $procId) { return }
    $p = Get-Process -Id $procId -ErrorAction SilentlyContinue
    if ($p) {
        Write-Step "Остановка: $Name"
        # Сначала дочерние процессы (если есть), затем сам процесс.
        Get-CimInstance Win32_Process -Filter "ParentProcessId = $procId" -ErrorAction SilentlyContinue |
            ForEach-Object { Stop-Process -Id $_.ProcessId -ErrorAction SilentlyContinue }
        Stop-Process -Id $procId -ErrorAction SilentlyContinue
        $p.WaitForExit(15000) | Out-Null
        Write-Ok "$Name остановлен"
    }
    Remove-SavedPid $Name
}

function Start-OllamaIfNeeded {
    if (Test-PortOpen 11434) { Write-Ok 'Ollama уже работает'; return }
    $o = Find-Ollama
    if (-not $o) { throw 'Ollama не установлена. Запустите setup.ps1.' }
    Write-Step 'Запуск Ollama'
    Ensure-Dir $Logs
    $p = Start-Process -FilePath $o -ArgumentList 'serve' -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput (Join-Path $Logs 'ollama.out.log') -RedirectStandardError (Join-Path $Logs 'ollama.err.log')
    Save-Pid 'ollama' $p.Id
    if (-not (Wait-Http 'http://127.0.0.1:11434/api/version' 60)) { throw 'Ollama не запустилась, см. runtime\logs\ollama.err.log' }
    Write-Ok 'Ollama работает'
}

function Ensure-OllamaModels {
    $ErrorActionPreference = 'Continue'
    $vars = Import-DotEnv
    $o = Find-Ollama
    $have = (& $o list) -join "`n"
    foreach ($m in @($vars['LLM_MODEL'], $vars['EMBED_MODEL'])) {
        if (-not $m) { continue }
        $name = $m
        if ($name -notmatch ':') { $name = "${name}:latest" }
        if ($have -match [regex]::Escape($name)) { Write-Ok "Модель $m загружена"; continue }
        Write-Step "Загрузка модели $m (однократно, может занять несколько минут)"
        $code = Invoke-Native $o @('pull', $m)
        if ($code -ne 0) { throw "Не удалось загрузить модель $m" }
    }
}

function Start-Caddy {
    if (Test-ProcessAlive 'caddy') { Write-Ok 'Caddy уже запущен'; return }
    $vars = Import-DotEnv
    $port = [int]$vars['CADDY_PORT']
    if (Test-PortOpen $port) { throw "Порт $port занят другой программой." }
    $caddy = Find-Caddy
    if (-not $caddy) { throw 'Caddy не установлен. Запустите setup.ps1.' }
    $dist = Join-Path $Root 'frontend\dist'
    if (-not (Test-Path (Join-Path $dist 'index.html'))) { throw 'Клиент не собран (frontend\dist). Запустите setup.ps1.' }
    $env:FRONTEND_DIST = $dist.Replace('\', '/')
    $env:XDG_DATA_HOME = (Join-Path $Runtime 'caddy-data')
    $env:XDG_CONFIG_HOME = (Join-Path $Runtime 'caddy-config')
    Write-Step "Запуск Caddy (HTTPS, порт $port)"
    $p = Start-Process -FilePath $caddy `
        -ArgumentList @('run', '--config', "`"$(Join-Path $Root 'deploy\caddy\Caddyfile')`"", '--adapter', 'caddyfile') `
        -WorkingDirectory $Root -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput (Join-Path $Logs 'caddy.out.log') -RedirectStandardError (Join-Path $Logs 'caddy.err.log')
    Save-Pid 'caddy' $p.Id
    $deadline = (Get-Date).AddSeconds(30)
    while (-not (Test-PortOpen $port) -and (Get-Date) -lt $deadline) { Start-Sleep -Milliseconds 500 }
    if (-not (Test-PortOpen $port)) { throw 'Caddy не запустился, см. runtime\logs\caddy.err.log' }
    Write-Ok "Caddy работает: https://localhost:$port"
}

function Stop-Caddy {
    if (-not (Test-ProcessAlive 'caddy')) { return }
    $caddy = Find-Caddy
    Write-Step 'Остановка Caddy'
    if ($caddy) { Invoke-Native $caddy @('stop', '--address', '127.0.0.1:2019') -Quiet | Out-Null }
    Start-Sleep -Milliseconds 800
    Stop-SavedProcess 'caddy'
}
