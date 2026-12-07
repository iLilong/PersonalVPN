"""Safe automatic *selection* of a public relay, not automatic activation."""
from __future__ import annotations
from hashlib import sha256
import os
from pathlib import Path
import re

from relays import Relay, gate_config

PREFIX = "vg-"
FOLDER = "PersonalVPN-Relays"

def public_name(relay: Relay, raw: bytes) -> str:
    slug = re.sub(r"[^a-z0-9-]", "-", relay.hostname.lower()).strip("-")[:12] or "relay"
    digest = sha256(raw).hexdigest()[:14]
    return f"{PREFIX}{slug}-{digest}"

def config_summary(raw: bytes) -> str:
    # Show active options without exposing inline certificate/private-key material.
    lines=[]; block=False
    for line in raw.decode("ascii").splitlines():
        s=line.strip()
        if s.startswith("</"):
            block=False; continue
        if s.startswith("<"):
            block=True; lines.append(s+" [inline data hidden]"); continue
        if not block and s and not s.startswith(("#",";")):
            lines.append(s)
    return "\n".join(lines)

def user_config_dir() -> Path:
    """Resolve the documented OpenVPN GUI user config setting, never config-auto."""
    if os.name!="nt":
        raise OSError("OpenVPN profile registration requires Windows.")
    import winreg
    home=Path.home().resolve()
    value=str(home/"OpenVPN"/"config")
    extension="ovpn"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r"SOFTWARE\OpenVPN-GUI") as key:
            try: value=winreg.QueryValueEx(key,"config_dir")[0]
            except FileNotFoundError: pass
            try: extension=winreg.QueryValueEx(key,"config_ext")[0]
            except FileNotFoundError: pass
    except FileNotFoundError: pass
    if not isinstance(value,str) or not isinstance(extension,str) or extension.lower().lstrip(".")!="ovpn":
        raise ValueError("OpenVPN GUI uses an unsupported profile folder or extension. Use manual import instead.")
    p=Path(os.path.expandvars(value))
    if not p.is_absolute() or str(p).startswith(("\\\\","//")):
        raise ValueError("OpenVPN GUI must use a local absolute configuration folder.")
    p=p.resolve()
    if not p.is_relative_to(home) or p==home or "config-auto" in {s.casefold() for s in p.parts}:
        raise ValueError("Automatic addition is limited to a user configuration folder inside your Windows home. Use manual import instead.")
    return p

def global_config_dir(exe: Path) -> Path:
    import winreg
    value=str(exe.parent.parent/"config")
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r"SOFTWARE\OpenVPN") as key:
            try: value=winreg.QueryValueEx(key,"config_dir")[0]
            except FileNotFoundError: pass
    except FileNotFoundError: pass
    if not isinstance(value,str):
        raise ValueError("Unexpected OpenVPN global configuration directory.")
    p=Path(os.path.expandvars(value))
    if not p.is_absolute() or str(p).startswith(("\\\\","//")):
        raise ValueError("Unsupported global configuration directory. Use manual import.")
    return p

def apply_selection(root: Path, relay: Relay, catalog, *, global_config: Path | None=None) -> tuple[str,Path]:
    """Revalidate, add a dedicated .ovpn without overwrite, and register it as public.

    root must be the already checked OpenVPN GUI user directory; intentionally
    separated from registry discovery for deterministic offline tests.
    """
    raw=gate_config(relay)
    name=public_name(relay,raw)
    existing_names=catalog.names("OpenVPN")
    matched=next((n for n in existing_names if n.casefold()==name.casefold()),None)
    if matched and (matched!=name or not catalog.is_public("OpenVPN",name)):
        raise ValueError("A different registered profile has the same name. Nothing was changed.")
    if not matched and len(existing_names)>=100:
        raise ValueError("Profile catalog limit reached. Remove an unused shortcut first.")
    if not root.is_absolute() or "config-auto" in {x.casefold() for x in root.parts}:
        raise ValueError("Unsafe profile folder.")
    root=root.resolve()
    folder=root/FOLDER
    if folder.is_symlink() or (folder.exists() and folder.resolve()!=folder):
        raise ValueError("Unexpected linked relay profile folder.")
    target=folder/(name+".ovpn")
    # OpenVPN GUI scans each immediate directory. Never shadow another profile.
    for scan in (root,global_config):
        if scan is None or not scan.exists(): continue
        for p in list(scan.iterdir())+[f for d in scan.iterdir() if d.is_dir() for f in d.iterdir()]:
            if p.name.casefold()==target.name.casefold() and p.resolve()!=target:
                raise ValueError("OpenVPN GUI already has another profile with this name.")
    if target.is_symlink() or (target.exists() and target.resolve()!=target):
        raise ValueError("Unexpected linked profile file.")
    if folder.exists() and any((folder/(name+"_"+suffix+".bat")).exists() for suffix in ("pre","up","down")):
        raise ValueError("Unexpected script beside this profile. No profile added.")
    folder.mkdir(parents=True,exist_ok=True)
    created=False
    if target.exists():
        if not target.is_file() or target.stat().st_size!=len(raw) or target.read_bytes()!=raw:
            raise ValueError("A different relay profile already exists. No files were overwritten.")
    else:
        with target.open("xb") as stream: stream.write(raw)
        created=True
    try:
        if not matched: catalog.add_public_openvpn(name)
    except Exception:
        if created and target.is_file() and target.read_bytes()==raw:
            target.unlink()
        raise
    return name,target

def verify_selected_public(root: Path,name: str) -> None:
    """Refuse modified auto-added public profiles or adjacent GUI scripts."""
    root=root.resolve()
    target=root/FOLDER/(name+".ovpn")
    if not re.fullmatch(r"vg-[a-z0-9-]{1,12}-[0-9a-f]{14}",name):
        raise ValueError("Invalid public relay name.")
    if not target.is_file() or target.is_symlink() or target.resolve()!=target or target.stat().st_size>128*1024:
        raise ValueError("Public relay file is missing or has moved; choose the relay again.")
    if sha256(target.read_bytes()).hexdigest()[:14]!=name.rsplit("-",1)[1]:
        raise ValueError("Public profile was modified. Choose a fresh relay instead.")
    if any((target.parent/(name+"_"+suffix+".bat")).exists() for suffix in ("pre","up","down")):
        raise ValueError("Unexpected script beside public profile. Connection refused.")
