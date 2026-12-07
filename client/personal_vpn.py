"""Local, native Tkinter controller. No accounts, subscriptions, or telemetry."""
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import threading
import queue
import webbrowser
import os
from controller import VERSION, find_engine, run

BG = "#0d1420"
PANEL = "#172334"
TEXT = "#e8eef6"
MUTED = "#9eafc0"
GREEN = "#57d8a0"
LINKS = {
    "WireGuard": "https://www.wireguard.com/install/",
    "SoftEther": "https://www.softether-download.com/",
    "OpenVPN": "https://openvpn.net/community-downloads/",
}
DETAILS = {
    "WireGuard": ("01 · PRIMARY", "UDP 51820  •  Torrenting and normal use", "Local trusted .conf file"),
    "SoftEther": ("02 · SECONDARY", "TCP 443  •  Alternative HTTPS tunnel", "Existing SoftEther account name"),
    "OpenVPN": ("03 · TERTIARY", "UDP 1194 / TCP 8443  •  Compatibility", "Existing OpenVPN GUI profile name"),
}
class App:
    def __init__(self, root):
        self.root = root
        self.busy = False
        self.queue = queue.Queue()
        root.title(f"Personal VPN  ·  {VERSION}")
        root.geometry("760x650")
        root.minsize(700, 610)
        root.configure(bg=BG)
        self.entries = {}
        self.buttons = []
        self.status = tk.StringVar(value="Ready · No connection has been verified.")
        self.confirmed = tk.BooleanVar(value=False)
        header = tk.Frame(root, bg=BG, padx=24, pady=18)
        header.pack(fill="x")
        tk.Label(header, text="PERSONAL VPN", fg=TEXT, bg=BG, font=("Segoe UI", 24, "bold")).pack(anchor="w")
        tk.Label(header, text="OPEN SOURCE  /  SELF-HOSTED  /  NO SUBSCRIPTION", fg=GREEN, bg=BG, font=("Segoe UI", 10, "bold")).pack(anchor="w")
        for engine, (priority, desc, hint) in DETAILS.items():
            card = tk.Frame(root, bg=PANEL, padx=14, pady=10)
            card.pack(fill="x", padx=24, pady=5)
            top = tk.Frame(card, bg=PANEL); top.pack(fill="x")
            tk.Label(top, text=engine, fg=TEXT, bg=PANEL, font=("Segoe UI", 15, "bold")).pack(side="left")
            tk.Label(top, text=priority, fg=GREEN, bg=PANEL, font=("Segoe UI", 9, "bold")).pack(side="right")
            tk.Label(card, text=desc, fg=MUTED, bg=PANEL, font=("Segoe UI", 10)).pack(anchor="w")
            pathbar = tk.Frame(card, bg=PANEL); pathbar.pack(fill="x", pady=(6, 1))
            v = tk.StringVar(value="" if engine == "WireGuard" else "personal-vpn")
            self.entries[engine] = v
            ent = ttk.Entry(pathbar, textvariable=v)
            ent.pack(side="left", fill="x", expand=True)
            if engine == "WireGuard":
                ttk.Button(pathbar, text="Browse", command=self.browse).pack(side="left", padx=5)
            tk.Label(card, text=hint, fg=MUTED, bg=PANEL, font=("Segoe UI", 9)).pack(anchor="w")
            bar = tk.Frame(card, bg=PANEL); bar.pack(fill="x", pady=(5, 0))
            for op in ("connect", "disconnect", "status"):
                b = ttk.Button(bar, text=op.title(), command=lambda e=engine, o=op: self.request(e,o))
                b.pack(side="left", padx=(0, 5))
                self.buttons.append(b)
            text = "Installed" if find_engine(engine) else "Install official engine"
            ttk.Button(bar, text=text, command=lambda e=engine: webbrowser.open(LINKS[e])).pack(side="right")
        tk.Checkbutton(root, variable=self.confirmed, text="I have stopped torrenting before switching/disconnecting and use only one VPN at a time.",
                       bg=BG, fg=TEXT, selectcolor=PANEL, activebackground=BG, activeforeground=TEXT,
                       wraplength=680, justify="left").pack(anchor="w", padx=24, pady=(8,2))
        tk.Label(root, textvariable=self.status, fg=GREEN, bg=BG, wraplength=690, justify="left", font=("Segoe UI", 10)).pack(anchor="w", padx=24, pady=4)
        tk.Label(root, text="Manual switching only • Status is not a leak test • Exiting does not disconnect VPNs.", fg=MUTED, bg=BG, font=("Segoe UI", 9)).pack(anchor="w", padx=24)
        root.after(100, self.poll)
        root.protocol("WM_DELETE_WINDOW", self.close)
    def browse(self):
        p = filedialog.askopenfilename(filetypes=[("WireGuard configuration", "*.conf")])
        if p:
            self.entries["WireGuard"].set(p)
    def request(self, engine, operation):
        if self.busy:
            return
        if os.name != "nt":
            messagebox.showinfo("Windows required", "This is the Windows controller; no network commands are run on this OS.")
            return
        if operation in ("connect", "disconnect") and not self.confirmed.get():
            messagebox.showwarning("Safety check", "Pause/exit qBittorrent, verify the previous tunnel is disconnected, and acknowledge the safety check.")
            return
        profile = self.entries[engine].get().strip()
        if operation in ("connect", "disconnect"):
            if not messagebox.askyesno("Confirm tunnel operation", f"{operation.title()} {engine}? This changes network connectivity. Confirm that torrenting is stopped."):
                return
        self.confirmed.set(False)
        self.busy = True
        for b in self.buttons:
            b.state(["disabled"])
        self.status.set(f"{engine}: {operation} requested...")
        def worker():
            try:
                result = run(engine, operation, profile)
            except (ValueError, OSError, RuntimeError, TimeoutError) as exc:
                result = f"Not verified: {exc}"
            except Exception:
                result = "Operation failed or timed out. Inspect the official client before retrying."
            self.queue.put(result)
        threading.Thread(target=worker, daemon=True).start()
    def poll(self):
        try:
            result = self.queue.get_nowait()
        except queue.Empty:
            pass
        else:
            self.status.set(result)
            self.busy = False
            for b in self.buttons:
                b.state(["!disabled"])
        self.root.after(100, self.poll)
    def close(self):
        if self.busy:
            messagebox.showwarning("In progress", "Wait for the current command to finish.")
            return
        self.root.destroy()

if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()
