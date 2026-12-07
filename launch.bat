@echo off
setlocal
pushd "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
    where py >nul 2>nul
    if errorlevel 1 (
        python -m venv .venv
    ) else (
        py -3 -m venv .venv
    )
    if errorlevel 1 goto setup_failed
)
set "launcher=tools\windows_launcher.py"
if not exist ".git" if exist ".venv\orion-updates\launcher.py" set "launcher=.venv\orion-updates\launcher.py"
rem Read this block before Git can replace the running batch file.
(
    ".venv\Scripts\python.exe" "%launcher%" %*
    if errorlevel 1 (
        echo.
        echo Age of the Stars could not start. See the message above.
        pause
        popd
        exit /b 1
    )
    popd
    exit /b 0
)
:setup_failed
echo.
echo Could not create the game environment. Install Python 3.10 or newer and try again.
pause
popd
exit /b 1
