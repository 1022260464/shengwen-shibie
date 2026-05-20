param(
  [string]$OutputPath = "models/campplus/campplus_cn_en_common_200k.onnx",
  [string]$Url = "https://huggingface.co/welcomyou/campplus-3dspeaker-200k-onnx/resolve/main/campplus_cn_en_common_200k.onnx"
)

$ErrorActionPreference = "Stop"

$target = Resolve-Path -Path "." | Select-Object -ExpandProperty Path
$fullOutputPath = Join-Path $target $OutputPath
$outputDir = Split-Path -Parent $fullOutputPath
$tmpPath = "$fullOutputPath.tmp"

New-Item -ItemType Directory -Path $outputDir -Force | Out-Null

Write-Host "Downloading CAM++ ONNX model..."
Write-Host "  URL=$Url"
Write-Host "  OUT=$fullOutputPath"

Invoke-WebRequest -Uri $Url -OutFile $tmpPath

if ((Get-Item $tmpPath).Length -lt 1000000) {
  Remove-Item -LiteralPath $tmpPath -Force
  throw "Downloaded file is too small. Please check network access or the model URL."
}

Move-Item -LiteralPath $tmpPath -Destination $fullOutputPath -Force

Write-Host "Done."
Write-Host "Set CAMPPLUS_ONNX_MODEL_PATH=$OutputPath"
