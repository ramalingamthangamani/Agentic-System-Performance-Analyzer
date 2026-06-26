$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$backendPython = Join-Path $root "backend\.venv\Scripts\python.exe"
$pythonCommand = Get-Command python -ErrorAction SilentlyContinue
if (-not $pythonCommand) {
  $pythonCommand = Get-Command py -ErrorAction SilentlyContinue
}
if ($pythonCommand) {
  $pythonLauncher = $pythonCommand.Source
}
if (-not $pythonLauncher) {
  throw "Python was not found. Install Python 3.10+ or add it to PATH."
}

$venvOk = $false
if (Test-Path $backendPython) {
  & $backendPython -c "import sys; print(sys.executable)" *> $null
  $venvOk = $LASTEXITCODE -eq 0
}

if (-not $venvOk) {
  Write-Host "Creating backend virtual environment..."
  if ((Split-Path -Leaf $pythonLauncher) -eq "py.exe") {
    & $pythonLauncher -3 -m venv (Join-Path $root "backend\.venv")
  } else {
    & $pythonLauncher -m venv (Join-Path $root "backend\.venv")
  }
}

Write-Host "Installing backend dependencies..."
& $backendPython -m pip install -r (Join-Path $root "backend\requirements.txt")

Write-Host "Installing frontend dependencies..."
Push-Location (Join-Path $root "frontend")
npm.cmd install
Pop-Location

Write-Host "Starting backend on http://127.0.0.1:8000"
Start-Process -WindowStyle Hidden -WorkingDirectory $root -FilePath $backendPython -ArgumentList @(
  "-m", "uvicorn", "app.main:app", "--app-dir", "backend", "--host", "127.0.0.1", "--port", "8000"
)

Write-Host "Starting frontend on http://127.0.0.1:5173"
Push-Location (Join-Path $root "frontend")
npm.cmd run dev
Pop-Location
