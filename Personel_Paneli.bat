@echo off
chcp 65001 >nul
title Personel Paneli Baslatiliyor
pushd "%~dp0"

netstat -ano | findstr ":8080 " | findstr "LISTENING" >nul 2>&1
if errorlevel 1 (
    echo Yerel sunucu baslatiliyor...
    start "Can Cerez Sunucu" /min cmd /c call "%~dp0Sirket_Sunucusunu_Baslat.bat"
    timeout /t 2 /nobreak >nul
)

start "" "http://localhost:8080/personel.html"
popd
exit /b 0
