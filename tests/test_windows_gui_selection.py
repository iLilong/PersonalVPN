"""Windows-only actual Tk widget interaction; no engine or network launched."""
import os
from pathlib import Path
import sys
import tempfile
import tkinter as tk
from types import SimpleNamespace
import unittest
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parents[1]/"client"),str(Path(__file__).resolve().parent)]
from personal_vpn import App
from profiles import ProfileCatalog
from relays import parse_gate
from test_relays import CONFIG, fixture_rows, row
from test_preview import CLIENT
from gate_selection import FOLDER, public_name

@unittest.skipUnless(os.name=="nt","Requires Windows Tk desktop")
class WindowsGuiSelection(unittest.TestCase):
    def test_doubleclick_exact_relay_and_trusted_profile(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d)
            root=tk.Tk(); self.addCleanup(root.destroy)
            catalog=ProfileCatalog(base/"profiles.json")
            a=base/"fast.conf"; a.write_text(CLIENT)
            b=base/"backup.conf"; b.write_text(CLIENT)
            catalog.add_wireguard(str(a)); catalog.add_wireguard(str(b))
            catalog.add_existing("OpenVPN","office")
            app=App(root,catalog)
            app.relay_browser(); root.update()
            ui=app.relay_window
            # Two records, same profile config must match each record's selected address.
            first=row()
            second=row(host="relay-two",ip="1.1.1.1",config=CONFIG.replace(b"relay-test.opengw.net",b"relay-two.opengw.net"))
            ui.rows=parse_gate(fixture_rows([first,second]))
            ui.render_gate()
            root.update()
            ids=ui.gate_tree.get_children()
            ui.gate_tree.selection_set(ids[0])
            x,y,w,h=ui.gate_tree.bbox(ids[1],column="#2")
            expected=ui.index[ids[1]]
            target=base/"OpenVPN"/"config"
            with patch("personal_vpn.find_engine",return_value=base/"openvpn-gui.exe"),patch("personal_vpn.user_config_dir",return_value=target),patch("personal_vpn.global_config_dir",return_value=base/"global"),patch("personal_vpn.messagebox.askyesno",return_value=True),patch("personal_vpn.run") as run:
                ui.double_gate(SimpleNamespace(x=x+w//2,y=y+h//2))
                root.update()
                expected_name=public_name(expected,CONFIG.replace(b"relay-test.opengw.net",b"relay-two.opengw.net"))
                self.assertEqual(app.entries["OpenVPN"].get(),expected_name)
                self.assertTrue(catalog.is_public("OpenVPN",expected_name))
                self.assertTrue((target/FOLDER/(expected_name+".ovpn")).exists())
                run.assert_not_called()
            app.relay_browser(); root.update(); ui=app.relay_window
            ui.tabs.select(ui.trusted); root.update()
            self.assertNotIn(expected_name,[ui.trust_tree.item(i,"values")[1] for i in ui.trust_tree.get_children()])
            chosen=next(i for i in ui.trust_tree.get_children() if ui.trust_index[i]==("WireGuard","backup"))
            x,y,w,h=ui.trust_tree.bbox(chosen,column="#2")
            ui.double_trusted(SimpleNamespace(x=x+w//2,y=y+h//2))
            root.update()
            self.assertEqual(app.entries["WireGuard"].get(),"backup")
            self.assertFalse(app.confirmed.get())
if __name__=="__main__": unittest.main()
