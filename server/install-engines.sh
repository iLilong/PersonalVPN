#!/usr/bin/env bash
set -euo pipefail
if [[ "${1:-}" != "--apply" ]]; then
  echo "PLAN: Ubuntu Server 24.04 LTS — apt install wireguard-tools openvpn easy-rsa softether-vpnserver nftables"
  echo "No changes made. On your owned Ubuntu server only, use sudo bash $0 --apply after review."
  exit 0
fi
[[ $EUID -eq 0 ]] || { echo 'Administrator (root) required.' >&2; exit 1; }
. /etc/os-release
[[ "${ID:-}" == ubuntu && "${VERSION_ID:-}" == 24.04 ]] || { echo "This release targets Ubuntu 24.04 only." >&2; exit 1; }
echo "Packages may automatically start their own system services. Disconnect public router port forwards during installation."
read -r -p 'Type INSTALL to proceed: ' answer
[[ "$answer" == INSTALL ]] || { echo "Cancelled"; exit 1; }
apt-get update
apt-get install wireguard-tools openvpn easy-rsa softether-vpnserver nftables python3
echo "Packages installed. No project keys or firewall rules generated; continue in SETUP.md."
