<#
  AGKUN METRICS - PC 2 밤사이 지표 수집 1회 실행기 (2026-12-18)

  예약 작업 'AGKUN-Metrics-Collector'(매일 23:30)가 호출한다.
    1) git pull --rebase --autostash  (최신 agkun-hub 로 맞춤)
    2) python collect-metrics.py --repo-root <저장소>  (공개 페이지만 수집)
    3) git add -- metrics/ → commit → push (실패 시 rebase 후 최대 3회 재시도)

  git 은 전부 숨김 프로세스 + 하드 타임아웃으로 실행하고,
  자격증명 입력·GUI 대기(GIT_TERMINAL_PROMPT=0 · GCM_INTERACTIVE=never)를 막는다.
  로그: pc-setup\pc2-metrics\logs\collector.log  (.gitignore 로 제외됨)

  사용
    powershell -NoProfile -ExecutionPolicy Bypass -File run-metrics-collector.ps1
    powershell -NoProfile -ExecutionPolicy Bypass -File run-metrics-collector.ps1 -SkipPush
#>
[CmdletBinding()]
param(
    [string]$RepoPath = (Join-Path $env:USERPROFILE 'agkun-hub'),
    [string]$Remote = 'origin',
    [string]$Branch = 'main',
    [switch]$SkipPush
)

$ErrorActionPreference = 'Continue'
$script:RepoPath = $RepoPath
$script:LogFile = Join-Path $RepoPath 'pc-setup\pc2-metrics\logs\collector.log'
$script:Utf8NoBom = New-Object System.Text.UTF8Encoding($false)
$script:GitExe = ''
try { $g = Get-Command git.exe -ErrorAction SilentlyContinue | Select-Object -First 1; if ($g) { $script:GitExe = $g.Source } } catch { }

# 숨김(비대화형) 실행에서 git 이 자격증명 입력·GUI 대기로 영구 정지하지 않게
$env:GIT_TERMINAL_PROMPT = '0'
$env:GCM_INTERACTIVE = 'never'
$env:GIT_MERGE_AUTOEDIT = 'no'
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'

function Write-Log([string]$m) {
    $line = '[' + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + '] ' + $m
    for ($i = 0; $i -lt 3; $i++) {
        try { Add-Content -Path $script:LogFile -Value $line -Encoding UTF8; return } catch { Start-Sleep -Milliseconds 150 }
    }
}

function Format-OneLine {
    param([string]$s, [int]$max = 300)
    if ($null -eq $s) { return '' }
    $t = ($s -replace '\s+', ' ').Trim()
    if ($t.Length -gt $max) { $t = $t.Substring(0, $max) + '...' }
    return $t
}

function Get-TextFile {
    param([string]$file, [int]$max = 3000)
    if (-not (Test-Path $file)) { return '' }
    try {
        $t = Get-Content -Raw -Path $file -Encoding UTF8 -ErrorAction Stop
        if ($null -eq $t) { return '' }
        # ★ PS 5.1 버그 회피: Get-Content 가 문자열에 붙이는 ETS 속성(PSPath·PSDrive…)을 ToString() 으로 떼어낸다.
        $s = $t.ToString()
        if ($s.Length -gt $max) { return $s.Substring($s.Length - $max) }
        return $s
    } catch { return '' }
}

function ConvertTo-ArgString {
    param([string[]]$Items)
    $parts = @()
    foreach ($x in @($Items)) {
        if ($null -eq $x) { continue }
        $s = [string]$x
        if ($s.Length -eq 0) { $parts += '""'; continue }
        if ($s -match '[\s"]') { $parts += ('"' + ($s -replace '"', '\"') + '"') } else { $parts += $s }
    }
    return ($parts -join ' ')
}

