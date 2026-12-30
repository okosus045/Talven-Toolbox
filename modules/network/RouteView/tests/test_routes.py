import json,tempfile,threading,unittest
from pathlib import Path
from unittest.mock import patch
from routeview.core import *
from routeview.backends import parse_ip,parse_proc,parse_windows,capture,ProbeError,run_fixed,PS_SCRIPT
def raw(v):return json.dumps(v).encode()
class ParsingTests(unittest.TestCase):
    def test_linux_default(self):
        rows,bad,lim=parse_ip(raw([{'dst':'default','gateway':'192.0.2.1','dev':'eth-demo','metric':100}]),4)
        self.assertEqual(rows,[normalize('0.0.0.0/0','192.0.2.1','eth-demo',100,'main','unicast')]);self.assertEqual(bad,0);self.assertFalse(lim)
    def test_ipv6_default(self):
        rows,*_=parse_ip(raw([{'dst':'default','gateway':'fe80::1','dev':'lan'}]),6);self.assertEqual(rows[0].destination,'::/0')
    def test_linux_prefix(self):
        rows,*_=parse_ip(raw([{'dst':'192.0.2.22/24','dev':'lan','table':100}]),4);self.assertEqual(rows[0].destination,'192.0.2.0/24');self.assertEqual(rows[0].table,'100')
    def test_multipath(self):
        rows,bad,_=parse_ip(raw([{'dst':'default','nexthops':[{'gateway':'192.0.2.1','dev':'a','weight':1},{'gateway':'192.0.2.2','dev':'b','weight':3}]}]),4)
        self.assertEqual([x.weight for x in rows],[1,3]);self.assertEqual(bad,0)
    def test_invalid_hop(self):
        rows,bad,_=parse_ip(raw([{'dst':'default','nexthops':[None,{'gateway':'192.0.2.1','dev':'a'}]}]),4);self.assertEqual(len(rows),1);self.assertEqual(bad,1)
    def test_linux_bad_row(self):
        rows,bad,_=parse_ip(raw([{'dst':'not-a-prefix'},17]),4);self.assertEqual(rows,[]);self.assertEqual(bad,2)
    def test_blackhole(self):
        rows,*_=parse_ip(raw([{'dst':'198.51.100.0/24','type':'blackhole'}]),4);self.assertEqual(rows[0].kind,'blackhole');self.assertIsNone(rows[0].gateway)
    def test_family_mismatch(self):
        rows,bad,_=parse_ip(raw([{'dst':'::/0'}]),4);self.assertFalse(rows);self.assertEqual(bad,1)
    def test_proc_little_endian(self):
        payload=b'Iface Destination Gateway Flags RefCnt Use Metric Mask MTU Window IRTT\nlan 00000000 010200C0 0003 0 0 100 00000000 0 0 0\nlan 000200C0 00000000 0001 0 0 0 00FFFFFF 0 0 0\n'
        rows,bad,lim=parse_proc(payload);self.assertEqual(rows[0].gateway,'192.0.2.1');self.assertEqual(rows[1].destination,'192.0.2.0/24');self.assertIsNone(rows[1].gateway);self.assertEqual(bad,0)
    def test_proc_invalid_header(self):
        with self.assertRaises(ProbeError):parse_proc(b'not route')
    def test_proc_bad_rows(self):
        r,bad,_=parse_proc(b'Iface Destination\nx 00\n');self.assertEqual(bad,1)
    def test_windows_array(self):
        r,bad,_=parse_windows(raw([{'DestinationPrefix':'0.0.0.0/0','NextHop':'192.0.2.1','InterfaceAlias':'Local demo','RouteMetric':10,'InterfaceMetric':20}]))
        self.assertEqual(r[0].interface_metric,20);self.assertEqual(r[0].metric,10);self.assertEqual(bad,0)
    def test_windows_single(self):
        r,*_=parse_windows(raw({'DestinationPrefix':'::/0','NextHop':'::','InterfaceIndex':3}));self.assertEqual(r[0].interface,'3');self.assertIsNone(r[0].gateway)
    def test_windows_invalid(self):
        r,bad,_=parse_windows(raw([{},None]));self.assertEqual(r,[]);self.assertEqual(bad,2)
    def test_json_malformed(self):
        with self.assertRaises(ProbeError):parse_windows(b'{')
    def test_route_cap(self):
        with patch('routeview.backends.MAX_ROUTES',2):
            rows,bad,lim=parse_windows(raw([{'DestinationPrefix':'::/0'}]*3))
        self.assertEqual(len(rows),2);self.assertTrue(lim)
    def test_numeric_fields(self):
        for v in [-1,True,2**32,'not']:
            with self.assertRaises(ValueError):normalize('0.0.0.0/0',metric=v)
    def test_control_fields(self):
        with self.assertRaises(ValueError):normalize('0.0.0.0/0',interface='demo\n')
    def test_windows_fixed_script(self):
        self.assertIn('NetTCPIP\\Get-NetRoute -PolicyStore ActiveStore',PS_SCRIPT);self.assertNotIn('Set-NetRoute',PS_SCRIPT);self.assertNotIn('ComputerName',PS_SCRIPT)
