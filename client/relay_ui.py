"""Separate public and trusted relay browsers. Neither view starts a VPN."""
from __future__ import annotations
from pathlib import Path
import queue
import threading
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog
import webbrowser
from relays import fetch_gate, gate_config, TrustedDirectory, HOME, SOFTETHER_DOWNLOAD, SOFTETHER_GUIDE, OPENVPN_GUIDE, POLICY

def metric(value, scale=1):
    return "—" if value is None else f"{value / scale:,.1f}" if scale != 1 else f"{value:,}"

def rank(rows,key):
    # Unknown values always last, ties stay alphabetical.
    return sorted(rows,key=lambda r:(key(r) is None, key(r) if key(r) is not None else 0))

class RelayBrowser:
    def __init__(self,app):
        self.app=app; self.rows=[]; self.index={}; self.q=queue.Queue(); self.gate_busy=False
        self.win=tk.Toplevel(app.root); self.win.title("Personal VPN • Relay directories")
        self.win.geometry("970x695"); self.win.minsize(800,560)
        self.tabs=ttk.Notebook(self.win); self.tabs.pack(fill="both",expand=True,padx=10,pady=10)
        self.public=ttk.Frame(self.tabs,padding=12); self.trusted=ttk.Frame(self.tabs,padding=12)
        self.tabs.add(self.public,text="VPN Gate • SoftEther + OpenVPN")
        self.tabs.add(self.trusted,text="Trusted relays • WireGuard + OpenVPN")
        self.build_public()
        self.directory=None
        try: self.directory=TrustedDirectory(app.catalog.path.with_name("relays.json"))
        except (OSError,ValueError,TypeError) as exc:
            self.directory_error=str(exc)
        self.build_trusted()
        self.win.after(150,self.poll)
    def build_public(self):
        frame=self.public
        ttk.Label(frame,text="PUBLIC VOLUNTEER RELAYS",font=("Segoe UI",16,"bold")).pack(anchor="w")
        ttk.Label(frame,text="Optional public exit • not your private server • operator and VPN Gate logging may apply.\nNot for torrenting unless independently authorized. Stop all active VPNs and torrenting before switching.",wraplength=820).pack(anchor="w",pady=(3,8))
        row=ttk.Frame(frame); row.pack(fill="x",pady=4)
        self.gate_refresh=ttk.Button(row,text="Refresh public list",command=self.refresh_gate); self.gate_refresh.pack(side="left")
        ttk.Label(row,text="Country / hostname / IP").pack(side="left",padx=(10,4))
        self.gate_filter=tk.StringVar(); ttk.Entry(row,textvariable=self.gate_filter,width=22).pack(side="left")
        self.gate_sort=tk.StringVar(value="Score")
        ttk.Combobox(row,textvariable=self.gate_sort,state="readonly",width=12,values=("Score","Speed","Ping","Country")).pack(side="right")
        self.gate_filter.trace_add("write",lambda *_:self.render_gate()); self.gate_sort.trace_add("write",lambda *_:self.render_gate())
        chooser=ttk.Frame(frame); chooser.pack(fill="x",pady=3)
        ttk.Label(chooser,text="Double-click a relay:").pack(side="left",padx=(0,6))
        self.gate_action=tk.StringVar(value="OpenVPN • add + select")
        ttk.Combobox(chooser,textvariable=self.gate_action,state="readonly",values=("OpenVPN • add + select","SoftEther • official client"),width=29).pack(side="left")
        self.gate_tree=self.table(frame,("Country","Relay","IP","Mbps","Ping ms","Sessions","Logging","OVPN"),(105,150,128,70,70,72,85,50))
        self.gate_tree.bind("<Double-1>",self.double_gate)
        self.gate_status=tk.StringVar(value="Click Refresh to request the official VPN Gate CSV over HTTPS. Nothing is fetched automatically.")
        ttk.Label(frame,textvariable=self.gate_status,wraplength=820).pack(anchor="w",pady=6)
        buttons=ttk.Frame(frame); buttons.pack(fill="x",pady=3)
        ttk.Button(buttons,text="Choose relay",command=self.choose_gate).pack(side="left")
        ttk.Button(buttons,text="Copy selected relay",command=self.copy_gate).pack(side="left",padx=4)
        ttk.Button(buttons,text="Save OpenVPN .ovpn for review",command=self.export_gate).pack(side="left",padx=4)
        ttk.Button(buttons,text="Open SoftEther manager",command=self.open_softether).pack(side="left",padx=4)
        links=ttk.Frame(frame); links.pack(fill="x",pady=3)
        for label,url in [("Official VPN Gate list",HOME),("Get SoftEther + VPN Gate",SOFTETHER_DOWNLOAD),("SoftEther guide",SOFTETHER_GUIDE),("OpenVPN guide",OPENVPN_GUIDE),("Logging policy",POLICY)]:
            ttk.Button(links,text=label,command=lambda u=url:webbrowser.open(u)).pack(side="left",padx=2)
        ttk.Label(frame,text="CSV is a subset of the official relay list, not a guarantee of native SoftEther support. Confirm in the official plug-in. Published speed/ping are not your measured speed or latency. Double-click adds/selects OpenVPN after review; SoftEther uses its official plug-in. No auto-connect.",wraplength=820).pack(anchor="w",pady=5)
    def table(self,parent,columns,widths):
        holder=ttk.Frame(parent); holder.pack(fill="both",expand=True,pady=5)
        tree=ttk.Treeview(holder,columns=columns,show="headings",selectmode="browse",height=12)
        for col,width in zip(columns,widths):
            tree.heading(col,text=col); tree.column(col,width=width,minwidth=40,stretch=True)
        sy=ttk.Scrollbar(holder,orient="vertical",command=tree.yview)
        tree.configure(yscrollcommand=sy.set); sy.pack(side="right",fill="y"); tree.pack(side="left",fill="both",expand=True)
        return tree
    def refresh_gate(self):
        if self.gate_busy: return
        self.gate_busy=True; self.gate_refresh.state(["disabled"])
        self.gate_status.set("Fetching official VPN Gate relay list…")
        def worker():
            try: self.q.put((True,fetch_gate()))
            except Exception: self.q.put((False,"VPN Gate refresh failed. Check your internet connection or open the official list. No fallback hosts were contacted."))
        threading.Thread(target=worker,daemon=True).start()
    def poll(self):
        try: ok,value=self.q.get_nowait()
        except queue.Empty: pass
        else:
            self.gate_busy=False; self.gate_refresh.state(["!disabled"])
            if ok:
                self.rows=value; self.render_gate()
                self.gate_status.set(f"{len(value)} relays in latest response. Select a relay. Metrics are directory-reported; availability may change.")
            else:
                self.gate_status.set(value + (" Previous results retained (may be stale)." if self.rows else ""))
        self.win.after(150,self.poll)
    def render_gate(self):
        if not hasattr(self,"gate_tree"): return
        query=self.gate_filter.get().casefold().strip()
        rows=[r for r in self.rows if query in f"{r.country} {r.code} {r.ip} {r.hostname}".casefold()]
        kind=self.gate_sort.get()
        if kind=="Country": rows.sort(key=lambda r:(r.country.casefold(),r.hostname))
        elif kind=="Ping": rows=rank(rows,lambda r:r.ping)
        elif kind=="Speed": rows=rank(rows,lambda r:None if r.speed is None else -r.speed)
        else: rows=rank(rows,lambda r:None if r.score is None else -r.score)
        self.gate_tree.delete(*self.gate_tree.get_children()); self.index={}
        for i,r in enumerate(rows):
            idx=str(i); self.index[idx]=r
            self.gate_tree.insert("","end",iid=idx,values=(r.country,r.hostname,r.ip,metric(r.speed,1e6),metric(r.ping),metric(r.sessions),r.logging or "Unknown","Yes" if r.config else "No"))
    def selected_gate(self):
        sel=self.gate_tree.selection()
        if not sel:
            messagebox.showinfo("Select relay","Refresh and select a public relay first.",parent=self.win); return None
        return self.index.get(sel[0])
    @staticmethod
    def clicked_item(tree,event):
        if tree.identify_region(event.x,event.y) not in ("cell","tree"):
            return False
        item=tree.identify_row(event.y)
        if not item: return False
        tree.selection_set(item); tree.focus(item)
        return True
    def double_gate(self,event):
        if self.clicked_item(self.gate_tree,event):
            self.choose_gate()
        return "break"
    def choose_gate(self):
        relay=self.selected_gate()
        if not relay: return
        if self.gate_action.get()=="OpenVPN • add + select":
            if self.app.choose_public_openvpn(relay,self.win):
                self.win.destroy()
            return
        if not messagebox.askyesno("Choose SoftEther relay",f"Use {relay.hostname} / {relay.ip} in the official VPN Gate plug-in?\n\nStop torrenting and other tunnels before connecting. The selected IP will be copied and the manager opened; verify the matching relay in its list. No connection starts here.",parent=self.win,default="no"):
            return
        self.copy_gate()
        self.app.manager("SoftEther")
    def copy_gate(self):
        relay=self.selected_gate()
        if relay:
            self.win.clipboard_clear(); self.win.clipboard_append(relay.ip)
            self.gate_status.set(f"Copied {relay.ip}. Locate {relay.hostname} or this IP in the official client. No connection started.")
    def export_gate(self):
        relay=self.selected_gate()
        if not relay: return
        try: raw=gate_config(relay)
        except ValueError as exc:
            messagebox.showwarning("Manual review required",str(exc)+"\n\nUse the official VPN Gate website to download the profile and inspect it yourself.",parent=self.win); return
        if not messagebox.askyesno("Public profile • review only",f"Save the selected relay's supplied OpenVPN config for local review?\n\n{relay.hostname} / {relay.ip}\n\nThis relay is a volunteer server. It may log traffic or use legacy settings. The configuration is NOT verified for security, compatibility, certificate identity or P2P permission. Inspect before importing; do not weaken certificate checks to connect. No tunnel will start.",parent=self.win): return
        target=filedialog.asksaveasfilename(parent=self.win,title="Save for manual review",initialfile=f"vpngate-{relay.hostname[:20]}.ovpn",defaultextension=".ovpn",filetypes=[("OpenVPN profile","*.ovpn")])
        if not target: return
        try:
            path=Path(target)
            if path.suffix.lower()!=".ovpn": raise ValueError("Choose an .ovpn file.")
            with path.open("xb") as stream: stream.write(raw)
            self.gate_status.set("Profile saved for review. Inspect it in a text editor before importing in the OpenVPN card. Not imported or connected.")
        except (ValueError,OSError) as exc: messagebox.showerror("Not saved",str(exc),parent=self.win)
    def open_softether(self):
        if not messagebox.askyesno("Open official manager","Use the VPN Gate plug-in in the official SoftEther Client Manager. Confirm the relay's address and protocol. Stop torrenting and other tunnels before connecting. Open the manager?",parent=self.win): return
        self.app.manager("SoftEther")
    def build_trusted(self):
        frame=self.trusted
        ttk.Label(frame,text="AUTHORIZED PRIVATE / TRUSTED RELAYS",font=("Segoe UI",16,"bold")).pack(anchor="w")
        ttk.Label(frame,text="WireGuard and OpenVPN profiles you have already registered. Add country, known speed and latency, and confirmed P2P permission. No public WireGuard network or credentials are supplied.",wraplength=820).pack(anchor="w",pady=(4,10))
        row=ttk.Frame(frame); row.pack(fill="x")
        self.trusted_engine=tk.StringVar(value="All")
        ttk.Combobox(row,textvariable=self.trusted_engine,state="readonly",values=("All","WireGuard","OpenVPN"),width=12).pack(side="left")
        self.trusted_filter=tk.StringVar(); ttk.Label(row,text="Search country / profile").pack(side="left",padx=(10,4)); ttk.Entry(row,textvariable=self.trusted_filter,width=24).pack(side="left")
        self.trusted_sort=tk.StringVar(value="Country")
        ttk.Combobox(row,textvariable=self.trusted_sort,state="readonly",values=("Country","Speed","Ping","P2P permission"),width=16).pack(side="right")
        self.trust_tree=self.table(frame,("Protocol","Profile","Country","Known Mbps","Known ping ms","P2P permission"),(100,150,120,100,115,120))
        self.trust_tree.bind("<Double-1>",self.double_trusted)
        self.trust_index={}
        for var in (self.trusted_engine,self.trusted_filter,self.trusted_sort): var.trace_add("write",lambda *_:self.render_trusted())
        bar=ttk.Frame(frame); bar.pack(fill="x",pady=6)
        ttk.Button(bar,text="Refresh registered profiles",command=self.render_trusted).pack(side="left",padx=2)
        ttk.Button(bar,text="Edit selected relay details",command=self.edit_trusted).pack(side="left",padx=2)
        ttk.Button(bar,text="Select on dashboard",command=self.select_trusted).pack(side="left",padx=2)
        ttk.Label(frame,text="Double-click a trusted profile to select it on the dashboard. These are user-entered notes, not live measurements or independently verified permission. Use the WireGuard Traffic rate button for actual current transfer rates. Add more trusted .conf/.ovpn profiles on the main dashboard.",wraplength=820).pack(anchor="w",pady=4)
        self.trusted_status=tk.StringVar(value="No directory metadata leaves this computer." if self.directory else "Cannot read local directory. Preserve and repair relays.json: "+self.directory_error)
        ttk.Label(frame,textvariable=self.trusted_status,wraplength=820).pack(anchor="w")
        self.render_trusted()
    def render_trusted(self):
        if not hasattr(self,"trust_tree"): return
        rows=[]; q=self.trusted_filter.get().casefold().strip()
        for engine in ("WireGuard","OpenVPN"):
            if self.trusted_engine.get() not in ("All",engine): continue
            for name in self.app.catalog.names(engine):
                if self.app.catalog.is_public(engine,name): continue
                d=self.directory.get(engine,name) if self.directory else {"country":"","mbps":None,"ping":None,"p2p":False}
                if q in f"{name} {engine} {d['country']}".casefold(): rows.append((engine,name,d))
        order=self.trusted_sort.get()
        if order=="Speed": rows=rank(rows,lambda r:None if r[2]["mbps"] is None else -r[2]["mbps"])
        elif order=="Ping": rows=rank(rows,lambda r:r[2]["ping"])
        elif order=="P2P permission": rows.sort(key=lambda r:not r[2]["p2p"])
        else: rows.sort(key=lambda r:(r[2]["country"].casefold(),r[1].casefold()))
        self.trust_tree.delete(*self.trust_tree.get_children()); self.trust_index={}
        for i,(engine,name,d) in enumerate(rows):
            idx=str(i); self.trust_index[idx]=(engine,name)
            self.trust_tree.insert("","end",iid=idx,values=(engine,name,d["country"] or "Unknown",metric(d["mbps"]),metric(d["ping"]),"User-confirmed" if d["p2p"] else "Not confirmed"))
    def selected_trusted(self):
        sel=self.trust_tree.selection()
        if not sel:
            messagebox.showinfo("Select profile","Register an authorized WireGuard or OpenVPN profile on the dashboard, then refresh and select it here.",parent=self.win); return None
        return self.trust_index.get(sel[0])
    def double_trusted(self,event):
        if self.clicked_item(self.trust_tree,event):
            self.select_trusted()
        return "break"
    def select_trusted(self):
        selected=self.selected_trusted()
        if selected:
            engine,name=selected
            if name not in self.app.catalog.names(engine):
                self.render_trusted(); return
            self.app.refresh(engine,name); self.app.confirmed.set(False); self.win.destroy()
            self.app.status.set(f"Selected {engine} / {name}. No connection started.")
    def edit_trusted(self):
        selected=self.selected_trusted()
        if not selected or not self.directory: return
        engine,name=selected; old=self.directory.get(engine,name)
        dlg=MetadataDialog(self.win,name,old)
        if dlg.result is not None:
            try:
                if name not in self.app.catalog.names(engine): raise ValueError("Profile no longer registered.")
                self.directory.update(engine,name,dlg.result); self.render_trusted(); self.trusted_status.set("Local relay details saved.")
            except (ValueError,OSError) as exc: messagebox.showerror("Not saved",str(exc),parent=self.win)

