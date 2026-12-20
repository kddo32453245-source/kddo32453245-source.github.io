# 주식 후보 알림 — git 없이 한 방 설치·실행 (PC 2) · AG-20261220-STOCK-01
# 사용: irm https://raw.githubusercontent.com/kddo32453245-source/kddo32453245-source.github.io/main/pc-setup/stock/get-stock-alert.ps1 -UseBasicParsing | iex
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch { }
$base = 'https://raw.githubusercontent.com/kddo32453245-source/kddo32453245-source.github.io/main/pc-setup/stock'
$dir = Join-Path $env:USERPROFILE 'AGKUN-Stock'
$sd = Join-Path $dir 'stock'
New-Item -ItemType Directory -Force -Path $sd | Out-Null
Write-Host '[1] 파일 내려받는 중...' -ForegroundColor Yellow
foreach ($f in @('collect.py', 'signals.py', 'run-stock-alert.ps1', 'watchlist.json')) {
    Invoke-WebRequest -Uri ($base + '/' + $f + '?t=' + [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()) -UseBasicParsing -OutFile (Join-Path $sd $f) -TimeoutSec 30
}
Write-Host '[1] 내려받기 OK' -ForegroundColor Green
& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $sd 'run-stock-alert.ps1') -Hub $dir -NoPush
