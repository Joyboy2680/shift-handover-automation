@echo off
chcp 65001 >nul
pushd "%~dp0"
echo Starting Shift Handover Server (Mobile + PC) on port 8090...
echo Keep this window open while mobile devices are connecting.
python "%~dp0server.py" --port 8090
popd
pause
