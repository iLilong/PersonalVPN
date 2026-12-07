"""Generate a reviewable configuration bundle on an owned Ubuntu server.

This tool does not install packages, enable routing, change firewall rules, or
start services. It runs WireGuard's key generator locally only when invoked,
creates a new 0700 directory, and writes secret-bearing files with mode 0600.
"""
from __future__ import annotations
import argparse
import ipaddress
import os
from pathlib import Path
import re
import shutil
import subprocess

TUNNELS = ("pvwg0", "pvovpn0", "pvovpn1")
IFACE = re.compile(r"[A-Za-z0-9_.-]{1,15}\Z")
HOST = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?\Z")
def validate(endpoint: str, wan: str) -> None:
    if not HOST.fullmatch(endpoint) or ".." in endpoint:
        raise ValueError("Endpoint must be a public IPv4 address or DNS hostname, without port.")
    try:
        addr = ipaddress.ip_address(endpoint)
        if addr.version != 4:
            raise ValueError("Only a public IPv4 endpoint is supported.")
        if not addr.is_global:
            raise ValueError("Use the public IPv4 address or public DNS name, not a private address.")
    except ValueError as err:
        if re.fullmatch(r"[0-9.]+", endpoint):
            raise err
    if not IFACE.fullmatch(wan) or wan in (*TUNNELS, "lo", ".", "..") or wan.startswith("-"):
        raise ValueError("Invalid physical outbound interface name.")

def wireguard(endpoint: str, server_key: str, server_pub: str, client_key: str, client_pub: str, psk: str) -> tuple[str, str]:
    server = f"""# Personal VPN: single device.
[Interface]
Address = 10.66.66.1/24, fd66:66:66::1/64
ListenPort = 51820
PrivateKey = {server_key}

[Peer]
PublicKey = {client_pub}
PresharedKey = {psk}
AllowedIPs = 10.66.66.2/32, fd66:66:66::2/128
"""
    client = f"""[Interface]
PrivateKey = {client_key}
Address = 10.66.66.2/32, fd66:66:66::2/128
DNS = 1.1.1.1, 1.0.0.1

[Peer]
PublicKey = {server_pub}
PresharedKey = {psk}
Endpoint = {endpoint}:51820
AllowedIPs = 0.0.0.0/0, ::/0
PersistentKeepalive = 25
"""
    return server, client

def firewall(wan: str, torrent_forward: bool) -> str:
    # These tables are dedicated to this project; existing firewall rules are preserved.
    # Forwarding remains subject to any other host base chains.
    ifs = '{ "pvwg0", "pvovpn0", "pvovpn1" }'
    ranges = "{ 10.66.66.0/24, 10.67.0.0/24, 10.67.1.0/24 }"
    dnat = ""
    incoming = ""
    if torrent_forward:
        for proto in ("tcp", "udp"):
            dnat += f'    iifname "{wan}" {proto} dport 45000 dnat to 10.66.66.2:45000\n'
            incoming += f'    iifname "{wan}" oifname "pvwg0" ip daddr 10.66.66.2 {proto} dport 45000 ct status dnat accept\n'
    return f"""# Review before installing. Do NOT flush the host's firewall.
table ip personal_vpn {{
  chain prerouting {{
    type nat hook prerouting priority dstnat; policy accept;
{dnat.rstrip()}
  }}
  chain postrouting {{
    type nat hook postrouting priority srcnat; policy accept;
    iifname {ifs} oifname "{wan}" ip saddr {ranges} masquerade
  }}
  chain forward {{
    type filter hook forward priority filter; policy accept;
    # Isolate VPN clients from private LANs and each other.
    iifname {ifs} ip daddr {{ 0.0.0.0/8, 10.0.0.0/8, 100.64.0.0/10, 127.0.0.0/8, 169.254.0.0/16, 172.16.0.0/12, 192.168.0.0/16, 224.0.0.0/4, 240.0.0.0/4 }} drop
    iifname "pvwg0" ip saddr != 10.66.66.0/24 drop
    iifname "pvovpn0" ip saddr != 10.67.0.0/24 drop
    iifname "pvovpn1" ip saddr != 10.67.1.0/24 drop
    iifname {ifs} oifname "{wan}" accept
    iifname {ifs} drop
    iifname "{wan}" oifname {ifs} ct state established,related accept
{incoming.rstrip()}
    oifname {ifs} drop
  }}
  chain input {{
    type filter hook input priority filter; policy accept;
    iifname {ifs} drop
  }}
}}
table ip6 personal_vpn6 {{
  chain forward {{
    type filter hook forward priority filter; policy accept;
    iifname {ifs} drop
    oifname {ifs} drop
  }}
  chain input {{
    type filter hook input priority filter; policy accept;
    iifname {ifs} drop
  }}
}}
"""

