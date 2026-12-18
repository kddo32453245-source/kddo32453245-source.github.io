<#
  AGKUN 24시간 라이브 - PC 1 동시 송출 확장팩 세팅 (유튜브 + 치지직 + 트위치)
  Windows 10/11, PowerShell 5.1+  ·  setup-live.ps1 을 먼저 한 번 실행한 PC 에서 사용

  리모트 화면의 PowerShell 에서 한 줄:
    irm https://raw.githubusercontent.com/kddo32453245-source/kddo32453245-source.github.io/main/pc-setup/pc1-live/setup-simulcast.ps1 -UseBasicParsing | iex

  하는 일
    1) 기존 유튜브 송출팩이 설치돼 있는지 확인
    2) 동시 송출 파일 내려받기 (start-24h-stream-simulcast.bat · README-simulcast.md)
    3) 치지직 · 트위치 스트림 키를 물어 stream_key_chzzk.txt / stream_key_twitch.txt 로 저장
       (입력 내용은 화면에 표시되지 않음 · Enter 만 누르면 그 플랫폼은 건너뜀 · 키는 저장소에 올리지 않습니다)
    4) 바탕화면 바로가기 'AGKUN 동시송출 시작'

  기존 유튜브 단독 송출(start-24h-stream.bat · 바로가기 · 예약 작업)은 건드리지 않습니다.

  옵션
    -ChzzkKey 'xxxx'    치지직 키를 미리 넘길 때
    -TwitchKey 'xxxx'   트위치 키를 미리 넘길 때
    -ResetKeys          이미 저장된 치지직/트위치 키를 다시 입력받기
    -SkipKeys           키 입력 단계 건너뛰기
    -BaseUrl '...'      파일을 받을 주소 (기본: 공개 배포 주소)
    -InstallDir '...'   설치 위치 (기본: %USERPROFILE%\AGKUN-Live)
