@echo off
chcp 65001 >nul
title MarketPulse-VL Marketing Analytics Agent

cd /d "%~dp0"
set "PROJECT_DIR=%CD%"
set "PYTHONPATH=%PYTHONPATH%;%PROJECT_DIR%\backend"
if "%QWEN_VL_MODEL_PATH%"=="" set "QWEN_VL_MODEL_PATH=%PROJECT_DIR%\models\qwen2.5vl"
if "%MARKETING_LORA_PATH%"=="" set "MARKETING_LORA_PATH=%PROJECT_DIR%\results\marketpulse-qwen25vl-lora"

REM Try activating Conda env py310 if available
where conda >nul 2>nul
if %errorlevel%==0 (
    call conda activate py310 >nul 2>nul
)

REM ============================================================================
REM Drag-and-Drop Mode: Drop any PDF directly onto this .bat file!
REM ============================================================================
if not "%~1"=="" (
    echo ==============================================================
    echo   MarketPulse-VL - Direct PDF Audit Mode
    echo   Target PDF: %~1
    echo ==============================================================
    set "OUT_MD=%~dpn1_audit_report.md"
    python "%PROJECT_DIR%\cli_marketing.py" "%~1" --pages 1 --save "%OUT_MD%"
    echo.
    if exist "%OUT_MD%" (
        echo [Done] Report saved to: %OUT_MD%
        start "" "%OUT_MD%"
    )
    pause
    exit /b 0
)

REM ============================================================================
REM Double-Click Interactive Menu
REM ============================================================================
:MENU
cls
echo ==============================================================
echo        MarketPulse-VL Multimodal Marketing Analytics Agent
echo ==============================================================
echo.
echo   [1] Select a PDF report and generate Markdown audit (No browser)
echo   [2] Launch Full Web Dashboard (Auto-open http://localhost:5173)
echo   [3] Exit
echo.
set /p CHOICE="Please enter 1, 2, or 3 and press Enter: "

if "%CHOICE%"=="1" goto RUN_FILE_PICKER
if "%CHOICE%"=="2" goto RUN_WEB
if "%CHOICE%"=="3" exit /b 0
goto MENU

:RUN_FILE_PICKER
echo Opening Windows file picker...
for /f "usebackq delims=" %%I in (`powershell -NoProfile -Command "Add-Type -AssemblyName System.Windows.Forms; $f = New-Object System.Windows.Forms.OpenFileDialog; $f.Filter = 'PDF Reports (*.pdf)|*.pdf'; $f.Title = 'Select a Marketing Report PDF'; if ($f.ShowDialog() -eq 'OK') { Write-Output $f.FileName }"`) do set "SELECTED_PDF=%%I"

if "%SELECTED_PDF%"=="" (
    echo No file selected. Returning to menu...
    timeout /t 2 >nul
    goto MENU
)

for %%F in ("%SELECTED_PDF%") do set "OUT_MD=%%~dpnF_audit_report.md"
echo.
echo Auditing: %SELECTED_PDF%
python "%PROJECT_DIR%\cli_marketing.py" "%SELECTED_PDF%" --pages 1 --save "%OUT_MD%"
echo.
if exist "%OUT_MD%" (
    echo [Done] Opening generated report: %OUT_MD%
    start "" "%OUT_MD%"
)
pause
goto MENU

:RUN_WEB
echo Starting FastAPI Backend (Port 8000) and React Dashboard (Port 5173)...
start "MarketPulse-VL Backend" cmd /k "cd /d %PROJECT_DIR% && set PYTHONPATH=%PYTHONPATH% && set QWEN_VL_MODEL_PATH=%QWEN_VL_MODEL_PATH% && set MARKETING_LORA_PATH=%MARKETING_LORA_PATH% && uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000"
start "MarketPulse-VL Frontend" cmd /k "cd /d %PROJECT_DIR%\frontend && npm run dev -- --host 0.0.0.0 --port 5173"

echo Waiting 5 seconds for servers to initialize...
timeout /t 5 >nul
start "" "http://localhost:5173"
echo Dashboard opened in your default browser!
pause
exit /b 0