def openvpn_config(protocol: str) -> str:
    tcp = protocol == "tcp"
    subnet = "10.67.1.0" if tcp else "10.67.0.0"
    ipv6 = "fd67:1::/64" if tcp else "fd67:0::/64"
    return f"""# Requires a local CA, server certificate/key and TLS-crypt key.
port {8443 if tcp else 1194}
proto {"tcp4-server" if tcp else "udp4"}
dev {"pvovpn1" if tcp else "pvovpn0"}
dev-type tun
topology subnet
server {subnet} 255.255.255.0
server-ipv6 {ipv6}
push "redirect-gateway def1 ipv6"
push "dhcp-option DNS 1.1.1.1"
push "dhcp-option DNS 1.0.0.1"
push "block-outside-dns"
block-ipv6
ca /etc/openvpn/server/pv-ca.crt
cert /etc/openvpn/server/pv-server.crt
key /etc/openvpn/server/pv-server.key
tls-crypt /etc/openvpn/server/pv-tls-crypt.key
dh none
tls-version-min 1.2
data-ciphers AES-256-GCM:AES-128-GCM:CHACHA20-POLY1305
verify-client-cert require
remote-cert-tls client
keepalive 10 60
persist-key
persist-tun
user nobody
group nogroup
verb 3
"""

def openvpn_client(endpoint: str, protocol: str) -> str:
    tcp = protocol == "tcp"
    return f"""# Template ONLY. Insert the device certificate, key, CA, and tls-crypt contents.
client
dev tun
proto {"tcp4-client" if tcp else "udp4"}
remote {endpoint} {8443 if tcp else 1194}
resolv-retry infinite
nobind
persist-key
persist-tun
remote-cert-tls server
verify-x509-name personal-vpn name
tls-version-min 1.2
data-ciphers AES-256-GCM:AES-128-GCM:CHACHA20-POLY1305
auth-nocache
block-outside-dns
verb 3
<ca>
REPLACE_WITH_CA_CERTIFICATE
</ca>
<cert>
REPLACE_WITH_DEVICE_CERTIFICATE
</cert>
<key>
REPLACE_WITH_DEVICE_PRIVATE_KEY
</key>
<tls-crypt>
REPLACE_WITH_TLS_CRYPT_KEY
</tls-crypt>
"""

def key(arg: str, input_key: str | None = None) -> str:
    return subprocess.run(["wg", arg], input=input_key, text=True, capture_output=True, check=True).stdout.strip()

def save(path: Path, content: str) -> None:
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8", newline="\n") as f:
        f.write(content)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--endpoint", required=True, help="Public IPv4 or public DNS hostname")
    p.add_argument("--wan", required=True, help="Outbound Linux interface, e.g. enp3s0")
    p.add_argument("--out", type=Path, required=True, help="New directory (must not exist)")
    p.add_argument("--torrent-forward", action="store_true", help="Forward TCP/UDP 45000 exclusively to the WireGuard device")
    p.add_argument("--generate", action="store_true", help="Actually create keys and configuration files")
    args = p.parse_args()
    try:
        validate(args.endpoint, args.wan)
        if args.out.exists():
            raise ValueError("Output directory exists; refusing to overwrite any files.")
        print("Endpoint:", args.endpoint, "| WAN:", args.wan, "| torrent port:", "45000" if args.torrent_forward else "disabled")
        if not args.generate:
            print("PLAN ONLY. Add --generate on your actual server to generate private keys.")
            return
        if not shutil.which("wg"):
            raise ValueError("Install Ubuntu's wireguard-tools package first.")
        sk, ck, psk = key("genkey"), key("genkey"), key("genpsk")
        sp, cp = key("pubkey", sk + "\n"), key("pubkey", ck + "\n")
        s, c = wireguard(args.endpoint, sk, sp, ck, cp, psk)
        args.out.mkdir(mode=0o700, parents=False)
        for filename, contents in {
            "pvwg0.conf": s, "personal-vpn.conf": c,
            "personal-vpn.nft": firewall(args.wan,args.torrent_forward),
            "pv-udp.conf": openvpn_config("udp"), "pv-tcp.conf": openvpn_config("tcp"),
            "personal-vpn-udp.ovpn.template": openvpn_client(args.endpoint,"udp"),
            "personal-vpn-tcp.ovpn.template": openvpn_client(args.endpoint,"tcp"),
        }.items():
            save(args.out / filename, contents)
        print("Configuration written. Private files must stay secret. Review SETUP.md before installation.")
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        p.error(str(exc) if not isinstance(exc, subprocess.CalledProcessError) else "WireGuard key generation failed.")
if __name__ == "__main__":
    main()
