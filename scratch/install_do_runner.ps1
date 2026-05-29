param(
  [string]$Repo = "Pruek-Sang/scaffold",
  [string]$HostName = "143.198.209.115",
  [string]$RunnerName = "scaffold-do-sgp1-runner",
  [string]$RunnerLabels = "stable-ci,docker",
  [string]$RunnerVersion = "2.334.0",
  [switch]$PasswordAuth
)

$ErrorActionPreference = "Stop"

$TempFile = Join-Path $env:TEMP "bootstrap_scaffold_do_runner.sh"

function ConvertTo-BashQuotedString {
  param([Parameter(Mandatory = $true)][string]$Value)
  return "'" + $Value.Replace("'", "'`"`"'`"'") + "'"
}

function Stop-WithFailure {
  param([Parameter(Mandatory = $true)][string]$Message)
  Write-Host "FAILED: $Message" -ForegroundColor Red
  exit 1
}

try {
  Write-Host "SCAFFOLD DigitalOcean runner bootstrap" -ForegroundColor Cyan
  Write-Host "Target: root@$HostName"
  Write-Host "Repo:   $Repo"
  Write-Host ""
  Write-Host "Fetching one-time GitHub runner registration token..."

  $Token = gh api -X POST "repos/$Repo/actions/runners/registration-token" --jq .token
  if ([string]::IsNullOrWhiteSpace($Token)) {
    Stop-WithFailure "Could not get GitHub runner registration token. Check gh auth."
  }

  $Template = @'
#!/usr/bin/env bash
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive

RUNNER_TOKEN=__TOKEN_Q__
REPO_URL=__REPO_URL_Q__
RUNNER_NAME=__RUNNER_NAME_Q__
RUNNER_LABELS=__RUNNER_LABELS_Q__
RUNNER_VERSION=__RUNNER_VERSION_Q__

cleanup() {
  rm -f /root/bootstrap_scaffold_do_runner.sh || true
}
trap cleanup EXIT

echo '[1/9] Installing base packages...'
apt-get update
apt-get install -y curl git jq tar unzip ca-certificates sudo gnupg lsb-release build-essential python3 python3-pip python3-venv

echo '[2/9] Installing GitHub CLI if needed...'
if ! command -v gh >/dev/null 2>&1; then
  mkdir -p -m 755 /etc/apt/keyrings
  curl -fsSL https://cli.github.com/packages/githubcli-archive-keyring.gpg | tee /etc/apt/keyrings/githubcli-archive-keyring.gpg >/dev/null
  chmod go+r /etc/apt/keyrings/githubcli-archive-keyring.gpg
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/githubcli-archive-keyring.gpg] https://cli.github.com/packages stable main" | tee /etc/apt/sources.list.d/github-cli.list >/dev/null
  apt-get update
  apt-get install -y gh
fi

echo '[3/9] Installing Docker if needed...'
if ! command -v docker >/dev/null 2>&1; then
  curl -fsSL https://get.docker.com | sh
fi
systemctl enable docker >/dev/null 2>&1 || true
systemctl start docker >/dev/null 2>&1 || true

echo '[4/9] Creating actions user...'
if ! id -u actions >/dev/null 2>&1; then
  useradd -m -s /bin/bash actions
fi
usermod -aG docker actions

echo '[5/9] Preparing runner directory...'
mkdir -p /home/actions/actions-runner
chown -R actions:actions /home/actions/actions-runner

echo '[6/9] Downloading GitHub Actions runner...'
cd /home/actions/actions-runner
if [ ! -f ./config.sh ]; then
  tarball="actions-runner-linux-x64-${RUNNER_VERSION}.tar.gz"
  url="https://github.com/actions/runner/releases/download/v${RUNNER_VERSION}/${tarball}"
  curl -L -o "${tarball}" "${url}"
  tar xzf "${tarball}"
fi
chown -R actions:actions /home/actions/actions-runner

echo '[7/9] Installing runner OS dependencies...'
/home/actions/actions-runner/bin/installdependencies.sh || true

