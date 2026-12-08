# Runs the experiment stages listed in configs/run.json (Windows PowerShell).
# Usage, from the repository folder:  powershell -ExecutionPolicy Bypass -File scripts\run.ps1 [config.json]
# Most users should use reproduce.py instead, which also checks the results.

$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent $PSScriptRoot

$Env:V6_ROOT = if ($Env:V6_ROOT) { $Env:V6_ROOT } else { "$Repo\work" }
$Env:V6_RAW  = if ($Env:V6_RAW)  { $Env:V6_RAW }  else { "$Repo\data\raw" }
$CondaEnv = if ($Env:CONDA_ENV) { $Env:CONDA_ENV } else { "fedevade" }
$Config = if ($args.Count -gt 0) { $args[0] } else { "$Repo\configs\run.json" }

$Env:PYTHONHASHSEED = "0"
$Env:PYTHONPATH = $Repo

New-Item -ItemType Directory -Force -Path $Env:V6_ROOT | Out-Null
Write-Host "V6_ROOT=$Env:V6_ROOT V6_RAW=$Env:V6_RAW config=$Config"

conda activate $CondaEnv

Set-Location $Env:V6_ROOT
python -u -m src.main "$Config"
