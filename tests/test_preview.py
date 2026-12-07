import os
import sys
import base64
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "client"), str(ROOT / "server")]
import controller as c
import prepare as p

KEY = base64.b64encode(bytes(range(32))).decode()
SERVER, CLIENT = p.wireguard("vpn.example.com",KEY,KEY,KEY,KEY,KEY)

class Validation(unittest.TestCase):
    def test_valid_profile(self):
        c.validate_wireguard(CLIENT)
    def test_missing_ipv6_route(self):
        with self.assertRaises(ValueError):
            c.validate_wireguard(CLIENT.replace(", ::/0",""))
    def test_missing_ipv6_address(self):
        with self.assertRaises(ValueError):
            c.validate_wireguard(CLIENT.replace(", fd66:66:66::2/128",""))
    def test_script_injection(self):
        with self.assertRaises(ValueError):
            c.validate_wireguard(CLIENT.replace("[Interface]", "[Interface]\nPostUp = cmd /c evil"))
    def test_duplicate_peer(self):
        with self.assertRaises(ValueError):
            c.validate_wireguard(CLIENT+"\n[Peer]\n")
    def test_bad_key(self):
        with self.assertRaises(ValueError):
            c.validate_wireguard(CLIENT.replace(KEY,"not-a-key"))
    def test_name_validation(self):
        for bad in ("../path", "/CMD", "a; b", "a b", "", "a"*33):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                c.profile_name(bad)
        self.assertEqual(c.profile_name("personal-vpn-udp"),"personal-vpn-udp")
    def test_wg_commands(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/"personal-vpn.conf"
            f.write_text(CLIENT)
            e=Path("wireguard.exe")
            self.assertEqual(c.command("WireGuard","connect",str(f),e), ["wireguard.exe","/installtunnelservice",str(f)])
            self.assertEqual(c.command("WireGuard","disconnect",str(f),e), ["wireguard.exe","/uninstalltunnelservice","personal-vpn"])
            self.assertEqual(c.command("WireGuard","status",str(f),Path("wg.exe")), ["wg.exe","show","personal-vpn","latest-handshakes"])
    def test_non_wg_commands(self):
        self.assertEqual(c.command("SoftEther","connect","personal-vpn",Path("vpncmd.exe")),["vpncmd.exe","localhost","/CLIENT","/CMD","AccountConnect","personal-vpn"])
        self.assertEqual(c.command("OpenVPN","disconnect","personal-vpn",Path("openvpn-gui.exe")),["openvpn-gui.exe","--command","disconnect","personal-vpn"])
        with self.assertRaises(ValueError):
            c.command("OpenVPN","status","personal-vpn",Path("openvpn-gui.exe"))
    def test_non_windows_is_safe(self):
        if os.name != "nt":
            with self.assertRaises(OSError):
                c.run("WireGuard","connect","dummy.conf")

class Server(unittest.TestCase):
    def test_parameters(self):
        p.validate("vpn.example.com","enp3s0")
        p.validate("8.8.8.8","eth0")
        for host, wan in (("192.168.1.1","eth0"),("vpn.com:443","eth0"),("a;ls","eth0"),("vpn.com","eth0;ls"),("vpn.com","pvwg0")):
            with self.subTest(host=host,wan=wan), self.assertRaises(ValueError):
                p.validate(host,wan)
    def test_port_forward_scoped(self):
        n=p.firewall("eth0",True)
        for proto in ("tcp","udp"):
            self.assertIn(f'{proto} dport 45000 dnat to 10.66.66.2:45000',n)
        self.assertIn('iifname "eth0" oifname "pvwg0"',n)
        self.assertNotIn("45000",p.firewall("eth0",False))
        self.assertIn("table ip6 personal_vpn6",n)
        self.assertNotIn("flush ruleset",n)
    def test_server_configs(self):
        for proto, port, dev in (("udp",1194,"pvovpn0"),("tcp",8443,"pvovpn1")):
            config=p.openvpn_config(proto)
            self.assertIn(f"port {port}",config)
            self.assertIn(f"dev {dev}",config)
            self.assertIn("remote-cert-tls client",config)
            profile=p.openvpn_client("vpn.example.com",proto)
            self.assertIn("remote-cert-tls server",profile)
            self.assertIn("REPLACE_WITH_DEVICE_PRIVATE_KEY",profile)
    def test_generation_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"private"
            argv=["prepare.py","--endpoint","vpn.example.com","--wan","eth0","--out",str(out)]
            with patch.object(sys,"argv",argv):
                p.main()
            self.assertFalse(out.exists())
            with patch.object(sys,"argv",argv+["--generate"]), patch.object(p.shutil,"which",return_value="/usr/bin/wg"),patch.object(p,"key",return_value=KEY):
                p.main()
                self.assertEqual(len(list(out.iterdir())),7)
                if os.name!="nt":
                    self.assertEqual(out.stat().st_mode & 0o777,0o700)
                    for f in out.iterdir():
                        self.assertEqual(f.stat().st_mode&0o777,0o600)
                c.validate_wireguard((out/"personal-vpn.conf").read_text())
                with self.assertRaises(SystemExit):
                    p.main()
if __name__ == "__main__":
    unittest.main()
