$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "Starting MWI Enterprise Intelligence (3 services)..." -ForegroundColor Cyan

Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$root\ai_service'; .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$root\backend'; node src/index.js"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$root\frontend'; npm.cmd run dev"

Write-Host "Services launching:" -ForegroundColor Green
Write-Host "  AI Service : http://127.0.0.1:8000/health"
Write-Host "  Express API: http://localhost:4000/api/health"
Write-Host "  Frontend UI: http://localhost:5173"
