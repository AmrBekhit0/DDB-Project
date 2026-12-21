param(
    [Parameter(Mandatory=$true)][ValidateSet('stop','start')][string]$Action,
    [Parameter(Mandatory=$true)][ValidateSet('n1','n2','n3')][string]$Node
)

$ErrorActionPreference = 'Stop'

$nodes = @{
    'n1' = @{ store='n1'; listen='localhost:26357'; sql='localhost:26257'; http='localhost:8081'; join='localhost:26357,localhost:26358,localhost:26359' }
    'n2' = @{ store='n2'; listen='localhost:26358'; sql='localhost:26258'; http='localhost:8082'; join='localhost:26357,localhost:26358,localhost:26359' }
    'n3' = @{ store='n3'; listen='localhost:26359'; sql='localhost:26259'; http='localhost:8083'; join='localhost:26357,localhost:26358,localhost:26359' }
}

function Get-NodeProcess($nodeName) {
    $marker = "--store=$nodeName"
    Get-CimInstance Win32_Process -Filter "Name='cockroach.exe'" | Where-Object { $_.CommandLine -and $_.CommandLine.Contains($marker) }
}

if ($Action -eq 'stop') {
    $p = Get-NodeProcess $Node
    if (-not $p) {
        Write-Output "NOT_RUNNING $Node"
        exit 0
    }
    foreach ($proc in $p) {
        Stop-Process -Id $proc.ProcessId -Force
        Write-Output "STOPPED $Node PID=$($proc.ProcessId)"
    }
    exit 0
}

if ($Action -eq 'start') {
    $existing = Get-NodeProcess $Node
    if ($existing) {
        Write-Output "ALREADY_RUNNING $Node PID=$($existing.ProcessId)"
        exit 0
    }
    $cfg = $nodes[$Node]
    $root = Split-Path -Parent $PSScriptRoot
    $exe = Join-Path $root 'cockroach.exe'
    $argList = @(
        'start',
        "--insecure",
        "--store=$($cfg.store)",
        "--listen-addr=$($cfg.listen)",
        "--http-addr=$($cfg.http)",
        "--sql-addr=$($cfg.sql)",
        "--join=$($cfg.join)",
        "--cache=.2",
        "--max-sql-memory=.2"
    )
    $proc = Start-Process -FilePath $exe -ArgumentList $argList -WorkingDirectory $root -PassThru -WindowStyle Hidden
    Write-Output "STARTED $Node PID=$($proc.Id)"
    exit 0
}
