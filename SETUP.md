# Setup and verification: owned Ubuntu 24.04 server + Windows client

## A. Establish the endpoint first

You need an owned Ubuntu 24.04 LTS computer, preferably dedicated to VPN use, with local physical console access and current patches. Do not replace an existing OS or firewall. Use Ethernet and a DHCP reservation/static private address on the router. The endpoint needs a public IPv4 or DNS name with an A record resolving to it (avoid an AAAA-only endpoint), inbound reachability, and permission from the network owner. CGNAT, carrier blocks, dynamic IP or a firewall may prevent incoming VPN sessions. Check these before configuring; never open SSH to the internet merely for this setup. If hosted on the same home ISP as your torrent client, the exit public IP is the same. An independently located server gives a different exit IP.

Reserve these ports on the router but DO NOT enable port forwards until the services are hardened and individually tested on a controlled network.

| Router public port | Map to server | Use |
|---|---|---|
| UDP 51820 | UDP 51820 | WireGuard |
| TCP 443 | TCP 443 | SoftEther |
| UDP 1194 | UDP 1194 | OpenVPN |
| TCP 8443 | TCP 8443 | OpenVPN backup |
| TCP and UDP 45000 (optional) | TCP and UDP 45000 | Incoming torrent peers via WireGuard |

Check the server's route and interface with `ip -4 route show default`; do not guess the name. Check port conflicts with `sudo ss -lntup`. Verify none of the tunnel subnets overlap existing networks: 10.66.66.0/24, 10.67.0.0/24, 10.67.1.0/24 and the SoftEther separate subnet. This preview targets one client on WireGuard only. It does not implement a public VPN service.

## B. Install server packages (review first)

Transfer the source folder to the owned Ubuntu machine. In a local terminal:

```bash
bash server/install-engines.sh
# Review the plan, then if correct:
sudo bash server/install-engines.sh --apply
```

APT installs packages from Ubuntu repositories. Package post-installation can start services. Keep internet-facing port forwards closed. Confirm SoftEther package and service version; do not use obsolete or unpatched VPN engines. Use Ubuntu security updates and review upstream advisories.

## C. Generate WireGuard and OpenVPN templates

Example only: substitute your real public DNS name and interface. The first command is a plan and does not produce keys. Run the second on your Linux host (NOT in a browser or public CI runner).

```bash
python3 server/prepare.py --endpoint vpn.your-domain.example --wan enp3s0 --out private --torrent-forward
python3 server/prepare.py --endpoint vpn.your-domain.example --wan enp3s0 --out private --torrent-forward --generate
```

Omit `--torrent-forward` if you don't need inbound seeding connections. The generator creates a unique server key pair, unique client key pair and preshared key with local `wg`. No keys are pre-generated or shared. The fresh directory is mode 0700; files mode 0600. Review them without displaying keys on a shared screen. A second invocation refuses an existing directory.

Files: `pvwg0.conf` (server), `personal-vpn.conf` (client), `personal-vpn.nft` (reviewable nftables rules), independent OpenVPN UDP/TCP server and client templates. The client uses IPv4 NAT and an IPv6 tunnel route with IPv6 forwarding intentionally blocked. DNS defaults to 1.1.1.1 and 1.0.0.1 via the tunnel; replace with trusted public DNS as desired. This is not verified leak protection.

## D. Firewall and forwarding — supervised installation

Review **all** existing firewall rules and back them up privately before any changes. Use the local console. Never blindly flush an existing firewall or apply new rules on a production/shared server. The generated nftables rules use only two project table names; they deny traffic to the host from WireGuard and OpenVPN clients, restrict VPN forwarding to the WAN, deny private-LAN destinations, block tunneled IPv6, NAT IPv4 and optionally forward the torrent port to 10.66.66.2. They do NOT replace or secure the host's inbound firewall. SoftEther's user-space NAT needs separate LAN isolation (see F).

```bash
sudo nft list tables
sudo nft -c -f private/personal-vpn.nft
```

Proceed only when syntax check passes, both table names are absent, and you have reviewed current firewall compatibility. On the dedicated host configure an inbound default-deny firewall, allowing the four VPN listeners only, plus local management as necessary. A firewall such as UFW also requires scoped forwarding allow rules for the three VPN interfaces to the physical WAN and, if requested, a DNAT forwarding allow for destination 10.66.66.2 port 45000 (TCP/UDP); its existing forward policy may otherwise drop traffic. Do not permit general forwarding or expose extra ports. Verify there is a trusted local console before applying any firewall changes. Existing firewall reloads that flush the ruleset could remove the project tables; test and review your host firewall persistence before trusting this design.

