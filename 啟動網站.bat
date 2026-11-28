@echo off
chcp 65001 >nul
title 校園 AI 助理（關閉此視窗即停止網站）
cd /d "%~dp0backend"

rem 若網站已在執行，直接開瀏覽器
powershell -NoProfile -Command "try { Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8000/api/health -TimeoutSec 2 | Out-Null; exit 0 } catch { exit 1 }"
if %errorlevel%==0 (
  echo 網站已經在執行中，正在開啟瀏覽器...
  start "" http://localhost:8000
  timeout /t 3 >nul
  exit /b
)

echo 正在啟動網站，請稍候...
echo 網址：http://localhost:8000
echo 要停止網站，直接關閉這個視窗（或按 Ctrl + C）。
echo.
start "" /b powershell -NoProfile -WindowStyle Hidden -Command "for($i=0;$i -lt 30;$i++){ try { Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8000/api/health -TimeoutSec 1 | Out-Null; Start-Process 'http://localhost:8000'; break } catch { Start-Sleep -Seconds 1 } }"
python -m uvicorn app.main:app --port 8000
echo.
echo 網站已停止。若上方有錯誤訊息，請截圖詢問。
pause
