@echo off
chcp 65001 >nul
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"
set "BASE=%~dp0"
if "%BASE:~-1%"=="\" set "BASE=%BASE:~0,-1%"

rem ============================================================
rem  24시간 라이브 — 조각 + 목록 방식 (AG-20261220-PC-02 §7)
rem  - 재연결마다: 목록(concat.txt)을 새로 섞고 → 재인코딩 없이(-c copy) 송출
rem  - 동시에 낮은 우선순위로 build 를 띄워 새 곡/회차를 조각으로 만들어 둠
rem    → 다음 재연결(max_seconds 뒤)부터 자동으로 포함
rem  - 기존 start-24h-stream.bat / start-lowpoly-live.bat 은 지우지 않는다 (되돌리기용)
rem
rem  segments.cfg (이 폴더, 키=값):
rem    profile=agkun | lowpoly
rem    bg=assets\rainy-night-lofi-loop-1080p.mp4      (agkun 만)
rem    watch=C:\Users\Win\agkun-hub\jobs\out           (선택, lowpoly 자동 감시)
rem    max_seconds=41400
rem ============================================================

set "PROFILE=agkun"
set "BG="
set "WATCH="
set "MAXSEC=41400"
set "ALLOWSRC="
set "MINSEC=0"
set "FETCHBASE="
if exist "%BASE%\segments.cfg" (
  for /f "usebackq eol=# tokens=1,* delims==" %%A in ("%BASE%\segments.cfg") do (
    if /i "%%A"=="profile" set "PROFILE=%%B"
    if /i "%%A"=="bg" set "BG=%%B"
    if /i "%%A"=="watch" set "WATCH=%%B"
    if /i "%%A"=="max_seconds" set "MAXSEC=%%B"
    if /i "%%A"=="allow_src" set "ALLOWSRC=%%B"
    if /i "%%A"=="min_seconds" set "MINSEC=%%B"
    if /i "%%A"=="fetch_base" set "FETCHBASE=%%B"
  )
)
if defined BG if not exist "%BG%" if exist "%BASE%\%BG%" set "BG=%BASE%\%BG%"
title %PROFILE% 24H LIVE (segments)

set "PY=python"
where py >nul 2>&1 && set "PY=py -3"

set "KEYFILE=%BASE%\stream_key.txt"
if exist "%KEYFILE%" set /p "KEY="<"%KEYFILE%"
if not defined KEY (
  echo [오류] stream_key.txt 가 없습니다. 기존 설치 폴더의 stream_key.txt 를 이 폴더에 두세요.
  pause
  exit /b 1
)

rem 0) 예전 3분 동기화 끄기 — 예전 sync 가 설정 바뀔 때 FFmpeg 를 끄면서 이 송출까지 건드리지 않게
if /i "%PROFILE%"=="agkun" schtasks /Change /TN "AGKUN-Live-ConfigSync" /DISABLE >nul 2>&1
if /i "%PROFILE%"=="lowpoly" schtasks /Change /TN "Lowpoly-Live-ConfigSync" /DISABLE >nul 2>&1
if not exist "%BASE%\logs" mkdir "%BASE%\logs"

:loop
rem 1) 새 조각 만들기 — 백그라운드, 낮은 우선순위 (송출을 기다리게 하지 않음)
set "BUILDARGS=build --profile %PROFILE%"
if defined BG set "BUILDARGS=!BUILDARGS! --bg "%BG%""
if defined WATCH set "BUILDARGS=!BUILDARGS! --watch "%WATCH%""
if defined ALLOWSRC set "BUILDARGS=!BUILDARGS! --allow-src "%ALLOWSRC%""
if defined FETCHBASE set "BUILDARGS=!BUILDARGS! --fetch-base "%FETCHBASE%""
set "BUILDARGS=!BUILDARGS! --min-seconds %MINSEC%"
start "segments-build" /b /low %PY% "%BASE%\live_segments.py" --base "%BASE%" !BUILDARGS!

rem 2) 목록 새로 섞기 (1초 이내)
%PY% "%BASE%\live_segments.py" --base "%BASE%" concat --max-seconds %MAXSEC%
if errorlevel 1 (
  echo [대기] 송출할 조각이 아직 없습니다. 60초 뒤 다시 확인합니다.
  timeout /t 60 /nobreak >nul
  goto loop
)

rem 3) 송출 — 재인코딩 없음
echo [%date% %time%] 송출 시작 (%MAXSEC%초 뒤 자동 재연결)
ffmpeg -hide_banner -nostats -loglevel warning -re -f concat -safe 0 -i "%BASE%\concat.txt" -t %MAXSEC% -c copy -flvflags no_duration_filesize -f flv "rtmp://a.rtmp.youtube.com/live2/%KEY%" >>"%BASE%\logs\stream.log" 2>&1
echo [%date% %time%] 송출 종료 — 20초 뒤 재연결 (VOD 마감 여유)
timeout /t 20 /nobreak >nul
goto loop
