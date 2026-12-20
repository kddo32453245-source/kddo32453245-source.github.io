# PC 2 — Lowpoly 라이브 정지(→ PC 1로 이전) + AGKUN 조각 라이브 준비 (AG-20261220-PC-02 §9, 대표 결정 12/20 17:08)
# 사용: irm https://raw.githubusercontent.com/kddo32453245-source/kddo32453245-source.github.io/main/pc-setup/live-segments/install-pc2-agkun-live.ps1 -UseBasicParsing | iex
# - AGKUN 음원은 GitHub masters 브랜치(incoming/)에서 자동으로 가져옴 (PC 2 의 agkun-masters 폴더)
# - 송출은 자동으로 시작하지 않음: 비공개 테스트 뒤 바탕화면 'AGKUN 조각 라이브 시작' 더블클릭
$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'
try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch { }
$base = 'https://raw.githubusercontent.com/kddo32453245-source/kddo32453245-source.github.io/main/pc-setup'
$root = Join-Path $env:USERPROFILE 'AGKUN-Live-Seg'
$masters = Join-Path $env:USERPROFILE 'agkun-masters'

Write-Host '[1/5] PC 2 Lowpoly 라이브 정지 (PC 1 로 옮김)' -ForegroundColor Yellow
$stop = Join-Path $env:USERPROFILE 'Lowpoly-Live\stop-lowpoly-live.bat'
if (Test-Path $stop) { & cmd /c "`"$stop`"" | Out-Null; Write-Host '   OK 정지' -ForegroundColor Green } else { Write-Host '   (Lowpoly-Live 없음 - 건너뜀)' }
try { Disable-ScheduledTask -TaskName 'Lowpoly-Live-ConfigSync' -ErrorAction Stop | Out-Null; Write-Host '   OK Lowpoly 3분 동기화 끔' -ForegroundColor Green } catch { Write-Host '   (Lowpoly 동기화 예약 없음)' }

Write-Host '[2/5] AGKUN 조각 라이브 폴더 준비' -ForegroundColor Yellow
foreach ($d in @($root, "$root\assets", "$root\segments", "$root\state", "$root\logs", "$root\incoming")) { New-Item -ItemType Directory -Force -Path $d | Out-Null }
$t = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
foreach ($f in @('live_segments.py', 'start-live-segments.bat')) {
    Invoke-WebRequest -Uri "$base/live-segments/$f`?t=$t" -UseBasicParsing -TimeoutSec 60 -OutFile (Join-Path $root $f)
}
$bg = Join-Path $root 'assets\rainy-night-lofi-loop-1080p.mp4'
if (-not (Test-Path $bg)) {
    Invoke-WebRequest -Uri "$base/pc1-live/assets/rainy-night-lofi-loop-1080p.mp4?t=$t" -UseBasicParsing -TimeoutSec 300 -OutFile ($bg + '.part')
    Move-Item ($bg + '.part') $bg -Force
}
Write-Host '   OK 스크립트·배경 영상' -ForegroundColor Green

Write-Host '[3/5] 설정 (음원 = masters 브랜치)' -ForegroundColor Yellow
$cfg = @(
    '# AGKUN-Live-Seg (PC 2) — masters 브랜치에 올린 음원을 자동으로 조각화',
    'profile=agkun',
    'bg=assets\rainy-night-lofi-loop-1080p.mp4',
    "watch=$masters\incoming",
    "allow_src=$masters\allow.txt",
    'max_seconds=41400'
) -join "`r`n"
[IO.File]::WriteAllText((Join-Path $root 'segments.cfg'), $cfg + "`r`n", (New-Object System.Text.UTF8Encoding($false)))
if (-not (Test-Path (Join-Path $masters 'incoming'))) {
    Write-Host '   .. masters 폴더가 아직 없음 — 발매 재료 예약(30분마다)이 처음 돌 때 자동으로 생김' -ForegroundColor Yellow
} else { Write-Host '   OK masters 폴더 연결' -ForegroundColor Green }

Write-Host '[4/5] AGKUN 스트림 키' -ForegroundColor Yellow
$keyFile = Join-Path $root 'stream_key.txt'
if (Test-Path $keyFile) { Write-Host '   OK 이미 있음' -ForegroundColor Green }
else {
    Write-Host '   YouTube Studio(@Agkun_Kim) > 라이브 > 스트림 키 를 붙여넣고 Enter (지금 비우면 나중에 stream_key.txt 에 직접)' -ForegroundColor Gray
    Write-Host '   ※ 비공개 테스트를 먼저 할 거면 테스트용 키를 넣으세요. Lowpoly 키 넣지 마세요.' -ForegroundColor Gray
    $k = Read-Host '   stream_key'
    if ($k -and $k.Trim()) { [IO.File]::WriteAllText($keyFile, $k.Trim(), (New-Object System.Text.UTF8Encoding($false))); Write-Host '   OK 저장(이 PC 에만)' -ForegroundColor Green }
}

Write-Host '[5/5] 바탕화면 바로가기 + 첫 조각 만들기 시작' -ForegroundColor Yellow
try {
    $ws = New-Object -ComObject WScript.Shell
    $lnk = $ws.CreateShortcut((Join-Path ([Environment]::GetFolderPath('Desktop')) 'AGKUN 조각 라이브 시작.lnk'))
    $lnk.TargetPath = Join-Path $root 'start-live-segments.bat'; $lnk.WorkingDirectory = $root; $lnk.Save()
    Write-Host '   OK 바로가기' -ForegroundColor Green
} catch { Write-Host '   (바로가기 실패 - 폴더에서 start-live-segments.bat 직접 실행)' }
$py = $null; foreach ($c in @('python', 'py')) { $g = Get-Command $c -ErrorAction SilentlyContinue; if ($g) { $py = $g.Source; break } }
if ($py -and (Test-Path "$masters\incoming")) {
    Start-Process -FilePath $py -ArgumentList @("`"$root\live_segments.py`"", '--base', "`"$root`"", 'build', '--profile', 'agkun', '--bg', "`"$bg`"", '--watch', "`"$masters\incoming`"", '--allow-src', "`"$masters\allow.txt`"") -WindowStyle Hidden
    Write-Host '   OK masters 음원 조각 만들기 백그라운드 시작' -ForegroundColor Green
}
Write-Host ''
Write-Host 'OK - PC 2 준비 끝. 다음: (1) PC 1 에 Lowpoly 라이브 설치·시작 (2) masters 브랜치에 AGKUN 음원 업로드 (3) 비공개 테스트 뒤 바탕화면 AGKUN 조각 라이브 시작' -ForegroundColor Green
