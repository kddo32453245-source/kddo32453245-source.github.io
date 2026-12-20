# PC 1 live-segments 원클릭 설치 — %USERPROFILE%\AGKUN-Live-Seg 에만 설치 (기존 라이브는 건드리지 않음)
# 사용: irm https://raw.githubusercontent.com/kddo32453245-source/kddo32453245-source.github.io/main/pc-setup/live-segments/install-pc1-live-segments.ps1 -UseBasicParsing | iex
# 하는 일: 새 폴더 생성 → live_segments.py · start-live-segments.bat 내려받기 → segments.cfg · allow.txt 준비
#          → 기존 PC 1 라이브 폴더의 stream_key.txt · 배경 영상을 '복사만' (원본 · 실행 중인 송출은 무손상)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch { }

$baseUrl = 'https://raw.githubusercontent.com/kddo32453245-source/kddo32453245-source.github.io/main/pc-setup/live-segments'
$root = Join-Path $env:USERPROFILE 'AGKUN-Live-Seg'
$bgName = 'rainy-night-lofi-loop-1080p.mp4'

function Write-Step { param($m) Write-Host ''; Write-Host ('== ' + $m) -ForegroundColor Cyan }
function Write-Ok   { param($m) Write-Host ('   OK  ' + $m) -ForegroundColor Green }
function Write-Note { param($m) Write-Host ('   ..  ' + $m) -ForegroundColor Yellow }

