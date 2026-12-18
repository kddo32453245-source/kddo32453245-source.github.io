@echo off
chcp 65001 >nul
setlocal EnableExtensions EnableDelayedExpansion
title AGKUN 24H LIVE (SIMULCAST)
cd /d "%~dp0"
set "BASE=%~dp0"

rem ============================================================
rem  AGKUN 24시간 동시 송출 (PC 1) - 유튜브 + 치지직 + 트위치
rem  - 인코딩은 1회만 하고 FFmpeg tee muxer 로 각 플랫폼에 복사 송출 (CPU 사용량은 단독 송출과 비슷)
rem  - 유튜브(stream_key.txt)는 필수. 치지직/트위치 키 파일이 없거나 비어 있으면 그 플랫폼은 자동으로 빠짐
rem  - 치지직/트위치가 끊겨도 유튜브는 계속 (onfail=ignore + fifo 자동 재접속 시도)
rem  - 유튜브가 끊기면 FFmpeg 가 종료되고 10초 뒤 전체 재연결
rem  - max_seconds(기본 41400초 = 11시간 30분)마다 자동 재연결 (기존 bat 과 같음)
rem  - 매 재연결 때 playlist.txt 를 다시 읽음 (3분 동기화로 바뀐 값이 실제로 반영됨)
rem  - 정지: 이 창을 닫거나 Ctrl+C
rem  ※ 이 파일은 UTF-8(BOM 없음) + CRLF 줄바꿈으로 저장해야 합니다
rem ============================================================

rem ---- 중복 송출 방지: 유튜브 단독 송출이 이미 돌고 있으면 멈춤 -------------
tasklist /FI "IMAGENAME eq ffmpeg.exe" 2>nul | find /I "ffmpeg.exe" >nul
if not errorlevel 1 (
  echo.
  echo [중지] 이미 FFmpeg 송출이 돌고 있습니다 ^(유튜브 단독 송출 창일 수 있습니다^).
  echo        바탕화면 'AGKUN 라이브 중지' 를 실행하거나 기존 라이브 창을 닫은 뒤 다시 실행하세요.
  pause
  exit /b 1
)

rem ---- FFmpeg 경로 -----------------------------------------------------------
set "FFMPEG=ffmpeg"
if exist "%BASE%ffmpeg_path.txt" set /p "FFMPEG="<"%BASE%ffmpeg_path.txt"
if not exist "%FFMPEG%" set "FFMPEG=ffmpeg"
if /i "%FFMPEG%"=="ffmpeg" (
  where ffmpeg >nul 2>&1
  if errorlevel 1 (
    echo [오류] ffmpeg 를 찾을 수 없습니다. setup-live.ps1 을 먼저 실행하세요.
    pause
    exit /b 1
  )
)

rem ---- 유튜브 키 (필수) ------------------------------------------------------
call :read_key "%BASE%stream_key.txt" KEY_YT
if not defined KEY_YT (
  echo.
  echo ============================================================
  echo  YouTube 스트림 키를 붙여넣고 Enter 를 누르세요.
  echo  ^(YouTube Studio ^> 라이브 ^> 스트림 키 복사^)
  echo ============================================================
  set /p "KEY_YT="
  if defined KEY_YT echo !KEY_YT!>"%BASE%stream_key.txt"
  call :read_key "%BASE%stream_key.txt" KEY_YT
)
if not defined KEY_YT (
  echo [오류] 유튜브 스트림 키가 없어 종료합니다.
  pause
  exit /b 1
)

if not exist "%BASE%logs" mkdir "%BASE%logs"
set "LOG=%BASE%logs\simulcast.log"

:loop
call :load_config
if errorlevel 1 (
  pause
  exit /b 1
)

rem ---- 치지직/트위치 키는 매 연결마다 다시 읽음 (키 파일을 바꾸면 다음 재연결부터 반영)
call :read_key "%BASE%stream_key_chzzk.txt" KEY_CZ
call :read_key "%BASE%stream_key_twitch.txt" KEY_TW

rem ---- tee 출력 목록 만들기 (키는 화면/로그에 출력하지 않음) -----------------
set "SLAVE=f=flv:flvflags=no_duration_filesize"
set "TEE=[!SLAVE!:onfail=abort]rtmp://a.rtmp.youtube.com/live2/!KEY_YT!"
set "ON=YouTube"

set "T=,!TARGETS!,"
if defined KEY_CZ (
  if /i not "!T:,chzzk,=!"=="!T!" (
    set "TEE=!TEE!|[!SLAVE!:onfail=ignore]!CHZZK_URL!/!KEY_CZ!"
    set "ON=!ON! + 치지직"
  )
)
if defined KEY_TW (
  if /i not "!T:,twitch,=!"=="!T!" (
    set "TEE=!TEE!|[!SLAVE!:onfail=ignore]!TWITCH_URL!/!KEY_TW!"
    set "ON=!ON! + 트위치"
  )
)

rem ---- 끊긴 플랫폼 자동 재접속 (fifo). simulcast_recovery=0 이면 끔 ----------
rem  재접속: 10초 간격, 최대 30회(약 5분). 그래도 안 되면 치지직/트위치는 다음 재연결까지 빠지고,
rem  유튜브는 FFmpeg 를 종료시켜 10초 뒤 전체 재연결
set "FIFO="
if "!RECOVERY!"=="1" set "FIFO=-use_fifo 1 -fifo_options attempt_recovery=1:recover_any_error=1:recovery_wait_time=10:max_recovery_attempts=30:drop_pkts_on_overflow=1:restart_with_keyframe=1:queue_size=600"

set /a GOP=FPS*2

