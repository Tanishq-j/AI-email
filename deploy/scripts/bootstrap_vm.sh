#!/bin/bash
# Maileo Production VM Bootstrap Script (Spec 06 §7)
# Idempotent host setup for Debian 12 / Ubuntu 22.04 LTS on GCP
# Run as root or with sudo: sudo ./bootstrap_vm.sh

set -euo pipefail

echo "=========================================================="
echo "Starting Maileo Host System Bootstrap"
echo "=========================================================="

export DEBIAN_FRONTEND=noninteractive

# 1. Update system packages
echo "Step 1: Updating apt repositories..."
apt-get update -y
apt-get upgrade -y

# 2. Install essential dependencies
echo "Step 2: Installing core packages..."
apt-get install -y \
    apt-transport-https \
    ca-certificates \
    curl \
    gnupg \
    lsb-release \
    ufw \
    unattended-upgrades \
    jq \
    age \
    cron

# 3. Configure Docker Official Repository & Install
if ! command -v docker >/dev/null 2>&1; then
    echo "Step 3: Installing Docker Engine..."
    install -m 0755 -d /etc/apt/keyrings
    curl -fsSL https://download.docker.com/linux/$(lsb_release -is | tr '[:upper:]' '[:lower:]')/gpg | gpg --dearmor -o /etc/apt/keyrings/docker.gpg
    chmod a+r /etc/apt/keyrings/docker.gpg

    echo \
      "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/$(lsb_release -is | tr '[:upper:]' '[:lower:]') \
      $(lsb_release -cs) stable" | tee /etc/apt/sources.list.d/docker.list > /dev/null

    apt-get update -y
    apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
fi

systemctl enable docker
systemctl start docker

# 4. Create deploy user (maileo)
echo "Step 4: Creating maileo deploy user..."
if ! id -u maileo >/dev/null 2>&1; then
    useradd -m -s /bin/bash maileo
    usermod -aG docker maileo
fi

# 5. Configure Swap File (2GB swap with swappiness=10)
SWAP_FILE="/swapfile"
if [ ! -f "${SWAP_FILE}" ]; then
    echo "Step 5: Allocating 2GB swap space..."
    fallocate -l 2G "${SWAP_FILE}" || dd if=/dev/zero of="${SWAP_FILE}" bs=1M count=2048
    chmod 600 "${SWAP_FILE}"
    mkswap "${SWAP_FILE}"
    swapon "${SWAP_FILE}"
    echo "${SWAP_FILE} none swap sw 0 0" >> /etc/fstab
    sysctl vm.swappiness=10
    echo "vm.swappiness=10" >> /etc/sysctl.conf
fi

# 6. Configure UFW Firewall (Only 22, 80, 443 allowed from outside)
echo "Step 6: Hardening firewall rules with UFW..."
ufw default deny incoming
ufw default allow outgoing
ufw allow 22/tcp comment 'SSH'
ufw allow 80/tcp comment 'Caddy HTTP'
ufw allow 443/tcp comment 'Caddy HTTPS'
echo "y" | ufw enable || true

# 7. Create Application Directory Layout
echo "Step 7: Creating /opt/maileo directory layout..."
mkdir -p /opt/maileo/backups/daily
mkdir -p /opt/maileo/backups/snapshots
mkdir -p /var/lib/maileo
chown -R maileo:maileo /opt/maileo /var/lib/maileo
chmod 750 /opt/maileo

# 8. Install System Metrics Timer
echo "Step 8: Configuring systemd metrics collection timer..."
cat << 'EOF' > /etc/systemd/system/maileo-metrics.service
[Unit]
Description=Maileo Host Metrics Collector
After=network.target

[Service]
Type=oneshot
User=root
ExecStart=/opt/maileo/deploy/scripts/metrics.sh
EOF

cat << 'EOF' > /etc/systemd/system/maileo-metrics.timer
[Unit]
Description=Run Maileo Metrics Collector every minute

[Timer]
OnBootSec=1min
OnUnitActiveSec=1min
AccuracySec=10s

[Install]
WantedBy=timers.target
EOF

systemctl daemon-reload
systemctl enable --now maileo-metrics.timer

echo "=========================================================="
echo "Host bootstrap completed successfully."
echo "Deploy user: maileo"
echo "Deploy dir:  /opt/maileo"
echo "=========================================================="
