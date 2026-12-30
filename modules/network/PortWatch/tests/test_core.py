from pathlib import Path
import json
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch,mock_open
import psutil
from portwatch.core import parse_ports,address_scope,inspect,redacted,describe,write_report,owner

class Fake:
    def __init__(self,host,port,kind="tcp",status=None,pid=123,v6=False):
        self.laddr=(host,port);self.type=socket.SOCK_STREAM if kind=="tcp" else socket.SOCK_DGRAM
        self.family=socket.AF_INET6 if v6 else socket.AF_INET
        self.status=status if status is not None else (psutil.CONN_LISTEN if kind=="tcp" else psutil.CONN_NONE)
        self.pid=pid
    @property
    def raddr(self):raise AssertionError("remote endpoint must not be accessed")

class ParseTests(unittest.TestCase):
    def test_ports_unique(self):
        self.assertEqual(parse_ports("443,80 8000-8002,80"),[80,443,8000,8001,8002])
    def test_bad_ports(self):
        for v in ("","0","65536","1-1000","2-1","host:80","-80","*.example.test"):
            with self.assertRaises(ValueError):parse_ports(v)
    def test_scopes(self):
        for host,scope in (("0.0.0.0","wildcard"),("::","wildcard"),("127.0.0.2","loopback"),("::1","loopback"),
                           ("::ffff:127.0.0.1","loopback"),("192.0.2.1","specific_address")):
            self.assertEqual(address_scope(host)[1],scope)
    def test_scope_id_redacted(self):
        self.assertEqual(address_scope("fe80::1%PRIVATE-IFACE"),("fe80::1","specific_address"))
    def test_invalid_address(self):
        self.assertEqual(address_scope("PRIVATE"),(None,"unknown"))

class InspectTests(unittest.TestCase):
    def test_tcp_listener_only(self):
        rows=[Fake("127.0.0.1",80),Fake("0.0.0.0",80,status=psutil.CONN_ESTABLISHED),Fake("0.0.0.0",81)]
        r=inspect("80,81,82","tcp",connection_reader=lambda kind:rows,owner_reader=lambda pid:("fixture.exe","observed"))
        self.assertEqual(len(r["ports"][0]["sockets"]),1);self.assertEqual(r["ports"][0]["sockets"][0]["scope"],"loopback")
        self.assertEqual(r["ports"][1]["sockets"][0]["scope"],"wildcard")
        self.assertEqual(r["ports"][2]["status"],"not_observed")
        self.assertIn("does not mean available",describe(r))
    def test_udp_bound(self):
        r=inspect("53","udp",connection_reader=lambda kind:[Fake("::",53,kind="udp",v6=True)],
                  owner_reader=lambda pid:("resolver","observed"))
        self.assertEqual(r["ports"][0]["sockets"][0]["socket_type"],"UDP bound")
        self.assertEqual(r["ports"][0]["sockets"][0]["family"],"IPv6")
    def test_permission_denied_query(self):
        def read(kind):raise psutil.AccessDenied()
        r=inspect("80","tcp",connection_reader=read)
        self.assertEqual(r["queries"]["tcp"]["limit_or_error"],"permission_denied")
        self.assertEqual(r["ports"][0]["status"],"query_unavailable_or_partial")
        self.assertTrue(r["ports"][0]["query_partial"])
    def test_protocol_partial(self):
        def read(kind):
            if kind=="tcp":raise psutil.AccessDenied()
            return [Fake("127.0.0.1",80,"udp",pid=None)]
        r=inspect("80","both",connection_reader=read)
        self.assertNotEqual(r["ports"][0]["status"],r["ports"][1]["status"])
        self.assertEqual(r["ports"][1]["sockets"][0]["owner_status"],"pid_unavailable")
    def test_linux_comm_only_no_cmdline(self):
        with patch('portwatch.core.sys.platform','linux'),patch('portwatch.core.Path.open',mock_open(read_data=b'fixture-label\n')) as f,patch('portwatch.core.psutil.Process') as proc:
            self.assertEqual(owner(123),('fixture-label','observed'))
            proc.assert_not_called();f.assert_called_once_with('rb')
    def test_no_pid_owner_lookup(self):
        r=inspect("80","tcp",connection_reader=lambda kind:[Fake("::",80,pid=None,v6=True)],
                  owner_reader=lambda pid:self.fail("must not query absent PID"))
        self.assertEqual(r["ports"][0]["sockets"][0]["owner_status"],"pid_unavailable")
    def test_owner_permission(self):
        r=inspect("80","tcp",connection_reader=lambda kind:[Fake("127.0.0.1",80)],
                  owner_reader=lambda pid:(None,"permission_denied"))
        self.assertEqual(r["ports"][0]["sockets"][0]["owner_status"],"permission_denied")
    def test_dedup_and_owner_cache(self):
        calls=[]
        def own(pid):calls.append(pid);return ("fixture","observed")
        r=inspect("80","tcp",connection_reader=lambda kind:[Fake("127.0.0.1",80),Fake("127.0.0.1",80),Fake("0.0.0.0",80)],
                  owner_reader=own)
        self.assertEqual(calls,[123]);self.assertEqual(len(r["ports"][0]["sockets"]),2)
    def test_selected_only_owner_lookup(self):
        calls=[]
        def own(pid):calls.append(pid);return ("fixture","observed")
        inspect("80","tcp",connection_reader=lambda kind:[Fake("127.0.0.1",80,pid=111),Fake("127.0.0.1",81,pid=222)],owner_reader=own)
        self.assertEqual(calls,[111])
    def test_partial_bound(self):
        r=inspect("80,81","tcp",connection_reader=lambda kind:[Fake("127.0.0.1",80),Fake("127.0.0.1",81)],
                  max_connections=1,owner_reader=lambda pid:("fixture","observed"))
        self.assertTrue(r["ports"][0]["query_partial"])
        self.assertEqual(r["ports"][0]["status"],"observed")
        self.assertEqual(r["ports"][1]["status"],"query_unavailable_or_partial")
    def test_redact_and_basename(self):
        r=inspect("80","tcp",connection_reader=lambda kind:[Fake("192.0.2.1",80)],
                  owner_reader=lambda pid:(r"C:\Users\PRIVATE\program.exe","observed"))
        self.assertEqual(r["ports"][0]["sockets"][0]["process_name"],"program.exe")
        self.assertNotIn("PRIVATE",json.dumps(r))
        data=json.dumps(redacted(r))
        self.assertNotIn("192.0.2.1",data);self.assertNotIn("program.exe",data)
        self.assertNotIn('"pid"',data)
    def test_no_remote_or_socket_probe(self):
        with patch("socket.socket",side_effect=AssertionError("must not create socket")):
            r=inspect("80","tcp",connection_reader=lambda kind:[Fake("127.0.0.1",80)],owner_reader=lambda pid:("fixture","observed"))
        self.assertEqual(r["ports"][0]["status"],"observed")
    def test_export_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"report.json";write_report({"a":1},p)
            with self.assertRaises(FileExistsError):write_report({"a":2},p)
            self.assertEqual(json.loads(p.read_text()),{"a":1})

class CliTests(unittest.TestCase):
    def test_actual_local_snapshot(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"snapshot.json"
            x=subprocess.run([sys.executable,"-m","portwatch","inspect","--ports","65535","--protocol","tcp","--redacted","--output",str(p)],capture_output=True,text=True,timeout=10)
            self.assertEqual(x.returncode,0,x.stderr)
            r=json.loads(p.read_text());self.assertEqual(r["selected_ports"],[65535])
            self.assertNotIn("local_address",p.read_text())

if __name__=="__main__":unittest.main()
