$root = $PSScriptRoot
$venvPython = Join-Path $root "venv\Scripts\python.exe"
$usersManage = Join-Path $root "users\manage.py"
$recruitmentManage = Join-Path $root "recruitment\manage.py"

if (-not (Test-Path $venvPython)) {
    Write-Error "Shared virtual environment not found at $venvPython. Create it with: python -m venv venv"
    exit 1
}

Start-Process powershell -ArgumentList @(
    "-NoExit",
    "-ExecutionPolicy", "Bypass",
    "-Command", "& '$venvPython' '$usersManage' runserver 8000"
)

Start-Process powershell -ArgumentList @(
    "-NoExit",
    "-ExecutionPolicy", "Bypass",
    "-Command", "& '$venvPython' '$recruitmentManage' runserver 8001"
)

Write-Host "Started users on http://127.0.0.1:8000 and recruitment on http://127.0.0.1:8001"
