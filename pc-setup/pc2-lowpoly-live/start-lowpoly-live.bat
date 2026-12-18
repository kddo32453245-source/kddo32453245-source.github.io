@echo off
chcp 65001 >nul
setlocal EnableExtensions EnableDelayedExpansion
title LOWPOLY 24H LIVE
cd /d "%~dp0"
set "BASE=%~dp0"

rem ============================================================
rem  Lowpoly Town 24시간 유튜브 라이브 (PC 2)
rem  - playlist.txt 설정을 읽어 FFmpeg 로 송출 (루프 영상에 자체 오디오 포함)
rem  - max_seconds(기본 11시간 30분 = 41400초)마다 자동 재연결 (유튜브 12시간 VOD 한도 전 30분 여유)
rem  - 오류로 끊겨도 10초 뒤 자동 재시도. 창을 닫거나 Ctrl+C 하면 정지
rem  - 창 제목 LOWPOLY 24H LIVE (PC 1 의 AGKUN 24H LIVE 와 구분)
rem ============================================================

set "VIDEO=assets\lowpoly-town-24h-loop-720p30.mp4"
set "MAXSEC=41400"
set "FPS=30"
set "VBR=2000k"
set "VMAX=2500k"
set "VBUF=5000k"
set "ABR=128k"

if exist "%BASE%playlist.txt" (
  for /f "usebackq eol=# tokens=1,* delims==" %%A in ("%BASE%playlist.txt") do (
    set "K=%%A"
    set "V=%%B"
    if /i "!K!"=="video" set "VIDEO=!V!"
    if /i "!K!"=="max_seconds" set "MAXSEC=!V!"
    if /i "!K!"=="fps" set "FPS=!V!"
    if /i "!K!"=="video_bitrate" set "VBR=!V!"
    if /i "!K!"=="maxrate" set "VMAX=!V!"
    if /i "!K!"=="bufsize" set "VBUF=!V!"
    if /i "!K!"=="audio_bitrate" set "ABR=!V!"
  )
)

rem 상대경로는 이 폴더 기준
if not exist "%VIDEO%" if exist "%BASE%%VIDEO%" set "VIDEO=%BASE%%VIDEO%"

if not exist "%VIDEO%" (
  echo [오류] 루프 영상이 없습니다: %VIDEO%
  echo        setup-lowpoly-live.ps1 을 먼저 실행하세요.
  pause
  exit /b 1
)

set "KEYFILE=%BASE%stream_key.txt"
if exist "%KEYFILE%" set /p "KEY="<"%KEYFILE%"
if not defined KEY (
  echo.
  echo ============================================================
  echo  Lowpoly Town 채널의 YouTube 스트림 키를 붙여넣고 Enter 를 누르세요.
  echo  ^(YouTube Studio ^> 라이브 ^> 스트림 키 복사 · AGKUN 채널 키 아님^)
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
    echo [오류] ffmpeg 를 찾을 수 없습니다. setup-lowpoly-live.ps1 을 먼저 실행하세요.
    pause
    exit /b 1
  )
)

set /a GOP=%FPS%*2
if not exist "%BASE%logs" mkdir "%BASE%logs"
set "LOG=%BASE%logs\live.log"

echo.
echo  LOWPOLY 24H LIVE  -  시작합니다
echo  영상: %VIDEO%
echo  재연결 간격: %MAXSEC%초 (약 11시간 30분)
echo  로그: %LOG%
echo  정지: 이 창을 닫거나 Ctrl+C  ^(또는 바탕화면 'Lowpoly 라이브 정지'^)
echo.

:loop
echo.>>"%LOG%"
echo [%date% %time%] === FFmpeg 시작 (max %MAXSEC%s) ===>>"%LOG%"
echo [LOWPOLY 24H] 방송 연결 중... Lowpoly Town 스튜디오에 라이브가 뜰 때까지 잠시 기다려 주세요.
"%FFMPEG%" -hide_banner -nostats -loglevel warning -re -stream_loop -1 -i "%VIDEO%" -t %MAXSEC% -map 0:v:0 -map 0:a:0 -c:v libx264 -preset veryfast -profile:v high -pix_fmt yuv420p -r %FPS% -g %GOP% -keyint_min %GOP% -sc_threshold 0 -b:v %VBR% -maxrate %VMAX% -bufsize %VBUF% -c:a aac -b:a %ABR% -ar 48000 -ac 2 -f flv "rtmp://a.rtmp.youtube.com/live2/%KEY%" >>"%LOG%" 2>&1
set "RC=!errorlevel!"
if "!RC!"=="0" (
  echo [%date% %time%] %MAXSEC%초 경과 - 새 VOD 를 시작하려 3초 뒤 재연결>>"%LOG%"
  echo [LOWPOLY 24H] 11시간 30분 경과 - 자동 재연결 중...
  timeout /t 3 /nobreak >nul
) else (
  echo [%date% %time%] FFmpeg 종료 코드 !RC! - 10초 뒤 재연결>>"%LOG%"
  echo [LOWPOLY 24H] 연결이 끊겼습니다 ^(코드 !RC!^) - 10초 뒤 자동 재시도...
  timeout /t 10 /nobreak >nul
)
goto loop