#>
[CmdletBinding()]
param(
    [string]$BaseUrl = 'https://kddo32453245-source.github.io/pc-setup/pc1-live',
    [string]$InstallDir = (Join-Path $env:USERPROFILE 'AGKUN-Live'),
    [string]$ChzzkKey = '',
    [string]$TwitchKey = '',
    [switch]$ResetKeys,
    [switch]$SkipKeys
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch { }

function Write-Step { param($m) Write-Host ''; Write-Host ('== ' + $m) -ForegroundColor Cyan }
function Write-Ok   { param($m) Write-Host ('   OK  ' + $m) -ForegroundColor Green }
function Write-Note { param($m) Write-Host ('   ..  ' + $m) -ForegroundColor Yellow }

function Get-AssetFile {
    param([string]$RelPath, [string]$DestRoot, [string]$BaseUrl, [string]$LocalDir)
    $dest = Join-Path $DestRoot ($RelPath -replace '/', '\')
    $dir = Split-Path -Parent $dest
    if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
    if ($LocalDir) {
        $cand = Join-Path $LocalDir ($RelPath -replace '/', '\')
        if (Test-Path $cand) {
            Copy-Item -Path $cand -Destination $dest -Force
            Write-Ok ('복사: ' + $RelPath)
            return
        }
    }
    # 스크립트(.bat)는 크기가 같아도 내용이 바뀔 수 있으므로 항상 새로 받음
    $url = ($BaseUrl.TrimEnd('/') + '/' + $RelPath + '?t=' + [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds())
    Write-Host ('   내려받는 중: ' + $RelPath + ' ...')
    $tmp = $dest + '.part'
    try {
        Invoke-WebRequest -Uri $url -OutFile $tmp -UseBasicParsing -TimeoutSec 300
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

function Read-SecretLine {
    param([string]$Prompt)
    $sec = Read-Host -Prompt $Prompt -AsSecureString
    $ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec)
    try { return [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }
}

function Test-KeyFile {
    param([string]$Path)
    if (-not (Test-Path $Path)) { return $false }
    try { $c = Get-Content -Raw -Path $Path; return ($c -and $c.Trim().Length -gt 0) } catch { return $false }
}

function Save-KeyFile {
    param([string]$Path, [string]$Value)
    # BOM 없는 UTF-8 (bat 의 set /p 가 그대로 읽을 수 있게)
    [IO.File]::WriteAllText($Path, $Value.Trim(), (New-Object System.Text.UTF8Encoding($false)))
}

function Set-PlatformKey {
    param([string]$Label, [string]$FileName, [string]$Given, [string]$Where)
    $path = Join-Path $InstallDir $FileName
    if ($Given -and $Given.Trim().Length -gt 0) {
        Save-KeyFile -Path $path -Value $Given
        Write-Ok ($Label + ' 키 저장됨 (' + $FileName + ')')
        return
    }
    if ((Test-KeyFile $path) -and -not $ResetKeys) {
        Write-Ok ($Label + ' 키가 이미 있습니다 (' + $FileName + '). 바꾸려면 -ResetKeys')
        return
    }
    Write-Host ('   ' + $Where) -ForegroundColor Yellow
    $k = Read-SecretLine ('   ' + $Label + ' 스트림 키 (입력 내용은 보이지 않음 / 건너뛰려면 Enter)')
    if ($k -and $k.Trim().Length -gt 0) {
        Save-KeyFile -Path $path -Value $k
        Write-Ok ($Label + ' 키 저장됨 (' + $FileName + ')')
    } else {
        if ($ResetKeys -and (Test-Path $path)) { Remove-Item -Path $path -Force }
        Write-Note ($Label + ' 건너뜀 - 키 파일이 없으면 동시 송출에서 자동으로 빠집니다.')
    }
}

Write-Host ''
Write-Host '============================================================' -ForegroundColor DarkCyan
Write-Host '  AGKUN 동시 송출 확장팩 세팅 (유튜브 + 치지직 + 트위치)' -ForegroundColor White
Write-Host ('  설치 위치: ' + $InstallDir) -ForegroundColor Gray
Write-Host '============================================================' -ForegroundColor DarkCyan

# ---- 1) 기존 송출팩 확인 ----------------------------------------------------
Write-Step '1/4  기존 유튜브 송출팩 확인'
$need = @('start-24h-stream.bat', 'playlist.txt', 'assets\v5-lofi-studio-loop-1080p.mp4', 'assets\agkun-lofi-ballad-playlist-1h.m4a')
$missing = @($need | Where-Object { -not (Test-Path (Join-Path $InstallDir $_)) })
if ($missing.Count -gt 0) {
    Write-Host ('   기존 송출팩이 없습니다: ' + ($missing -join ', ')) -ForegroundColor Red
    Write-Host '   setup-live.ps1 을 먼저 실행한 뒤 다시 실행하세요.' -ForegroundColor Red
    return
}
Write-Ok '기존 송출팩 있음'
if (-not (Test-KeyFile (Join-Path $InstallDir 'stream_key.txt'))) {
    Write-Note 'stream_key.txt(유튜브 키)가 아직 없습니다. 동시 송출 첫 실행 때 물어봅니다. (유튜브는 필수)'
}

# ---- 2) 파일 내려받기 -------------------------------------------------------
Write-Step '2/4  동시 송출 파일 내려받기'
$LocalSource = $null
try { if ($PSScriptRoot -and (Test-Path (Join-Path $PSScriptRoot 'start-24h-stream-simulcast.bat'))) { $LocalSource = $PSScriptRoot } } catch { }
$failed = $false
foreach ($f in @('start-24h-stream-simulcast.bat', 'README-simulcast.md')) {
    try { Get-AssetFile -RelPath $f -DestRoot $InstallDir -BaseUrl $BaseUrl -LocalDir $LocalSource }
    catch { $failed = $true }
}
if ($failed) { Write-Note '일부 파일을 받지 못했습니다. 연결을 확인하고 다시 실행해 주세요.' }

# ---- 3) 스트림 키 -----------------------------------------------------------
Write-Step '3/4  치지직 · 트위치 스트림 키'
if ($SkipKeys) {
    Write-Note '-SkipKeys: 키 입력을 건너뜁니다.'
} else {
    Set-PlatformKey -Label '치지직' -FileName 'stream_key_chzzk.txt' -Given $ChzzkKey -Where '치지직 스튜디오 > 방송 설정(방송 관리) > 스트림 키 복사'
    Set-PlatformKey -Label '트위치' -FileName 'stream_key_twitch.txt' -Given $TwitchKey -Where 'Twitch 크리에이터 대시보드 > 설정 > 스트림 > 기본 스트림 키 복사'
}

# ---- 4) 바탕화면 바로가기 ---------------------------------------------------
Write-Step '4/4  바탕화면 바로가기 만들기'
$desktop = [Environment]::GetFolderPath('Desktop')
try {
    New-ShortcutLnk -Path (Join-Path $desktop 'AGKUN 동시송출 시작.lnk') -TargetPath $env:ComSpec -Arguments ('/c "' + (Join-Path $InstallDir 'start-24h-stream-simulcast.bat') + '"') -WorkingDirectory $InstallDir -Description 'AGKUN 유튜브+치지직+트위치 동시 송출 시작'
    Write-Ok '바로가기: AGKUN 동시송출 시작'
} catch { Write-Note ('바로가기 만들기 실패: ' + $_.Exception.Message) }

# ---- 요약 ------------------------------------------------------------------
$on = @('유튜브')
if (Test-KeyFile (Join-Path $InstallDir 'stream_key_chzzk.txt')) { $on += '치지직' }
if (Test-KeyFile (Join-Path $InstallDir 'stream_key_twitch.txt')) { $on += '트위치' }
Write-Host ''
Write-Host '============================================================' -ForegroundColor DarkCyan
Write-Host '  세팅 완료!' -ForegroundColor White
Write-Host ('   송출 대상(키 기준): ' + ($on -join ' + '))
Write-Host '   1) 유튜브 단독 송출 중이면 먼저 "AGKUN 라이브 중지" (같은 키로 두 번 송출 방지)'
Write-Host '   2) 바탕화면 "AGKUN 동시송출 시작" 더블클릭'
Write-Host '   3) 각 플랫폼 스튜디오에서 라이브가 보이는지 확인'
Write-Host '   되돌리기: 이 창을 닫고 "AGKUN 24H 라이브 시작" 으로 다시 유튜브 단독 송출'
Write-Host '   자세한 내용: README-simulcast.md'
Write-Host '============================================================' -ForegroundColor DarkCyan
