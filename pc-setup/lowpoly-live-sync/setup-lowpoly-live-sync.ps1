# Lowpoly 24H live - new-short auto join (lowpoly-live-sync) + 24H stream setup - PC 2, run once
# use (PC 2 PowerShell, paste this one line):
#   irm https://raw.githubusercontent.com/kddo32453245-source/kddo32453245-source.github.io/main/pc-setup/lowpoly-live-sync/setup-lowpoly-live-sync.ps1 -UseBasicParsing | iex
# - own folder only: C:\agkun-live-lowpoly  (agkun-hub files, AGKUN 24H live, uploader are untouched)
# - registers 2 scheduled tasks: AGKUN-Lowpoly-LiveSync (every 30 min) and AGKUN-Lowpoly-Live24H (at logon / manual run)
# - the stream key is stored ONLY in C:\agkun-live-lowpoly\stream_key.txt on this PC (never in git / mirror / logs)
$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'
try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch { }
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }

$src = 'https://raw.githubusercontent.com/kddo32453245-source/kddo32453245-source.github.io/main/pc-setup/lowpoly-live-sync'
$root = 'C:\agkun-live-lowpoly'
$t = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()

function Say($m, $c) { Write-Host $m -ForegroundColor $c }

$py = $null
foreach ($c in @('python', 'py')) { $g = Get-Command $c -ErrorAction SilentlyContinue; if ($g) { $py = $g.Source; break } }
if (-not $py) { Say 'X python not found - run this on PC 2 (agkun-hub worker PC)' 'Red'; return }

Say '[1/6] folder C:\agkun-live-lowpoly' 'Yellow'
$made = $false
try {
    foreach ($d in @($root, "$root\segments", "$root\state", "$root\logs", "$root\incoming")) { New-Item -ItemType Directory -Force -Path $d -ErrorAction Stop | Out-Null }
    $made = $true
} catch { }
if (-not $made) {
    $alt = Join-Path $env:USERPROFILE 'agkun-live-lowpoly'
    Say ('   C:\agkun-live-lowpoly cannot be created - using ' + $alt) 'Yellow'
    $root = $alt
    foreach ($d in @($root, "$root\segments", "$root\state", "$root\logs", "$root\incoming")) { New-Item -ItemType Directory -Force -Path $d | Out-Null }
}
Say ('   OK ' + $root) 'Green'

Say '[2/6] scripts from the public mirror' 'Yellow'
foreach ($f in @('sync_lowpoly_live.py', 'start-lowpoly-live24h.bat', 'stop-lowpoly-live24h.bat', 'README.md')) {
    try { Invoke-WebRequest -Uri ($src + '/' + $f + '?t=' + $t) -UseBasicParsing -TimeoutSec 60 -OutFile (Join-Path $root $f) }
    catch { Say ('X download failed: ' + $f + ' - ' + $_.Exception.Message) 'Red'; return }
}
if (-not (Test-Path (Join-Path $root 'lowpoly-allow.txt'))) {
    try { Invoke-WebRequest -Uri ($src + '/lowpoly-allow.txt?t=' + $t) -UseBasicParsing -TimeoutSec 60 -OutFile (Join-Path $root 'lowpoly-allow.txt') }
    catch { Say 'X lowpoly-allow.txt download failed' 'Red'; return }
    Say '   OK scripts + lowpoly-allow.txt (seed 5 shorts)' 'Green'
} else {
    Say '   OK scripts (lowpoly-allow.txt already exists - kept)' 'Green'
}

Say '[3/6] config.json (where agkun-hub is on this PC)' 'Yellow'
$hub = $null
foreach ($c in @((Join-Path $env:USERPROFILE 'agkun-hub'), 'C:\agkun-hub', 'C:\Users\Win\agkun-hub')) {
    if ($c -and (Test-Path (Join-Path $c 'upload_done'))) { $hub = $c; break }
}
if (-not $hub) { $hub = Join-Path $env:USERPROFILE 'agkun-hub' }
$cfgPath = Join-Path $root 'config.json'
if (-not (Test-Path $cfgPath)) {
    $cfgObj = @{ hub = $hub; max_seconds = 41400 }
    [IO.File]::WriteAllText($cfgPath, ($cfgObj | ConvertTo-Json -Compress), (New-Object System.Text.UTF8Encoding($false)))
    Say ('   OK hub=' + $hub) 'Green'
} else {
    Say '   OK config.json already exists - kept' 'Green'
}
if (-not (Test-Path (Join-Path $root 'max_seconds.txt'))) {
    [IO.File]::WriteAllText((Join-Path $root 'max_seconds.txt'), "41400`r`n", (New-Object System.Text.UTF8Encoding($false)))
}
if (Test-Path (Join-Path $hub 'upload_done')) { Say '   OK upload_done found' 'Green' }
else { Say '   .. upload_done not found - check the hub path in config.json' 'Yellow' }