class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.a=normalize('0.0.0.0/0','192.0.2.1','Secret local LAN',100,'main','unicast')
        self.b=normalize('0.0.0.0/0','192.0.2.2','Secret local LAN',100,'main','unicast')
        self.s=snapshot('linux-ip',[self.a],['IPv4','IPv6'])
    def test_redact(self):
        doc=public_snapshot(self.s);s=json.dumps(doc);self.assertNotIn('192.0.2.1',s);self.assertNotIn('Secret local LAN',s);self.assertNotIn('0.0.0.0',s);self.assertTrue(doc['routes'][0]['default'])
    def test_raw_export_explicit(self):
        self.assertEqual(public_snapshot(self.s,identifiers=True)['routes'][0]['gateway'],'192.0.2.1')
    def test_comparison(self):
        c=compare(self.s,snapshot('linux-ip',[self.b],['IPv4','IPv6']));self.assertEqual(c.added,(self.b,));self.assertEqual(c.removed,(self.a,));self.assertTrue(c.comparable)
    def test_duplicate_multiset(self):
        a=snapshot('linux-ip',[self.a,self.a],['IPv4','IPv6']);c=compare(a,self.s);self.assertEqual(c.common,1);self.assertEqual(c.removed,(self.a,))
    def test_partial_not_comparable(self):
        other=snapshot('linux-ip',[self.a],['IPv4'],'partial');self.assertFalse(compare(self.s,other).comparable)
    def test_comparison_same_alias(self):
        c=compare(self.s,snapshot('linux-ip',[self.b],['IPv4','IPv6']));d=public_comparison(c)
        self.assertEqual(d['before']['routes'][0]['interface'],d['after']['routes'][0]['interface'])
        self.assertEqual(d['added'][0]['gateway'],d['after']['routes'][0]['gateway'])
        self.assertNotEqual(d['removed'][0]['gateway'],d['added'][0]['gateway'])
    def test_roundtrip_raw(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'s.json';export_new(public_snapshot(self.s,identifiers=True),p);self.assertEqual(load_snapshot(p),self.s)
    def test_inconsistent_import_rejected(self):
        for changes in ({"backend":"unsupported","coverage":[]},{"coverage":["IPv6"]},{"coverage":["IPv4","IPv4"]},{"status":"unavailable"},{"notes":["malformed_rows"]},{"backend":"linux-proc-ipv4"}):
            with self.subTest(changes=changes), tempfile.TemporaryDirectory() as td:
                p=Path(td)/"s.json";doc=public_snapshot(self.s,identifiers=True);doc.update(changes);export_new(doc,p)
                with self.assertRaises(ValueError):load_snapshot(p)
    def test_inconsistent_compare_not_comparable(self):
        x=snapshot("unsupported",[self.a],[],status="complete")
        self.assertFalse(compare(x,x).comparable)
    def test_valid_partial_import(self):
        s=snapshot("linux-proc-ipv4",[self.a],["IPv4"],"partial",("ipv6_not_covered",))
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"s.json";export_new(public_snapshot(s,identifiers=True),p);self.assertEqual(load_snapshot(p),s)
    def test_redacted_not_reloadable(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'s.json';export_new(public_snapshot(self.s),p)
            with self.assertRaises(ValueError):load_snapshot(p)
    def test_export_exclusive(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'s.json';export_new({},p)
            with self.assertRaises(FileExistsError):export_new({},p)
    def test_cancelled(self):
        e=threading.Event();e.set();self.assertEqual(capture(e,system='Linux').status,'cancelled')
    def test_unsupported(self):
        self.assertEqual(capture(system='Other').status,'unavailable')
    def test_windows_mock(self):
        with patch('routeview.backends.windows_ps',return_value='/trusted/powershell'),patch('routeview.backends.run_fixed',return_value=raw([{'DestinationPrefix':'::/0'}])) as run:
            s=capture(system='Windows');self.assertEqual(s.status,'complete');self.assertEqual(run.call_args.args[0][:4],['/trusted/powershell','-NoLogo','-NoProfile','-NonInteractive'])
    def test_windows_permission(self):
        with patch('routeview.backends.windows_ps',side_effect=ProbeError('permission_denied')):
            self.assertEqual(capture(system='Windows').status,'permission_denied')
    def test_linux_two_families(self):
        with patch('routeview.backends.linux_ip_path',return_value='/trusted/ip'),patch('routeview.backends.run_fixed',side_effect=[raw([{'dst':'default'}]),raw([{'dst':'default'}])]):
            s=capture(system='Linux');self.assertEqual(s.status,'complete');self.assertEqual(set(s.coverage),{'IPv4','IPv6'})
    def test_linux_partial(self):
        with patch('routeview.backends.linux_ip_path',return_value='/trusted/ip'),patch('routeview.backends.run_fixed',side_effect=[raw([{'dst':'default'}]),ProbeError('permission_denied')]):
            s=capture(system='Linux');self.assertEqual(s.status,'partial');self.assertEqual(s.coverage,('IPv4',))
if __name__=='__main__':unittest.main()
