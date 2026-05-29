$ErrorActionPreference = "Stop"

$HostName = "143.198.209.115"
$Remote = @'
set -u
echo "=== SCAFFOLD DO runner repair $(date -Is) ==="
echo "--- host ---"
hostname || true
uptime || true
free -h || true
df -h / /home /var/lib/docker 2>/dev/null || df -h || true

echo "--- runner services before ---"
systemctl status 'actions.runner.*' --no-pager || true

echo "--- recent runner logs ---"
journalctl -u 'actions.runner.*' -n 120 --no-pager || true

echo "--- oom / docker kernel evidence ---"
dmesg -T 2>/dev/null | egrep -i 'oom|killed process|out of memory|docker|runner' | tail -80 || true

echo "--- docker / port 5432 before ---"
docker ps -a --format 'table {{.ID}}\t{{.Names}}\t{{.Status}}\t{{.Ports}}' 2>/dev/null || true
ss -ltnp 'sport = :5432' 2>/dev/null || true

echo "--- remove stale containers publishing 5432 ---"
docker ps -aq --filter "publish=5432" 2>/dev/null | xargs -r docker rm -f || true

echo "--- prune only stopped containers/networks ---"
docker container prune -f 2>/dev/null || true
docker network prune -f 2>/dev/null || true

echo "--- ensure actions user can use docker ---"
id actions || true
usermod -aG docker actions || true

echo "--- restart runner services ---"
systemctl daemon-reload || true
systemctl enable 'actions.runner.*' || true
systemctl restart 'actions.runner.*' || true
sleep 5

echo "--- runner services after ---"
systemctl status 'actions.runner.*' --no-pager || true

echo "--- docker / port 5432 after ---"
docker ps -a --format 'table {{.ID}}\t{{.Names}}\t{{.Status}}\t{{.Ports}}' 2>/dev/null || true
ss -ltnp 'sport = :5432' 2>/dev/null || true

echo "=== repair complete $(date -Is) ==="
'@

$TempFile = Join-Path $env:TEMP "repair_scaffold_do_runner.sh"
$RemoteFile = "/root/repair_scaffold_do_runner.sh"
$Utf8NoBom = [System.Text.UTF8Encoding]::new($false)
[System.IO.File]::WriteAllText($TempFile, ($Remote -replace "`r?`n", "`n"), $Utf8NoBom)

try {
  Write-Host "SCAFFOLD DigitalOcean runner repair" -ForegroundColor Cyan
  Write-Host "Target: root@$HostName"
  Write-Host "Step A uploads the repair script. Enter Droplet root password if SCP asks." -ForegroundColor Yellow
  Write-Host ""
  scp `
    -o ConnectTimeout=15 `
    -o ServerAliveInterval=10 `
    -o ServerAliveCountMax=2 `
    -o PreferredAuthentications=password `
    -o PubkeyAuthentication=no `
    -o StrictHostKeyChecking=accept-new `
    $TempFile "root@${HostName}:$RemoteFile"
  if ($LASTEXITCODE -ne 0) {
    Write-Host "FAILED: scp repair script exited with $LASTEXITCODE" -ForegroundColor Red
    return
  }

  Write-Host ""
  Write-Host "Step B runs the repair script. Enter Droplet root password again if SSH asks." -ForegroundColor Yellow
  Write-Host ""
  ssh `
    -o ConnectTimeout=15 `
    -o ServerAliveInterval=10 `
    -o ServerAliveCountMax=2 `
    -o PreferredAuthentications=password `
    -o PubkeyAuthentication=no `
    -o StrictHostKeyChecking=accept-new `
    "root@$HostName" "chmod 700 $RemoteFile && bash $RemoteFile; rc=`$?; rm -f $RemoteFile; exit `$rc"
  if ($LASTEXITCODE -ne 0) {
    Write-Host "FAILED: ssh repair exited with $LASTEXITCODE" -ForegroundColor Red
  } else {
    Write-Host "Repair command finished." -ForegroundColor Green
  }
}
finally {
  Remove-Item -LiteralPath $TempFile -Force -ErrorAction SilentlyContinue
  Write-Host ""
  Read-Host "Press Enter to close this window"
}
