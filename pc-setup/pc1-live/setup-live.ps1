<#
  AGKUN 24시간 유튜브 라이브 - PC 1 원클릭 세팅 (Windows 10/11, PowerShell 5.1+)

  리모트 화면의 PowerShell 에서 한 줄:
    irm https://raw.githubusercontent.com/kddo32453245-source/kddo32453245-source.github.io/main/pc-setup/pc1-live/setup-live.ps1 -UseBasicParsing | iex

  하는 일
    1) winget 으로 OBS Studio · FFmpeg · Python 3.12 설치
    2) 16:9 1080p 비 오는 밤 창가 로파이 루프 영상 + AGKUN 정식 발매 전곡 순환(Content ID 테스트용)을
       %USERPROFILE%\AGKUN-Live\assets 에 내려받기
    3) YouTube 스트림 키를 물어 stream_key.txt 로 저장 (키는 저장소에 올리지 않습니다)
    4) 바탕화면 바로가기: 'AGKUN 24H 라이브 시작' · 'AGKUN 라이브 중지' · 'OBS Studio'
    5) 3분마다 라이브 설정(pc-setup/pc1-live/playlist.txt) 변경을 반영하는 예약 작업 등록

  옵션
    -StreamKey 'xxxx'   스트림 키를 미리 넘길 때
    -AutoStart          PC 로그인 때 라이브 자동 시작 (시작프로그램 등록)
    -SkipWinget         winget 설치 건너뛰기 (이미 설치된 경우)
    -NoTask             설정 동기화 예약 작업 등록 건너뛰기
    -BaseUrl '...'      파일을 받을 주소 (기본: 공개 배포 주소)
    -InstallDir '...'   설치 위치 (기본: %USERPROFILE%\AGKUN-Live)
