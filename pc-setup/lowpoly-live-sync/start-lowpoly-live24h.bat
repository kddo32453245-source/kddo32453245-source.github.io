@echo off
setlocal EnableExtensions EnableDelayedExpansion
title LOWPOLY 24H LIVE (PC2)
cd /d "%~dp0"
set "BASE=%~dp0"
if "%BASE:~-1%"=="\" set "BASE=%BASE:~0,-1%"

rem ============================================================
rem  Lowpoly Town 24H live - PC 2 (C:\agkun-live-lowpoly)
rem  - streams playlist.txt (ffconcat of pre-encoded 1920x1080 30fps segments) with -c copy
rem  - stream CPU ~1-2%: no re-encode while streaming
rem  - reconnects every MAXSEC (default 41400 = 11h30m) -> then reads the NEW playlist.txt
rem  - stream key is read ONLY from .\stream_key.txt (never in git / mirror / logs)
rem  - does NOT touch the AGKUN 24H live (AGKUN-Live-Seg) or any other ffmpeg
rem  - stop: close this window / Ctrl+C / stop-lowpoly-live24h.bat
rem ============================================================

set "MAXSEC=41400"
if exist "%BASE%\max_seconds.txt" set /p "MAXSEC="<"%BASE%\max_seconds.txt"
if not defined MAXSEC set "MAXSEC=41400"

set "KEYFILE=%BASE%\stream_key.txt"
if exist "%KEYFILE%" set /p "KEY="<"%KEYFILE%"
if not defined KEY (
  echo [ERROR] stream_key.txt is missing: %KEYFILE%
  echo         Put the Lowpoly Town stream key in that file ^(one line^) and run again.
  exit /b 1
)
set "KEY=!KEY: =!"
set "KEY=!KEY:"=!"

set "FFMPEG=ffmpeg"
if exist "%BASE%\ffmpeg_path.txt" set /p "FFMPEG="<"%BASE%\ffmpeg_path.txt"
if not exist "%FFMPEG%" set "FFMPEG=ffmpeg"

if not exist "%BASE%\logs" mkdir "%BASE%\logs"
set "LOG=%BASE%\logs\live.log"

echo.
echo  LOWPOLY 24H LIVE - PC 2  ^(C:\agkun-live-lowpoly^)
echo  playlist : %BASE%\playlist.txt
echo  reconnect: %MAXSEC%s  ^(new playlist.txt is used at the next reconnect^)
echo  log      : %LOG%
echo.

:loop
if not exist "%BASE%\playlist.txt" (
  echo [%date% %time%] playlist.txt not found - waiting 60s>>"%LOG%"
  timeout /t 60 /nobreak >nul
  goto loop
)
echo.>>"%LOG%"
echo [%date% %time%] === ffmpeg start ^(-c copy, max %MAXSEC%s^) ===>>"%LOG%"
"%FFMPEG%" -hide_banner -nostats -loglevel warning -re -f concat -safe 0 -i "%BASE%\playlist.txt" -t %MAXSEC% -c copy -flvflags no_duration_filesize -f flv "rtmp://a.rtmp.youtube.com/live2/%KEY%" >>"%LOG%" 2>&1
set "RC=!errorlevel!"
if "!RC!"=="0" (
  echo [%date% %time%] %MAXSEC%s elapsed - reconnect in 20s>>"%LOG%"
  timeout /t 20 /nobreak >nul
) else (
  echo [%date% %time%] ffmpeg exit !RC! - reconnect in 10s>>"%LOG%"
  timeout /t 10 /nobreak >nul
)
goto loop