echo.
echo  AGKUN 24H 동시 송출  -  시작합니다
echo  송출 대상: !ON!
echo  영상: !VIDEO!
echo  음악: !AUDIO!
echo  비트레이트: 영상 !VBR! / 음성 !ABR!  ^(!FPS!fps, 키프레임 2초^)
echo  재연결 간격: !MAXSEC!초
echo  로그: %LOG%
echo  정지: 이 창을 닫거나 Ctrl+C
echo.

echo.>>"%LOG%"
echo [%date% %time%] === FFmpeg 동시 송출 시작: !ON! (max !MAXSEC!s) ===>>"%LOG%"
echo [AGKUN 24H] 방송 연결 중... 각 플랫폼 스튜디오에 라이브가 뜰 때까지 잠시 기다려 주세요.

"%FFMPEG%" -hide_banner -nostats -loglevel warning -re -stream_loop -1 -i "!VIDEO!" -re -stream_loop -1 -i "!AUDIO!" -map 0:v:0 -map 1:a:0 -t !MAXSEC! -c:v libx264 -preset veryfast -profile:v high -pix_fmt yuv420p -r !FPS! -g !GOP! -keyint_min !GOP! -sc_threshold 0 -b:v !VBR! -maxrate !VBR! -bufsize !BUFSIZE! -c:a aac -b:a !ABR! -ar 48000 -ac 2 -flags +global_header -f tee !FIFO! "!TEE!" >>"%LOG%" 2>&1
set "RC=!errorlevel!"

if "!RC!"=="0" (
  echo [%date% %time%] !MAXSEC!초 경과 - 3초 뒤 재연결>>"%LOG%"
  echo [AGKUN 24H] 송출 시간 경과 - 자동 재연결 중...
  timeout /t 3 /nobreak >nul
) else (
  echo [%date% %time%] FFmpeg 종료 코드 !RC! - 10초 뒤 재연결>>"%LOG%"
  echo [AGKUN 24H] 연결이 끊겼습니다 ^(코드 !RC!^) - 10초 뒤 자동 재시도...
  timeout /t 10 /nobreak >nul
)
goto loop


rem ============================================================
rem  :read_key 파일경로 변수명  - 첫 줄을 읽어 공백/따옴표 제거. 없거나 비면 변수 미정의
rem ============================================================
:read_key
set "%~2="
set "_K="
if exist "%~1" set /p "_K="<"%~1"
if defined _K set "_K=!_K: =!"
if defined _K set "_K=!_K:"=!"
if defined _K set "%~2=!_K!"
set "_K="
exit /b 0


rem ============================================================
rem  :load_config  - 기본값 → playlist.txt 값으로 덮어쓰기 (매 재연결마다 호출)
rem ============================================================
:load_config
set "VIDEO=assets\v5-lofi-studio-loop-1080p.mp4"
set "AUDIO=assets\agkun-lofi-ballad-playlist-1h.m4a"
set "MAXSEC=41400"
set "FPS=30"
set "VBR=4500k"
set "ABR=160k"
rem 치지직 주소: 치지직 스튜디오 > 방송 설정에 보이는 '스트림 URL' 과 다르면 playlist.txt 의 chzzk_url 로 바꾸세요
set "CHZZK_URL=rtmp://rtmp-ingest.chzzk.naver.com/live"
rem 트위치 주소: Twitch 공식 ingest 목록의 Default 서버
set "TWITCH_URL=rtmp://ingest.global-contribute.live-video.net/app"
set "TARGETS=youtube,chzzk,twitch"
set "RECOVERY=1"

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
    if /i "!K!"=="chzzk_url" set "CHZZK_URL=!V!"
    if /i "!K!"=="twitch_url" set "TWITCH_URL=!V!"
    if /i "!K!"=="simulcast_targets" set "TARGETS=!V!"
    if /i "!K!"=="simulcast_recovery" set "RECOVERY=!V!"
  )
)

rem 값 정리: 공백 제거, 주소 끝의 / 제거, 슬래시를 역슬래시로
set "TARGETS=!TARGETS: =!"
set "RECOVERY=!RECOVERY: =!"
if "!CHZZK_URL:~-1!"=="/" set "CHZZK_URL=!CHZZK_URL:~0,-1!"
if "!TWITCH_URL:~-1!"=="/" set "TWITCH_URL=!TWITCH_URL:~0,-1!"
if /i not "!VIDEO:~0,4!"=="http" set "VIDEO=!VIDEO:/=\!"
if /i not "!AUDIO:~0,4!"=="http" set "AUDIO=!AUDIO:/=\!"

rem 버퍼 = 영상 비트레이트 x2 (4500k -> 9000k). 숫자가 아니면 9000k
set "_B=0"
set "_N=!VBR:k=!"
set /a _B=_N*2 >nul 2>&1
if !_B! GTR 0 (set "BUFSIZE=!_B!k") else (set "BUFSIZE=9000k")

rem 상대경로는 이 폴더 기준
if not exist "!VIDEO!" if exist "%BASE%!VIDEO!" set "VIDEO=%BASE%!VIDEO!"
if not exist "!AUDIO!" if exist "%BASE%!AUDIO!" set "AUDIO=%BASE%!AUDIO!"
if not exist "!VIDEO!" (
  echo [오류] 루프 영상이 없습니다: !VIDEO!
  echo        setup-live.ps1 을 먼저 실행하세요.
  exit /b 1
)
if not exist "!AUDIO!" (
  echo [오류] 플레이리스트 오디오가 없습니다: !AUDIO!
  echo        setup-live.ps1 을 먼저 실행하세요.
  exit /b 1
)
exit /b 0
