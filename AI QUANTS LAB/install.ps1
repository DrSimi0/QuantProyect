<#
.SYNOPSIS
  Instala el AI QUANTS LAB (familias Claude y Antigravity) global y/o en un proyecto.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File install.ps1
      Instalacion global (agentes en todos los proyectos).
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File install.ps1 -Project "C:\ruta\a\mi\proyecto"
      Global + prepara ese proyecto (.quantlab/, CLAUDE.md, AGENTS.md, orquestador por defecto).
.EXAMPLE
  install.ps1 -Project "C:\ruta" -ProjectOnly
      Solo el proyecto (el hook vigilante se pone en el proyecto en lugar de global).
#>
param(
  [string]$Project,
  [switch]$ProjectOnly,
  [switch]$NoDefaultAgent,
  [switch]$SkipClaude,
  [switch]$SkipAntigravity
)
$ErrorActionPreference = "Stop"
$lab = Split-Path -Parent $MyInvocation.MyCommand.Path
$py = (Get-Command python -ErrorAction SilentlyContinue)
if (-not $py) { Write-Error "No se encontro 'python' en el PATH. Instala Python 3.9+ y vuelve a ejecutar."; exit 1 }
$argsList = @("$lab\core\installer.py")
if ($Project) { $argsList += @("--project", $Project) }
if ($ProjectOnly) { $argsList += "--project-only" }
if ($NoDefaultAgent) { $argsList += "--no-default-agent" }
if ($SkipClaude) { $argsList += "--skip-claude" }
if ($SkipAntigravity) { $argsList += "--skip-antigravity" }
& python @argsList
exit $LASTEXITCODE
