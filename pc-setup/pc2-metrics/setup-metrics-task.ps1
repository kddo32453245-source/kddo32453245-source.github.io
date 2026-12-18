<#
  AGKUN METRICS - PC 2 밤사이 지표 자동 수집기 예약 작업 등록 (2026-12-18)

  리모트 화면의 PowerShell 에서 한 줄:
    irm https://raw.githubusercontent.com/kddo32453245-source/kddo32453245-source.github.io/main/pc-setup/pc2-metrics/setup-metrics-task.ps1 -UseBasicParsing | iex

  하는 일
    - 매일 23:30(KST) 에 1회  pc-setup\pc2-metrics\run-metrics-collector.ps1 을 실행하는
      Windows 작업 스케줄러 작업 'AGKUN-Metrics-Collector' 등록
      (다른 작업 AGKUN-Hub-Worker · Lowpoly-Live-ConfigSync 와 이름·경로가 모두 다르다)
    - 실행기는 공개 페이지만 수집 → metrics/daily/YYYY-MM-DD.json · metrics/latest.json 저장
      → git add metrics/ && git commit && git push (비대화형 안전 설정 + 하드 타임아웃)

  옵션
    -RepoDir '...'   agkun-hub 저장소 위치 (기본: %USERPROFILE%\agkun-hub)
    -Time '23:30'    매일 실행 시각 HH:mm (PC 현지 시각 · KST 기준)
    -TaskName '...'  작업 이름 (기본: AGKUN-Metrics-Collector)
    -RunNow          등록 직후 1회 지금 실행해서 결과 로그까지 확인
    -Uninstall       등록된 예약 작업 제거
    -NoTask          예약 등록 없이 실행기만 지금 1회 실행