The following installs project-owned files (stop if any target already exists; don't overwrite). Review the supplied unit before enabling it:
```bash
sudo install -d -m 700 /etc/personal-vpn
sudo install -m 600 private/personal-vpn.nft /etc/personal-vpn/personal-vpn.nft
sudo install -m 644 server/personal-vpn-firewall.service /etc/systemd/system/personal-vpn-firewall.service
sudo systemctl daemon-reload
sudo systemctl enable --now personal-vpn-firewall.service
sudo systemctl status personal-vpn-firewall.service
```

IPv4 routing must be enabled for a forwarding VPN. First inspect `sysctl net.ipv4.ip_forward`. On the dedicated host, once the firewall is verified, create the new file `/etc/sysctl.d/90-personal-vpn.conf` with `net.ipv4.ip_forward=1` (do not overwrite other settings), and apply it using `sudo sysctl -p /etc/sysctl.d/90-personal-vpn.conf`. This changes host-wide behavior.

### Start WireGuard

Install the newly generated server config with permission 0600 at `/etc/wireguard/pvwg0.conf`. Create the systemd override `sudo systemctl edit wg-quick@pvwg0.service` with:

```ini
[Unit]
BindsTo=personal-vpn-firewall.service
After=personal-vpn-firewall.service
```

Then `sudo systemctl enable --now wg-quick@pvwg0.service` and check `sudo wg show pvwg0` and `sudo systemctl status wg-quick@pvwg0.service`. Never paste private key output into chat. Once hardening is complete, transfer only `personal-vpn.conf` to your Windows device using a trusted secure channel, such as SSH on a trusted LAN. Do not send keys through email, GitHub, or public chat. Enable the required router port forwards only after checks. The upstream WireGuard client supports a restrictive firewall behavior for a single-peer /0 profile while the tunnel is active; stopping the tunnel can restore the normal network.

## E. OpenVPN Community — tertiary, manual certificate setup

The generator provides configurations for separate listeners, devices and subnets. Do not start them before creating a dedicated CA and reviewing OpenVPN's current package version. Follow official Easy-RSA documentation (https://github.com/OpenVPN/easy-rsa/blob/master/README.quickstart.md) with a separate, protected, offline CA where practical. Keep the CA private key encrypted and offline. Issue a server certificate with CN `personal-vpn`, the server usage extension, and one unique client certificate per device (client usage extension). Generate a TLS-crypt key using `openvpn --genkey secret /path/to/private/pv-tls-crypt.key`; never reuse it for unrelated VPNs. Keep all private keys secret.

Put the relevant **server-only** files under /etc/openvpn/server (key files 0600):
- pv-ca.crt (CA certificate; never deploy CA private key)
- pv-server.crt (server certificate)
- pv-server.key (server private key)
- pv-tls-crypt.key (TLS-crypt key)
- pv-udp.conf and pv-tcp.conf from generator

Set up a CRL using Easy-RSA, install it on the server and add `crl-verify /etc/openvpn/server/pv-crl.pem` to each server configuration. Ensure the runtime service can read the CRL after privilege drop; update after revocations. The templates do not initially include a CRL until it exists. For unattended boot, the server key needs an appropriate protected non-interactive key handling strategy; the CA key must remain encrypted.

Use `systemctl edit openvpn-server@pv-udp.service` and `systemctl edit openvpn-server@pv-tcp.service` with the same BindsTo/After firewall override from D. Then enable and start each service independently. Stop if the status is not active or port is already in use. Inspect `journalctl -u openvpn-server@pv-udp.service` locally. Confirm the TCP and UDP tunnel devices appear separately. The generated profiles push default routing and Windows DNS blocking, and target IPv6 blocking. These are NOT a general kill switch; test before use.

For a Windows client, populate each .ovpn.template with the CA certificate, that device's certificate and private key, and TLS-crypt key; retain the tags and save as `personal-vpn-udp.ovpn` and `personal-vpn-tcp.ovpn`. Import into official OpenVPN GUI. Use the profile names without .ovpn in the dashboard. Do not use torrenting on this fallback in 0.1.0.

## F. SoftEther — secondary, supervised setup

Use the official administration tools on a local/private management connection (or an authorized SSH local forward). On the dedicated server open `sudo vpncmd localhost:443 /SERVER` (the initial server might have a different local listener; use the locally confirmed listener). Never put administrative passwords on command lines. In the interactive console:
- Set a strong administrator password immediately using `ServerPasswordSet`, respond to its prompts.
- Verify the server supports modern TLS and configure a trusted TLS certificate matched to the endpoint. An independently obtained private CA certificate with appropriate trust installed on the client is another option. Do not bypass certificate validation.
- `ListenerList`: confirm TCP 443, use `ListenerDisable 992` and `ListenerDisable 5555` if present. Do not disable the listener needed for your management session until an alternative is established.
- Disable SoftEther's OpenVPN clone (`OpenVpnEnable no`), Microsoft SSTP and IPsec/L2TP support if enabled and unused; inspect before changing. Do not enable the SoftEther WireGuard emulation. Check the actual port allocation.
- Disable unneeded public VPN Azure, DDNS and NAT-traversal/relay features if using direct router forwarding. Confirm the project does not depend on those services.
- Create a new Virtual Hub `PERSONAL` using `HubCreate PERSONAL` and choose a strong hub administration password at the prompt. Select the hub (`Hub PERSONAL`), create a per-device user with `UserCreate`, set its password with `UserPasswordSet` and prompts, or preferably use a client certificate. Never use the administrator password for clients.
- In that hub configure SecureNAT with a separate address pool (for example 10.68.0.0/24), default gateway, DNS and DHCP; verify no overlap. Use the official manager and `SecureNatEnable` only after the settings are reviewed. Do NOT locally bridge to your home network.
- SecureNAT originates traffic from the server and can reach networks the server itself can reach. The WireGuard/OpenVPN nftables forward rules do not isolate SecureNAT. Put the server on an isolated guest VLAN/network or apply separately reviewed host/network egress restrictions so VPN users cannot access your private LAN or management. Until this is verified keep this service inaccessible from the internet.
- On Windows install SoftEther VPN Client, create a virtual adapter and an existing account named personal-vpn using the server's DNS name and TCP 443, hub name PERSONAL, and device credentials. Enable server certificate verification in the official client and verify the expected certificate. Confirm the supplied IPv4 routes/DNS independently and ensure IPv6 cannot bypass the tunnel before sensitive use.

See https://www.softether.org/4-docs/1-manual/6/6.3 and https://www.softether.org/4-docs/1-manual/6/6.4 for the command references. Do not treat the controller as a replacement for the official client's status window. Neither SoftEther nor OpenVPN fallback has been leak-tested in this preview.

## G. Windows qBittorrent (WireGuard only)

1. Stop all torrents and exit qBittorrent before switching protocols or configuring rules.
2. Connect your trusted WireGuard profile. Confirm a recent handshake *and* that actual traffic uses the expected public server IP.
3. In qBittorrent, Tools > Options > Advanced > Network interface: choose the exact WireGuard virtual interface. Do not choose Any interface. If needed bind to 10.66.66.2 as well. In Connection, configure listening port 45000 if inbound forwarding enabled; disable random port on startup and automatic UPnP/NAT-PMP mappings.
4. Restart and test only an authorized test torrent (for example an Ubuntu Linux ISO); check connection over the intended interface. Test IPv4/IPv6 and DNS leak behavior before use.
5. Test losing the endpoint, disconnecting the tunnel, and reconnecting. Verify qBittorrent never establishes a direct connection on Ethernet/Wi-Fi. Keep torrents paused until these checks pass. WireGuard's built-in firewall is not an always-on kill switch when the tunnel service is stopped; adapter binding is essential. An additional tested Windows firewall egress rule may be appropriate.
6. Only switch to SoftEther or OpenVPN when qBittorrent is stopped. No automatic failover in this preview, deliberately. Use one active VPN at a time.

Reference: https://github.com/qbittorrent/wiki/blob/master/How-to-bind-your-vpn-to-prevent-ip-leaks.md and https://git.zx2c4.com/wireguard-windows/about/docs/netquirk.md.

## H. Verification gates before regular use

- Gate 1: package versions, firewall review, port isolation, server key/cert permission checks, router exposure, time synchronization and updates.
- Gate 2: WireGuard from a different network; handshake + public exit IP; DNS/IPv6 leak checks; torrent bind, inbound port, induced disconnect and reconnect. Stop at any suspected leak.
- Gate 3: SoftEther certificate verification, separate hub, DNS/IPv6 routing; OpenVPN UDP and TCP separately, certificate validation, revocation, no LAN access. Fallbacks for ordinary browsing only in this version.
- Gate 4: reboot server and Windows; check tunnel/firewall dependency, recovery, and no unintended VPN service running. Verify actual bandwidth and CPU load.

No actual network gate is marked passed in this source release. To roll back supervised changes, stop VPN services FIRST, disable router forwards, then disable the project firewall service (only its two tables are removed). Restore original IPv4 forwarding only if it was changed solely for this project and no other service needs it. Preserve private keys for later recovery or revoke them intentionally; never remove other host rules.

## Upstream command references

https://git.zx2c4.com/wireguard-windows/about/docs/enterprise.md
https://www.softether.org/4-docs/1-manual/6/6.5
https://github.com/OpenVPN/openvpn-gui/blob/master/README.rst
https://openvpn.net/community-docs/community-articles/openvpn-2-6-manual/
