"""Local profile catalog: store only labels and references, never credentials."""
from __future__ import annotations
import json
import os
import re
from pathlib import Path
import tempfile
from controller import profile_name, wireguard_path

ENGINES = ("WireGuard", "SoftEther", "OpenVPN")
MAX_ENTRIES = 100

def local_catalog_path() -> Path:
    root = os.environ.get("LOCALAPPDATA")
    if not root:
        raise OSError("Windows LOCALAPPDATA is unavailable.")
    return Path(root) / "PersonalVPN" / "profiles.json"

class ProfileCatalog:
    def __init__(self, path: Path):
        self.path = path
        self.data = {e: {} for e in ENGINES}
        self.public_openvpn = set()
        if path.exists():
            try:
                if path.stat().st_size > 1000000:
                    raise ValueError("Catalog is too large.")
                raw = json.loads(path.read_text(encoding="utf-8"))
                if raw.get("version") != 1:
                    raise ValueError("Unsupported profile catalog.")
                for e in ENGINES:
                    group = raw["profiles"].get(e, {})
                    if not isinstance(group, dict) or len(group) > MAX_ENTRIES:
                        raise ValueError("Invalid profile catalog.")
                    for name, ref in group.items():
                        profile_name(name)
                        if not isinstance(ref, str):
                            raise ValueError("Invalid profile reference.")
                        if e == "WireGuard":
                            _, stem = wireguard_path(ref,check_content=False)
                            if name != stem:
                                raise ValueError("WireGuard label must match filename.")
                        else:
                            profile_name(ref)
                            if name != ref:
                                raise ValueError("Use the original engine profile name.")
                        self.data[e][name] = ref
                public = raw.get("public_openvpn",[])
                if not isinstance(public,list) or any(not isinstance(n,str) or n not in self.data["OpenVPN"] or not re.fullmatch(r"vg-[a-z0-9-]{1,12}-[0-9a-f]{14}",n) for n in public):
                    raise ValueError("Invalid public profile labels.")
                self.public_openvpn = set(public)
            except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
                raise ValueError("Cannot read profile catalog. Preserve it and repair or rename it before proceeding.") from exc
    def names(self, engine: str) -> tuple[str, ...]:
        return tuple(sorted(self.data[engine],key=str.casefold))
    def get(self, engine: str, name: str) -> str:
        try:
            return self.data[engine][name]
        except KeyError:
            raise ValueError("Select a registered profile first.") from None
    def _register(self, engine: str, label: str, ref: str):
        group = self.data[engine]
        if any(n.casefold()==label.casefold() for n in group):
            raise ValueError("A profile with this name is already registered. Nothing was overwritten.")
        if len(group)>=MAX_ENTRIES:
            raise ValueError("Profile catalog limit reached.")
        group[label]=ref
        try:
            self.save()
        except Exception:
            del group[label]
            raise
    def add_wireguard(self, filename: str) -> str:
        path, label=wireguard_path(filename)
        self._register("WireGuard",label,str(path))
        return label
    def add_existing(self, engine: str, name: str) -> str:
        if engine not in ("SoftEther","OpenVPN"):
            raise ValueError("Add WireGuard using a trusted .conf file.")
        name=profile_name(name)
        if engine=="OpenVPN" and re.fullmatch(r"vg-[a-z0-9-]{1,12}-[0-9a-f]{14}",name,re.IGNORECASE):
            raise ValueError("Select this managed public relay from the VPN Gate directory instead.")
        self._register(engine,name,name)
        return name
    def is_public(self,engine: str,name: str) -> bool:
        return engine=="OpenVPN" and name in self.public_openvpn
    def add_public_openvpn(self,name: str) -> str:
        from re import fullmatch
        if not fullmatch(r"vg-[a-z0-9-]{1,12}-[0-9a-f]{14}",name):
            raise ValueError("Invalid public relay name.")
        if name in self.data["OpenVPN"] or name in self.public_openvpn:
            raise ValueError("Profile already exists.")
        self.public_openvpn.add(name)
        try:
            self._register("OpenVPN",name,name)
        except Exception:
            self.public_openvpn.discard(name)
            raise
        return name
    def remove(self, engine: str, name: str) -> None:
        ref=self.get(engine,name)
        del self.data[engine][name]
        public=self.is_public(engine,name)
        if public: self.public_openvpn.remove(name)
        try:
            self.save()
        except Exception:
            self.data[engine][name]=ref
            if public: self.public_openvpn.add(name)
            raise
    def save(self) -> None:
        self.path.parent.mkdir(parents=True,exist_ok=True)
        fd,tmp=tempfile.mkstemp(dir=self.path.parent,prefix=".profiles-",suffix=".tmp")
        try:
            with os.fdopen(fd,"w",encoding="utf-8") as f:
                json.dump({"version":1,"profiles":self.data,"public_openvpn":sorted(self.public_openvpn)},f,indent=2)
            os.replace(tmp,self.path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