function Invoke-Git {
    # git 을 숨김 프로세스로 실행하고 하드 타임아웃으로 끊는다.
    param([string[]]$GitArgs, [int]$TimeoutSec = 120)
    if (-not $script:GitExe) { return @{ ExitCode = -127; TimedOut = $false; Output = 'git.exe not found' } }
    $stamp = [guid]::NewGuid().ToString('N')
    $tmpOut = Join-Path $env:TEMP ('agkun_metrics_git_' + $stamp + '.out')
    $tmpErr = Join-Path $env:TEMP ('agkun_metrics_git_' + $stamp + '.err')
    $argStr = ConvertTo-ArgString $GitArgs
    $p = $null
    try {
        $p = Start-Process -FilePath $script:GitExe -ArgumentList $argStr -WorkingDirectory $script:RepoPath -RedirectStandardOutput $tmpOut -RedirectStandardError $tmpErr -PassThru -WindowStyle Hidden
        try { $null = $p.Handle } catch { }
    } catch {
        return @{ ExitCode = -1; TimedOut = $false; Output = ('git 실행 실패: ' + $_.Exception.Message) }
    }
    $done = $false
    try { $done = $p.WaitForExit($TimeoutSec * 1000) } catch { $done = $false }
    if (-not $done) {
        try { & taskkill.exe /PID $p.Id /T /F | Out-Null } catch { }
        try { $p.Kill() } catch { }
    } else {
        try { $p.WaitForExit() } catch { }
    }
    $text = ''
    try { if (Test-Path $tmpOut) { $o = Get-Content -Raw -Path $tmpOut -Encoding UTF8 -ErrorAction SilentlyContinue; if ($o) { $text += $o.ToString() } } } catch { }
    try { if (Test-Path $tmpErr) { $e = Get-Content -Raw -Path $tmpErr -Encoding UTF8 -ErrorAction SilentlyContinue; if ($e) { $text += "`n" + $e.ToString() } } } catch { }
    $code = 0
    if ($done) { try { $code = [int]$p.ExitCode } catch { $code = 0 } } else { $code = -999 }
    try { Remove-Item -Path $tmpOut -Force -ErrorAction SilentlyContinue } catch { }
    try { Remove-Item -Path $tmpErr -Force -ErrorAction SilentlyContinue } catch { }
    return @{ ExitCode = $code; TimedOut = (-not $done); Output = $text.Trim() }
}

