# PC 1 발매 홍보 재료 — 예약 작업이 30분마다 부르는 실행기
$base = Join-Path $env:USERPROFILE 'AGKUN-Promo'
$tools = Join-Path $base 'tools'
$env:PYTHONIOENCODING = 'utf-8'
$log = Join-Path $base 'release-kit.log'
$py = $null; foreach ($c in @('python', 'py')) { $g = Get-Command $c -ErrorAction SilentlyContinue; if ($g) { $py = $g.Source; break } }
if (-not $py) { Add-Content $log '[X] python 없음' -Encoding UTF8; exit 1 }
$stamp = Get-Date -Format 'MM-dd HH:mm'
$out = & $py (Join-Path $tools 'release_kit.py') --base $base --tools $tools --max 2 2>&1
Add-Content $log ("[$stamp] " + (($out | Select-Object -Last 6) -join ' | ')) -Encoding UTF8
