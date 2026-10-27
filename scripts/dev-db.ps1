# Для разработки: создать .env (если нет), кластер БД и базы, запустить или остановить PostgreSQL.
# Использование: .\scripts\dev-db.ps1 [-Stop]
param([switch]$Stop)
. "$PSScriptRoot\lib\common.ps1"
. "$PSScriptRoot\lib\envfile.ps1"
. "$PSScriptRoot\lib\db.ps1"

if ($Stop) { Stop-PgCluster; exit 0 }
Initialize-EnvFile
Initialize-PgCluster
Start-PgCluster
Initialize-PgDatabases
