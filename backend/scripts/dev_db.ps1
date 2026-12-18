param(
    [Parameter(Position = 0)]
    [ValidateSet("init", "start", "stop", "status")]
    [string]$Action = "start",
    [int]$Port = 5433,
    [string]$DataDir,
    [string]$PgBin = "C:\Program Files\PostgreSQL\13\bin"
)

$ErrorActionPreference = "Stop"

if (-not $DataDir) {
    $persistentData = Join-Path $env:LOCALAPPDATA 'AuctionOfWords\pgdata'
    $previousData = Join-Path $env:TEMP 'auction-of-words-pg'
    $DataDir = $persistentData
    if (-not (Test-Path (Join-Path $persistentData 'PG_VERSION')) -and
        (Test-Path (Join-Path $previousData 'PG_VERSION'))) {
        $DataDir = $previousData
    }
}

$pgctl = Join-Path $PgBin 'pg_ctl.exe'
if ($Action -in @('init', 'start')) {
    if (-not (Test-Path (Join-Path $DataDir 'PG_VERSION'))) {
        if ($Action -ne 'init') {
            Write-Error 'Кластер PostgreSQL не найден. Для первого запуска используйте init.'
        }
        & "$PgBin\initdb.exe" -D $DataDir -U postgres -A trust -E UTF8 --locale=C
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    }
    & $pgctl -D $DataDir status *> $null
    if ($LASTEXITCODE -ne 0) {
        & $pgctl -D $DataDir -o "-p $Port" -l "$DataDir.log" -w start
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    }
}

switch ($Action) {
    "init" {
        foreach ($database in @('wordauction', 'wordauction_test')) {
            $exists = & "$PgBin\psql.exe" -w -h 127.0.0.1 -p $Port -U postgres -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname = '$database'"
            if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
            if ($exists -ne '1') {
                & "$PgBin\createdb.exe" -w -h 127.0.0.1 -p $Port -U postgres $database
                if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
            }
        }
        Write-Host "PostgreSQL запущен на localhost:$Port"
    }
    "start" {
        Write-Host "PostgreSQL запущен на localhost:$Port"
    }
    "stop" {
        & $pgctl -D $DataDir -m fast stop
        exit $LASTEXITCODE
    }
    "status" {
        & $pgctl -D $DataDir status
        exit $LASTEXITCODE
    }
}
