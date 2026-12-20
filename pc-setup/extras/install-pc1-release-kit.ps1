# PC 1 발매 홍보 재료 자동 생성 설치 (AG-20261220-PC-02 추가 활용 2)
# 사용: irm https://raw.githubusercontent.com/kddo32453245-source/kddo32453245-source.github.io/main/pc-setup/extras/install-pc1-release-kit.ps1 -UseBasicParsing | iex
# 폴더: %USERPROFILE%\AGKUN-Promo\  (incoming\ 에 마스터 넣기 · allow.txt 에 곡 이름 · out\ 에 결과)
$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'
try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch { }
$base = Join-Path $env:USERPROFILE 'AGKUN-Promo'
$tools = Join-Path $base 'tools'
foreach ($d in @($base, $tools, (Join-Path $base 'incoming'), (Join-Path $base 'out'))) { New-Item -ItemType Directory -Force -Path $d | Out-Null }
$url = 'https://raw.githubusercontent.com/kddo32453245-source/kddo32453245-source.github.io/main/pc-setup/extras'
Write-Host '[1/4] 도구 내려받는 중...' -ForegroundColor Yellow
foreach ($f in @('release_kit.py', 'make_audio_variants.py', 'whisper_word_subs.py', 'run-release-kit.ps1', 'agkun-allow.example.txt')) {
    Invoke-WebRequest -Uri ($url + '/' + $f + '?t=' + [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()) -UseBasicParsing -OutFile (Join-Path $tools $f) -TimeoutSec 60
}
$allow = Join-Path $base 'allow.txt'
if (-not (Test-Path $allow)) { Copy-Item (Join-Path $tools 'agkun-allow.example.txt') $allow }
$py = $null; foreach ($c in @('python', 'py')) { $g = Get-Command $c -ErrorAction SilentlyContinue; if ($g) { $py = $g.Source; break } }
if (-not $py) { Write-Host 'X 파이썬이 없어요.' -ForegroundColor Red; return }
Write-Host '[2/4] 가사 받아쓰기 도구(faster-whisper) 설치 중... (처음 한 번, 몇 분)' -ForegroundColor Yellow
& $py -m pip install -q "faster-whisper>=1.1.0,<2" 2>&1 | Select-Object -Last 2
Write-Host '[3/4] 30분마다 자동 실행 예약' -ForegroundColor Yellow
$a = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument ("-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"" + (Join-Path $tools 'run-release-kit.ps1') + "`"")
$t = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(2) -RepetitionInterval (New-TimeSpan -Minutes 30)
$o = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Hours 2) -StartWhenAvailable -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName 'AGKUN-Release-Kit' -Action $a -Trigger $t -Settings $o -Force | Out-Null
Write-Host '[4/4] 완료' -ForegroundColor Green
Write-Host ("OK - 마스터 음원을 " + (Join-Path $base 'incoming') + " 에 넣으면 30분 안에 out\곡이름\ 에 하이라이트·로파이·가사 자막이 생겨요. 미발매 곡은 allow.txt 에 이름이 있을 때만 처리.") -ForegroundColor Green