try {
    Write-Host ''
    Write-Host '============================================================' -ForegroundColor DarkCyan
    Write-Host '  AGKUN live-segments 설치 (PC 1 · 새 폴더에만 설치)' -ForegroundColor White
    Write-Host ('  설치 위치: ' + $root) -ForegroundColor Gray
    Write-Host '  기존 AGKUN-Live 라이브 · 송출 · 파일은 그대로 둡니다.' -ForegroundColor Gray
    Write-Host '============================================================' -ForegroundColor DarkCyan

    # ---- 1) 새 폴더 -----------------------------------------------------------
    Write-Step '1/5  새 폴더 만들기'
    foreach ($rel in @('', 'assets', 'incoming', 'segments', 'state', 'logs')) {
        $d = $root
        if ($rel) { $d = Join-Path $root $rel }
        if (-not (Test-Path -LiteralPath $d)) { New-Item -ItemType Directory -Force -Path $d | Out-Null }
    }
    Write-Ok $root

    # ---- 2) 스크립트 2개 내려받기 --------------------------------------------
    Write-Step '2/5  스크립트 내려받기 (live_segments.py · start-live-segments.bat)'
    $stamp = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
    foreach ($f in @('live_segments.py', 'start-live-segments.bat')) {
        $url = $baseUrl + '/' + $f + '?t=' + $stamp
        Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 30 -OutFile (Join-Path $root $f)
        Write-Ok $f
    }

    # ---- 3) segments.cfg (없으면 생성 · 있으면 보존) --------------------------
    Write-Step '3/5  segments.cfg'
    $cfg = Join-Path $root 'segments.cfg'
    if (Test-Path -LiteralPath $cfg) {
        Write-Ok 'segments.cfg 이미 있음 — 그대로 유지'
    } else {
        $cfgText = "# AGKUN-Live-Seg settings (PC 1)`r`nprofile=agkun`r`nbg=assets\$bgName`r`nmax_seconds=41400`r`n"
        [IO.File]::WriteAllText($cfg, $cfgText, (New-Object System.Text.UTF8Encoding($false)))
        Write-Ok 'segments.cfg 새로 만듦 (profile=agkun · max_seconds=41400)'
    }

    # ---- 4) 기존 라이브 폴더에서 키 · 배경 영상 복사 (복사만) ----------------
    Write-Step '4/5  기존 라이브 폴더에서 stream_key.txt · 배경 영상 복사 (원본 무손상)'
    $candList = New-Object System.Collections.ArrayList
    [void]$candList.Add((Join-Path $env:USERPROFILE 'AGKUN-Live'))
    [void]$candList.Add('C:\Users\Win\AGKUN-Live')
    [void]$candList.Add((Join-Path $env:USERPROFILE 'agkun-live'))
    try {
        Get-ChildItem -Path 'C:\Users' -Directory -ErrorAction SilentlyContinue | ForEach-Object {
            [void]$candList.Add((Join-Path $_.FullName 'AGKUN-Live'))
            [void]$candList.Add((Join-Path $_.FullName 'agkun-live'))
        }
    } catch { }
    $cands = @()
    foreach ($c in $candList) {
        if (-not $c) { continue }
        if ($cands -contains $c) { continue }
        if ((Test-Path -LiteralPath $c) -or (Test-Path -LiteralPath (Join-Path $c 'stream_key.txt')) -or (Test-Path -LiteralPath (Join-Path $c ('assets\' + $bgName)))) { $cands += $c }
    }
    if ($cands.Count -gt 0) { Write-Ok ('찾은 기존 폴더: ' + ($cands -join ' ; ')) }
    else { Write-Note '기존 라이브 폴더를 찾지 못했습니다 — 아래 복사 안내를 따라 주세요.' }

    $keyDest = Join-Path $root 'stream_key.txt'
    if (Test-Path -LiteralPath $keyDest) {
        Write-Ok 'stream_key.txt 이미 있음 — 유지'
    } else {
        $keySrc = $null
        foreach ($c in $cands) {
            $p = Join-Path $c 'stream_key.txt'
            if ((Test-Path -LiteralPath $p) -and ((Get-Item -LiteralPath $p).Length -gt 0)) { $keySrc = $p; break }
        }
        if ($keySrc) {
            Copy-Item -LiteralPath $keySrc -Destination $keyDest -Force
            Write-Ok 'stream_key.txt 복사됨 (원본 유지 · 키 내용은 출력하지 않음)'
        } else {
            Write-Note 'stream_key.txt 를 찾지 못했습니다. 기존 AGKUN-Live 폴더의 stream_key.txt 를 이 폴더에 직접 복사해 주세요.'
        }
    }

    $bgDest = Join-Path $root ('assets\' + $bgName)
    if (Test-Path -LiteralPath $bgDest) {
        Write-Ok ($bgName + ' 이미 있음 — 유지')
    } else {
        $bgSrc = $null
        foreach ($c in $cands) {
            foreach ($p in @((Join-Path $c ('assets\' + $bgName)), (Join-Path $c $bgName))) {
                if ((Test-Path -LiteralPath $p) -and ((Get-Item -LiteralPath $p).Length -gt 1048576)) { $bgSrc = $p; break }
            }
            if ($bgSrc) { break }
        }
        if ($bgSrc) {
            Copy-Item -LiteralPath $bgSrc -Destination $bgDest -Force
            Write-Ok ('배경 영상 복사됨: ' + $bgSrc)
        } else {
            # 기존 폴더에 없을 때만 공개 미러(pc1-live/assets)에서 같은 파일을 내려받음 — 기존 폴더는 건드리지 않음
            $bgUrl = 'https://raw.githubusercontent.com/kddo32453245-source/kddo32453245-source.github.io/main/pc-setup/pc1-live/assets/' + $bgName
            try {
                $bgPart = $bgDest + '.part'
                Invoke-WebRequest -Uri ($bgUrl + '?t=' + $stamp) -UseBasicParsing -TimeoutSec 180 -OutFile $bgPart
                Move-Item -LiteralPath $bgPart -Destination $bgDest -Force
                Write-Ok '배경 영상을 기존 폴더에서 못 찾아 공개 미러에서 내려받음 (같은 파일)'
            } catch {
                Write-Note ('배경 영상을 준비하지 못했습니다: ' + $_.Exception.Message)
            }
        }
    }

    # ---- 5) allow.txt (없을 때만 빈 템플릿 · 기존 파일 절대 덮어쓰지 않음) ---
    Write-Step '5/5  allow.txt (송출 허용 목록)'
    $allow = Join-Path $root 'allow.txt'
    if (Test-Path -LiteralPath $allow) {
        Write-Ok 'allow.txt 이미 있음 — 건드리지 않음'
    } else {
        $allowLines = @(
            '# AGKUN-Live-Seg 송출 허용 목록 (한 줄에 곡 이름 하나 · 확장자 제외)',
            '# incoming\ 폴더에 넣은 파일 이름과 글자 하나까지 같아야 조각으로 만들어져 송출됩니다.',
            '# 여기에 없는 파일은 폴더에 있어도 송출되지 않습니다. 미발매 곡은 발매·Content ID 확인 뒤에 추가하세요.'
        )
        $allowText = ($allowLines -join "`r`n") + "`r`n"
        [IO.File]::WriteAllText($allow, $allowText, (New-Object System.Text.UTF8Encoding($false)))
        Write-Ok 'allow.txt 빈 템플릿 생성 (기존 목록 없었음)'
    }

    # ---- 도구 확인 (안내만 · 설치하지 않음) ----------------------------------
    $pyOk = $false
    foreach ($c in @('python', 'py')) { if (Get-Command $c -ErrorAction SilentlyContinue) { $pyOk = $true; break } }
    $ffOk = $false
    if (Get-Command ffmpeg -ErrorAction SilentlyContinue) { $ffOk = $true }
    if (-not $pyOk) { Write-Note 'Python 을 PATH 에서 찾지 못했습니다 — ffmpeg · python 이 PATH 에 있어야 build 가 됩니다.' }
    if (-not $ffOk) { Write-Note 'ffmpeg 을 PATH 에서 찾지 못했습니다 — 기존 라이브가 쓰는 ffmpeg 의 PATH 를 확인해 주세요.' }

    Write-Host ''
    Write-Host 'OK - AGKUN-Live-Seg 설치 완료' -ForegroundColor Green
    Write-Host ('  [다음 1] ' + (Join-Path $root 'incoming') + ' 에 발매곡 음원을 넣고 allow.txt 에 곡 이름을 한 줄씩 적은 뒤:  cd "' + $root + '"; python live_segments.py --base . build --profile agkun --bg "assets\' + $bgName + '"  →  python live_segments.py --base . status 로 조각 수·한 바퀴 길이 확인') -ForegroundColor Cyan
    Write-Host '  [다음 2] 비공개 테스트 스트림으로 30분 확인(이음매 · VOD · 게임 렉) 후 기존 라이브를 정지하고 이 폴더의 start-live-segments.bat 실행 — 기존 폴더와 start-24h-stream.bat 은 그대로 남아 있어 되돌리기 쉬워요.' -ForegroundColor Cyan
}
catch {
    Write-Host ''
    Write-Host ('X 설치 실패: ' + $_.Exception.Message) -ForegroundColor Red
    Write-Host '  인터넷 연결을 확인하고 같은 한 줄을 다시 붙여넣어 주세요. (기존 라이브와 파일은 아무것도 바뀌지 않았습니다)' -ForegroundColor Yellow
}
