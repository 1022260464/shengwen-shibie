param(
  [string]$HostName = "127.0.0.1",
  [int]$Port = 5173
)

$ErrorActionPreference = "Stop"

$repoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
$frontendDir = Join-Path $repoRoot "frontend"

$nodeExe = "C:\Users\冯宏涛\scoop\apps\nodejs\current\node.exe"
$npmCli = "C:\Users\冯宏涛\scoop\apps\nodejs\current\node_modules\npm\bin\npm-cli.js"

if (-not (Test-Path $nodeExe)) {
  throw "node.exe not found: $nodeExe"
}

if (-not (Test-Path $npmCli)) {
  throw "npm-cli.js not found: $npmCli"
}

Push-Location $frontendDir
try {
  Write-Host "Starting Vue dev server..."
  Write-Host "  URL=http://$HostName`:$Port/"
  & $nodeExe $npmCli run dev -- --host $HostName --port $Port
} finally {
  Pop-Location
}
