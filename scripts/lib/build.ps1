# Окружения Python и сборка клиента. Пересобирается только то, что изменилось
# (отпечатки requirements.txt, package-lock.json и исходников клиента).
# Требует предварительно подключённых common.ps1 и services.ps1.

function Get-FileHashText([string]$Path) {
    if (-not (Test-Path $Path)) { return '' }
    return (Get-FileHash -Algorithm SHA256 -Path $Path).Hash
}

function Ensure-Venv([string]$Service, [string]$Python) {
    $dir = Join-Path $Root $Service
    $venvPy = Get-VenvPython $Service
    if (-not (Test-Path $venvPy)) {
        if (-not $Python) { $Python = Find-Python }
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

function Build-Frontend {
    $dir = Join-Path $Root 'frontend'
    $dist = Join-Path $dir 'dist\index.html'
    $stamp = Join-Path $Runtime 'frontend-build.sha256'
    $lock = Join-Path $dir 'package-lock.json'
    $lockStamp = Join-Path $Runtime 'frontend-deps.sha256'
    # Отпечаток исходников: package-lock + все файлы src.
    $files = @(Get-ChildItem (Join-Path $dir 'src') -Recurse -File) + @(Get-Item $lock)
    $sig = ($files | Sort-Object FullName | ForEach-Object { "$($_.FullName)|$($_.Length)|$($_.LastWriteTimeUtc.Ticks)" }) -join "`n"
    $sha = [BitConverter]::ToString((New-Object Security.Cryptography.SHA256Managed).ComputeHash([Text.Encoding]::UTF8.GetBytes($sig))).Replace('-', '')
    if ((Test-Path $dist) -and (Test-Path $stamp) -and ((Get-Content $stamp -Raw).Trim() -eq $sha)) { Write-Ok 'Клиент уже собран'; return }
    Push-Location $dir
    try {
        $lockHash = Get-FileHashText $lock
        $depsOk = (Test-Path (Join-Path $dir 'node_modules')) -and (Test-Path $lockStamp) -and ((Get-Content $lockStamp -Raw).Trim() -eq $lockHash)
        if (-not $depsOk) {
            Write-Step 'Установка зависимостей клиента (npm ci)'
            if ((Invoke-Native 'npm.cmd' @('ci', '--no-audit', '--no-fund')) -ne 0) { throw 'npm ci завершился с ошибкой' }
            Set-Content -Path $lockStamp -Value $lockHash -Encoding ASCII
        }
        Write-Step 'Сборка клиента'
        if ((Invoke-Native 'npm.cmd' @('run', 'build')) -ne 0) { throw 'Сборка клиента завершилась с ошибкой' }
    } finally { Pop-Location }
    Set-Content -Path $stamp -Value $sha -Encoding ASCII
    Write-Ok 'Клиент собран'
}
