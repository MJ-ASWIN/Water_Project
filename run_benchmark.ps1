param([string]$Port='COM4',[switch]$Simulate)
$ErrorActionPreference='Stop'
$env:PYTHONDONTWRITEBYTECODE=1
Push-Location $PSScriptRoot
try {
  $localPython=Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
  if(Test-Path -LiteralPath $localPython){$python=$localPython}
  else{$python='python'}
  if($Simulate){& $python -B scripts/run_bench.py}
  else{& $python -B scripts/run_bench.py --port $Port}
  if($LASTEXITCODE -ne 0){throw "Python exited with code $LASTEXITCODE"}
} finally {Pop-Location}
