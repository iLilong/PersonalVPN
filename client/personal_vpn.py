"""Local native Windows controller. All VPN data traffic is handled by the upstream engines."""
from __future__ import annotations
import os
from pathlib import Path
import queue
import sys
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
import webbrowser

from controller import VERSION, find_engine, run, launch_manager, import_profile, measure_wireguard
from profiles import ProfileCatalog, local_catalog_path
from relay_ui import RelayBrowser
from relays import TrustedDirectory, gate_config
from gate_selection import apply_selection, user_config_dir, global_config_dir, public_name, config_summary, verify_selected_public

BG="#0c1420"; PANEL="#182638"; TEXT="#e8eef6"; MUTED="#a6b5c7"; GREEN="#57d8a0"
LINKS={
    "WireGuard":"https://www.wireguard.com/install/",
    "SoftEther":"https://www.softether-download.com/",
    "OpenVPN":"https://openvpn.net/community-downloads/",
}
DETAILS={
    "WireGuard":("01 / PRIMARY • SPEED + P2P", "Direct WireGuard engine • UDP (default 51820)"),
    "SoftEther":("02 / SECONDARY", "Native HTTPS tunnel • TCP (default 443)"),
    "OpenVPN":("03 / TERTIARY", "Prefer UDP for speed; TCP for restrictive networks"),
}

