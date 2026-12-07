# Personal VPN 0.1.0 — initial development preview

**MIT-licensed controller, subscription-free, self-hosted.** No third-party VPN accounts or cloud rentals. The VPN engines themselves are independently installed from their official upstream sources; no engine binaries are bundled.

| Priority | Engine | Default port | Role |
|---|---|---|---|
| Primary | WireGuard | UDP 51820 | Personal internet gateway; lawful P2P |
| Secondary | SoftEther native SSL-VPN | TCP 443 | Manual alternative |
| Tertiary | OpenVPN Community | UDP 1194 / TCP 8443 | Manual alternatives |
| Optional | Torrent port | TCP + UDP 45000 | Forward to the initial WireGuard peer only |

## What works in this development preview
- Native Windows Python/Tkinter interface without third-party Python packages.
- Official engine discovery in standard Program Files paths.
- Explicit connect/disconnect commands for user-selected trusted profiles.
- Single-peer full-tunnel WireGuard configuration validation; handshake-age query through its command interface.
- SoftEther account connection/status commands and OpenVPN GUI connection commands.
- Ubuntu 24.04 package installation plan and reviewable configuration generator; local WireGuard key generation; optional torrent port forwarding rules; OpenVPN UDP/TCP templates; manual SoftEther setup guide.
- No telemetry, accounts, payment code, embedded server credentials, or automatic downloads.

## Start
1. Extract the ZIP on your Windows PC.
2. Install Python 3 with Tcl/Tk from https://www.python.org/downloads/windows/ if it is not already installed. No pip packages are necessary.
3. Double-click `Launch-PersonalVPN.cmd`. The dashboard opens even without the VPN engines.
4. Install the official engines from their links in the dashboard. Use the setup guide to provision an **owned** Ubuntu 24.04 endpoint, then obtain profiles securely. For WireGuard service activation run the launcher as Administrator, only after reviewing the code and using trusted configurations. SoftEther and OpenVPN GUI should be operated at their normal required privilege level.
5. Read [SETUP.md](SETUP.md) for the staged installation and validation.

Windows UI, driver interactions, nftables and live networking require a real Windows machine and a real Linux endpoint. This is NOT a verified production VPN, a stand-alone VPN engine, an all-traffic kill switch, or anonymous browsing. A successful command does not establish successful routing. Automatic failover, real-time throughput graphs, a packaged EXE, client firewall automation and full leak protection remain future work. Torrent traffic must stay stopped until binding and leak tests pass.

The server can be a spare PC, laptop, or mini-PC that you own; for a different public IP, host at another location on a different internet connection with permission. A router behind CGNAT without inbound public reachability usually cannot accept these direct inbound connections. Hosting at the same home connection does **not** change the public exit IP. Electricity and internet charges can still apply.

## Source and licensing

Our original controller and configuration generator are MIT licensed (LICENSE). Preserve dependencies' own notices if you distribute them. Only separate upstream executables are invoked; none is bundled or modified in this archive.

- WireGuard Windows source (MIT repository, individual components may have separate licenses): https://github.com/WireGuard/wireguard-windows
- WireGuard Tools (GPL-2.0): https://github.com/WireGuard/wireguard-tools
- SoftEther stable (Apache-2.0; some bundled assets have separate terms): https://github.com/SoftEtherVPN/SoftEtherVPN_Stable
- OpenVPN Community (GPL-2.0 and exceptions): https://github.com/OpenVPN/openvpn
- OpenVPN GUI: https://github.com/OpenVPN/openvpn-gui
- Easy-RSA: https://github.com/OpenVPN/easy-rsa

This is a source release suitable for an eventual GitHub repository. No repository has been published. Never commit profiles, private keys, logs, passwords, or server configuration containing secrets.
