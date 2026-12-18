@echo off
chcp 65001 >nul
title AGKUN LIVE STOP
echo AGKUN 24시간 라이브를 정지합니다...

rem 라이브 창(제목 AGKUN 24H LIVE)과 그 안의 ffmpeg 를 함께 종료
taskkill /FI "WINDOWTITLE eq AGKUN 24H LIVE*" /T /F >nul 2>&1
taskkill /IM ffmpeg.exe /F >nul 2>&1

echo 정지 완료. (방송 중이던 라이브는 YouTube 에서 "스트리밍 종료"로 정리됩니다.)
timeout /t 3 >nul