class App:
    def __init__(self,root,catalog):
        self.root=root; self.catalog=catalog; self.busy=False; self.queue=queue.Queue()
        self.entries={}; self.combos={}; self.buttons=[]; self.relay_window=None
        self.status=tk.StringVar(value="Ready — no connection has been verified.")
        self.confirmed=tk.BooleanVar(value=False)
        root.title(f"Personal VPN  /  {VERSION}")
        root.geometry("830x805"); root.minsize(790,690); root.configure(bg=BG)
        style=ttk.Style(root)
        if "clam" in style.theme_names(): style.theme_use("clam")
        style.configure("TButton",padding=(9,5),font=("Segoe UI",9))
        style.configure("TCombobox",padding=4,font=("Segoe UI",10))
        header=tk.Frame(root,bg=BG,padx=24,pady=14); header.pack(fill="x")
        tk.Label(header,text="PERSONAL VPN",fg=TEXT,bg=BG,font=("Segoe UI",24,"bold")).pack(anchor="w")
        tk.Label(header,text="OPEN SOURCE  /  SUBSCRIPTION-FREE  /  NATIVE VPN ENGINES",fg=GREEN,bg=BG,font=("Segoe UI",10,"bold")).pack(anchor="w")
        for engine,(priority,desc) in DETAILS.items():
            card=tk.Frame(root,bg=PANEL,padx=14,pady=9); card.pack(fill="x",padx=24,pady=5)
            top=tk.Frame(card,bg=PANEL); top.pack(fill="x")
            tk.Label(top,text=engine,fg=TEXT,bg=PANEL,font=("Segoe UI",17,"bold")).pack(side="left")
            tk.Label(top,text=priority,fg=GREEN,bg=PANEL,font=("Segoe UI",9,"bold")).pack(side="right")
            tk.Label(card,text=desc,fg=MUTED,bg=PANEL,font=("Segoe UI",10)).pack(anchor="w")
            row=tk.Frame(card,bg=PANEL); row.pack(fill="x",pady=(5,1))
            v=tk.StringVar(); self.entries[engine]=v
            combo=ttk.Combobox(row,textvariable=v,state="readonly")
            self.combos[engine]=combo; combo.pack(side="left",fill="x",expand=True)
            self.add_button(row,"Add .conf" if engine=="WireGuard" else ("Import .vpn" if engine=="SoftEther" else "Import .ovpn"),lambda e=engine:self.add_file(e))
            if engine!="WireGuard":
                self.add_button(row,"Add existing",lambda e=engine:self.add_existing(e))
            self.add_button(row,"Remove shortcut",lambda e=engine:self.remove(e))
            bar=tk.Frame(card,bg=PANEL); bar.pack(fill="x",pady=(4,0))
            for op in ("connect","disconnect","status"):
                self.add_button(bar,op.title(),lambda e=engine,o=op:self.request(e,o))
            if engine=="WireGuard":
                self.add_button(bar,"Traffic rate",lambda:self.request("WireGuard","rate"))
            self.add_button(bar,"Open manager",lambda e=engine:self.manager(e))
            ttk.Button(bar,text="Engine installed" if find_engine(engine) else "Get free engine",command=lambda e=engine:webbrowser.open(LINKS[e])).pack(side="right")
            self.refresh(engine)
        ttk.Button(root,text="Browse relay directories  •  VPN Gate + trusted profiles",command=self.relay_browser).pack(fill="x",padx=24,pady=(8,4))
        tk.Checkbutton(root,variable=self.confirmed,text="I stopped torrenting and will use only one VPN at a time.",bg=BG,fg=TEXT,selectcolor=PANEL,activebackground=BG,activeforeground=TEXT,wraplength=740,justify="left").pack(anchor="w",padx=24,pady=(8,1))
        tk.Label(root,textvariable=self.status,fg=GREEN,bg=BG,wraplength=760,justify="left",font=("Segoe UI",10)).pack(anchor="w",padx=24,pady=4)
        tk.Label(root,text="Profiles stay local • WireGuard requires UAC for tunnel service operations • Status is not a leak test",fg=MUTED,bg=BG,font=("Segoe UI",9),wraplength=760,justify="left").pack(anchor="w",padx=24)
        tk.Label(root,text="Manual connection only (double-click selects). Exiting this interface does not disconnect the VPN. See the setup guide.",fg=MUTED,bg=BG,font=("Segoe UI",9),wraplength=760,justify="left").pack(anchor="w",padx=24,pady=3)
        root.after(100,self.poll); root.protocol("WM_DELETE_WINDOW",self.close)
    def relay_browser(self):
        if self.relay_window and self.relay_window.win.winfo_exists():
            self.relay_window.win.lift(); self.relay_window.render_trusted(); return
        self.relay_window=RelayBrowser(self)
    def add_button(self,parent,label,command):
        b=ttk.Button(parent,text=label,command=command)
        b.pack(side="left",padx=(4,0)); self.buttons.append(b)
    def refresh(self,engine,select=None):
        names=self.catalog.names(engine)
        self.combos[engine].configure(values=names)
        current=self.entries[engine].get()
        self.entries[engine].set(select if select in names else current if current in names else names[0] if names else "")
    def show_error(self,exc):
        messagebox.showerror("Personal VPN",str(exc))
    def add_existing(self,engine):
        name=simpledialog.askstring("Add existing profile",f"Enter the exact profile name in the official {engine} manager, without an extension.\n\nUse 1–32 ASCII letters, digits, _, -, or .\nOnly register trusted profiles whose certificate and settings you verified.",parent=self.root)
        if not name: return
        try:
            self.refresh(engine,self.catalog.add_existing(engine,name.strip()))
            self.status.set(f"{engine} shortcut registered; no VPN connection started.")
        except (OSError,ValueError) as exc: self.show_error(exc)
    def add_file(self,engine):
        suffix={"WireGuard":".conf","SoftEther":".vpn","OpenVPN":".ovpn"}[engine]
        selected=filedialog.askopenfilename(title=f"Add {engine} profile",filetypes=[(f"{engine} profile","*"+suffix)])
        if not selected: return
        if not messagebox.askyesno("Trusted profile only","Only use profiles from a server you own or explicitly trust. Configuration files may contain private keys, and some engines permit scripts or insecure settings. Confirm that you have reviewed this file locally."):
            return
        if engine=="WireGuard":
            try:
                self.refresh(engine,self.catalog.add_wireguard(selected))
                self.status.set("WireGuard profile registered. The original secure .conf remains in place; keys were not copied.")
            except (OSError,ValueError) as exc: self.show_error(exc)
            return
        if engine=="OpenVPN" and not messagebox.askyesno("OpenVPN GUI must be running","Start the official OpenVPN GUI and leave it running in the system tray before importing. Is it running?\n\nIf not, choose No and use Open manager first."):
            return
        self.submit(f"Importing {engine} profile…",lambda:import_profile(engine,selected),lambda:self.add_existing(engine))
    def choose_public_openvpn(self,relay,parent):
        if self.busy:
            messagebox.showwarning("Operation in progress","Wait for the current engine operation.",parent=parent); return False
        try:
            raw=gate_config(relay)
            name=public_name(relay,raw)
            exe=find_engine("OpenVPN")
            if not exe:
                messagebox.showwarning("OpenVPN required","Install OpenVPN Community (Get free engine on the dashboard), then double-click this relay again.",parent=parent)
                return False
            folder=user_config_dir()
            summary=config_summary(raw)
            details=(f"{relay.country} / {relay.hostname} / {relay.ip}\n"
                     f"Profile: {name}\nLogging: {relay.logging or 'Unknown'}\n\n"
                     "Public volunteer relay; not a private or trusted P2P endpoint. "
                     "No assurance of privacy, server identity, encryption compatibility or connectivity. "
                     "Review these active options locally. No certificate checks or ciphers will be silently changed.\n\n"
                     f"{summary}\n\nAutomatically add this profile to OpenVPN GUI and select it on the dashboard? "
                     "No tunnel will start. Connect separately after checking the certificate/settings.")
            if not messagebox.askyesno("Choose public OpenVPN relay",details,parent=parent,default="no"):
                return False
            name,path=apply_selection(folder,relay,self.catalog,global_config=global_config_dir(exe))
            self.refresh("OpenVPN",name)
            self.confirmed.set(False)
            self.status.set(f"Selected public relay {relay.hostname} ({name}). OpenVPN GUI will find the added profile on rescan/reopen of its tray menu. No connection started.")
            return True
        except (ValueError,OSError,RuntimeError) as exc:
            messagebox.showerror("Public profile not added",str(exc)+"\nUse the existing manual export option if needed.",parent=parent)
            return False
    def remove(self,engine):
        name=self.entries[engine].get()
        if not name: return
        if messagebox.askyesno("Remove local shortcut",f"Remove {name} from this application's list? The engine profile, original file, private keys and any active connection will not be changed."):
            try:
                if engine in ("WireGuard","OpenVPN"):
                    directory=TrustedDirectory(self.catalog.path.with_name("relays.json"))
                    if f"{engine}:{name}" in directory.data:
                        directory.update(engine,name,{})
                self.catalog.remove(engine,name); self.refresh(engine); self.status.set("Shortcut removed; actual profile unchanged.")
                if self.relay_window and self.relay_window.win.winfo_exists():
                    self.relay_window.win.destroy()
            except (ValueError,OSError) as exc: self.show_error(exc)
    def manager(self,engine):
        try: launch_manager(engine)
        except (ValueError,OSError,RuntimeError) as exc: self.show_error(exc)
    def request(self,engine,operation):
        if self.busy: return
        if os.name!="nt":
            messagebox.showinfo("Windows required","This client is intended for Windows 11. No network commands were run."); return
        try: ref=self.catalog.get(engine,self.entries[engine].get())
        except ValueError as exc: self.show_error(exc); return
        if operation=="connect" and self.catalog.is_public(engine,self.entries[engine].get()):
            try: verify_selected_public(user_config_dir(),ref)
            except (ValueError,OSError) as exc: self.show_error(exc); return
            if not messagebox.askyesno("Public VPN Gate relay","This public volunteer relay may log traffic. Stop torrenting and other VPNs; verify the certificate and settings in OpenVPN GUI. Do not weaken TLS checks. Continue to the normal connection confirmation?",default="no"):
                return
        if operation in ("connect","disconnect"):
            if not self.confirmed.get():
                messagebox.showwarning("Safety check","Stop qBittorrent, verify the previous tunnel state, and acknowledge the check."); return
            if not messagebox.askyesno("Confirm tunnel operation",f"{operation.title()} {engine}? Network connectivity will change."):
                return
            self.confirmed.set(False)
        self.submit(f"{engine}: {operation} requested…",lambda:measure_wireguard(ref) if operation=="rate" else run(engine,operation,ref))
    def submit(self,description,fn,after=None):
        if self.busy: return
        self.busy=True; self.status.set(description)
        for b in self.buttons: b.state(["disabled"])
        def worker():
            try: self.queue.put((True,fn(),after))
            except (ValueError,OSError,RuntimeError,TimeoutError) as exc: self.queue.put((False,f"Not verified: {exc}",None))
            except Exception: self.queue.put((False,"Operation failed or timed out. Inspect the official client before retrying.",None))
        threading.Thread(target=worker,daemon=True).start()
    def poll(self):
        try: ok,result,after=self.queue.get_nowait()
        except queue.Empty: pass
        else:
            self.status.set(result); self.busy=False
            for b in self.buttons: b.state(["!disabled"])
            if ok and after:
                if messagebox.askyesno("Confirm in official client",result+"\n\nHas the official manager finished importing and have you checked the profile?"):
                    after()
        self.root.after(100,self.poll)
    def close(self):
        if self.busy: messagebox.showwarning("In progress","Wait for the current engine operation to finish."); return
        self.root.destroy()

def main():
    if "--self-test" in sys.argv:
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            root=tk.Tk(); root.withdraw()
            app=App(root,ProfileCatalog(Path(d)/"profiles.json"))
            root.update_idletasks()
            assert set(app.combos)=={"WireGuard","SoftEther","OpenVPN"}
            app.relay_browser(); root.update_idletasks()
            assert len(app.relay_window.tabs.tabs())==2
            app.relay_window.win.destroy()
            root.destroy()
        return
    root=tk.Tk(); root.withdraw()
    try: catalog=ProfileCatalog(local_catalog_path())
    except (OSError,ValueError) as exc:
        messagebox.showerror("Personal VPN",str(exc)); root.destroy(); raise SystemExit(1)
    root.deiconify(); App(root,catalog); root.mainloop()
if __name__=="__main__":
    main()
