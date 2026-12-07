"""Personal VPN command construction. No credentials or network telemetry are logged."""
from __future__ import annotations
import base64
import ipaddress
import os
import re
import subprocess
from pathlib import Path

VERSION = "0.3.0"
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,31}\Z")
ENGINE_PATHS = {
    "WireGuard": ("WireGuard/wireguard.exe",),
    "WireGuard status": ("WireGuard/wg.exe",),
    "SoftEther": ("SoftEther VPN Client/vpncmd.exe", "SoftEther VPN Client/vpncmd_x64.exe"),
    "SoftEther manager": ("SoftEther VPN Client/vpncmgr.exe", "SoftEther VPN Client/vpncmgr_x64.exe"),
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
    if engine == "WireGuard" and operation in ("connect", "disconnect"):
        return elevate_wireguard(args)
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

def import_command(engine: str, path: Path, executable: Path) -> list[str]:
    suffix = {"SoftEther": ".vpn", "OpenVPN": ".ovpn"}.get(engine)
    if not suffix or not path.is_absolute() or path.suffix.lower()!=suffix or str(path).startswith(("\\\\","//")):
        raise ValueError("Select a trusted local profile file with the correct extension.")
    if not path.is_file() or not 0 < path.stat().st_size <= 2*1024*1024:
        raise ValueError("Profile is missing, empty or too large.")
    if engine=="SoftEther":
        return [str(executable),"localhost","/CLIENT","/CMD","AccountImport",str(path)]
    return [str(executable),"--command","import",str(path)]

def launch_manager(engine: str) -> None:
    if os.name!="nt":
        raise OSError("Windows required.")
    exe=find_engine("SoftEther manager" if engine=="SoftEther" else engine)
    if not exe:
        raise FileNotFoundError("Install the official engine first.")
    subprocess.Popen([str(exe)],cwd=str(exe.parent))

def import_profile(engine: str, filename: str) -> str:
    if os.name!="nt":
        raise OSError("Windows required.")
    exe=find_engine(engine)
    if not exe:
        raise FileNotFoundError("Install the official engine first.")
    args=import_command(engine,Path(filename),exe)
    flags=getattr(subprocess,"CREATE_NO_WINDOW",0)
    if engine=="OpenVPN":
        subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=flags,cwd=str(exe.parent))
        return "Import requested. Finish in OpenVPN GUI, then register its exact profile name."
    result=subprocess.run(args,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30,creationflags=flags,cwd=str(exe.parent))
    if result.returncode:
        raise RuntimeError("SoftEther import failed. Use the official manager to inspect the profile.")
    return "SoftEther import command accepted. Verify the account and certificate in its manager, then register its actual account name."

def parse_transfer(output: str) -> tuple[int,int]:
    rx=tx=0
    found=False
    for line in output.splitlines():
        fields=line.split()
        if len(fields)==3 and valid_key(fields[0]) and fields[1].isascii() and fields[1].isdigit() and fields[2].isascii() and fields[2].isdigit():
            rx+=int(fields[1]); tx+=int(fields[2]); found=True
        elif line.strip():
            raise ValueError("Unexpected WireGuard transfer output.")
    if not found:
        raise ValueError("No peer transfer data returned.")
    return rx,tx

def transfer_rate(first: tuple[int,int], second: tuple[int,int], seconds: float) -> tuple[float,float]:
    if seconds<=0 or second[0]<first[0] or second[1]<first[1]:
        raise ValueError("Counter reset or invalid sampling interval.")
    return ((second[0]-first[0])*8/seconds/1e6,(second[1]-first[1])*8/seconds/1e6)

def measure_wireguard(profile: str) -> str:
    import time
    if os.name!="nt":
        raise OSError("Windows required.")
    exe=find_engine("WireGuard status")
    if not exe:
        raise FileNotFoundError("WireGuard tools not installed.")
    _,name=wireguard_path(profile,check_content=False)
    def counters():
        res=subprocess.run([str(exe),"show",name,"transfer"],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,timeout=10,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0),cwd=str(exe.parent))
        if res.returncode:
            raise RuntimeError("Transfer counters unavailable; check the tunnel and upstream permissions.")
        return parse_transfer(res.stdout)
    a=counters(); t1=time.monotonic()
    time.sleep(2)
    b=counters(); t2=time.monotonic()
    down,up=transfer_rate(a,b,t2-t1)
    return f"WireGuard observed rate: RX {down:.2f} Mbps • TX {up:.2f} Mbps (during a 2 s sample of existing traffic; not a speed test)."

def elevate_wireguard(args: list[str]) -> str:
    # Run only the official WireGuard executable with UAC, not the whole controller.
    import ctypes
    from ctypes import wintypes
    class SHELLEXECUTEINFO(ctypes.Structure):
        _fields_=[("cbSize",wintypes.DWORD),("fMask",wintypes.ULONG),("hwnd",wintypes.HWND),
                  ("lpVerb",wintypes.LPCWSTR),("lpFile",wintypes.LPCWSTR),("lpParameters",wintypes.LPCWSTR),
                  ("lpDirectory",wintypes.LPCWSTR),("nShow",ctypes.c_int),("hInstApp",wintypes.HINSTANCE),
                  ("lpIDList",ctypes.c_void_p),("lpClass",wintypes.LPCWSTR),("hkeyClass",wintypes.HKEY),
                  ("dwHotKey",wintypes.DWORD),("hIcon",wintypes.HANDLE),("hProcess",wintypes.HANDLE)]
    from ctypes import WinDLL
    shell=WinDLL("shell32",use_last_error=True); kernel=WinDLL("kernel32",use_last_error=True)
    shell.ShellExecuteExW.argtypes=[ctypes.POINTER(SHELLEXECUTEINFO)]
    shell.ShellExecuteExW.restype=wintypes.BOOL
    kernel.WaitForSingleObject.argtypes=[wintypes.HANDLE,wintypes.DWORD]; kernel.WaitForSingleObject.restype=wintypes.DWORD
    kernel.GetExitCodeProcess.argtypes=[wintypes.HANDLE,ctypes.POINTER(wintypes.DWORD)]; kernel.GetExitCodeProcess.restype=wintypes.BOOL
    kernel.CloseHandle.argtypes=[wintypes.HANDLE]; kernel.CloseHandle.restype=wintypes.BOOL
    info=SHELLEXECUTEINFO(); info.cbSize=ctypes.sizeof(info); info.fMask=0x40
    info.lpVerb="runas"; info.lpFile=args[0]; info.lpParameters=subprocess.list2cmdline(args[1:]); info.lpDirectory=str(Path(args[0]).parent); info.nShow=1
    if not shell.ShellExecuteExW(ctypes.byref(info)):
        raise RuntimeError("WireGuard elevation was declined or failed.")
    if not info.hProcess:
        raise RuntimeError("No WireGuard process handle; verify tunnel state in the official client.")
    try:
        if kernel.WaitForSingleObject(info.hProcess,60000)!=0:
            raise RuntimeError("WireGuard operation did not complete within 60 seconds; check official client.")
        code=wintypes.DWORD()
        if not kernel.GetExitCodeProcess(info.hProcess,ctypes.byref(code)) or code.value:
            raise RuntimeError("WireGuard command failed; inspect official client for details.")
    finally:
        kernel.CloseHandle(info.hProcess)
    return "WireGuard command completed. Verify handshake, exit IP, and torrent binding in the official client."
