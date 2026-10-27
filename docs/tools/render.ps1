<#
.SYNOPSIS
  Пересборка всех PNG-диаграмм «ТурПодбор» (наборы coursework и diploma).

.DESCRIPTION
  1. PlantUML: docs/diagrams/<набор>/src/*.puml -> docs/diagrams/<набор>/img/*.png
  2. BPMN:     docs/diagrams/<набор>/src/*.bpmn -> docs/diagrams/<набор>/img/*.png (bpmn-js + безголовый Chromium)
  С ключом -Regenerate BPMN-файлы предварительно пересоздаются из описаний моделей
  (docs/tools/bpmn/models) — ручные правки .bpmn при этом будут перезаписаны.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File docs\tools\render.ps1
  powershell -ExecutionPolicy Bypass -File docs\tools\render.ps1 -Regenerate
  powershell -ExecutionPolicy Bypass -File docs\tools\render.ps1 -Set coursework
#>
param(
  [switch]$Regenerate,
  [ValidateSet('all', 'coursework', 'diploma')]
  [string]$Set = 'all'
)

$ErrorActionPreference = 'Stop'
$tools = $PSScriptRoot
$docs = Split-Path $tools -Parent
$diagrams = Join-Path $docs 'diagrams'
$bpmnDir = Join-Path $tools 'bpmn'
$jar = Join-Path $tools 'plantuml.jar'

if ($Set -eq 'all') { $sets = @('coursework', 'diploma') } else { $sets = @($Set) }

# --- поиск Java ---
$java = $null
if ($env:JAVA_HOME -and (Test-Path (Join-Path $env:JAVA_HOME 'bin\java.exe'))) { $java = Join-Path $env:JAVA_HOME 'bin\java.exe' }
if (-not $java) {
  $cmd = Get-Command java.exe -ErrorAction SilentlyContinue
  if ($cmd) { $java = $cmd.Source }
}
if (-not $java) {
  $cand = Get-ChildItem 'C:\Program Files\Microsoft' -Filter 'jdk-*' -Directory -ErrorAction SilentlyContinue | Sort-Object Name -Descending | Select-Object -First 1
  if ($cand) { $java = Join-Path $cand.FullName 'bin\java.exe' }
}
if (-not $java -or -not (Test-Path $java)) { throw 'Не найдена Java (нужна версия 11+). Установите JDK или задайте JAVA_HOME.' }
if (-not (Test-Path $jar)) { throw "Не найден $jar" }

# --- PlantUML ---
foreach ($s in $sets) {
  $src = Join-Path $diagrams "$s\src"
  $img = Join-Path $diagrams "$s\img"
  New-Item -ItemType Directory -Force -Path $img | Out-Null
  $pumls = Get-ChildItem $src -Filter '*.puml' | ForEach-Object { $_.FullName }
  if ($pumls) {
    Write-Host "[plantuml] $s : $($pumls.Count) файл(ов)"
    & $java '-Djava.awt.headless=true' '-DPLANTUML_LIMIT_SIZE=16384' -jar $jar -tpng -charset UTF-8 -o $img @pumls
    if ($LASTEXITCODE -ne 0) { throw "PlantUML завершился с кодом $LASTEXITCODE ($s)" }
  }
}

# --- BPMN ---
$node = Get-Command node.exe -ErrorAction SilentlyContinue
if (-not $node) { throw 'Не найден Node.js (node.exe) — нужен для рендера BPMN.' }
Push-Location $bpmnDir
try {
  if (-not (Test-Path (Join-Path $bpmnDir 'node_modules\bpmn-js'))) {
    Write-Host '[bpmn] установка зависимостей (bpmn-js, puppeteer) в docs/tools/bpmn ...'
    & npm.cmd install --no-audit --no-fund
    if ($LASTEXITCODE -ne 0) { throw 'npm install завершился с ошибкой' }
  }
  if (-not (Test-Path (Join-Path $bpmnDir '.cache\puppeteer\chrome-headless-shell'))) {
    Write-Host '[bpmn] загрузка безголового Chromium в docs/tools/bpmn/.cache ...'
    & npx.cmd puppeteer browsers install chrome-headless-shell
    if ($LASTEXITCODE -ne 0) { throw 'Не удалось установить Chromium для puppeteer' }
  }
  if ($Regenerate) {
    & node.exe build.js
    if ($LASTEXITCODE -ne 0) { throw 'Генерация BPMN завершилась с ошибкой' }
  }
  & node.exe render.js @sets
  if ($LASTEXITCODE -ne 0) { throw 'Рендер BPMN завершился с ошибкой' }
}
finally {
  Pop-Location
}
& node.exe (Join-Path $tools 'index-gen.js')
if ($LASTEXITCODE -ne 0) { throw 'Генерация index.html завершилась с ошибкой' }
Write-Host 'Готово: PNG обновлены в docs/diagrams/<набор>/img'
