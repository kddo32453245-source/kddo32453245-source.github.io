<#
  주식 후보 알림 — 한 방 실행기 (PC 2) · AG-20261220-STOCK-01
  한 번 실행하면: 준비 확인 → 시세 받기 → 계산 → 화면에 결과 표 → 저장소 올리기 → (처음이면) 매일 예약 등록
  - 어떤 단계도 무한 대기하지 않음: 단계마다 시간 제한, git 로그인 창·입력 대기 차단
  - 주문·증권사 연결 없음. 저장소에 계좌·보유·금액 정보 0.

  사용 (PowerShell 한 줄):
    $env:GIT_TERMINAL_PROMPT='0'; $env:GCM_INTERACTIVE='never'; cd $env:USERPROFILE\agkun-hub; git pull; powershell -NoProfile -ExecutionPolicy Bypass -File .\stock\run-stock-alert.ps1
  옵션: -NoSchedule (예약 등록 안 함) · -NoPush (저장소에 안 올림)
  예약 해제: Get-ScheduledTask 'AGKUN-Stock-Alert-*' | Unregister-ScheduledTask -Confirm:$false
#>
param(
    [string]$Hub = (Join-Path $env:USERPROFILE 'agkun-hub'),
    [switch]$NoSchedule,
    [switch]$NoPush,
    [switch]$Scheduled   # 예약 작업이 부를 때 (예약 재등록 안 함)
)

$ErrorActionPreference = 'Continue'
$env:GIT_TERMINAL_PROMPT = '0'
$env:GCM_INTERACTIVE = 'never'
$env:GIT_MERGE_AUTOEDIT = 'no'
$env:PYTHONIOENCODING = 'utf-8'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch { }
try { [Diagnostics.Process]::GetCurrentProcess().PriorityClass = 'BelowNormal' } catch { }

$stock = Join-Path $Hub 'stock'
$logDir = Join-Path $stock 'logs'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$log = Join-Path $logDir 'run.log'

function L([string]$m, [string]$c = 'Gray') {
    $line = '[' + (Get-Date -Format 'HH:mm:ss') + '] ' + $m
    Write-Host $line -ForegroundColor $c
    Add-Content -Path $log -Value $line -Encoding UTF8
}

