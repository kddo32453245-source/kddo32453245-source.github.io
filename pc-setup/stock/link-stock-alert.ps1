# 주식 알림 → 저장소(피클) 연결 · AG-20261220-STOCK-01
# PC 2 agkun-hub 폴더(렌더 워커가 3분마다 최신으로 받아 두는 곳)의 실행기를 예약 작업으로 돌린다.
# 예약 작업은 창 없이 돌아서 콘솔이 멈추지 않고, git 로그인 창 대기도 차단된 상태로 저장소에 올린다.
$ErrorActionPreference = 'Continue'
$hub = Join-Path $env:USERPROFILE 'agkun-hub'
$s = Join-Path $hub 'stock\run-stock-alert.ps1'
if (-not (Test-Path $s)) { Write-Host "X $s 없음 — 렌더 워커가 아직 최신을 못 받았어요. 3분 뒤 다시 실행해 주세요." -ForegroundColor Red; return }
Get-ScheduledTask -TaskName 'AGKUN-Stock-Alert-*' -ErrorAction SilentlyContinue | Unregister-ScheduledTask -Confirm:$false
$plans = @(
  @{ n = '1640'; at = '16:40'; d = @('Monday','Tuesday','Wednesday','Thursday','Friday') },
  @{ n = '0710'; at = '07:10'; d = @('Tuesday','Wednesday','Thursday','Friday','Saturday') }
)
foreach ($t in $plans) {
  $a = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$s`" -Scheduled"
  $g = New-ScheduledTaskTrigger -Weekly -DaysOfWeek $t.d -At $t.at
  $o = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Minutes 10) -StartWhenAvailable
  Register-ScheduledTask -TaskName ('AGKUN-Stock-Alert-' + $t.n) -Action $a -Trigger $g -Settings $o -Force | Out-Null
}
Start-ScheduledTask -TaskName 'AGKUN-Stock-Alert-1640'
Write-Host 'OK — 예약 2개 등록 + 지금 1회 실행 시작 (창 없이 1~2분). 이 창은 닫아도 돼요.' -ForegroundColor Green