#>
[CmdletBinding()]
param(
    [string]$BaseUrl = 'https://kddo32453245-source.github.io/pc-setup/pc1-live',
    [string]$InstallDir = (Join-Path $env:USERPROFILE 'AGKUN-Live'),
    [string]$StreamKey = '',
    [switch]$AutoStart,
    [switch]$SkipWinget,
    [switch]$NoTask
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch { }

function Write-Step { param($m) Write-Host ''; Write-Host ('== ' + $m) -ForegroundColor Cyan }
function Write-Ok   { param($m) Write-Host ('   OK  ' + $m) -ForegroundColor Green }
function Write-Note { param($m) Write-Host ('   ..  ' + $m) -ForegroundColor Yellow }

function Test-Admin {
    try {
        $wid = [Security.Principal.WindowsIdentity]::GetCurrent()
        return (New-Object Security.Principal.WindowsPrincipal($wid)).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    } catch { return $false }
}

function Update-SessionPath {
    try {
        $m = [Environment]::GetEnvironmentVariable('Path', 'Machine')
        $u = [Environment]::GetEnvironmentVariable('Path', 'User')
        $env:Path = ($m + ';' + $u)
    } catch { }
}

function Ensure-WingetPackage {
    param([string]$Id, [string]$Name)
    $listed = $false
    try {
        $out = & winget list --id $Id --exact --accept-source-agreements --disable-interactivity 2>$null | Out-String
        if ($out -match [regex]::Escape($Id)) { $listed = $true }
    } catch { }
    if ($listed) { Write-Ok ($Name + ' 이미 설치됨 (' + $Id + ')'); return }
    Write-Host ('   설치 중: ' + $Name + ' (' + $Id + ') ...')
    try {
        & winget install --id $Id --exact --source winget --accept-package-agreements --accept-source-agreements --silent --disable-interactivity | Out-Host
        if ($LASTEXITCODE -eq 0) { Write-Ok ($Name + ' 설치 완료') }
        else { Write-Note ($Name + ' 설치가 코드 ' + $LASTEXITCODE + ' 로 끝났습니다. 이미 설치돼 있다면 정상입니다.') }
    } catch { Write-Note ($Name + ' 설치 명령 오류: ' + $_.Exception.Message) }
}

function Find-FFmpegPath {
    $c = Get-Command ffmpeg.exe -ErrorAction SilentlyContinue
    if ($c) { return $c.Source }
    $roots = @("$env:LOCALAPPDATA\Microsoft\WinGet\Packages", "$env:ProgramFiles", "${env:ProgramFiles(x86)}", "$env:LOCALAPPDATA\Microsoft\WinGet\Links")
    foreach ($r in $roots) {
        if ($r -and (Test-Path $r)) {
            $hit = Get-ChildItem -Path $r -Filter ffmpeg.exe -Recurse -ErrorAction SilentlyContinue | Select-Object -First 1
            if ($hit) { return $hit.FullName }
        }
    }
    return $null
}

function Find-ObsPath {
    $cands = @()
    if ($env:ProgramFiles) { $cands += (Join-Path $env:ProgramFiles 'obs-studio\bin\64bit\obs64.exe') }
    if (${env:ProgramFiles(x86)}) { $cands += (Join-Path ${env:ProgramFiles(x86)} 'obs-studio\bin\64bit\obs64.exe') }
    if ($env:LOCALAPPDATA) { $cands += (Join-Path $env:LOCALAPPDATA 'Programs\obs-studio\bin\64bit\obs64.exe') }
    foreach ($c in $cands) { if ($c -and (Test-Path $c)) { return $c } }
    $cmd = Get-Command obs64.exe -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    return $null
}

function Get-AssetFile {
    param([string]$RelPath, [string]$DestRoot, [string]$BaseUrl, [string]$LocalDir)
    $dest = Join-Path $DestRoot ($RelPath -replace '/', '\')
    $dir = Split-Path -Parent $dest
    if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
    if ($LocalDir) {
        $cand = Join-Path $LocalDir ($RelPath -replace '/', '\')
        if (Test-Path $cand) {
            if ((Test-Path $dest) -and ((Get-Item $dest).Length -eq (Get-Item $cand).Length)) { Write-Ok ('있음: ' + $RelPath); return }
            Copy-Item -Path $cand -Destination $dest -Force
            Write-Ok ('복사: ' + $RelPath)
            return
        }
    }
    $url = ($BaseUrl.TrimEnd('/') + '/' + $RelPath)
    $remoteLen = -1
    try {
        $head = Invoke-WebRequest -Uri $url -Method Head -UseBasicParsing -TimeoutSec 30
        if ($head.Headers['Content-Length']) { $remoteLen = [int64]$head.Headers['Content-Length'] }
    } catch { }
    if ((Test-Path $dest) -and $remoteLen -ge 0 -and ((Get-Item $dest).Length -eq $remoteLen)) {
        Write-Ok ('이미 받음: ' + $RelPath + ' (' + $remoteLen + ' bytes)')
        return
    }
    Write-Host ('   내려받는 중: ' + $RelPath + ' ...')
    $tmp = $dest + '.part'
    try {
        Invoke-WebRequest -Uri $url -OutFile $tmp -UseBasicParsing -TimeoutSec 1800
        Move-Item -Path $tmp -Destination $dest -Force
        Write-Ok ('내려받음: ' + $RelPath)
    } catch {
        Write-Note ('내려받기 실패: ' + $RelPath + ' - ' + $_.Exception.Message)
        throw
    }
}

function New-ShortcutLnk {
    param([string]$Path, [string]$TargetPath, [string]$Arguments = '', [string]$WorkingDirectory = '', [string]$Description = '')
    $shell = New-Object -ComObject WScript.Shell
    $sc = $shell.CreateShortcut($Path)
    $sc.TargetPath = $TargetPath
    if ($Arguments) { $sc.Arguments = $Arguments }
    if ($WorkingDirectory) { $sc.WorkingDirectory = $WorkingDirectory }
    if ($Description) { $sc.Description = $Description }
    $sc.Save()
}

$isAdmin = Test-Admin
Write-Host ''
Write-Host '============================================================' -ForegroundColor DarkCyan
Write-Host '  AGKUN 24시간 라이브 세팅 (PC 1 - 유튜브 라이브 송출기)' -ForegroundColor White
Write-Host ('  설치 위치: ' + $InstallDir) -ForegroundColor Gray
Write-Host '============================================================' -ForegroundColor DarkCyan
if (-not $isAdmin) { Write-Note '관리자 권한이 아닙니다. winget 설치 중 UAC 창이 뜨면 "예"를 누르세요.' }

# ---- 1) winget 설치 ---------------------------------------------------------
Write-Step '1/6  프로그램 설치 (OBS Studio · FFmpeg · Python 3.12)'
if ($SkipWinget) {
    Write-Note '-SkipWinget: 설치를 건너뜁니다.'
} elseif (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
    Write-Host '   winget 이 없습니다. Microsoft Store 에서 "앱 설치 관리자(App Installer)"를 설치한 뒤 다시 실행하세요.' -ForegroundColor Red
    return
} else {
    Ensure-WingetPackage -Id 'OBSProject.OBSStudio' -Name 'OBS Studio'
    Ensure-WingetPackage -Id 'Gyan.FFmpeg' -Name 'FFmpeg'
    Ensure-WingetPackage -Id 'Python.Python.3.12' -Name 'Python 3.12'
    Update-SessionPath
}

# ---- 2) 라이브 파일 준비 ----------------------------------------------------
Write-Step '2/6  라이브 파일 준비 (루프 영상 · 전곡 순환 플레이리스트 · 스크립트)'
foreach ($d in @($InstallDir, (Join-Path $InstallDir 'logs'), (Join-Path $InstallDir 'state'))) {
    if (-not (Test-Path $d)) { New-Item -ItemType Directory -Force -Path $d | Out-Null }
}
$LocalSource = $null
try { if ($PSScriptRoot -and (Test-Path (Join-Path $PSScriptRoot 'start-24h-stream.bat'))) { $LocalSource = $PSScriptRoot } } catch { }
$files = @('start-24h-stream.bat', 'stop-live.bat', 'sync-live-config.ps1', 'playlist.txt', 'start-24h-stream-simulcast.bat', 'setup-simulcast.ps1', 'README-simulcast.md', 'assets/rainy-night-lofi-loop-1080p.mp4', 'assets/agkun-all-tracks-loop.m4a')
$assetFailed = $false
foreach ($f in $files) {
    try { Get-AssetFile -RelPath $f -DestRoot $InstallDir -BaseUrl $BaseUrl -LocalDir $LocalSource }
    catch { $assetFailed = $true }
}
if ($assetFailed) { Write-Note '일부 파일을 네트워크에서 받지 못했습니다. 연결을 확인하고 다시 실행해 주세요.' }

# ---- 3) FFmpeg 경로 --------------------------------------------------------
Write-Step '3/6  FFmpeg 경로 확인'
Update-SessionPath
$ff = Find-FFmpegPath
if ($ff) {
    Set-Content -Path (Join-Path $InstallDir 'ffmpeg_path.txt') -Value $ff -Encoding ASCII
    Write-Ok $ff
} else {
    Write-Note 'ffmpeg.exe 를 아직 찾지 못했습니다. PATH 에 들어가면 start-24h-stream.bat 이 자동으로 찾습니다.'
}

# ---- 4) 스트림 키 -----------------------------------------------------------
Write-Step '4/6  YouTube 스트림 키'
$keyFile = Join-Path $InstallDir 'stream_key.txt'
$haveKey = $false
if (Test-Path $keyFile) {
    try { $cur = Get-Content -Raw -Path $keyFile; if ($cur -and $cur.Trim().Length -gt 0) { $haveKey = $true } } catch { }
}
if ($StreamKey -and $StreamKey.Trim().Length -gt 0) {
    [IO.File]::WriteAllText($keyFile, $StreamKey.Trim())
    $haveKey = $true
    Write-Ok '스트림 키 저장됨 (-StreamKey)'
} elseif ($haveKey) {
    Write-Ok 'stream_key.txt 이미 있습니다.'
} else {
    Write-Host '   YouTube Studio > 라이브 > 스트림 키를 복사해서 붙여넣고 Enter (지금 비워도 됩니다):' -ForegroundColor Yellow
    $k = Read-Host '   stream_key'
    if ($k -and $k.Trim().Length -gt 0) {
        [IO.File]::WriteAllText($keyFile, $k.Trim())
        $haveKey = $true
        Write-Ok '스트림 키 저장됨 (stream_key.txt)'
    } else {
        Write-Note '나중에 입력해도 됩니다. 바탕화면 "AGKUN 24H 라이브 시작" 첫 실행 때 물어봅니다.'
    }
}

# ---- 5) 바탕화면 바로가기 ---------------------------------------------------
Write-Step '5/6  바탕화면 바로가기 만들기'
$desktop = [Environment]::GetFolderPath('Desktop')
try {
    New-ShortcutLnk -Path (Join-Path $desktop 'AGKUN 24H 라이브 시작.lnk') -TargetPath $env:ComSpec -Arguments ('/c "' + (Join-Path $InstallDir 'start-24h-stream.bat') + '"') -WorkingDirectory $InstallDir -Description 'AGKUN 24시간 유튜브 라이브 시작'
    New-ShortcutLnk -Path (Join-Path $desktop 'AGKUN 라이브 중지.lnk') -TargetPath $env:ComSpec -Arguments ('/c "' + (Join-Path $InstallDir 'stop-live.bat') + '"') -WorkingDirectory $InstallDir -Description 'AGKUN 24시간 라이브 정지'
    Write-Ok '바로가기: AGKUN 24H 라이브 시작 / AGKUN 라이브 중지'
} catch { Write-Note ('바로가기 만들기 실패: ' + $_.Exception.Message) }
$obs = Find-ObsPath
if ($obs) {
    try {
        New-ShortcutLnk -Path (Join-Path $desktop 'OBS Studio.lnk') -TargetPath $obs -WorkingDirectory (Split-Path -Parent $obs) -Description 'OBS Studio'
        Write-Ok ('바로가기: OBS Studio (' + $obs + ')')
    } catch { }
}

if ($AutoStart) {
    try {
        $startup = [Environment]::GetFolderPath('Startup')
        New-ShortcutLnk -Path (Join-Path $startup 'AGKUN 24H 라이브 시작.lnk') -TargetPath $env:ComSpec -Arguments ('/c "' + (Join-Path $InstallDir 'start-24h-stream.bat') + '"') -WorkingDirectory $InstallDir -Description 'AGKUN 24시간 라이브 자동 시작'
        Write-Ok '시작프로그램 등록: PC 로그인 때 라이브 자동 시작'
    } catch { Write-Note ('시작프로그램 등록 실패: ' + $_.Exception.Message) }
}

# ---- 6) 설정 동기화 예약 (3분) ----------------------------------------------
Write-Step '6/6  라이브 설정 자동 동기화 예약 (3분 간격)'
if ($NoTask) {
    Write-Note '-NoTask: 예약 작업 등록을 건너뜁니다.'
} else {
    $sync = Join-Path $InstallDir 'sync-live-config.ps1'
    $registered = $false
    try {
        $act = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument ('-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File "' + $sync + '" -Once')
        $trg1 = New-ScheduledTaskTrigger -AtLogOn
        $trg2 = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(2) -RepetitionInterval (New-TimeSpan -Minutes 3)
        $set = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
        Register-ScheduledTask -TaskName 'AGKUN-Live-ConfigSync' -Action $act -Trigger @($trg1, $trg2) -Settings $set -Force | Out-Null
        $registered = $true
        Write-Ok '예약 작업 등록: AGKUN-Live-ConfigSync (로그인 시 + 3분마다)'
    } catch {
        Write-Note ('예약 작업 등록 실패: ' + $_.Exception.Message)
    }
    if (-not $registered) {
        try {
            $startup = [Environment]::GetFolderPath('Startup')
            New-ShortcutLnk -Path (Join-Path $startup 'AGKUN-Live-ConfigSync.lnk') -TargetPath 'powershell.exe' -Arguments ('-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File "' + $sync + '" -Loop') -WorkingDirectory $InstallDir -Description 'AGKUN 라이브 설정 동기화'
            Write-Ok '대신 시작프로그램에 등록했습니다: AGKUN-Live-ConfigSync'
        } catch { Write-Note ('시작프로그램 등록도 실패: ' + $_.Exception.Message) }
    }
}

# ---- 요약 ------------------------------------------------------------------
Write-Host ''
Write-Host '============================================================' -ForegroundColor DarkCyan
Write-Host '  세팅 완료! 이제 3단계만:' -ForegroundColor White
Write-Host '   1) 바탕화면 "AGKUN 24H 라이브 시작" 더블클릭'
Write-Host '   2) YouTube Studio > 라이브 > 스트림 키 (stream_key.txt 에 저장됩니다)'
Write-Host '   3) "방송 연결 중..." 이 뜨고 YouTube Studio 에 라이브가 보이면 끝!'
Write-Host '      정지는 "AGKUN 라이브 중지" 더블클릭'
Write-Host '  * 11시간 30분(41,400초)마다 자동 재연결 / playlist.txt 변경은 3분 안에 반영'
Write-Host '============================================================' -ForegroundColor DarkCyan
