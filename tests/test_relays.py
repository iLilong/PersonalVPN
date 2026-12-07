import base64
import csv
from dataclasses import replace
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"client"))
from relays import FIELDS, Relay, parse_gate, gate_config, official_url, TrustedDirectory, fetch_gate, API
from relay_ui import rank

CONFIG = b"""client
dev tun
proto udp
remote relay-test.opengw.net 1194
remote-cert-tls server
<ca>
-----BEGIN CERTIFICATE-----
ZmljdGl0aW91cyB0ZXN0
-----END CERTIFICATE-----
</ca>
"""
def fixture_rows(rows):
    stream=io.StringIO()
    writer=csv.writer(stream,lineterminator="\n")
    writer.writerow(["*vpn_servers"])
    writer.writerow(["#"+FIELDS[0],*FIELDS[1:]])
    writer.writerows(rows)
    writer.writerow(["*"])
    return stream.getvalue().encode()
def row(host="relay-test",ip="8.8.8.8",speed="123000000",ping="24",config=CONFIG):
    return [host,ip,"2000",ping,speed,"Test, Country","TC","5","1000","10","1000","2weeks","Operator","Note with comma, and quote",base64.b64encode(config).decode()]
class GateTests(unittest.TestCase):
    def test_parse_shape_and_metrics(self):
        relay,=parse_gate(fixture_rows([row()]))
        self.assertEqual(relay.country,"Test, Country")
        self.assertEqual(relay.speed,123000000)
        self.assertEqual(relay.ping,24)
        self.assertEqual(relay.logging,"2weeks")
        self.assertEqual(gate_config(relay),CONFIG)
    def test_unknown_metrics(self):
        relay,=parse_gate(fixture_rows([row(speed="-",ping="-")]))
        self.assertIsNone(relay.speed)
        self.assertIsNone(relay.ping)
        self.assertEqual(rank([None,2,1],lambda x:x),[1,2,None])
    def test_bad_rows_and_duplicates(self):
        rows=[row(),row(),row(ip="127.0.0.1"),row(ip="224.0.0.1"),row(host="bad/host"),["bad"]]
        self.assertEqual(len(parse_gate(fixture_rows(rows))),1)
    def test_header(self):
        with self.assertRaises(ValueError): parse_gate(b"<!doctype html>")
        with self.assertRaises(ValueError): parse_gate(b"*vpn_servers\n#Wrong\n*\n")
    def test_https_only(self):
        self.assertTrue(official_url(API))
        for url in ["http://www.vpngate.net/","https://vpngate.net.evil.test","https://vpngate.net:8443","https://vpngate.net@evil.test","https://user@vpngate.net"]:
            self.assertFalse(official_url(url))
    def test_fetch_only_official_url(self):
        with patch("relays.build_opener") as opener:
            response=opener.return_value.open.return_value.__enter__.return_value
            response.geturl.return_value=API; response.read.return_value=fixture_rows([row()])
            self.assertEqual(len(fetch_gate()),1)
            request=opener.return_value.open.call_args.args[0]
            self.assertEqual(request.full_url,API)
            response.geturl.return_value="https://example.com/"
            with self.assertRaises(ValueError): fetch_gate()
    def test_reject_unsafe_directives_and_remote(self):
        bad=[CONFIG+b"up evil.cmd\n",CONFIG+b"plugin evil.dll\n",CONFIG+b"config other.conf\n",CONFIG+b"script-security 2\n",CONFIG+b"management 127.0.0.1 1234\n",CONFIG.replace(b"relay-test.opengw.net",b"evil.example"),CONFIG+b"remote 8.8.8.8 1234\n",CONFIG+b"ca outside.pem\n",CONFIG.replace(b"</ca>",b"</cert>"),CONFIG.replace(b"dev tun",b"dev tun\x00")]
        for cfg in bad:
            with self.subTest(cfg=cfg):
                relay,=parse_gate(fixture_rows([row(config=cfg)]))
                with self.assertRaises(ValueError): gate_config(relay)
    def test_missing_config(self):
        relay,=parse_gate(fixture_rows([row(config=b"")]))
        with self.assertRaises(ValueError): gate_config(relay)
class LocalDirectoryTests(unittest.TestCase):
    def test_metadata_roundtrip_no_credentials(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"relays.json"
            local=TrustedDirectory(p)
            self.assertFalse(local.get("WireGuard","MyServer")["p2p"])
            local.update("WireGuard","MyServer",{"country":"India","mbps":100,"ping":12,"p2p":True,"PrivateKey":"must-not-be-saved"})
            self.assertEqual(TrustedDirectory(p).get("WireGuard","MyServer"),{"country":"India","mbps":100,"ping":12,"p2p":True})
            self.assertNotIn("must-not-be-saved",p.read_text())
            local.update("WireGuard","MyServer",{})
            self.assertFalse(TrustedDirectory(p).get("WireGuard","MyServer")["p2p"])
    def test_invalid_values_and_unknown_p2p(self):
        with self.assertRaises(ValueError): TrustedDirectory.validate({"mbps":-1})
        with self.assertRaises(ValueError): TrustedDirectory.validate({"ping":"24"})
        self.assertFalse(TrustedDirectory.validate({"p2p":"yes"})["p2p"])
    def test_invalid_names(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):
                TrustedDirectory(Path(d)/"relays.json").update("WireGuard","../bad",{})
if __name__=="__main__":
    unittest.main()
