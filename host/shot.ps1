# Grab HarmonyOS screen over wireless HDC.
# Wireless debugging drops silently: HDC returns 0 but writes no file.
# So: reconnect every time, unique remote name, verify local file, retry.
# Usage: powershell -File shot.ps1 [-Out path] [-Retries n] [-Target ip:port]
# Config via env: WB_HDC (hdc.exe), WB_TARGET (ip:port), WB_OUT (default output)
# Note: IP and port change whenever wireless debugging is toggled.
# Keep all comments ASCII: Windows PowerShell 5.1 mis-parses UTF-8 comments.
param(
    [string]$Out = '',
    [int]$Retries = 3,
    [string]$Target = ''
)

$env:HTTP_PROXY = ''
$env:HTTPS_PROXY = ''
$hdc = if ($env:WB_HDC) { $env:WB_HDC } else { 'E:\Tools\HapInstaller\Release\data\flutter_assets\assets\windows\hdc.exe' }
$ipport = if ($Target) { $Target } elseif ($env:WB_TARGET) { $env:WB_TARGET } else { '192.168.1.103:36689' }
$outPath = if ($Out) { $Out } elseif ($env:WB_OUT) { $env:WB_OUT } else { 'screen.jpeg' }

if (-not (Test-Path $hdc)) { Write-Output 'ERROR: hdc.exe not found - set WB_HDC'; exit 1 }

for ($i = 1; $i -le $Retries; $i++) {
    & $hdc tconn $ipport 2>&1 | Out-Null

    $stamp  = Get-Date -Format 'HHmmssfff'
    $remote = "/data/local/tmp/wb-$stamp.jpeg"

    & $hdc -t $ipport shell "snapshot_display -f $remote" 2>&1 | Out-Null

    if (Test-Path $outPath) { Remove-Item $outPath -Force -Confirm:$false }
    & $hdc -t $ipport file recv $remote $outPath 2>&1 | Out-Null

    if ((Test-Path $outPath) -and ((Get-Item $outPath).Length -gt 10000)) {
        Write-Output ("OK attempt={0} bytes={1} path={2}" -f $i, (Get-Item $outPath).Length, $outPath)
        & $hdc -t $ipport shell "rm -f $remote" 2>&1 | Out-Null
        exit 0
    }

    Write-Output "attempt $i failed (wireless likely dropped), retrying..."
    Start-Sleep -Milliseconds 800
}

Write-Output 'ERROR: all attempts failed - check wireless debugging and port'
exit 1
