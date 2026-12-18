@echo off
chcp 65001 >nul
setlocal EnableExtensions EnableDelayedExpansion
title AGKUN 24H LIVE
cd /d "%~dp0"
set "BASE=%~dp0"

rem ============================================================
rem  AGKUN 24시간 유튜브 라이브 (PC 1)
rem  - playlist.txt 설정을 읽어 FFmpeg 로 송출
rem  - max_seconds(기본 11시간 30분 = 41400초)마다 자동 재연결 (유튜브 12시간 VOD 한도 전 30분 여유)
rem  - 오류로 끊겨도 10초 뒤 자동 재시도. 창을 닫거나 Ctrl+C 하면 정지
rem ============================================================

:loop
set "VIDEO=assets\v5-lofi-studio-loop-1080p.mp4"
set "AUDIO=assets\agkun-lofi-ballad-playlist-1h.m4a"
set "MAXSEC=41400"
set "FPS=30"
set "VBR=4500k"
set "ABR=160k"

if exist "%BASE%playlist.txt" (
  for /f "usebackq eol=# tokens=1,* delims==" %%A in ("%BASE%playlist.txt") do (
    set "K=%%A"
    set "V=%%B"
    if /i "!K!"=="video" set "VIDEO=!V!"
    if /i "!K!"=="audio" set "AUDIO=!V!"
    if /i "!K!"=="max_seconds" set "MAXSEC=!V!"
    if /i "!K!"=="fps" set "FPS=!V!"
    if /i "!K!"=="video_bitrate" set "VBR=!V!"
    if /i "!K!"=="audio_bitrate" set "ABR=!V!"
  )
)

rem 상대경로는 이 폴더 기준
if not exist "%VIDEO%" if exist "%BASE%%VIDEO%" set "VIDEO=%BASE%%VIDEO%"
if not exist "%AUDIO%" if exist "%BASE%%AUDIO%" set "AUDIO=%BASE%%AUDIO%"

if not exist "%VIDEO%" (
  echo [오류] 루프 영상이 없습니다: %VIDEO%
  echo        setup-live.ps1 을 먼저 실행하세요.
  pause
  exit /b 1
)
if not exist "%AUDIO%" (
  echo [오류] 플레이리스트 오디오가 없습니다: %AUDIO%
  echo        setup-live.ps1 을 먼저 실행하세요.
  pause
  exit /b 1
)

set "KEYFILE=%BASE%stream_key.txt"
if exist "%KEYFILE%" set /p "KEY="<"%KEYFILE%"
if not defined KEY (
  echo.
  echo ============================================================
  echo  YouTube 스트림 키를 붙여넣고 Enter 를 누르세요.
  echo  ^(YouTube Studio ^> 라이브 ^> 스트림 키 복사^)
  echo ============================================================
  set /p "KEY="
  if defined KEY echo !KEY!>"%KEYFILE%"
)
if not defined KEY (
  echo [오류] 스트림 키가 없어 종료합니다.
  pause
  exit /b 1
)
set "KEY=!KEY: =!"
set "KEY=!KEY:"=!"

set "FFMPEG=ffmpeg"
if exist "%BASE%ffmpeg_path.txt" set /p "FFMPEG="<"%BASE%ffmpeg_path.txt"
if not exist "%FFMPEG%" set "FFMPEG=ffmpeg"
if not exist "%FFMPEG%" (
  where ffmpeg >nul 2>&1
  if errorlevel 1 (
    echo [오류] ffmpeg 를 찾을 수 없습니다. setup-live.ps1 을 먼저 실행하세요.
    pause
    exit /b 1
  )
)

set /a GOP=%FPS%*2
if not exist "%BASE%logs" mkdir "%BASE%logs"
set "LOG=%BASE%logs\live.log"

echo.
echo  AGKUN 24H LIVE  -  시작합니다
echo  영상: %VIDEO%
echo  음악: %AUDIO%
echo  재연결 간격: %MAXSEC%초 (약 11시간 30분)
echo  로그: %LOG%
echo  정지: 이 창을 닫거나 Ctrl+C  ^(또는 바탕화면 'AGKUN 라이브 중지'^)
echo.

echo.>>"%LOG%"
echo [%date% %time%] === FFmpeg 시작 (max %MAXSEC%s) ===>>"%LOG%"
echo [AGKUN 24H] 방송 연결 중... 유튜브 스튜디오에 라이브가 뜰 때까지 잠시 기다려 주세요.
"%FFMPEG%" -hide_banner -nostats -loglevel warning -re -stream_loop -1 -i "%VIDEO%" -re -stream_loop -1 -i "%AUDIO%" -map 0:v:0 -map 1:a:0 -t %MAXSEC% -c:v libx264 -preset veryfast -profile:v high -pix_fmt yuv420p -r %FPS% -g %GOP% -keyint_min %GOP% -sc_threshold 0 -b:v %VBR% -maxrate 6000k -bufsize 12000k -c:a aac -b:a %ABR% -ar 48000 -ac 2 -f flv "rtmp://a.rtmp.youtube.com/live2/%KEY%" >>"%LOG%" 2>&1
set "RC=!errorlevel!"
if "!RC!"=="0" (
  echo [%date% %time%] %MAXSEC%초 경과 - 새 VOD 를 시작하려 3초 뒤 재연결>>"%LOG%"
  echo [AGKUN 24H] 11시간 30분 경과 - 자동 재연결 중...
  timeout /t 3 /nobreak >nul
) else (
  echo [%date% %time%] FFmpeg 종료 코드 !RC! - 10초 뒤 재연결>>"%LOG%"
  echo [AGKUN 24H] 연결이 끊겼습니다 ^(코드 !RC!^) - 10초 뒤 자동 재시도...
  timeout /t 10 /nobreak >nul
)
goto loop
