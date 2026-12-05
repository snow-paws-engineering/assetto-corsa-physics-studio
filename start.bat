@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

set "PYTHON_CMD="

python -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>nul
if not errorlevel 1 (
    set "PYTHON_CMD=python"
    goto :run
)

py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>nul
if not errorlevel 1 (
    set "PYTHON_CMD=py -3"
    goto :run
)

for /d %%I in ("%LocalAppData%\Programs\Python\Python3*") do (
    if exist "%%I\python.exe" (
        "%%I\python.exe" -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>nul
        if not errorlevel 1 (
            set PYTHON_CMD="%%I\python.exe"
            goto :run
        )
    )
)

echo.
echo [エラー] 有効な Python 3 (3.11以降) が見つかりませんでした。
echo Python をインストールするか、PATH に追加してください。
echo https://www.python.org/downloads/
echo.
pause
exit /b 1

:run
echo Assetto Corsa Physics Studio を起動しています...
%PYTHON_CMD% app.py %*
if %errorlevel% neq 0 (
    echo.
    echo [エラー] アプリケーションが終了コード %errorlevel% で停止しました。
    pause
)