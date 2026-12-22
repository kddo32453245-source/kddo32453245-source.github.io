<#
  AGKUN HUB - PC 2 (클로드 코드 + 영상 렌더링 서버) 원클릭 세팅 (Windows 10/11, PowerShell 5.1+)

  리모트 화면의 PowerShell 에서 한 줄:
    irm https://raw.githubusercontent.com/kddo32453245-source/kddo32453245-source.github.io/main/pc-setup/pc2-dev/setup-dev.ps1 -UseBasicParsing | iex

  하는 일
    1) winget 으로 Git · Node.js LTS · Python 3.12 · FFmpeg · GitHub CLI(gh) 설치
    2) npm install -g @anthropic-ai/claude-code  (클로드 코드 CLI)
    3) gh 로그인(처음 1회) → 비공개 저장소 agkun-hub 를 %USERPROFILE%\agkun-hub 에 복제
    4) pip install pillow numpy  (renderers/render_agkun_v5.py · render_lowpoly.py 가 쓰는 패키지)
    5) 3분마다 jobs/pending/ 을 처리하는 자동 작업 워커를 작업 스케줄러에 등록
       (작업 이름: AGKUN-Hub-Worker / pc-setup/pc2-dev/watch-agkun-hub.ps1 -Once)

  옵션
    -RepoDir '...'   저장소 복제 위치 (기본: %USERPROFILE%\agkun-hub)
    -NoTask          자동 작업 워커(작업 스케줄러) 등록 건너뛰기
    -SkipWinget      winget 설치 건너뛰기
