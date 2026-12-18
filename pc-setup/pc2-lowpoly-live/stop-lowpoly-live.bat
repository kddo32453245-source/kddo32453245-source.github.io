@echo off
chcp 65001 >nul
title LOWPOLY LIVE STOP
echo Lowpoly Town 24시간 라이브를 정지합니다...

rem 1) 라이브 창(제목 LOWPOLY 24H LIVE)과 그 안의 ffmpeg 를 함께 종료
taskkill /FI "WINDOWTITLE eq LOWPOLY 24H LIVE*" /T /F >nul 2>&1

rem 2) 남은 Lowpoly 송출 프로세스만 정밀 종료
rem    (PC 2 의 agkun-hub 렌더 ffmpeg 는 절대 건드리지 않습니다 - Lowpoly-Live 경로로만 찾음)
powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-CimInstance Win32_Process | Where-Object { ($_.Name -eq 'cmd.exe' -and $_.CommandLine -like '*Lowpoly-Live*start-lowpoly-live.bat*') -or ($_.Name -eq 'ffmpeg.exe' -and $_.CommandLine -like '*Lowpoly-Live*') } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }" >nul 2>&1

echo 정지 완료. (방송 중이던 라이브는 YouTube 에서 "스트리밍 종료"로 정리됩니다.)
echo 참고: PC 2 의 agkun-hub 작업은 종료하지 않았습니다.
timeout /t 3 >nul
