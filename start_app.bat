@echo off
chcp 65001 >nul
pushd "%~dp0"

set PORT=8090
set URL=http://localhost:%PORT%

powershell -NoProfile -Command "try { $c = New-Object Net.Sockets.TcpClient; $ok = $c.ConnectAsync('127.0.0.1', %PORT%).Wait(300); $c.Close(); if ($ok) { exit 0 } else { exit 1 } } catch { exit 1 }"
if %errorlevel% neq 0 (
    where pythonw >nul 2>&1
    if %errorlevel% equ 0 (
        start "" pythonw "%~dp0server.py" --port %PORT%
    ) else (
        start /min "" python "%~dp0server.py" --port %PORT%
    )
    timeout /t 2 /nobreak >nul
)

if exist "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" (
    start "" "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" --app=%URL%
) else if exist "C:\Program Files\Microsoft\Edge\Application\msedge.exe" (
    start "" "C:\Program Files\Microsoft\Edge\Application\msedge.exe" --app=%URL%
) else if exist "C:\Program Files\Google\Chrome\Application\chrome.exe" (
    start "" "C:\Program Files\Google\Chrome\Application\chrome.exe" --app=%URL%
) else (
    start "" "%URL%"
)

popd