Say '[4/6] stream key (stored only on this PC)' 'Yellow'
$keyFile = Join-Path $root 'stream_key.txt'
$haveKey = $false
if (Test-Path $keyFile) {
    if ((Get-Item $keyFile).Length -gt 0) { $haveKey = $true; Say '   OK stream_key.txt already exists - kept' 'Green' }
}
if (-not $haveKey) {
    Write-Host '   Lowpoly Town (@LowpolyTownStories) YouTube Studio > LIVE > stream key - paste and Enter' -ForegroundColor Gray
    Write-Host '   (empty = add later. To test 1 hour while PC 1 is still live, paste a TEST stream key first)' -ForegroundColor Gray
    $k = Read-Host '   stream_key'
    if ($k -and $k.Trim()) {
        [IO.File]::WriteAllText($keyFile, $k.Trim(), (New-Object System.Text.UTF8Encoding($false)))
        $haveKey = $true
        Say '   OK saved (this PC only)' 'Green'
    } else {
        Say '   .. empty - the live will not start until stream_key.txt is filled' 'Yellow'
    }
}

Say '[5/6] scheduled tasks: AGKUN-Lowpoly-LiveSync (30 min) + AGKUN-Lowpoly-Live24H (at logon)' 'Yellow'
try {
    $act1 = New-ScheduledTaskAction -Execute $py -Argument ('"' + $root + '\sync_lowpoly_live.py" --base "' + $root + '" sync') -WorkingDirectory $root
    $tr1 = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(10) -RepetitionInterval (New-TimeSpan -Minutes 30)
    $set1 = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Minutes 25) -StartWhenAvailable -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
    Register-ScheduledTask -TaskName 'AGKUN-Lowpoly-LiveSync' -Action $act1 -Trigger $tr1 -Settings $set1 -Force | Out-Null

    $act2 = New-ScheduledTaskAction -Execute 'cmd.exe' -Argument ('/c "' + $root + '\start-lowpoly-live24h.bat"') -WorkingDirectory $root
    $tr2 = New-ScheduledTaskTrigger -AtLogOn
    $set2 = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -StartWhenAvailable -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
    Register-ScheduledTask -TaskName 'AGKUN-Lowpoly-Live24H' -Action $act2 -Trigger $tr2 -Settings $set2 -Force | Out-Null
    Say '   OK registered (AGKUN-Live-* and agkun-hub tasks were not touched)' 'Green'
} catch {
    Say ('X scheduled task registration failed: ' + $_.Exception.Message) 'Red'
}
try {
    $ws = New-Object -ComObject WScript.Shell
    $desk = [Environment]::GetFolderPath('Desktop')
    $l = $ws.CreateShortcut((Join-Path $desk 'Lowpoly 24H LIVE start (PC2).lnk')); $l.TargetPath = Join-Path $root 'start-lowpoly-live24h.bat'; $l.WorkingDirectory = $root; $l.Save()
    $l2 = $ws.CreateShortcut((Join-Path $desk 'Lowpoly 24H LIVE stop (PC2).lnk')); $l2.TargetPath = Join-Path $root 'stop-lowpoly-live24h.bat'; $l2.WorkingDirectory = $root; $l2.Save()
} catch { }

Say '[6/6] first sync - building segments from published shorts (a few minutes)' 'Yellow'
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
& $py (Join-Path $root 'sync_lowpoly_live.py') '--base' $root 'sync'

Say '' 'Cyan'
Say '================================================================' 'DarkCyan'
Say (' OK - Lowpoly 24H live is ready on PC 2 (' + $root + ')') 'Green'
if ($haveKey) {
    Say ' next: (1) STOP the PC 1 Lowpoly live first - one stream key must never run on two PCs' 'Cyan'
    Say '       (2) schtasks /Run /TN "AGKUN-Lowpoly-Live24H"   (or desktop shortcut: Lowpoly 24H LIVE start (PC2))' 'Cyan'
    Say '       (3) watch YouTube Studio stream health for 1 hour (dropped frames 0)' 'Cyan'
} else {
    Say (' next: put the Lowpoly Town stream key into ' + $keyFile + ' (one line)') 'Cyan'
    Say '       then: schtasks /Run /TN "AGKUN-Lowpoly-Live24H"' 'Cyan'
}
Say (' status: ' + $py + ' "' + $root + '\sync_lowpoly_live.py" --base "' + $root + '" status') 'Gray'
