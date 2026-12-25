# Create an isolated virtual environment and install Abinot Kelid on Windows.
# Usage (from PowerShell, in the repository root):
#   powershell -ExecutionPolicy Bypass -File .\scripts\install-windows.ps1
#   powershell -ExecutionPolicy Bypass -File .\scripts\install-windows.ps1 -WithTests
#   powershell -ExecutionPolicy Bypass -File .\scripts\install-windows.ps1 -WebOnly
param(
    [switch]$WithTests,
    [switch]$WebOnly
)

$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

$Python = $null
foreach ($candidate in @("py", "python")) {
    if (Get-Command $candidate -ErrorAction SilentlyContinue) {
        $Python = $candidate
        break
    }
}
if (-not $Python) {
    Write-Error "Python 3.11+ was not found. Install it from https://www.python.org/downloads/ and enable 'Add python.exe to PATH'."
}

$versionArgs = if ($Python -eq "py") { @("-3", "-c", "import sys; print(sys.version)") } else { @("-c", "import sys; print(sys.version)") }
$version = & $Python @versionArgs
Write-Host "Using $Python ($version)"
if ($LASTEXITCODE -ne 0) {
    Write-Error "Python could not be started. Install 64-bit Python 3.11 or newer."
}

if (-not (Test-Path ".venv")) {
    Write-Host "Creating virtual environment in .venv ..."
    if ($Python -eq "py") {
        & py -3 -m venv .venv
    } else {
        & python -m venv .venv
    }
    if ($LASTEXITCODE -ne 0) {
        Write-Error "Creating the virtual environment failed."
    }
}

$VenvPython = Join-Path (Get-Location) ".venv\Scripts\python.exe"
& $VenvPython -m pip install --upgrade pip

if ($WebOnly) {
    if ($WithTests) {
        & $VenvPython -m pip install -e ".[test]"
    } else {
        & $VenvPython -m pip install -e .
    }
} else {
    if ($WithTests) {
        & $VenvPython -m pip install -e ".[qt,test]"
    } else {
        & $VenvPython -m pip install -e ".[qt]"
    }
}
if ($LASTEXITCODE -ne 0) {
    Write-Error "Installation failed. Check the output above and your internet connection."
}

Write-Host ""
Write-Host "Installation finished."
Write-Host "Activate the environment first:"
Write-Host "  .\.venv\Scripts\Activate.ps1"
if (-not $WebOnly) {
    Write-Host "Then start the native desktop application with:"
    Write-Host "  kelid-qt"
    Write-Host "Without activation: .\.venv\Scripts\kelid-qt.exe"
} else {
    Write-Host "Then start the local web interface with:"
    Write-Host "  kelid serve"
    Write-Host "Without activation: .\.venv\Scripts\kelid.exe serve"
}
