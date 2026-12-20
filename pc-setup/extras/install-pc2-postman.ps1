# PC 2 — 우체부(5분 묶음 올리기·생존 신호·로그 회전) 설치 + 중복 링크 점검 끄기  AG-20261220-OPT-TECH-01 (대표 승인 12/20 20:01)
# 사용: irm https://raw.githubusercontent.com/kddo32453245-source/kddo32453245-source.github.io/main/pc-setup/extras/install-pc2-postman.ps1 -UseBasicParsing | iex
$ErrorActionPreference = 'Continue'
$hub = Join-Path $env:USERPROFILE 'agkun-hub'
$s = Join-Path $hub 'pc-setup\extras\postman.ps1'
if (-not (Test-Path $s)) { Write-Host 'X agkun-hub 에 아직 우체부 파일이 없어요. 3분 뒤 같은 줄을 다시 넣어 주세요.' -ForegroundColor Red; return }
$a = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$s`""
$t = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 5)
$o = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Minutes 15) -StartWhenAvailable -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName 'AGKUN-Postman' -Action $a -Trigger $t -Settings $o -Force | Out-Null
Write-Host 'OK 우체부 등록 (5분마다)' -ForegroundColor Green
try { Unregister-ScheduledTask -TaskName 'AGKUN-Extras-Links' -Confirm:$false -ErrorAction Stop; Write-Host 'OK 중복 링크 점검(PC 2) 끔 — PC 1 관제실이 대신 봄' -ForegroundColor Green } catch { Write-Host '   (링크 점검 예약 없음)' }
Start-ScheduledTask -TaskName 'AGKUN-Postman'
Write-Host 'OK - 끝. 창 닫아도 돼요.' -ForegroundColor Green
