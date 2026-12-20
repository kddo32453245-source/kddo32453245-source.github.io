# PC 2 추가 활용 설치 — 예약 3개 등록 + 바로 1회씩 실행 (AG-20261220-PC-02)
# 사용: irm https://raw.githubusercontent.com/kddo32453245-source/kddo32453245-source.github.io/main/pc-setup/extras/install-pc2-extras.ps1 -UseBasicParsing | iex
$ErrorActionPreference = 'Continue'
$hub = Join-Path $env:USERPROFILE 'agkun-hub'
$runner = Join-Path $hub 'pc-setup\extras\pc2-extras.ps1'
if (-not (Test-Path $runner)) {
    Write-Host 'X agkun-hub 에 아직 새 파일이 없어요. 렌더 워커가 3분마다 받아 오니 3분 뒤 같은 줄을 다시 넣어 주세요.' -ForegroundColor Red
    return
}
function Reg($name, $task, $trigger, $limitMin) {
    $a = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$runner`" -Task $task"
    $o = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Minutes $limitMin) -StartWhenAvailable -MultipleInstances IgnoreNew
    Register-ScheduledTask -TaskName $name -Action $a -Trigger $trigger -Settings $o -Force | Out-Null
}
$hourly = New-ScheduledTaskTrigger -Once -At (Get-Date).Date.AddHours((Get-Date).Hour + 1).AddMinutes(5) -RepetitionInterval (New-TimeSpan -Hours 1)
Reg 'AGKUN-Extras-Live'   'live'   $hourly 10
Reg 'AGKUN-Extras-Links'  'links'  (New-ScheduledTaskTrigger -Daily -At '05:10') 10
Reg 'AGKUN-Extras-Thumbs' 'extras' (New-ScheduledTaskTrigger -Daily -At '03:30') 150
$every30 = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 30)
Reg 'AGKUN-Extras-Kit' 'kit' $every30 120
Start-ScheduledTask -TaskName 'AGKUN-Extras-Live'
Start-ScheduledTask -TaskName 'AGKUN-Extras-Links'
Start-ScheduledTask -TaskName 'AGKUN-Extras-Thumbs'
Start-ScheduledTask -TaskName 'AGKUN-Extras-Kit'
Write-Host 'OK - PC 2 예약 4개 등록(라이브 기록 매시 · 링크 점검 05:10 · 썸네일·자막 03:30 · 발매 재료 30분마다) + 지금 1회씩 실행 시작. 창 닫아도 돼요.' -ForegroundColor Green
