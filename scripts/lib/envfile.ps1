# Генерация файла .env со случайными секретами (только если его ещё нет).
# Требует предварительно подключённого common.ps1.

function Initialize-EnvFile {
    if (Test-Path $EnvFile) { Write-Ok 'Файл .env уже существует'; return }
    Write-Step 'Генерация .env со случайными секретами'
    $superPw = New-Password 24
    $appPw = New-Password 24
    $lines = @(
        '# Сгенерировано setup.ps1. Не публикуйте этот файл.',
        'EDITION=coursework',
        '',
        '# Адреса узлов',
        'APP_ORIGIN=https://localhost:8443',
        'CADDY_PORT=8443',
        'BACKEND_HOST=127.0.0.1',
        'BACKEND_PORT=8000',
        'AI_SERVICE_HOST=127.0.0.1',
        'AI_SERVICE_PORT=8100',
        'AI_SERVICE_URL=http://127.0.0.1:8100',
        '',
        '# PostgreSQL (собственный кластер проекта)',
        'PG_HOST=127.0.0.1',
        'PG_PORT=5544',
        'PG_DB=tourpodbor',
        'PG_TEST_DB=tourpodbor_test',
        'PG_SUPERUSER=tour_admin',
        "PG_SUPERUSER_PASSWORD=$superPw",
        'PG_APP_USER=tour_app',
        "PG_APP_PASSWORD=$appPw",
        "DATABASE_URL=postgresql+asyncpg://tour_app:$appPw@127.0.0.1:5544/tourpodbor",
        "TEST_DATABASE_URL=postgresql+asyncpg://tour_app:$appPw@127.0.0.1:5544/tourpodbor_test",
        '',
        '# Секреты безопасности',
        "JWT_SECRET=$(New-Secret 48)",
        "DATA_ENCRYPTION_KEY=$(New-Secret 32)",
        "BACKUP_ENCRYPTION_KEY=$(New-Secret 32)",
        "AI_SERVICE_TOKEN=$(New-Secret 32)",
        '',
        '# Модели (Ollama, локально)',
        'OLLAMA_URL=http://127.0.0.1:11434',
        'LLM_PROVIDER=ollama',
        'LLM_MODEL=qwen3:4b',
        'EMBED_MODEL=bge-m3',
        'LLM_TIMEOUT_S=60',
        'EMBED_TIMEOUT_S=30',
        'OLLAMA_MAX_LOADED_MODELS=2',
        'OLLAMA_NUM_PARALLEL=1',
        'OLLAMA_KEEP_ALIVE=30m'
    )
    [System.IO.File]::WriteAllLines($EnvFile, $lines, (New-Object System.Text.UTF8Encoding($false)))
    Write-Ok 'Файл .env создан'
}
