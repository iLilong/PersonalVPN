"""Personal VPN command construction. No credentials or network telemetry are logged."""
from __future__ import annotations
import base64
import ipaddress
import os
import re
import subprocess
from pathlib import Path

VERSION = "0.1.0"
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,31}\Z")
ENGINE_PATHS = {
    "WireGuard": ("WireGuard/wireguard.exe",),
    "WireGuard status": ("WireGuard/wg.exe",),
    "SoftEther": ("SoftEther VPN Client/vpncmd.exe", "SoftEther VPN Client/vpncmd_x64.exe"),
    "OpenVPN": ("OpenVPN/bin/openvpn-gui.exe",),
}

def find_engine(engine: str) -> Path | None:
    if os.name != "nt":
        return None
    roots = [os.environ.get(n) for n in ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)")]
    for root in dict.fromkeys(x for x in roots if x):
        for relative in ENGINE_PATHS[engine]:
            candidate = Path(root) / relative
            if candidate.is_file():
                return candidate
    return None

def profile_name(value: str) -> str:
    if not NAME.fullmatch(value) or value in (".", ".."):
        raise ValueError("Use a profile name of 1–32 ASCII letters, digits, _, -, or .")
    return value

def valid_key(value: str) -> bool:
    try:
        return len(base64.b64decode(value, validate=True)) == 32
    except (ValueError, TypeError):
        return False

def validate_wireguard(text: str) -> None:
    """Restrict activation to simple, single-peer, dual-default-route configs."""
    sections: dict[str, dict[str, str]] = {}
    section = None
    allowed = {
        "Interface": {"PrivateKey", "Address", "DNS", "ListenPort", "MTU"},
        "Peer": {"PublicKey", "PresharedKey", "AllowedIPs", "Endpoint", "PersistentKeepalive"},
    }
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith(("#", ";")):
            continue
        if line in ("[Interface]", "[Peer]"):
            section = line[1:-1]
            if section in sections:
                raise ValueError("Exactly one Interface and one Peer are permitted.")
            sections[section] = {}
            continue
        if section is None or "=" not in line:
            raise ValueError("Invalid WireGuard profile structure.")
        key, value = (part.strip() for part in line.split("=", 1))
        if key not in allowed[section] or key in sections[section] or not value:
            raise ValueError("Unsupported, duplicated or empty WireGuard directive.")
        sections[section][key] = value
    if set(sections) != {"Interface", "Peer"}:
        raise ValueError("Exactly one Interface and one Peer are required.")
    i, p = sections["Interface"], sections["Peer"]
    if not valid_key(i.get("PrivateKey", "")) or not valid_key(p.get("PublicKey", "")):
        raise ValueError("Invalid or missing WireGuard key.")
    if "PresharedKey" in p and not valid_key(p["PresharedKey"]):
        raise ValueError("Invalid optional pre-shared key.")
    if not i.get("Address") or not i.get("DNS"):
        raise ValueError("Tunnel Address and DNS are required.")
    try:
        addresses = [ipaddress.ip_interface(v.strip()) for v in i["Address"].split(",")]
        if not {a.version for a in addresses}.issuperset({4, 6}):
            raise ValueError
        for v in i["DNS"].split(","):
            ipaddress.ip_address(v.strip())
    except ValueError:
        raise ValueError("Use IPv4 and IPv6 tunnel addresses and explicit numeric DNS servers.") from None
    if {v.strip() for v in p.get("AllowedIPs", "").split(",")} != {"0.0.0.0/0", "::/0"}:
        raise ValueError("Both default routes are mandatory: 0.0.0.0/0, ::/0.")
    if not p.get("Endpoint"):
        raise ValueError("A server endpoint is required.")
    if "#" in p["Endpoint"] or any(c.isspace() for c in p["Endpoint"]):
        raise ValueError("Invalid WireGuard endpoint.")

def wireguard_path(value: str, *, check_content: bool = True) -> tuple[Path, str]:
    if not value or value.startswith(("\\\\", "//")):
        raise ValueError("Select a trusted local WireGuard .conf file.")
    path = Path(value)
    if not path.is_absolute() or path.suffix.lower() != ".conf":
        raise ValueError("Select an absolute local .conf file.")
    name = profile_name(path.stem)
    if check_content:
        if not path.is_file() or path.stat().st_size > 65536:
            raise ValueError("Profile is missing or too large.")
        try:
            validate_wireguard(path.read_text(encoding="utf-8-sig"))
        except UnicodeError:
            raise ValueError("Profile must be UTF-8 text.") from None
    return path, name

def command(engine: str, operation: str, profile: str, executable: Path) -> list[str]:
    if operation not in {"connect", "disconnect", "status"}:
        raise ValueError("Unknown operation.")
    exe = str(executable)
    if engine == "WireGuard":
        path, name = wireguard_path(profile, check_content=operation == "connect")
        if operation == "connect":
            return [exe, "/installtunnelservice", str(path)]
        if operation == "disconnect":
            return [exe, "/uninstalltunnelservice", name]
        return [exe, "show", name, "latest-handshakes"]
    name = profile_name(profile)
    if engine == "SoftEther":
        cmd = {"connect": "AccountConnect", "disconnect": "AccountDisconnect", "status": "AccountStatusGet"}[operation]
        return [exe, "localhost", "/CLIENT", "/CMD", cmd, name]
    if engine == "OpenVPN":
        if operation == "status":
            raise ValueError("OpenVPN GUI has no status CLI. Check its system-tray status window.")
        return [exe, "--command", operation, name]
    raise ValueError("Unknown engine.")

def run(engine: str, operation: str, profile: str) -> str:
    if os.name != "nt":
        raise OSError("Real engine operations are supported only on Windows.")
    exe = find_engine("WireGuard status" if engine == "WireGuard" and operation == "status" else engine)
    if not exe:
        raise FileNotFoundError("Official engine not found in Program Files. Install it first.")
    args = command(engine, operation, profile, exe)
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    if engine == "OpenVPN":
        # Its GUI process can persist after starting a connection, so never wait/kill it.
        subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, creationflags=flags,
                         cwd=str(exe.parent))
        return "Command sent to OpenVPN GUI. Confirm actual state in its tray window."
    result = subprocess.run(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, errors="replace",
                            timeout=30, creationflags=flags, cwd=str(exe.parent))
    if result.returncode:
        # Avoid exposing engine stdout, which might contain account information.
        raise RuntimeError(f"Engine returned exit code {result.returncode}. Check its official client; WireGuard service operations may require administrator rights.")
    if operation == "status" and engine == "WireGuard":
        import time
        times = []
        for line in result.stdout.splitlines():
            fields = line.split()
            if len(fields) == 2 and fields[1].isdigit():
                times.append(int(fields[1]))
        latest = max(times, default=0)
        return ("WireGuard handshake: never observed." if not latest else
                f"Last WireGuard handshake: {max(0, int(time.time()) - latest)} seconds ago. Not proof of internet access or leak protection.")
    if operation == "status":
        return "SoftEther status command succeeded. Inspect the official client's status details."
    return f"{engine} {operation} command accepted. Verify actual tunnel state in the official client."