#>
[CmdletBinding()]
param(
    [string]$RepoDir = (Join-Path $env:USERPROFILE 'agkun-hub'),
    [string]$Time = '23:30',
    [string]$TaskName = 'AGKUN-Metrics-Collector',
    [switch]$RunNow,
    [switch]$Uninstall,
    [switch]$NoTask
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

function Write-Step { param($m) Write-Host ''; Write-Host ('== ' + $m) -ForegroundColor Cyan }
function Write-Ok   { param($m) Write-Host ('   OK  ' + $m) -ForegroundColor Green }
function Write-Note { param($m) Write-Host ('   ..  ' + $m) -ForegroundColor Yellow }
function Write-Err  { param($m) Write-Host ('   !!  ' + $m) -ForegroundColor Red }

Write-Host ''
Write-Host '============================================================' -ForegroundColor DarkCyan
Write-Host '  AGKUN METRICS - PC 2 밤사이 지표 자동 수집기 (매일 1회)' -ForegroundColor White
Write-Host ('  저장소: ' + $RepoDir) -ForegroundColor Gray
Write-Host '============================================================' -ForegroundColor DarkCyan

# ---- 0) 제거 모드 -----------------------------------------------------------
if ($Uninstall) {
    Write-Step ('예약 작업 제거: ' + $TaskName)
    $removed = $false
    try {
        Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction Stop
        $removed = $true
    } catch { }
    if (-not $removed) {
        try { & schtasks.exe /Delete /TN $TaskName /F | Out-Host; if ($LASTEXITCODE -eq 0) { $removed = $true } } catch { }
    }
    if ($removed) { Write-Ok ('제거 완료: ' + $TaskName) } else { Write-Note '제거할 작업이 없거나 제거하지 못했습니다.' }
    return
}

# ---- 1) 입력 확인 -----------------------------------------------------------
if ($Time -notmatch '^([01]\d|2[0-3]):[0-5]\d$') {
    Write-Err ('-Time 형식 오류: ' + $Time + ' (HH:mm 예: 23:30)')
    return
}
$runner = Join-Path $RepoDir 'pc-setup\pc2-metrics\run-metrics-collector.ps1'
$collector = Join-Path $RepoDir 'pc-setup\pc2-metrics\collect-metrics.py'
$logFile = Join-Path $RepoDir 'pc-setup\pc2-metrics\logs\collector.log'

if (-not (Test-Path $RepoDir)) {
    Write-Err ('저장소가 없습니다: ' + $RepoDir)
    Write-Note '먼저 PC 2 세팅(pc2-dev/setup-dev.ps1)으로 agkun-hub 를 복제하세요.'
    return
}
if (-not (Test-Path $runner) -or -not (Test-Path $collector)) {
    Write-Err ('지표 수집 스크립트가 아직 없습니다: ' + (Join-Path $RepoDir 'pc-setup\pc2-metrics'))
    Write-Note '2번 PC 의 AGKUN-Hub-Worker 가 3분 안에 최신 agkun-hub 를 내려받습니다. 잠시 뒤 다시 실행하거나 바탕 창에서 git pull 을 한 번 실행하세요.'
    return
}
Write-Ok ('스크립트 확인: ' + $runner)

# PC 시간대가 KST(UTC+9)가 아니면 예약 시각이 달라질 수 있음을 알린다
try {
    $offset = [TimeZoneInfo]::Local.BaseUtcOffset
    if ($offset -ne [TimeSpan]::FromHours(9)) {
        Write-Note ('이 PC 시간대 오프셋이 UTC' + $offset.ToString() + ' 입니다. 예약 시각(' + $Time + ')은 PC 현지 시각 기준이라 KST 로 돌리려면 PC 시간대를 (UTC+09:00) 서울로 맞춰 주세요.')
    } else {
        Write-Ok 'PC 시간대: UTC+09:00 (KST)'
    }
} catch { }

# 파이썬 확인 (실행기가 다시 찾지만 미리 알려 준다)
$pyFound = $null
try {
    $c = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($c) { $pyFound = $c.Source }
    if (-not $pyFound -and $env:LOCALAPPDATA) {
        foreach ($v in @('Python312', 'Python311')) {
            $cand = Join-Path $env:LOCALAPPDATA ('Programs\Python\' + $v + '\python.exe')
            if (Test-Path $cand) { $pyFound = $cand; break }
        }
    }
} catch { }
if ($pyFound) { Write-Ok ('python: ' + $pyFound) } else { Write-Note 'python.exe 를 PATH 에서 못 찾았습니다. 실행기가 기본 설치 경로에서 다시 찾습니다.' }

# ---- 2) -NoTask: 예약 등록 없이 지금 1회만 --------------------------------
if ($NoTask) {
    Write-Step '예약 등록 없이 지금 1회 실행'
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $runner
    Write-Note ('종료 코드: ' + $LASTEXITCODE)
    if (Test-Path $logFile) { Get-Content -Path $logFile -Tail 15 -Encoding UTF8 | ForEach-Object { Write-Host $_ } }
    return
}

# ---- 3) 예약 작업 등록 (매일 $Time) ----------------------------------------
Write-Step ('예약 작업 등록: ' + $TaskName + ' — 매일 ' + $Time)
$parts = $Time.Split(':')
$at = (Get-Date).Date.AddHours([int]$parts[0]).AddMinutes([int]$parts[1])
$arg = '-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File "' + $runner + '"'

$registered = $false
try {
    $action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $arg -WorkingDirectory $RepoDir
    $trigger = New-ScheduledTaskTrigger -Daily -At $at
    $settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 20)
    Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings -Description 'AGKUN 밤사이 지표 자동 수집 (공개 페이지만 -> agkun-hub/metrics)' -Force | Out-Null
    $registered = $true
} catch {
    Write-Note ('Register-ScheduledTask 실패: ' + $_.Exception.Message + ' → schtasks 로 재시도')
}
if (-not $registered) {
    try {
        $tr = 'powershell.exe ' + $arg
        & schtasks.exe /Create /TN $TaskName /SC DAILY /ST $Time /TR $tr /F | Out-Host
        if ($LASTEXITCODE -eq 0) { $registered = $true }
    } catch { Write-Note ('schtasks 등록 실패: ' + $_.Exception.Message) }
}

if (-not $registered) {
    Write-Err '예약 작업 등록에 실패했습니다.'
    return
}
Write-Ok ('등록 완료: ' + $TaskName + ' — 매일 ' + $Time + ' (PC 현지 시각)')
Write-Note ('실행기: ' + $runner)
Write-Note ('로그:   ' + $logFile)

# ---- 4) -RunNow: 등록한 작업을 지금 1회 실행 ------------------------------
if ($RunNow) {
    Write-Step '지금 1회 실행 테스트'
    try {
        Start-ScheduledTask -TaskName $TaskName
    } catch {
        Write-Note ('Start-ScheduledTask 실패: ' + $_.Exception.Message)
    }
    Start-Sleep -Seconds 3
    for ($i = 0; $i -lt 90; $i++) {
        try {
            $state = [string](Get-ScheduledTask -TaskName $TaskName).State
            if ($state -ne 'Running') { break }
        } catch { break }
        Start-Sleep -Seconds 2
    }
    try {
        $info = Get-ScheduledTaskInfo -TaskName $TaskName
        Write-Ok ('마지막 실행: ' + $info.LastRunTime + ' · 결과 코드: ' + $info.LastTaskResult)
    } catch { }
    start-sleep -Seconds 1
    if (Test-Path $logFile) {
        Write-Host ''
        Write-Host '--- collector.log 마지막 15줄 ---' -ForegroundColor Gray
        Get-Content -Path $logFile -Tail 15 -Encoding UTF8 | ForEach-Object { Write-Host $_ }
    } else {
        Write-Note ('아직 로그가 없습니다: ' + $logFile)
    }
}

# ---- 5) 요약 ----------------------------------------------------------------
Write-Host ''
Write-Host '============================================================' -ForegroundColor DarkCyan
Write-Host ('  완료! ' + $TaskName + ' → 매일 ' + $Time + ' KST 자동 실행') -ForegroundColor White
Write-Host ('  · 지금 바로 1회 돌려보기:  Start-ScheduledTask -TaskName ''' + $TaskName + '''') -ForegroundColor Gray
Write-Host ('  · 최근 로그 보기:          Get-Content "' + $logFile + '" -Tail 20') -ForegroundColor Gray
Write-Host '  · 결과 확인:               https://github.com/kddo32453245-source/agkun-hub/blob/main/metrics/latest.json' -ForegroundColor Gray
Write-Host '============================================================' -ForegroundColor DarkCyan
