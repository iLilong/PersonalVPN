# Personal VPN 0.2.0 — Windows 11 development preview

**MIT-licensed controller, subscription-free, self-hosted.** No third-party VPN accounts or cloud rentals. The VPN engines themselves are independently installed from their official upstream sources; no engine binaries are bundled.

| Priority | Engine | Default port | Role |
|---|---|---|---|
| Primary | WireGuard | UDP 51820 | Personal internet gateway; lawful P2P |
| Secondary | SoftEther native SSL-VPN | TCP 443 | Manual alternative |
| Tertiary | OpenVPN Community | UDP 1194 / TCP 8443 | Manual alternatives |
| Optional | Torrent port | TCP + UDP 45000 | Forward to the initial WireGuard peer only |

## What works in this development preview
- Native Windows interface with bundled Python/Tk runtime in the Windows 11 x64 installer.
- Multiple profile catalog; add WireGuard .conf, import SoftEther .vpn or OpenVPN .ovpn through official engines, register existing profiles, remove application shortcuts without deleting actual VPN profiles.
- WireGuard real transfer rates sampled from existing tunnel traffic. The controller is not in the VPN data path.
- Official engine discovery in standard Program Files paths.
- Explicit connect/disconnect commands for user-selected trusted profiles.
- Single-peer full-tunnel WireGuard configuration validation; handshake-age query through its command interface.
- SoftEther account connection/status commands and OpenVPN GUI connection commands.
- Ubuntu 24.04 package installation plan and reviewable configuration generator; local WireGuard key generation; optional torrent port forwarding rules; OpenVPN UDP/TCP templates; manual SoftEther setup guide.
- No telemetry, accounts, payment code, embedded server credentials, or automatic downloads.

## Start
1. Download the Windows 11 x64 installer from this repository's Releases (if built). The app runtime is included, so a separate Python installation is not needed. The installer is unsigned; verify SHA256SUMS.txt against the release asset before use. Official VPN engine installers must still be installed separately.
2. In the dashboard, choose **Get free engine** to open the official download, then install only the protocols you need. Restart the dashboard after installing engines.
3. WireGuard: **Add .conf** registers a trusted single-peer, dual-default-route profile without copying its keys. Keep the original file in a private local folder. The file basename is the tunnel name.
4. SoftEther: **Import .vpn** imports an exported file through the official client; verify the account's actual name, server certificate and settings before registering it. **Open manager** permits manual new connection creation. **Add existing** registers a trusted account already created in the manager.
5. OpenVPN: start the official OpenVPN GUI tray application first, then **Import .ovpn**. Confirm the import in the official GUI, then register the profile's actual name without extension. Use **Add existing** for already imported profiles. Keep all profiles trusted; do not install random public VPN configurations.
6. Select a profile, stop torrenting before connecting/disconnecting, tick the safety acknowledgment, and use Connect. WireGuard service actions request UAC for the official executable only. Run normally, not as administrator. Query actual handshake and **Traffic rate** (2-second measurement of present traffic, not a benchmark); if upstream permissions deny status, use the official manager.
7. Use [SETUP.md](SETUP.md) to provision a trusted self-hosted endpoint. The server files are preserved from 0.1.0. For source-only use, install Python 3 with Tcl/Tk and double-click Launch-PersonalVPN.cmd.

## Speed and security
WireGuard is primary (native upstream engine, UDP, default MTU unless testing demonstrates a need to change it). OpenVPN UDP is usually preferable over TCP when both work. Use Ethernet where possible; choose a nearby, high-bandwidth server on a different internet connection for a different exit IP. The desktop controller is not in the packet path. Actual throughput depends on both networks, endpoint CPU, packet loss, MTU, and ISP limitations. No speed guarantee or automatic protocol failover. Torrenting requires a verified qBittorrent WireGuard interface binding and controlled disconnect tests; pause torrenting before switching. No built-in always-on kill switch. 
No live endpoint is included; a server at the same home connection has the same public exit IP. Electricity and internet still apply. 

## Source and licensing

Our original controller and configuration generator are MIT licensed (LICENSE). Preserve dependencies' own notices if you distribute them. Only separate upstream executables are invoked; none is bundled or modified in this archive.

- WireGuard Windows source (MIT repository, individual components may have separate licenses): https://github.com/WireGuard/wireguard-windows
- WireGuard Tools (GPL-2.0): https://github.com/WireGuard/wireguard-tools
- SoftEther stable (Apache-2.0; some bundled assets have separate terms): https://github.com/SoftEtherVPN/SoftEtherVPN_Stable
- OpenVPN Community (GPL-2.0 and exceptions): https://github.com/OpenVPN/openvpn
- OpenVPN GUI: https://github.com/OpenVPN/openvpn-gui
- Easy-RSA: https://github.com/OpenVPN/easy-rsa

This repository contains the public source. The GitHub Actions workflow builds a Windows 11 x64 installer and publishes a prerelease only after its offline and installer smoke checks pass. No live VPN endpoints are provided. Never commit profiles, private keys, logs, passwords, or server configuration containing secrets.
