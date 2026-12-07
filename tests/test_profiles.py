import os,sys,tempfile,unittest,json
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"client"),str(ROOT/"server")]
import controller as c
from profiles import ProfileCatalog
from test_preview import CLIENT,KEY

class Profiles(unittest.TestCase):
    def test_catalog_multiple_protocols(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); db=root/"profiles.json"; a=root/"fast.conf"; b=root/"backup.conf"
            a.write_text(CLIENT); b.write_text(CLIENT)
            store=ProfileCatalog(db)
            store.add_wireguard(str(a)); store.add_wireguard(str(b))
            store.add_existing("SoftEther","tcp443"); store.add_existing("OpenVPN","udp1194")
            store.add_existing("OpenVPN","tcp8443")
            again=ProfileCatalog(db)
            self.assertEqual(again.names("WireGuard"),("backup","fast"))
            self.assertEqual(again.names("SoftEther"),("tcp443",))
            self.assertEqual(again.names("OpenVPN"),("tcp8443","udp1194"))
            self.assertEqual(again.get("WireGuard","fast"),str(a))
            self.assertNotIn(KEY,db.read_text())
            self.assertNotIn("PrivateKey",db.read_text())
            again.remove("WireGuard","fast")
            self.assertTrue(a.exists())
            self.assertEqual(ProfileCatalog(db).names("WireGuard"),("backup",))
    def test_duplicate_unchanged(self):
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/"profiles.json"; store=ProfileCatalog(db)
            store.add_existing("OpenVPN","office")
            original=db.read_bytes()
            with self.assertRaises(ValueError): store.add_existing("OpenVPN","OFFICE")
            self.assertEqual(original,db.read_bytes())
    def test_catalog_rejects_corrupt_data(self):
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/"profiles.json"; db.write_text("not json")
            with self.assertRaises(ValueError): ProfileCatalog(db)
            self.assertEqual(db.read_text(),"not json")
    def test_catalog_never_copies_private_file(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); db=root/"app"/"profiles.json"; f=root/"secret.conf"; f.write_text(CLIENT)
            ProfileCatalog(db).add_wireguard(str(f))
            self.assertEqual(list(db.parent.iterdir()),[db])
            self.assertEqual(f.read_text(),CLIENT)
    def test_import_commands(self):
        with tempfile.TemporaryDirectory() as d:
            s=Path(d)/"account.vpn"; s.write_text("sample")
            o=Path(d)/"profile.ovpn"; o.write_text("sample")
            self.assertEqual(c.import_command("SoftEther",s,Path("vpncmd.exe")),["vpncmd.exe","localhost","/CLIENT","/CMD","AccountImport",str(s)])
            self.assertEqual(c.import_command("OpenVPN",o,Path("openvpn-gui.exe")),["openvpn-gui.exe","--command","import",str(o)])
            with self.assertRaises(ValueError): c.import_command("SoftEther",o,Path("vpncmd.exe"))
    def test_transfer_rate(self):
        self.assertEqual(c.parse_transfer(KEY+"\t1250000\t2500000\n"),(1250000,2500000))
        self.assertEqual(c.transfer_rate((0,0),(1250000,2500000),2),(5.0,10.0))
        with self.assertRaises(ValueError): c.transfer_rate((5,0),(1,1),2)
        with self.assertRaises(ValueError): c.parse_transfer("invalid")
    def test_save_failure_rolls_back(self):
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/"profiles.json"; store=ProfileCatalog(db)
            with patch.object(store,"save",side_effect=OSError("test error")):
                with self.assertRaises(OSError): store.add_existing("OpenVPN","test")
            self.assertEqual(store.names("OpenVPN"),())
if __name__=="__main__": unittest.main()
