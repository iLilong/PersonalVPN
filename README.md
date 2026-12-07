# Personal VPN 0.4.0 — Windows 11 development preview

**MIT-licensed controller, subscription-free, self-hosted.** No paid VPN accounts or cloud rentals. Optional community VPN Gate relays are separate from your private endpoint. The VPN engines themselves are independently installed from their official upstream sources; no engine binaries are bundled.

| Priority | Engine | Default port | Role |
|---|---|---|---|
| Primary | WireGuard | UDP 51820 | Personal internet gateway; lawful P2P |
| Secondary | SoftEther native SSL-VPN | TCP 443 | Manual alternative |
| Tertiary | OpenVPN Community | UDP 1194 / TCP 8443 | Manual alternatives |
| Optional | Torrent port | TCP + UDP 45000 | Forward to the initial WireGuard peer only |

## What works in this development preview
- Native Windows interface with bundled Python/Tk runtime in the Windows 11 x64 installer.
- Multiple profile catalog; add WireGuard .conf, import SoftEther .vpn or OpenVPN .ovpn through official engines, register existing profiles, remove application shortcuts without deleting actual VPN profiles.
- Double-click a public OpenVPN relay to review and automatically create/select its exact profile in the official per-user configuration folder (no manual file dialog/name entry); double-click a trusted relay to select its existing profile. SoftEther double-click copies the exact relay IP and opens its official plug-in workflow. No automatic connections.
- Optional VPN Gate public relay browser for SoftEther and OpenVPN: live official CSV refresh on demand, country/IP search, reported speed/ping/score sorting, visible logging policy, OpenVPN profile export for manual review, and the official SoftEther VPN Gate plug-in handoff.
- Local trusted directory for WireGuard and OpenVPN: registered profiles, editable country, known speed/latency and owner-confirmed P2P permission notes; filter, sort and select a profile without connecting. No public WireGuard credentials are supplied.
- WireGuard real transfer rates sampled from existing tunnel traffic. The controller is not in the VPN data path.
- Official engine discovery in standard Program Files paths.
- Explicit connect/disconnect commands for user-selected trusted profiles.
- Single-peer full-tunnel WireGuard configuration validation; handshake-age query through its command interface.
- SoftEther account connection/status commands and OpenVPN GUI connection commands.
- Ubuntu 24.04 package installation plan and reviewable configuration generator; local WireGuard key generation; optional torrent port forwarding rules; OpenVPN UDP/TCP templates; manual SoftEther setup guide.
- No telemetry, accounts, payment code, embedded server credentials, or automatic downloads. The public relay browser contacts the official VPN Gate HTTPS API only when you press Refresh; opening upstream links is explicit.

## Start
1. Download the Windows 11 x64 installer from this repository's Releases (if built). The app runtime is included, so a separate Python installation is not needed. The installer is unsigned; verify SHA256SUMS.txt against the release asset before use. Official VPN engine installers must still be installed separately.
2. In the dashboard, choose **Get free engine** to open the official download, then install only the protocols you need. Restart the dashboard after installing engines.
3. WireGuard: **Add .conf** registers a trusted single-peer, dual-default-route profile without copying its keys. Keep the original file in a private local folder. The file basename is the tunnel name.
4. SoftEther: **Import .vpn** imports an exported file through the official client; verify the account's actual name, server certificate and settings before registering it. **Open manager** permits manual new connection creation. **Add existing** registers a trusted account already created in the manager.
5. OpenVPN: start the official OpenVPN GUI tray application first, then **Import .ovpn**. Confirm the import in the official GUI, then register the profile's actual name without extension. Use **Add existing** for already imported profiles. Keep all profiles trusted; do not install random public VPN configurations.
6. Select a profile, stop torrenting before connecting/disconnecting, tick the safety acknowledgment, and use Connect. WireGuard service actions request UAC for the official executable only. Run normally, not as administrator. Query actual handshake and **Traffic rate** (2-second measurement of present traffic, not a benchmark); if upstream permissions deny status, use the official manager.
7. Use [SETUP.md](SETUP.md) to provision a trusted self-hosted endpoint. The server files are preserved from 0.1.0. For source-only use, install Python 3 with Tcl/Tk and double-click Launch-PersonalVPN.cmd.

## Relay directories

Click **Browse relay directories** on the dashboard.

