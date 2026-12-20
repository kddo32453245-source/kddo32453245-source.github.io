<#
  AGKUN 24시간 라이브 설정 동기화 (PC 1)

  - 3분마다 pc-setup/pc1-live/playlist.txt 를 확인해서 바뀌면 반영합니다.
  - 새 영상/오디오는 같은 주소에서 내려받고, 값이 바뀌었으면 방송 중인 FFmpeg 만 잠깐 끊습니다.
    start-24h-stream.bat 이 3초 뒤 새 설정으로 다시 연결하므로 방송은 자동으로 이어집니다.

  사용
    powershell -NoProfile -ExecutionPolicy Bypass -File sync-live-config.ps1 -Once   (예약 작업: 3분마다 1회)
    powershell -NoProfile -ExecutionPolicy Bypass -File sync-live-config.ps1 -Loop   (직접 실행: 3분 간격 반복)
#>
param(
    [string]$BaseUrl = 'https://kddo32453245-source.github.io/pc-setup/pc1-live',
    [string]$InstallDir = (Join-Path $env:USERPROFILE 'AGKUN-Live'),
    [int]$IntervalSeconds = 180,
    [switch]$Once
)

$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'
try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch { }

$logDir = Join-Path $InstallDir 'logs'
$stateDir = Join-Path $InstallDir 'state'
foreach ($d in @($logDir, $stateDir)) { if (-not (Test-Path $d)) { New-Item -ItemType Directory -Force -Path $d | Out-Null } }
$logFile = Join-Path $logDir 'sync.log'
$stateFile = Join-Path $stateDir 'live-config-state.json'
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)

function Write-Log([string]$m) {
    $line = '[' + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + '] ' + $m
    try { Add-Content -Path $logFile -Value $line -Encoding UTF8 } catch { }
}

function Get-PlaylistDict([string]$text) {
    $d = @{}
    foreach ($raw in ($text -split "`r?`n")) {
        $line = $raw.Trim()
        if ($line.Length -eq 0) { continue }
        if ($line.StartsWith('#')) { continue }
        $i = $line.IndexOf('=')
        if ($i -lt 1) { continue }
        $k = $line.Substring(0, $i).Trim().ToLower()
        $v = $line.Substring($i + 1).Trim()
        $d[$k] = $v
    }
    return $d
}

function Invoke-SyncPass {
    $stamp = [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()
    $url = $BaseUrl.TrimEnd('/') + '/playlist.txt?t=' + $stamp
    try {
        $resp = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 30
    } catch {
        Write-Log ('원격 playlist.txt 를 읽지 못했습니다: ' + $_.Exception.Message)
        return
    }
    $text = [string]$resp.Content
    if (-not $text -or $text.Trim().Length -eq 0) { Write-Log '원격 playlist.txt 가 비어 있습니다.'; return }

    $sha = [Security.Cryptography.SHA256]::Create()
    $hash = [BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($text))).Replace('-', '')

    $state = $null
    if (Test-Path $stateFile) { try { $state = Get-Content -Raw -Path $stateFile -Encoding UTF8 | ConvertFrom-Json } catch { $state = $null } }
    if ($state -and $state.hash -eq $hash) { return }

    $new = Get-PlaylistDict $text
    $old = @{}
    if ($state -and $state.values) {
        foreach ($p in $state.values.PSObject.Properties) { $old[$p.Name] = [string]$p.Value }
    }

    # 1) 새 자산 내려받기 (video / audio 가 상대경로인 경우)
    foreach ($key in @('video', 'audio')) {
        $rel = $new[$key]
        if (-not $rel) { continue }
        if ($rel -match '^https?://') { continue }
        $dest = Join-Path $InstallDir ($rel -replace '/', '\')
        $dir = Split-Path -Parent $dest
        if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
        $assetUrl = $BaseUrl.TrimEnd('/') + '/' + $rel.TrimStart('/')

        $need = $false
        $remoteLen = -1
        try {
            $head = Invoke-WebRequest -Uri ($assetUrl + '?t=' + $stamp) -Method Head -UseBasicParsing -TimeoutSec 30
            if ($head.Headers['Content-Length']) { $remoteLen = [int64]$head.Headers['Content-Length'] }
        } catch { }
        if (-not (Test-Path $dest)) { $need = $true }
        elseif ($remoteLen -ge 0 -and ((Get-Item $dest).Length -ne $remoteLen)) { $need = $true }
        elseif ($remoteLen -lt 0 -and $old[$key] -ne $rel) { $need = $true }

        if ($need) {
            Write-Log ('자산 내려받기 시작: ' + $rel)
            try {
                Invoke-WebRequest -Uri ($assetUrl + '?t=' + $stamp) -OutFile ($dest + '.part') -UseBasicParsing -TimeoutSec 1800
                Move-Item -Path ($dest + '.part') -Destination $dest -Force
                Write-Log ('자산 내려받기 완료: ' + $rel)
            } catch {
                Write-Log ('자산 내려받기 실패 ' + $rel + ': ' + $_.Exception.Message)
                return
            }
        }
    }

    # 2) playlist.txt 갱신
    [IO.File]::WriteAllText((Join-Path $InstallDir 'playlist.txt'), $text, $utf8NoBom)

    # 3) 방송 중이고 값이 바뀌었으면 FFmpeg 재시작 (bat 이 3초 뒤 새 설정으로 다시 연결)
    $restartKeys = @('video', 'audio', 'max_seconds', 'fps', 'video_bitrate', 'audio_bitrate', 'simulcast_targets', 'simulcast_recovery', 'chzzk_url', 'twitch_url')
    $changed = $false
    foreach ($k in $restartKeys) { if ([string]$old[$k] -ne [string]$new[$k]) { $changed = $true } }
    if ($changed) {
        # 이 폴더(AGKUN-Live) 송출 FFmpeg 만 재시작 — 다른 FFmpeg(자동 업로드·조각 송출·렌더)는 건드리지 않음 (2026-12-20 수정)
        $procs = @()
        try {
            # 기존 송출 = 유튜브 rtmp 로 보내는 FFmpeg 중 조각 송출(-f concat)·Lowpoly 가 아닌 것
            $procs = @(Get-CimInstance Win32_Process -Filter "Name='ffmpeg.exe'" -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -and ($_.CommandLine -like '*rtmp*') -and ($_.CommandLine -notlike '*-f concat*') -and ($_.CommandLine -notlike '*owpoly*') })
        } catch { Write-Log ('프로세스 조회 실패: ' + $_.Exception.Message) }
        if ($procs.Count -gt 0) {
            Write-Log ('설정 변경 -> AGKUN 송출 FFmpeg 재시작 (' + $procs.Count + '개 · 다른 ffmpeg 는 유지)')
            foreach ($p in $procs) { try { Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue } catch { } }
        } else {
            Write-Log '설정 변경 저장 (지금은 방송 꺼져 있음 - 다음 시작 때 적용)'
        }
    } else {
        Write-Log '제목/주석만 변경 - 방송 재시작 없음'
    }

    # 4) 상태 저장
    $st = [ordered]@{ hash = $hash; updated_at = (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'); values = $new }
    [IO.File]::WriteAllText($stateFile, ($st | ConvertTo-Json -Depth 6), $utf8NoBom)
    Write-Log '적용 완료'
}

if ($Once) { Invoke-SyncPass; exit 0 }
while ($true) {
    try { Invoke-SyncPass } catch { Write-Log ('오류: ' + $_.Exception.Message) }
    Start-Sleep -Seconds $IntervalSeconds
}
