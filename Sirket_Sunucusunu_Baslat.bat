@echo off
chcp 65001 >nul
title Sirket Gorev Takip Sunucusu
pushd "%~dp0"

echo ====================================================================
echo   KOORDINASYON GOREV TAKIP SISTEMI - SUNUCU BASLATILIYOR...
echo ====================================================================

set "PYTHON_CMD="
if exist "%USERPROFILE%\AppData\Roaming\uv\python\cpython-3.14-windows-x86_64-none\python.exe" (
    set "PYTHON_CMD="%USERPROFILE%\AppData\Roaming\uv\python\cpython-3.14-windows-x86_64-none\python.exe""
) else if exist "%USERPROFILE%\.local\bin\uv.exe" (
    set "PYTHON_CMD="%USERPROFILE%\.local\bin\uv.exe" run python"
) else (
    where py >nul 2>&1
    if not errorlevel 1 (
        set "PYTHON_CMD=py -3"
    ) else (
        python --version >nul 2>&1
        if not errorlevel 1 (
            set "PYTHON_CMD=python"
        )
    )
)

if not defined PYTHON_CMD (
    echo [HATA] Sistemde Python bulunamadi!
    echo Lutfen https://www.python.org adresinden Python 3 kurun.
    popd
    pause
    exit /b 1
)

%PYTHON_CMD% sunucu.py
popd
pause
