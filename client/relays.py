"""Opt-in VPN Gate directory and local metadata for authorized profiles.

Directory data is untrusted. No requests to relay hosts, tunnel activation,
credential distribution, or automatic configuration import happen here.
"""
from __future__ import annotations
import base64
import csv
from dataclasses import dataclass
import io
import ipaddress
import json
import os
from pathlib import Path
import re
import tempfile
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.parse import urlsplit

API = "https://www.vpngate.net/api/iphone/"
HOME = "https://www.vpngate.net/en/"
SOFTETHER_DOWNLOAD = "https://www.vpngate.net/en/download.aspx"
SOFTETHER_GUIDE = "https://www.vpngate.net/en/howto_softether.aspx"
OPENVPN_GUIDE = "https://www.vpngate.net/en/howto_openvpn.aspx"
POLICY = "https://www.vpngate.net/en/about_abuse.aspx"
MAX_BYTES = 16 * 1024 * 1024
MAX_CONFIG = 128 * 1024
FIELDS = ("HostName","IP","Score","Ping","Speed","CountryLong","CountryShort","NumVpnSessions","Uptime","TotalUsers","TotalTraffic","LogType","Operator","Message","OpenVPN_ConfigData_Base64")
HOST_RE = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?\Z")

def clean(value, limit=100):
    """Only display printable data, without terminal/control characters."""
    return "".join(c for c in str(value) if c.isprintable())[:limit].strip()

def number(value, maximum=10**15):
    try:
        n = int(value)
        return n if 0 <= n <= maximum else None
    except (ValueError, TypeError):
        return None

@dataclass(frozen=True)
class Relay:
    hostname: str
    ip: str
    country: str
    code: str
    speed: int | None
    ping: int | None
    sessions: int | None
    score: int | None
    logging: str
    config: str
    @property
    def label(self):
        return self.hostname

def parse_gate(payload: bytes) -> list[Relay]:
    if len(payload) > MAX_BYTES:
        raise ValueError("VPN Gate response exceeded the size limit.")
    lines = payload.decode("utf-8-sig", errors="replace").splitlines()
    if len(lines) < 3 or lines[0].strip() != "*vpn_servers":
        raise ValueError("The response was not a VPN Gate server list.")
    reader = csv.reader(io.StringIO("\n".join(lines[1:])))
    header = next(reader, [])
    if [x.lstrip("#") for x in header] != list(FIELDS):
        raise ValueError("Unsupported VPN Gate directory format.")
    result = []
    seen = set()
    for row in reader:
        if row == ["*"]:
            break
        if len(row) != len(FIELDS):
            continue
        d = dict(zip(FIELDS, row))
        host = d["HostName"].lower()
        try:
            ip = ipaddress.ip_address(d["IP"])
            if not ip.is_global or ip.is_multicast or ip.is_unspecified or ip.is_reserved or not HOST_RE.fullmatch(host):
                continue
        except ValueError:
            continue
        if (host, str(ip)) in seen:
            continue
        seen.add((host, str(ip)))
        cfg = d["OpenVPN_ConfigData_Base64"]
        if len(cfg) > MAX_CONFIG * 2:
            cfg = ""
        result.append(Relay(host,str(ip),clean(d["CountryLong"],80),clean(d["CountryShort"],4),
            number(d["Speed"]),number(d["Ping"],100000),number(d["NumVpnSessions"]),
            number(d["Score"]),clean(d["LogType"],80),cfg))
        if len(result) >= 2000:
            break
    return result

def official_url(url):
    parts = urlsplit(url)
    return (parts.scheme == "https" and parts.hostname in {"www.vpngate.net","vpngate.net"}
            and not parts.username and not parts.password and parts.port in (None, 443))

class OfficialRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not official_url(newurl):
            raise ValueError("VPN Gate redirected outside its official HTTPS site.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)

def fetch_gate():
    opener = build_opener(OfficialRedirect())
    with opener.open(Request(API, headers={"User-Agent":"PersonalVPN/0.3.0","Accept":"text/plain,text/csv"}),timeout=10) as response:
        if not official_url(response.geturl()):
            raise ValueError("VPN Gate response came from an unexpected site.")
        return parse_gate(response.read(MAX_BYTES + 1))

# A restricted, inline-only preview/export. Reject all executable hooks, file
# references, plugins, management, proxy, additional config and unknown options.
# Export does NOT imply a trusted certificate or a working tunnel.
SIMPLE = {
    "client":0, "dev":1, "proto":1, "remote":2, "resolv-retry":1,
    "nobind":0, "persist-key":0, "persist-tun":0, "cipher":1,
    "data-ciphers":1, "data-ciphers-fallback":1, "auth":1, "verb":1,
    "remote-cert-tls":1, "tls-version-min":1, "auth-nocache":0,
    "explicit-exit-notify":1, "reneg-sec":1, "connect-retry":1,
    "connect-timeout":1, "mute":1, "float":0, "remote-random":0,
}
BLOCKS = {"ca","cert","key","tls-auth","tls-crypt"}
def gate_config(relay: Relay) -> bytes:
    if not relay.config:
        raise ValueError("No OpenVPN configuration is supplied for this relay.")
    try:
        raw = base64.b64decode(relay.config,validate=True)
        if len(raw) > MAX_CONFIG:
            raise ValueError
        content = raw.decode("ascii")
    except (ValueError, UnicodeError):
        raise ValueError("Invalid OpenVPN configuration data.") from None
    allowed_chars = set("\r\n\t") | {chr(i) for i in range(32,127)}
    if any(c not in allowed_chars for c in content):
        raise ValueError("Unexpected characters in the OpenVPN profile.")
    seen = set()
    active = None
    remote = False
    for line in content.splitlines():
        line = line.strip()
        if active:
            if line == "</" + active + ">":
                active = None
            elif not re.fullmatch(r"[A-Za-z0-9+/= -]+",line) and line:
                raise ValueError("Unexpected content in an inline certificate/key block.")
            continue
        if not line or line.startswith(("#",";")):
            continue
        if line.startswith("<") and line.endswith(">"):
            active = line[1:-1]
            if active not in BLOCKS or active in seen:
                raise ValueError("Unsupported inline block.")
            seen.add(active)
            continue
        # Reject quoting, escapes, comments and options with a leading '--'.
        if not re.fullmatch(r"[A-Za-z0-9_./:+ -]+",line):
            raise ValueError("Unsupported OpenVPN directive syntax.")
        items = line.split()
        key = items[0]
        if key not in SIMPLE or len(items) != SIMPLE[key]+1 or key in seen:
            raise ValueError("Profile contains unsupported options; download it from the official site and review manually.")
        seen.add(key)
        if key == "remote":
            host, port = items[1:]
            if host.lower() not in {relay.ip,relay.hostname,relay.hostname + ".opengw.net"} or not (port.isdecimal() and 1 <= int(port) <= 65535):
                raise ValueError("OpenVPN endpoint does not match the selected relay.")
            remote = True
        elif key == "dev" and items[1] not in ("tun","tap"):
            raise ValueError("Unsupported tunnel device.")
        elif key == "proto" and items[1] not in ("udp","udp4","udp6","tcp","tcp-client","tcp4-client","tcp6-client"):
            raise ValueError("Unsupported transport.")
    if active or not remote or not {"client","ca","dev","proto"}.issubset(seen):
        raise ValueError("Missing required OpenVPN options or incomplete inline data.")
    return raw

class TrustedDirectory:
    """Country, user-provided performance notes and P2P permission labels only."""
    def __init__(self,path: Path):
        self.path = path
        self.data = {}
        if path.exists():
            if path.stat().st_size > 1000000:
                raise ValueError("Trusted directory is too large.")
            raw = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(raw,dict) or raw.get("version") != 1 or not isinstance(raw.get("entries"),dict):
                raise ValueError("Invalid trusted directory.")
            for key,value in raw["entries"].items():
                if not isinstance(value,dict) or not re.fullmatch(r"(WireGuard|OpenVPN):[A-Za-z0-9][A-Za-z0-9_.-]{0,31}",key):
                    raise ValueError("Invalid trusted directory entry.")
                self.data[key] = self.validate(value)
    @staticmethod
    def validate(data):
        country = clean(data.get("country",""),80)
        speed = data.get("mbps")
        ping = data.get("ping")
        if speed is not None and (type(speed) is not int or not 0 <= speed <= 1000000):
            raise ValueError("Mbps must be a whole number from 0 to 1,000,000, or blank.")
        if ping is not None and (type(ping) is not int or not 0 <= ping <= 100000):
            raise ValueError("Ping must be a whole number from 0 to 100,000, or blank.")
        return {"country":country,"mbps":speed,"ping":ping,"p2p":data.get("p2p") is True}
    def get(self,engine,name):
        return self.data.get(f"{engine}:{name}",{"country":"","mbps":None,"ping":None,"p2p":False})
    def update(self,engine,name,data):
        key = f"{engine}:{name}"
        if not re.fullmatch(r"(WireGuard|OpenVPN):[A-Za-z0-9][A-Za-z0-9_.-]{0,31}",key):
            raise ValueError("Invalid trusted profile name.")
        validated = self.validate(data)
        new = dict(self.data)
        new[key] = validated
        self.path.parent.mkdir(parents=True,exist_ok=True)
        fd,tmp = tempfile.mkstemp(dir=self.path.parent,prefix=".relays-",suffix=".tmp")
        try:
            with os.fdopen(fd,"w",encoding="utf-8") as f:
                json.dump({"version":1,"entries":new},f,indent=2)
            os.replace(tmp,self.path)
            self.data = new
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