# 외부 명령을 시간 제한으로 실행 (멈추면 강제 종료)
function Run([string]$exe, [string[]]$argv, [int]$sec, [string]$label) {
    $o = [IO.Path]::GetTempFileName(); $e = [IO.Path]::GetTempFileName()
    $quoted = $argv | ForEach-Object { if ($_ -match '[\s"]') { '"' + ($_ -replace '"', '\"') + '"' } else { $_ } }
    try {
        $p = Start-Process -FilePath $exe -ArgumentList $quoted -NoNewWindow -PassThru -WorkingDirectory $Hub `
             -RedirectStandardOutput $o -RedirectStandardError $e
    } catch {
        L ("  X $label 실행 불가: " + $_.Exception.Message) 'Red'; return @{ ok = $false; out = '' }
    }
    if (-not $p.WaitForExit($sec * 1000)) {
        try { $p.Kill() } catch { }
        L "  X $label 시간 초과(${sec}초) - 강제 중단" 'Red'
        return @{ ok = $false; out = '' }
    }
    $p.WaitForExit()
    $out = ((Get-Content $o -Raw -Encoding UTF8) + "`n" + (Get-Content $e -Raw -Encoding UTF8))
    Remove-Item $o, $e -ErrorAction SilentlyContinue
    if ($out.Trim()) { $out.Trim() -split "`r?`n" | Where-Object { $_.Trim() } | ForEach-Object { L ("    " + $_) 'DarkGray' } }
    return @{ ok = ($p.ExitCode -eq 0); out = $out }
}

L '=== 주식 후보 알림 실행 시작 ===' 'Cyan'
if (-not (Test-Path (Join-Path $stock 'collect.py'))) { L "X $stock 에 collect.py 가 없습니다. agkun-hub 위치를 확인하세요." 'Red'; exit 1 }

# 1) 파이썬
$py = $null
foreach ($cand in @('python', 'py')) { $c = Get-Command $cand -ErrorAction SilentlyContinue; if ($c) { $py = $c.Source; break } }
if (-not $py) { L 'X 파이썬을 찾을 수 없습니다.' 'Red'; exit 1 }
L "1/5 파이썬 OK ($py)" 'Green'

# 2) 시세 도구 (없으면 설치)
$chk = Run $py @('-c', 'import FinanceDataReader') 60 '시세 도구 확인'
if (-not $chk.ok) {
    L '2/5 시세 도구 설치 중...' 'Yellow'
    $ins = Run $py @('-m', 'pip', 'install', '-q', 'finance-datareader') 300 '시세 도구 설치'
    if (-not $ins.ok) { L 'X 설치 실패 - 위 메시지를 캡처해 주세요.' 'Red'; exit 1 }
}
L '2/5 시세 도구 OK' 'Green'

# 3) 시세 받기
L '3/5 시세 받는 중 (종목당 몇 초)...' 'Yellow'
Run $py @("$stock\collect.py", '--watch', "$stock\watchlist.json", '--data', "$stock\data") 180 '시세 받기' | Out-Null
L '3/5 시세 받기 끝' 'Green'

# 4) 계산
$scan = Run $py @("$stock\signals.py", 'scan', '--data', "$stock\data", '--watch', "$stock\watchlist.json", '--out', "$stock\latest.json") 60 '계산'
if (-not $scan.ok -or -not (Test-Path "$stock\latest.json")) { L 'X 계산 실패 - 위 메시지를 캡처해 주세요.' 'Red'; exit 1 }
L '4/5 계산 OK - 결과:' 'Green'
try {
    $j = Get-Content "$stock\latest.json" -Raw -Encoding UTF8 | ConvertFrom-Json
    $rows = foreach ($x in $j.items) {
        [pscustomobject]@{
            '종목' = $x.name; '상태' = $x.state; '기준일' = $x.date; '종가' = $x.close
            '알림' = (($x.signals | ForEach-Object { $_.label + ' (' + $_.why + ')' }) -join ' / ')
        }
    }
    $rows | Format-Table -AutoSize | Out-String -Width 200 | Write-Host
    L ("    오늘 알림 " + $j.alert_count + "건 · 알림 전용, 주문 없음") 'Cyan'
} catch { L '    (표 표시 실패 - latest.json 은 만들어짐)' 'Yellow' }

# 5) 저장소에 올리기 (실패해도 결과는 PC 에 남음)
if ($NoPush -or -not (Test-Path (Join-Path $Hub '.git'))) { L '5/5 저장소 올리기 건너뜀 (결과는 이 PC 에만 저장)' 'Yellow' }
else {
    $gc = Get-Command git -ErrorAction SilentlyContinue
    if (-not $gc) { L 'X git 없음 - 저장소 올리기 건너뜀' 'Yellow' }
    else {
        $git = $gc.Source
        Run $git @('add', 'stock/latest.json') 30 'git add' | Out-Null
        $diff = Run $git @('diff', '--cached', '--quiet') 30 'git diff'
        if ($diff.ok) { L '5/5 바뀐 내용 없음 (이미 최신)' 'Green' }
        else {
            Run $git @('commit', '-q', '-m', ('stock: 후보 알림 갱신 ' + (Get-Date -Format 'yyyy-MM-dd HH:mm'))) 30 'git commit' | Out-Null
            $pushed = $false
            foreach ($i in 1..2) {
                $pu = Run $git @('push', '-q') 90 'git push'
                if ($pu.ok) { $pushed = $true; break }
                Run $git @('pull', '--rebase', '--autostash', '-q') 90 'git pull' | Out-Null
            }
            if ($pushed) { L '5/5 저장소 올리기 완료' 'Green' }
            else { L 'X 저장소 올리기 실패 (로그인·권한 문제일 수 있음). 결과는 PC 의 stock\latest.json 에 있음 - 이 화면을 캡처해 주세요.' 'Red' }
        }
    }
}

# 6) 매일 예약 (처음 한 번만)
if (-not $NoSchedule -and -not $Scheduled) {
    $have = Get-ScheduledTask -TaskName 'AGKUN-Stock-Alert-*' -ErrorAction SilentlyContinue
    if ($have) { L '예약 이미 있음 (평일 16:40 · 화~토 07:10)' 'Green' }
    else {
        try {
            $me = $MyInvocation.MyCommand.Path
            $plans = @(
                @{ n = '1640'; at = '16:40'; d = @('Monday','Tuesday','Wednesday','Thursday','Friday') },
                @{ n = '0710'; at = '07:10'; d = @('Tuesday','Wednesday','Thursday','Friday','Saturday') }
            )
            foreach ($t in $plans) {
                $a = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$me`" -Scheduled"
                $g = New-ScheduledTaskTrigger -Weekly -DaysOfWeek $t.d -At $t.at
                $o = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Minutes 10) -Priority 7 -StartWhenAvailable
                Register-ScheduledTask -TaskName ('AGKUN-Stock-Alert-' + $t.n) -Action $a -Trigger $g -Settings $o -Force | Out-Null
            }
            L '매일 예약 등록 완료 (평일 16:40 · 화~토 07:10)' 'Green'
        } catch { L ('X 예약 등록 실패: ' + $_.Exception.Message) 'Yellow' }
    }
}

L '=== 끝 ===' 'Cyan'