### VPN Gate (SoftEther / OpenVPN)
1. Click **Refresh public list** to request the project’s official HTTPS CSV list. Filter by country, relay hostname or IP. Sort by published score, speed, ping or country; view logging and whether an OpenVPN configuration is listed. These are directory-reported metrics, not measurements from your computer; this CSV is a subset, not proof that every server supports SoftEther.
2. SoftEther: use **Get SoftEther + VPN Gate** to obtain the official free client with the VPN Gate plug-in. Install **SoftEther VPN Client**; leave the volunteer relay service disabled unless you intend to host a public relay. Choose **SoftEther • official client** and double-click the row to copy the exact selected IP and open the official manager after confirmation, or use **Copy selected relay** and **Open SoftEther manager**. Open the plug-in’s live relay list, locate the chosen server, verify it, then connect manually. See the official [SoftEther guide](https://www.vpngate.net/en/howto_softether.aspx).
3. OpenVPN: choose **OpenVPN • add + select**, double-click a row, review its active options and confirm. The application validates and writes the unchanged profile into the current user’s official OpenVPN GUI config folder (PersonalVPN-Relays subfolder), automatically registers it as public and selects it on the dashboard. No file dialog or manual profile name is required. Existing profiles are never overwritten; identical profiles are reused. The OpenVPN GUI can rescan when you open its tray menu. Connect separately after verifying certificate/settings and stopping torrents and other VPNs. **Save OpenVPN .ovpn for review** remains available for manual export. Export is restricted to a simple inline-only configuration with matching relay address; unsupported formats are rejected. If rejected, use the [official VPN Gate site](https://www.vpngate.net/en/) or [OpenVPN guide](https://www.vpngate.net/en/howto_openvpn.aspx). Inspect the saved configuration's certificates, server identity, routing and crypto settings before importing through the OpenVPN card. Never weaken certificate or cipher checks to make a public relay connect. The format check is not a security audit. The double-click flow adds a public profile only after explicit review and confirmation; it never activates a public profile automatically. Auto-added public profiles are excluded from the trusted directory. A public profile edited on disk cannot be connected using the dashboard; choose a fresh relay. Custom external/network config folders use manual import instead.
4. Public volunteer relays are not your own servers. [VPN Gate's anti-abuse policy](https://www.vpngate.net/en/about_abuse.aspx) describes logging; the relay operator may inspect traffic. Do not assume P2P permission, anonymity, leak protection, availability, or a particular country. Stop torrents and other VPNs before switching; keep lawful P2P on a verified trusted WireGuard endpoint.

### Trusted relays (WireGuard / OpenVPN)
1. Register your own or explicitly authorized profiles via the main dashboard. WireGuard requires the server operator to authorize your individual public key; VPN Gate does not offer WireGuard. Do not download shared private keys from strangers.
2. Open the **Trusted relays** tab and select **Refresh registered profiles**. Edit the selected profile’s country, known Mbps and latency (optional), and mark P2P permission only when the operator has explicitly confirmed it. These are manually entered notes, not verified or live measurements. Filter or sort, then double-click a row (or **Select on dashboard**) to choose the actual profile. Connect separately after your normal safety checks.
3. The metadata is stored on this computer in %LOCALAPPDATA%/PersonalVPN/relays.json, with no configuration files, passwords or keys in that metadata. Removing a shortcut resets its relay metadata. Existing profiles from 0.3.0 are preserved. The directory is initially empty until you register your own profiles; it is not a free public WireGuard provider and does not provision server peers.

## Speed and security
WireGuard is primary (native upstream engine, UDP, default MTU unless testing demonstrates a need to change it). OpenVPN UDP is usually preferable over TCP when both work. Use Ethernet where possible; choose a nearby, high-bandwidth server on a different internet connection for a different exit IP. The desktop controller is not in the packet path. Actual throughput depends on both networks, endpoint CPU, packet loss, MTU, and ISP limitations. No speed guarantee or automatic protocol failover. Torrenting requires a verified qBittorrent WireGuard interface binding and controlled disconnect tests; pause torrenting before switching. No built-in always-on kill switch. 
No private live endpoint is included; a server at the same home connection has the same public exit IP. Electricity and internet still apply. 

## Source and licensing

Our original controller and configuration generator are MIT licensed (LICENSE). Preserve dependencies' own notices if you distribute them. Only separate upstream executables are invoked; none is bundled or modified in this archive.

- WireGuard Windows source (MIT repository, individual components may have separate licenses): https://github.com/WireGuard/wireguard-windows
- WireGuard Tools (GPL-2.0): https://github.com/WireGuard/wireguard-tools
- SoftEther stable (Apache-2.0; some bundled assets have separate terms): https://github.com/SoftEtherVPN/SoftEtherVPN_Stable
- OpenVPN Community (GPL-2.0 and exceptions): https://github.com/OpenVPN/openvpn
- OpenVPN GUI: https://github.com/OpenVPN/openvpn-gui
- Easy-RSA: https://github.com/OpenVPN/easy-rsa

This repository contains the public source. The GitHub Actions workflow builds a Windows 11 x64 installer and publishes a prerelease only after its offline and installer smoke checks pass. No private live VPN endpoint is provided; optional public relays are listed by the external VPN Gate service. Never commit profiles, private keys, logs, passwords, or server configuration containing secrets.
