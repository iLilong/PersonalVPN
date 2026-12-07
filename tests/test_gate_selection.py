from dataclasses import replace
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock,patch
sys.path[:0]=[str(Path(__file__).resolve().parents[1]/"client"),str(Path(__file__).resolve().parent)]
from gate_selection import apply_selection, public_name, config_summary, verify_selected_public, FOLDER
from relays import parse_gate
from profiles import ProfileCatalog
from relay_ui import RelayBrowser
from test_relays import CONFIG,fixture_rows,row

class GateSelectionTests(unittest.TestCase):
    def setUp(self):
        self.d=tempfile.TemporaryDirectory(); self.addCleanup(self.d.cleanup)
        self.root=Path(self.d.name)
        self.catalog=ProfileCatalog(self.root/"profiles.json")
        self.config=self.root/"OpenVPN"/"config"
        self.relay=parse_gate(fixture_rows([row()]))[0]
        self.name=public_name(self.relay,CONFIG)
    def test_register_select_reuse_and_preserve_existing(self):
        self.catalog.add_existing("OpenVPN","myoffice")
        name,target=apply_selection(self.config,self.relay,self.catalog)
        self.assertEqual(name,self.name)
        self.assertEqual(target.read_bytes(),CONFIG)
        self.assertEqual(self.catalog.names("OpenVPN"),("myoffice",name))
        self.assertTrue(ProfileCatalog(self.catalog.path).is_public("OpenVPN",name))
        self.assertFalse(self.catalog.is_public("OpenVPN","myoffice"))
        self.assertEqual(apply_selection(self.config,self.relay,self.catalog),(name,target))
        self.assertEqual(len(list(target.parent.glob("*.ovpn"))),1)
        verify_selected_public(self.config,name)
    def test_never_overwrite_existing_or_global(self):
        path=self.config/FOLDER/(self.name+".ovpn"); path.parent.mkdir(parents=True)
        path.write_bytes(b"other data")
        with self.assertRaises(ValueError): apply_selection(self.config,self.relay,self.catalog)
        self.assertEqual(path.read_bytes(),b"other data")
        path.unlink()
        global_dir=self.root/"global"; global_dir.mkdir()
        (global_dir/(self.name+".ovpn")).write_bytes(CONFIG)
        with self.assertRaises(ValueError): apply_selection(self.config,self.relay,self.catalog,global_config=global_dir)
        self.assertEqual(self.catalog.names("OpenVPN"),())
    def test_invalid_dir_and_bad_config(self):
        with self.assertRaises(ValueError): apply_selection(self.root/"config-auto",self.relay,self.catalog)
        bad=replace(self.relay,config="not-base64")
        with self.assertRaises(ValueError): apply_selection(self.config,bad,self.catalog)
        self.assertFalse(self.config.exists())
    def test_rollback_catalog_save_failure(self):
        with patch.object(self.catalog,"save",side_effect=OSError("test")):
            with self.assertRaises(OSError): apply_selection(self.config,self.relay,self.catalog)
        self.assertEqual(self.catalog.names("OpenVPN"),())
        self.assertEqual(self.catalog.public_openvpn,set())
        self.assertFalse((self.config/FOLDER/(self.name+".ovpn")).exists())
    def test_mutation_and_script_refused(self):
        name,path=apply_selection(self.config,self.relay,self.catalog)
        path.write_bytes(CONFIG+b"up evil.bat\n")
        with self.assertRaises(ValueError): verify_selected_public(self.config,name)
        path.write_bytes(CONFIG)
        (path.parent/(name+"_pre.bat")).write_text("echo BAD")
        with self.assertRaises(ValueError): verify_selected_public(self.config,name)
        with self.assertRaises(ValueError): apply_selection(self.config,self.relay,self.catalog)
    def test_remove_then_reselect(self):
        name,path=apply_selection(self.config,self.relay,self.catalog)
        self.catalog.remove("OpenVPN",name)
        self.assertFalse(self.catalog.is_public("OpenVPN",name))
        self.assertTrue(path.exists())
        with self.assertRaises(ValueError): self.catalog.add_existing("OpenVPN",name)
        self.assertEqual(apply_selection(self.config,self.relay,self.catalog),(name,path))
    def test_summary_hides_inline_material(self):
        summary=config_summary(CONFIG)
        self.assertIn("remote relay-test.opengw.net 1194",summary)
        self.assertIn("[inline data hidden]",summary)
        self.assertNotIn("ZmljdGl0aW91cyB0ZXN0",summary)
    def test_doubleclick_exact_row_and_headers(self):
        event=Mock(x=2,y=8); tree=Mock(); tree.identify_region.return_value="heading"
        self.assertFalse(RelayBrowser.clicked_item(tree,event))
        tree.selection_set.assert_not_called()
        tree.identify_region.return_value="cell"; tree.identify_row.return_value="specific-iid"
        self.assertTrue(RelayBrowser.clicked_item(tree,event))
        tree.selection_set.assert_called_once_with("specific-iid")
        tree.focus.assert_called_once_with("specific-iid")
    def test_dispatch_public_and_trusted(self):
        browser=Mock()
        browser.clicked_item.return_value=True
        self.assertEqual(RelayBrowser.double_gate(browser,Mock()),"break")
        browser.choose_gate.assert_called_once()
        self.assertEqual(RelayBrowser.double_trusted(browser,Mock()),"break")
        browser.select_trusted.assert_called_once()
    def test_cancel_does_not_select_or_open(self):
        browser=Mock()
        browser.selected_gate.return_value=self.relay
        browser.gate_action.get.return_value="OpenVPN • add + select"
        browser.app.choose_public_openvpn.return_value=False
        RelayBrowser.choose_gate(browser)
        browser.win.destroy.assert_not_called()
        browser.gate_action.get.return_value="SoftEther • official client"
        with patch("relay_ui.messagebox.askyesno",return_value=False):
            RelayBrowser.choose_gate(browser)
        browser.copy_gate.assert_not_called()
        browser.app.manager.assert_not_called()
    def test_softether_selection_handoff(self):
        browser=Mock(); browser.selected_gate.return_value=self.relay
        browser.gate_action.get.return_value="SoftEther • official client"
        with patch("relay_ui.messagebox.askyesno",return_value=True):
            RelayBrowser.choose_gate(browser)
        browser.copy_gate.assert_called_once()
        browser.app.manager.assert_called_once_with("SoftEther")
if __name__=="__main__": unittest.main()
