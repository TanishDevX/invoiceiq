Stop-Process -Name "python*" -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 1
$proc = Start-Process -FilePath "backend\.venv\Scripts\python.exe" -ArgumentList "-m uvicorn app.main:app --host 127.0.0.1 --port 8000 --app-dir backend" -PassThru
Start-Sleep -Seconds 4
try {
    & "backend\.venv\Scripts\python.exe" "backend\scripts\e2e.py" --base-url "http://127.0.0.1:8000"
} finally {
    Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
}