function Find-Python {
    $cands = @()
    if ($env:LOCALAPPDATA) {
        $cands += (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe')
        $cands += (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python311\python.exe')
    }
    if ($env:ProgramFiles) {
        $cands += (Join-Path $env:ProgramFiles 'Python312\python.exe')
        $cands += (Join-Path $env:ProgramFiles 'Python311\python.exe')
    }
    foreach ($p in $cands) { if ($p -and (Test-Path $p)) { return $p } }
    $c = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($c) { return $c.Source }
    $root = Join-Path $env:LOCALAPPDATA 'Programs\Python'
    if (Test-Path $root) {
        $hit = Get-ChildItem -Path $root -Filter python.exe -Recurse -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($hit) { return $hit.FullName }
    }
    return $null
}

function Invoke-Process {
    param([string]$Exe, [string]$ArgString, [string]$WorkDir, [string]$OutFile, [string]$ErrFile, [int]$TimeoutSec = 300)
    $p = Start-Process -FilePath $Exe -ArgumentList $ArgString -WorkingDirectory $WorkDir -RedirectStandardOutput $OutFile -RedirectStandardError $ErrFile -PassThru -WindowStyle Hidden
    try { $null = $p.Handle } catch { }   # PS 5.1 -PassThru ExitCode 버그 회피
    $done = $false
    try { $done = $p.WaitForExit($TimeoutSec * 1000) } catch { $done = $false }
    if (-not $done) {
        try { & taskkill.exe /PID $p.Id /T /F | Out-Null } catch { }
        try { $p.Kill() } catch { }
        return @{ ExitCode = -999; TimedOut = $true }
    }
    try { $p.WaitForExit() } catch { }
    $code = 0
    try { $code = [int]$p.ExitCode } catch { $code = 0 }
    return @{ ExitCode = $code; TimedOut = $false }
}

function Invoke-CollectorRun {
    $started = Get-Date
    Write-Log ('=== 수집 시작 (' + $started.ToString('yyyy-MM-dd HH:mm:ss') + ') ===')

    if (-not (Test-Path (Join-Path $script:RepoPath '.git'))) { Write-Log ('저장소 없음: ' + $script:RepoPath); return 1 }
    if (-not $script:GitExe) { Write-Log 'git.exe not found'; return 1 }

    # 1) 최신화 (실패해도 수집은 시도, push 단계에서 다시 pull 재시도)
    $pl = Invoke-Git -GitArgs @('pull', '--rebase', '--autostash', $Remote, $Branch) -TimeoutSec 300
    if ($pl.TimedOut) {
        Write-Log 'git pull 타임아웃(300s) - 이번 회차 중단'
        $null = Invoke-Git -GitArgs @('rebase', '--abort') -TimeoutSec 30
        return 1
    }
    if ($pl.ExitCode -ne 0) {
        Write-Log ('git pull 실패: ' + (Format-OneLine $pl.Output 200))
        $null = Invoke-Git -GitArgs @('rebase', '--abort') -TimeoutSec 30
    }

    # 2) 파이썬 수집 (공개 페이지만)
    $py = Find-Python
    if (-not $py) { Write-Log 'python.exe not found'; return 1 }
    $scriptFile = Join-Path $script:RepoPath 'pc-setup\pc2-metrics\collect-metrics.py'
    if (-not (Test-Path $scriptFile)) { Write-Log ('수집 스크립트 없음: ' + $scriptFile); return 1 }

    $stamp = [guid]::NewGuid().ToString('N')
    $outFile = Join-Path $env:TEMP ('agkun_metrics_' + $stamp + '.out')
    $errFile = Join-Path $env:TEMP ('agkun_metrics_' + $stamp + '.err')
    $argString = '"' + $scriptFile + '" --repo-root "' + $script:RepoPath + '"'
    Write-Log ('collect: ' + $py + ' ' + $argString)
    $t0 = Get-Date
    $r = Invoke-Process -Exe $py -ArgString $argString -WorkDir $script:RepoPath -OutFile $outFile -ErrFile $errFile -TimeoutSec 300
    $elapsed = [math]::Round(((Get-Date) - $t0).TotalSeconds, 1)
    $outText = Get-TextFile $outFile 4000
    $errText = Get-TextFile $errFile 2000
    try { Remove-Item -Path $outFile -Force -ErrorAction SilentlyContinue } catch { }
    try { Remove-Item -Path $errFile -Force -ErrorAction SilentlyContinue } catch { }
    Write-Log ('collect 종료: exit=' + $r.ExitCode + ' timeout=' + [string]$r.TimedOut + ' elapsed=' + $elapsed + 's')
    if ($outText) { foreach ($line in ($outText -split "`r?`n")) { if ($line.Trim()) { Write-Log ('  ' + (Format-OneLine $line 300)) } } }
    if ($errText) { Write-Log ('  stderr: ' + (Format-OneLine $errText 300)) }
    if ($r.TimedOut -or $r.ExitCode -ne 0) { Write-Log '수집 실패 - 커밋하지 않음'; return 1 }

    # 3) 이번 실행에서 최신 파일이 실제로 갱신됐는지 확인
    $latest = Join-Path $script:RepoPath 'metrics\latest.json'
    if (-not (Test-Path $latest)) { Write-Log 'metrics\latest.json 없음 - 커밋하지 않음'; return 1 }
    try {
        $fi = Get-Item $latest
        if ($fi.LastWriteTime -lt $started.AddSeconds(-5)) { Write-Log 'metrics\latest.json 이 이번 실행에서 갱신되지 않음 - 커밋하지 않음'; return 1 }
    } catch { }

    # 4) metrics/ 만 스테이징 → 커밋
    $add = Invoke-Git -GitArgs @('add', '--', 'metrics') -TimeoutSec 60
    if ($add.TimedOut -or $add.ExitCode -ne 0) {
        Write-Log ('git add 실패: ' + (Format-OneLine $add.Output 200))
        return 1
    }
    $diff = Invoke-Git -GitArgs @('diff', '--cached', '--quiet', '--', 'metrics') -TimeoutSec 30
    if ((-not $diff.TimedOut) -and $diff.ExitCode -eq 0) { Write-Log 'metrics 변경 없음 - 커밋 생략'; return 0 }

    $msg = 'metrics: ' + (Get-Date -Format 'yyyy-MM-dd') + ' nightly snapshot (PC2 auto)'
    $c = Invoke-Git -GitArgs @('commit', '-m', $msg, '--', 'metrics') -TimeoutSec 60
    if ($c.TimedOut) { Write-Log 'git commit 타임아웃(60s)'; return 1 }
    if ($c.ExitCode -ne 0) { Write-Log ('git commit 실패: ' + (Format-OneLine $c.Output 250)); return 1 }
    Write-Log ('commit 완료: ' + $msg)

    if ($SkipPush) { Write-Log '-SkipPush: 푸시 생략'; return 0 }

    # 5) push — 거절되면 pull --rebase --autostash 후 최대 3회 재시도
    for ($i = 1; $i -le 3; $i++) {
        $pu = Invoke-Git -GitArgs @('push', $Remote, ('HEAD:' + $Branch)) -TimeoutSec 120
        if ((-not $pu.TimedOut) -and $pu.ExitCode -eq 0) { Write-Log 'git push 완료'; return 0 }
        if ($pu.TimedOut) { Write-Log ('git push 타임아웃(120s) 재시도 ' + $i) }
        else { Write-Log ('git push 실패 재시도 ' + $i + ': ' + (Format-OneLine $pu.Output 200)) }
        Start-Sleep -Seconds 5
        $pl2 = Invoke-Git -GitArgs @('pull', '--rebase', '--autostash', $Remote, $Branch) -TimeoutSec 300
        if ($pl2.TimedOut) { Write-Log 'git pull 타임아웃(300s) - 다음 회차에 다시 시도'; return 1 }
        if ($pl2.ExitCode -ne 0) {
            Write-Log ('git pull 실패: ' + (Format-OneLine $pl2.Output 250))
            $null = Invoke-Git -GitArgs @('rebase', '--abort') -TimeoutSec 30
            return 1
        }
    }
    Write-Log 'git push 실패 - 다음 회차에 다시 시도'
    return 1
}

# ---- 진입 -------------------------------------------------------------------
$logDir = Split-Path -Parent $script:LogFile
try {
    if (-not (Test-Path $logDir)) { New-Item -ItemType Directory -Force -Path $logDir | Out-Null }
    if ((Test-Path $script:LogFile) -and ((Get-Item $script:LogFile).Length -gt 1048576)) {
        Move-Item -Path $script:LogFile -Destination ($script:LogFile + '.old') -Force -ErrorAction SilentlyContinue
    }
} catch { }

$exitCode = 1
try { $exitCode = Invoke-CollectorRun } catch { Write-Log ('치명 오류: ' + $_.Exception.Message); $exitCode = 1 }

# ---- 생존 신호 기록 (AG-20261222-OPS-AUDIT) ---------------------------------
# 이 작업은 하루 1회라 heartbeat 에 없으면 멈춰도 아무도 모른다. 수집 결과를 'metrics' 로 남긴다.
#  - 실패(exit≠0) 또는 유튜브 소스 실패 → fail (관제실 ntfy 알림 대상)
#  - 그 외 소스만 실패 → ok + msg 에 실패 소스 기록
#  - every-min 900: 마지막 성공 후 30시간 넘게 갱신 없으면 late (하룻밤 누락 감지)
try {
    $hbPy = Find-Python
    $hbScript = Join-Path $script:RepoPath 'pc-setup\extras\heartbeat.py'
    if ($hbPy -and (Test-Path $hbScript)) {
        $hbOk = ($exitCode -eq 0)
        $hbMsg = ''
        $lj = Join-Path $script:RepoPath 'metrics\latest.json'
        if ($hbOk -and (Test-Path $lj)) {
            $j = (Get-Content -Raw -Path $lj -Encoding UTF8).ToString() | ConvertFrom-Json
            $failed = @($j.summary.failed | Where-Object { $_ })
            if ($failed.Count -gt 0) {
                $hbMsg = 'failed: ' + ($failed -join ',')
                if (@($failed | Where-Object { $_ -like 'youtube:*' }).Count -gt 0) { $hbOk = $false }
            }
        } elseif (-not $hbOk) {
            $hbMsg = 'exit=' + $exitCode + ' (logs\collector.log)'
        }
        $res = 'fail'
        if ($hbOk) { $res = 'ok' }
        $hbArgs = '"' + $hbScript + '" --repo-root "' + $script:RepoPath + '" set metrics ' + $res + ' --every-min 900 --msg "' + ($hbMsg -replace '"', '') + '"'
        $hbStamp = [guid]::NewGuid().ToString('N')
        $hbOut = Join-Path $env:TEMP ('agkun_metrics_hb_' + $hbStamp + '.out')
        $hbErr = Join-Path $env:TEMP ('agkun_metrics_hb_' + $hbStamp + '.err')
        $null = Invoke-Process -Exe $hbPy -ArgString $hbArgs -WorkDir $script:RepoPath -OutFile $hbOut -ErrFile $hbErr -TimeoutSec 30
        try { Remove-Item -Path $hbOut, $hbErr -Force -ErrorAction SilentlyContinue } catch { }
        Write-Log ('heartbeat: metrics ' + $res + $(if ($hbMsg) { ' · ' + $hbMsg } else { '' }))
    }
} catch { Write-Log ('heartbeat 기록 실패(수집 결과에는 영향 없음): ' + $_.Exception.Message) }

exit $exitCode
