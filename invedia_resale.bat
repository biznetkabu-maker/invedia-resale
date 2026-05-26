@echo off
setlocal
chcp 65001 > nul
set PYTHONIOENCODING=utf-8
set ROOT=%~dp0
set PY_DIR=%ROOT%scripts
cd /d %ROOT%

:menu
cls
echo ==================================================
echo   Resale  ^|  Invedia.resale
echo ==================================================
echo   日常: [0] FULL AUTO  ^(Intake入力後^)  /  週1: [S] Scan Deals
echo --------------------------------------------------
echo   [0] FULL AUTO     [9] Status
echo   [7] List          [8] Circulate     [M] Sold同期
echo --------------------------------------------------
echo   [6] Research+Intake    [6b] Intakeのみ
echo   [S] Scan Deals    [V] 稼働確認      [L] シート一覧
echo --------------------------------------------------
echo   [Q] 終了
echo ==================================================
set /p cmd="Choice: "

if "%cmd%"=="0" python "%PY_DIR%\resale_auto.py" & pause & goto menu
if "%cmd%"=="6" python "%PY_DIR%\resale_research.py" & python "%PY_DIR%\resale_intake.py" & pause & goto menu
if /i "%cmd%"=="6b" python "%PY_DIR%\resale_intake.py" & pause & goto menu
if "%cmd%"=="7" python "%PY_DIR%\resale_list.py" & pause & goto menu
if "%cmd%"=="8" python "%PY_DIR%\resale_circulate.py" & pause & goto menu
if "%cmd%"=="9" python "%PY_DIR%\resale_status.py" & pause & goto menu
if /i "%cmd%"=="S" python "%PY_DIR%\resale_scan_deals.py" & pause & goto menu
if /i "%cmd%"=="M" python "%PY_DIR%\resale_sync_sold.py" & pause & goto menu
if /i "%cmd%"=="V" python "%PY_DIR%\verify_resale_pipeline.py" & pause & goto menu
if /i "%cmd%"=="L" python "%PY_DIR%\list_spreadsheets.py" & pause & goto menu
if /i "%cmd%"=="Q" exit
goto menu
