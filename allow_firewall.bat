@echo off
chcp 65001 >nul
net session >nul 2>&1
if %errorlevel% neq 0 (
    echo Requesting Administrator privileges to open Windows Firewall port 8090...
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

netsh advfirewall firewall delete rule name="Shift Handover Server 8090" >nul 2>&1
netsh advfirewall firewall add rule name="Shift Handover Server 8090" dir=in action=allow protocol=TCP localport=8090
if %errorlevel% equ 0 (
    echo [OK] Opened TCP port 8090 in Windows Firewall for mobile access.
) else (
    echo [ERROR] Failed to add firewall rule.
)
pause