echo '[8/9] Configuring runner...'
cd /home/actions/actions-runner
./svc.sh stop >/dev/null 2>&1 || true
./svc.sh uninstall >/dev/null 2>&1 || true
sudo -u actions -H env \
  RUNNER_TOKEN="$RUNNER_TOKEN" \
  REPO_URL="$REPO_URL" \
  RUNNER_NAME="$RUNNER_NAME" \
  RUNNER_LABELS="$RUNNER_LABELS" \
  bash <<'RUNNER_CONFIG'
set -euo pipefail
cd /home/actions/actions-runner
if [ -f .runner ]; then
  ./config.sh remove --unattended --token "${RUNNER_TOKEN}" || true
  rm -f .runner .credentials .credentials_rsaparams
fi
./config.sh --url "${REPO_URL}" --token "${RUNNER_TOKEN}" --name "${RUNNER_NAME}" --labels "${RUNNER_LABELS}" --work _work --unattended --replace
RUNNER_CONFIG
unset RUNNER_TOKEN

echo '[9/9] Installing and starting runner service...'
cd /home/actions/actions-runner
./svc.sh install actions
./svc.sh start
./svc.sh status || true

echo 'DONE: scaffold-do-sgp1-runner installed and started.'
'@

  $RemoteScript = $Template
  $RemoteScript = $RemoteScript.Replace("__TOKEN_Q__", (ConvertTo-BashQuotedString $Token))
  $RemoteScript = $RemoteScript.Replace("__REPO_URL_Q__", (ConvertTo-BashQuotedString "https://github.com/$Repo"))
  $RemoteScript = $RemoteScript.Replace("__RUNNER_NAME_Q__", (ConvertTo-BashQuotedString $RunnerName))
  $RemoteScript = $RemoteScript.Replace("__RUNNER_LABELS_Q__", (ConvertTo-BashQuotedString $RunnerLabels))
  $RemoteScript = $RemoteScript.Replace("__RUNNER_VERSION_Q__", (ConvertTo-BashQuotedString $RunnerVersion))
  $RemoteScript = $RemoteScript -replace "`r?`n", "`n"
  $Utf8NoBom = [System.Text.UTF8Encoding]::new($false)
  [System.IO.File]::WriteAllText($TempFile, $RemoteScript, $Utf8NoBom)

  Write-Host ""
  Write-Host "Step A: uploading bootstrap script. Enter Droplet root password when asked." -ForegroundColor Yellow
  $SshOptions = @("-o", "StrictHostKeyChecking=accept-new")
  if ($PasswordAuth) {
    $SshOptions += @("-o", "PreferredAuthentications=password", "-o", "PubkeyAuthentication=no")
  }
  scp @SshOptions $TempFile "root@${HostName}:/root/bootstrap_scaffold_do_runner.sh"
  if ($LASTEXITCODE -ne 0) {
    Stop-WithFailure "scp failed with exit code $LASTEXITCODE"
  }

  Write-Host ""
  Write-Host "Step B: running bootstrap script. Enter Droplet root password again when asked." -ForegroundColor Yellow
  ssh @SshOptions "root@$HostName" "chmod 700 /root/bootstrap_scaffold_do_runner.sh && bash /root/bootstrap_scaffold_do_runner.sh"
  if ($LASTEXITCODE -ne 0) {
    Stop-WithFailure "ssh/bootstrap failed with exit code $LASTEXITCODE"
  }

  Write-Host ""
  Write-Host "Checking GitHub runner list..." -ForegroundColor Cyan
  gh api "repos/$Repo/actions/runners" --jq '.runners[] | {name,status,busy,labels:[.labels[].name]}'
  Write-Host ""
  Write-Host "Installer finished." -ForegroundColor Green
}
catch {
  Write-Host ""
  Write-Host "FAILED: $($_.Exception.Message)" -ForegroundColor Red
}
finally {
  Remove-Item -LiteralPath $TempFile -Force -ErrorAction SilentlyContinue
  Write-Host ""
  Read-Host "Press Enter to close this window"
}
