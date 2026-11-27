# Instalador de agent-orchestator para Windows.
#   Desde la carpeta del repo:  powershell -ExecutionPolicy Bypass -File .\install.ps1
#   Remoto (repo en GitHub):    irm https://raw.githubusercontent.com/OWNER/agent-orchestator/main/install.ps1 | iex
# Es seguro correrlo varias veces (sirve tambien para actualizar).

$ErrorActionPreference = "Stop"
$RepoZip = "https://github.com/OWNER/agent-orchestator/archive/refs/heads/main.zip"

Write-Host "== agent-orchestator: instalador" -ForegroundColor Cyan

# 1. uv (instala y maneja Python solo; no hace falta tener Python)
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Host "Instalando uv..."
    powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex"
    $env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) { throw "No pude instalar uv. Abri una terminal nueva y volve a intentar." }
}

# 2. Origen: carpeta local, variable AGENT_ORCH_SOURCE, o el zip del repo
$Local = [bool]$PSScriptRoot -and (Test-Path (Join-Path $PSScriptRoot "pyproject.toml"))
if ($env:AGENT_ORCH_SOURCE) { $Source = $env:AGENT_ORCH_SOURCE }
elseif ($Local)             { $Source = $PSScriptRoot }
else                        { $Source = $RepoZip }

Write-Host "Instalando desde: $Source"
uv tool install --force --reinstall --python 3.12 "$Source"
if ($LASTEXITCODE -ne 0) { throw "Fallo la instalacion con uv." }
# update-shell escribe en stderr aunque todo este bien; en PowerShell 5.1 eso cortaria el script
$prev = $ErrorActionPreference; $ErrorActionPreference = "Continue"
try { uv tool update-shell *> $null } catch { } finally { $ErrorActionPreference = $prev }

# 3. Asistente de configuracion
$Exe = Join-Path ((uv tool dir --bin) | Out-String).Trim() "agent-orchestator.exe"
if ($Local) { Push-Location $PSScriptRoot }   # permite importar un .env viejo de esta carpeta
try { & $Exe setup } finally { if ($Local) { Pop-Location } }

