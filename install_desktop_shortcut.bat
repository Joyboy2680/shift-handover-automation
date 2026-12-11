@echo off
chcp 65001 >nul
pushd "%~dp0"

powershell -NoProfile -Command "$ws = New-Object -ComObject WScript.Shell; $desktop = [Environment]::GetFolderPath('Desktop'); $lnk = $ws.CreateShortcut((Join-Path $desktop 'ระบบรายงานปัญหาต่อกะ.lnk')); $lnk.TargetPath = '%~dp0start_app.bat'; $lnk.WorkingDirectory = '%~dp0'; $lnk.Description = 'ระบบรายงานปัญหาต่อกะ (Automation 1 & 2)'; $lnk.IconLocation = 'shell32.dll,137'; $lnk.Save(); Write-Host 'Created Desktop Shortcut:' $lnk.FullName"

echo.
echo สร้างทางลัด (Shortcut) บนหน้า Desktop เรียบร้อยแล้วครับ
popd
pause