class MetadataDialog(simpledialog.Dialog):
    def __init__(self,parent,name,old):
        self.old=old; super().__init__(parent,title="Relay details: "+name)
    def body(self,master):
        self.inputs={}
        for i,(field,label) in enumerate([("country","Country / region"),("mbps","Known Mbps (optional)"),("ping","Known latency ms (optional)")]):
            ttk.Label(master,text=label).grid(row=i,column=0,sticky="w",padx=6,pady=4)
            v=self.old[field]; e=ttk.Entry(master,width=28); e.insert(0,"" if v is None else str(v)); e.grid(row=i,column=1,padx=6,pady=4); self.inputs[field]=e
        self.p2p=tk.BooleanVar(value=self.old["p2p"])
        ttk.Checkbutton(master,variable=self.p2p,text="I verified the owner permits lawful P2P on this endpoint.").grid(row=3,column=0,columnspan=2,padx=6,pady=8,sticky="w")
        return self.inputs["country"]
    def validate(self):
        try:
            d={key:(int(e.get()) if e.get().strip() else None) if key!="country" else e.get() for key,e in self.inputs.items()}
            d["p2p"]=self.p2p.get(); self.result=TrustedDirectory.validate(d); return True
        except ValueError as exc:
            messagebox.showerror("Invalid details",str(exc),parent=self); return False
