# PC 1 — ① 관제실(라이브·사이트 감시 + 폰 알림) ② Lowpoly 조각 라이브(새 롱폼 자동 추가) 설치
# 사용: irm https://raw.githubusercontent.com/kddo32453245-source/kddo32453245-source.github.io/main/pc-setup/extras/install-pc1-watch-lowpoly.ps1 -UseBasicParsing | iex
# 지금 송출 중인 Lowpoly 라이브는 건드리지 않음 (전환은 따로 한 줄)
$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'
try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch { }
$base = 'https://raw.githubusercontent.com/kddo32453245-source/kddo32453245-source.github.io/main/pc-setup'
$t = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
$py = $null; foreach ($c in @('python', 'py')) { $g = Get-Command $c -ErrorAction SilentlyContinue; if ($g) { $py = $g.Source; break } }
if (-not $py) { Write-Host 'X 파이썬이 없어요.' -ForegroundColor Red; return }

# ---------- ① 관제실 ----------
Write-Host '[1/4] 관제실 설치' -ForegroundColor Yellow
$w = Join-Path $env:USERPROFILE 'AGKUN-Watch'
New-Item -ItemType Directory -Force -Path $w | Out-Null
Invoke-WebRequest -Uri "$base/extras/watchdog.py?t=$t" -UseBasicParsing -TimeoutSec 60 -OutFile (Join-Path $w 'watchdog.py')
$cfgPath = Join-Path $w 'config.json'
if (Test-Path $cfgPath) { $topic = (Get-Content $cfgPath -Raw | ConvertFrom-Json).ntfy_topic }
else {
    $topic = 'agkun-' + (-join ((48..57) + (97..122) | Get-Random -Count 14 | ForEach-Object { [char]$_ }))
    [IO.File]::WriteAllText($cfgPath, ('{"ntfy_topic": "' + $topic + '", "ntfy_server": "https://ntfy.sh"}'), (New-Object System.Text.UTF8Encoding($false)))
}
$a = New-ScheduledTaskAction -Execute $py -Argument ("`"" + (Join-Path $w 'watchdog.py') + "`" --base `"$w`"")
$tr = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 5)
$o = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Minutes 4) -StartWhenAvailable -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName 'AGKUN-Watchdog' -Action $a -Trigger $tr -Settings $o -Force | Out-Null
& $py (Join-Path $w 'watchdog.py') --base $w --test | Out-Null
Write-Host '   OK 5분마다 감시 (라이브 2 · PC 2 생존 신호 · 사주웹 · 자료실 · Gumroad) · 6시간마다 스스로 최신판 갱신' -ForegroundColor Green
try { Unregister-ScheduledTask -TaskName 'AGKUN-Release-Kit' -Confirm:$false -ErrorAction Stop; Write-Host '   OK 안 쓰는 예전 발매 재료 예약(PC 1) 삭제' -ForegroundColor Green } catch { }

# ---------- ② Lowpoly 조각 라이브 ----------
Write-Host '[2/4] Lowpoly 조각 라이브 폴더 준비' -ForegroundColor Yellow
$r = Join-Path $env:USERPROFILE 'Lowpoly-Live-Seg'
foreach ($d in @($r, "$r\incoming", "$r\segments", "$r\state", "$r\logs")) { New-Item -ItemType Directory -Force -Path $d | Out-Null }
foreach ($f in @('live_segments.py', 'start-live-segments.bat')) {
    Invoke-WebRequest -Uri "$base/live-segments/$f`?t=$t" -UseBasicParsing -TimeoutSec 60 -OutFile (Join-Path $r $f)
}
$cfg = @('# Lowpoly-Live-Seg (PC 1) — 공개 미러의 공개 롱폼을 자동으로 받아 조각화', 'profile=lowpoly', "fetch_base=$base", 'min_seconds=120', 'max_seconds=41400') -join "`r`n"
[IO.File]::WriteAllText((Join-Path $r 'segments.cfg'), $cfg + "`r`n", (New-Object System.Text.UTF8Encoding($false)))
$key = Join-Path $r 'stream_key.txt'
if (-not (Test-Path $key)) {
    $old = Join-Path $env:USERPROFILE 'Lowpoly-Live\stream_key.txt'
    if (Test-Path $old) { Copy-Item $old $key; Write-Host '   OK Lowpoly 스트림 키 복사 (기존 폴더에서)' -ForegroundColor Green }
    else { Write-Host '   .. 기존 Lowpoly 키를 못 찾음 — Lowpoly-Live-Seg\stream_key.txt 에 직접 넣어 주세요' -ForegroundColor Yellow }
}
Write-Host '[3/4] 새 롱폼 받아서 조각 만들기 — 매시 자동 (지금 1회 시작)' -ForegroundColor Yellow
$ba = New-ScheduledTaskAction -Execute $py -Argument ("`"$r\live_segments.py`" --base `"$r`" build --profile lowpoly --fetch-base $base --min-seconds 120")
$btr = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(2) -RepetitionInterval (New-TimeSpan -Hours 1)
$bo = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Minutes 50) -StartWhenAvailable -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName 'Lowpoly-Seg-Build' -Action $ba -Trigger $btr -Settings $bo -Force | Out-Null
Start-ScheduledTask -TaskName 'Lowpoly-Seg-Build'
Write-Host '[4/4] 바탕화면 바로가기' -ForegroundColor Yellow
try {
    $ws = New-Object -ComObject WScript.Shell
    $l = $ws.CreateShortcut((Join-Path ([Environment]::GetFolderPath('Desktop')) 'Lowpoly 조각 라이브 시작.lnk'))
    $l.TargetPath = "$r\start-live-segments.bat"; $l.WorkingDirectory = $r; $l.Save()
} catch { }
Write-Host ''
Write-Host '============================================================' -ForegroundColor Cyan
Write-Host ' 폰에 ntfy 앱 설치 → + 눌러 아래 주소 구독하면 알림이 와요' -ForegroundColor White
Write-Host ("   " + $topic) -ForegroundColor Yellow
Write-Host ' (방금 시험 알림 1개를 보냈어요 · 이 주소는 이 PC 에만 저장)' -ForegroundColor Gray
Write-Host '============================================================' -ForegroundColor Cyan
Write-Host 'OK - 관제실 가동 · Lowpoly 조각 준비 시작(첫 조각 10~20분). 기존 Lowpoly 라이브는 그대로 송출 중.' -ForegroundColor Green
