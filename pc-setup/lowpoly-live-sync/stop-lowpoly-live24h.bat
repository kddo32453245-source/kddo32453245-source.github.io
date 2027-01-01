@echo off
chcp 65001 >nul
title LOWPOLY 24H LIVE STOP (PC2)
echo Stopping Lowpoly 24H live on PC 2 ^(C:\agkun-live-lowpoly^)...

rem 1) scheduled task (if started by Task Scheduler)
schtasks /End /TN "AGKUN-Lowpoly-Live24H" >nul 2>&1

rem 2) this live's own window only (title starts with LOWPOLY 24H LIVE (PC2))
taskkill /FI "WINDOWTITLE eq LOWPOLY 24H LIVE (PC2)*" /T /F >nul 2>&1

rem 3) leftover processes of THIS live only (matched by path - never by image name)
powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-CimInstance Win32_Process | Where-Object { ($_.Name -eq 'cmd.exe' -and $_.CommandLine -like '*agkun-live-lowpoly*start-lowpoly-live24h.bat*') -or ($_.Name -eq 'ffmpeg.exe' -and $_.CommandLine -like '*agkun-live-lowpoly*playlist.txt*') } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }" >nul 2>&1

echo Done. AGKUN 24H live and agkun-hub jobs were not touched.
timeout /t 3 >nul
