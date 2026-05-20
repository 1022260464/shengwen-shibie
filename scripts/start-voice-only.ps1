param(
  [string]$HostName = "0.0.0.0",
  [int]$Port = 8000
)

$ErrorActionPreference = "Stop"

Write-Host "Starting voiceprint-only backend"
Write-Host "  URL=http://127.0.0.1:$Port/"
Write-Host "  Entry=voice_only.main:app"

uvicorn voice_only.main:app --host $HostName --port $Port
