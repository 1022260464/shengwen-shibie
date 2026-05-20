param(
  [string]$HostName = "0.0.0.0",
  [int]$Port = 8000
)

$ErrorActionPreference = "Stop"

Write-Host "Starting backend with configuration from .env"
Write-Host "  URL=http://127.0.0.1:$Port/"

uvicorn app.main:app --host $HostName --port $Port
