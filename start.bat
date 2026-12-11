@echo off
chcp 65001 >nul
pushd "%~dp0"
echo Starting Shift Handover Issue Reporting System...
start "" http://localhost:8090
python server.py --port 8090
popd
pause