#>
[CmdletBinding()]
param(
    [string]$RepoDir = (Join-Path $env:USERPROFILE 'agkun-hub'),
    [string]$RepoSlug = 'kddo32453245-source/agkun-hub',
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

$isAdmin = Test-Admin
Write-Host ''
Write-Host '============================================================' -ForegroundColor DarkCyan
Write-Host '  AGKUN HUB - PC 2 세팅 (클로드 코드 + 영상 렌더링 서버)' -ForegroundColor White
Write-Host ('  저장소 위치: ' + $RepoDir) -ForegroundColor Gray
Write-Host '============================================================' -ForegroundColor DarkCyan
if (-not $isAdmin) { Write-Note '관리자 권한이 아닙니다. winget 설치 중 UAC 창이 뜨면 "예"를 누르세요.' }

# ---- 1) winget 설치 ---------------------------------------------------------
Write-Step '1/7  프로그램 설치 (Git · Node.js LTS · Python 3.12 · FFmpeg · GitHub CLI)'
if ($SkipWinget) {
    Write-Note '-SkipWinget: 설치를 건너뜁니다.'
} elseif (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
    Write-Host '   winget 이 없습니다. Microsoft Store 에서 "앱 설치 관리자(App Installer)"를 설치한 뒤 다시 실행하세요.' -ForegroundColor Red
    return
} else {
    Ensure-WingetPackage -Id 'Git.Git' -Name 'Git'
    Ensure-WingetPackage -Id 'OpenJS.NodeJS.LTS' -Name 'Node.js LTS'
    Ensure-WingetPackage -Id 'Python.Python.3.12' -Name 'Python 3.12'
    Ensure-WingetPackage -Id 'Gyan.FFmpeg' -Name 'FFmpeg'
    Ensure-WingetPackage -Id 'GitHub.cli' -Name 'GitHub CLI (gh)'
    Update-SessionPath
}

# ---- 2) 클로드 코드 CLI -----------------------------------------------------
Write-Step '2/7  클로드 코드 CLI 설치 (npm install -g @anthropic-ai/claude-code)'
Update-SessionPath
$npm = Get-Command npm.cmd -ErrorAction SilentlyContinue
if (-not $npm) {
    $cand = Join-Path $env:ProgramFiles 'nodejs\npm.cmd'
    if (Test-Path $cand) { $npm = Get-Item $cand }
}
if ($npm) {
    $npmExe = if ($npm.Source) { $npm.Source } else { $npm.FullName }
    try {
        & $npmExe install -g @anthropic-ai/claude-code | Out-Host
        Update-SessionPath
        if (Get-Command claude -ErrorAction SilentlyContinue) { Write-Ok ('claude CLI: ' + (Get-Command claude).Source) }
        else { Write-Note 'claude 명령을 아직 PATH 에서 찾지 못했습니다. 새 PowerShell 창을 열면 잡힙니다.' }
    } catch { Write-Note ('npm 설치 오류: ' + $_.Exception.Message) }
} else {
    Write-Note 'npm 을 찾지 못했습니다. Node.js LTS 설치 후 새 PowerShell 창에서 다시 실행하세요.'
}

# ---- 3) GitHub 로그인 -------------------------------------------------------
Write-Step '3/7  GitHub 로그인 (gh)'
$gh = Get-Command gh.exe -ErrorAction SilentlyContinue
if (-not $gh) {
    $ghCand = Join-Path $env:ProgramFiles 'GitHub CLI\gh.exe'
    if (Test-Path $ghCand) { $gh = Get-Item $ghCand }
}
$ghOk = $false
if ($gh) {
    $ghExe = if ($gh.Source) { $gh.Source } else { $gh.FullName }
    $prevEAP = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    & $ghExe auth status *> $null
    $ghRc = $LASTEXITCODE
    $ErrorActionPreference = $prevEAP
    if ($ghRc -eq 0) { $ghOk = $true; Write-Ok 'GitHub 로그인됨' }
    else {
        Write-Host '   브라우저가 열리면 GitHub 계정으로 로그인하고 화면에 나오는 코드를 붙여넣으세요.' -ForegroundColor Yellow
        & $ghExe auth login --hostname github.com --git-protocol https --web | Out-Host
        if ($LASTEXITCODE -eq 0) { $ghOk = $true; Write-Ok 'GitHub 로그인 완료' }
        else { Write-Note 'GitHub 로그인이 끝나지 않았습니다. 나중에 다시 실행해 주세요.' }
    }
    if ($ghOk) {
        $prevEAP = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
        & $ghExe auth setup-git *> $null
        $ErrorActionPreference = $prevEAP
    }
} else {
    Write-Note 'gh 를 찾지 못했습니다. GitHub CLI 설치 후 다시 실행하세요.'
}

# ---- 4) agkun-hub 저장소 ----------------------------------------------------
Write-Step '4/7  agkun-hub 저장소 복제 / 갱신'
$repoOk = $false
if (Test-Path (Join-Path $RepoDir '.git')) {
    Push-Location $RepoDir
    try {
        & git pull --rebase --autostash origin main | Out-Host
        if ($LASTEXITCODE -eq 0) { $repoOk = $true; Write-Ok ('저장소 최신화: ' + $RepoDir) }
        else { Write-Note 'git pull 실패 - 저장소 상태를 확인하세요.' }
    } finally { Pop-Location }
} elseif ($ghOk -and (Get-Command gh -ErrorAction SilentlyContinue)) {
    & gh repo clone $RepoSlug $RepoDir | Out-Host
    if ($LASTEXITCODE -eq 0) { $repoOk = $true; Write-Ok ('저장소 복제: ' + $RepoDir) }
    else { Write-Note '저장소 복제 실패 (저장소 접근 권한을 확인하세요).' }
} elseif ($ghOk) {
    & git clone ('https://github.com/' + $RepoSlug + '.git') $RepoDir | Out-Host
    if ($LASTEXITCODE -eq 0) { $repoOk = $true; Write-Ok ('저장소 복제: ' + $RepoDir) }
    else { Write-Note '저장소 복제 실패.' }
} else {
    Write-Note 'GitHub 로그인이 안 돼 저장소를 복제하지 못했습니다. gh 로그인 후 setup-dev.ps1 을 다시 실행하세요.'
}

if ($repoOk) {
    Push-Location $RepoDir
    try {
        $n = & git config user.name
        $e = & git config user.email
        if (-not $n) { & git config user.name 'AGKUN Worker' }
        if (-not $e) { & git config user.email 'kddo32453245-source@users.noreply.github.com' }
    } finally { Pop-Location }
}

# ---- 5) 파이썬 패키지 -------------------------------------------------------
Write-Step '5/7  파이썬 패키지 (pillow · numpy)'
$py = $null
$cands = @()
if ($env:LOCALAPPDATA) { $cands += (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe') }
if ($env:ProgramFiles) { $cands += (Join-Path $env:ProgramFiles 'Python312\python.exe') }
foreach ($c in $cands) { if ($c -and (Test-Path $c)) { $py = $c; break } }
if (-not $py) {
    $pc = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($pc) { $py = $pc.Source }
}
if ($py) {
    & $py -m pip install --disable-pip-version-check pillow numpy | Out-Host
    & $py -c "import PIL, numpy; print('pillow', PIL.__version__, '/ numpy', numpy.__version__)"
    Write-Ok ('python: ' + $py)
} else {
    Write-Note 'python.exe 를 찾지 못했습니다. Python 3.12 설치 후 다시 실행하세요.'
}

# ---- 6) 자동 작업 워커 등록 -------------------------------------------------
Write-Step '6/7  자동 작업 워커 등록 (3분마다 jobs/pending/ 처리)'
$worker = Join-Path $RepoDir 'pc-setup\pc2-dev\watch-agkun-hub.ps1'
if ($NoTask) {
    Write-Note '-NoTask: 자동 작업 워커 등록을 건너뜁니다.'
} elseif (-not (Test-Path $worker)) {
    Write-Note ('워커 스크립트가 없습니다: ' + $worker + ' (저장소 복제 후 다시 실행하세요)')
} else {
    $registered = $false
    try {
        $act = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument ('-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File "' + $worker + '" -Once')
        $trg1 = New-ScheduledTaskTrigger -AtLogOn
        $trg2 = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(2) -RepetitionInterval (New-TimeSpan -Minutes 3)
        # ExecutionTimeLimit 은 최대 작업 timeout(120분)+여유(30분). MultipleInstances=IgnoreNew 라 한 회차가 멈추면 다음 3분 트리거는 그동안 조용히 건너뛰어진다 → 워커 스크립트의 모든 외부 호출(git 포함)에 하드 타임아웃이 있어야 한다.
        $set = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 150)
        Register-ScheduledTask -TaskName 'AGKUN-Hub-Worker' -Action $act -Trigger @($trg1, $trg2) -Settings $set -Force | Out-Null
        $registered = $true
        Write-Ok '예약 작업 등록: AGKUN-Hub-Worker (로그인 시 + 3분마다)'
    } catch { Write-Note ('예약 작업 등록 실패: ' + $_.Exception.Message) }
    if (-not $registered) {
        try {
            $shell = New-Object -ComObject WScript.Shell
            $startup = [Environment]::GetFolderPath('Startup')
            $sc = $shell.CreateShortcut((Join-Path $startup 'AGKUN-Hub-Worker.lnk'))
            $sc.TargetPath = 'powershell.exe'
            $sc.Arguments = ('-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File "' + $worker + '" -Loop')
            $sc.WorkingDirectory = $RepoDir
            $sc.Description = 'AGKUN HUB 자동 작업 워커'
            $sc.Save()
            Write-Ok '대신 시작프로그램에 등록했습니다: AGKUN-Hub-Worker'
        } catch { Write-Note ('시작프로그램 등록도 실패: ' + $_.Exception.Message) }
    }
}

# ---- 7) 요약 ---------------------------------------------------------------
Write-Host ''
Write-Host '============================================================' -ForegroundColor DarkCyan
Write-Host '  세팅 완료! 이제 아래 3가지만 하면 됩니다:' -ForegroundColor White
Write-Host '   1) 새 PowerShell 창에서  cd ' $RepoDir
Write-Host '      →  claude  실행 → Claude Pro 계정으로 로그인 (브라우저 1회)'
Write-Host '   2) claude 안에서 플러그인 2줄 입력:'
Write-Host '        /plugin marketplace add openai/codex-plugin-cc'
Write-Host '        /plugin install codex@openai-codex'
Write-Host '   3) 렌더러 시험 실행 (예):'
Write-Host '        python renderers\render_agkun_v5.py --plan renderers\schemas\agkun-v5-plan.example.json --out jobs\out\test.mp4'
Write-Host '  * 이후 jobs/pending/ 에 JSON 지시서를 올리면 3분 안에 자동 처리됩니다.'
Write-Host '============================================================' -ForegroundColor DarkCyan
