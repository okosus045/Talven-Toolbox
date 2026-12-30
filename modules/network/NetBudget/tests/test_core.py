import json,os,subprocess,sys,tempfile,threading,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from netbudget.core import Counter,Sample,Session,checked,compare,import_csv,monitor,validate_session
from netbudget.backends import SysfsBackend,WindowsBackend,PsutilBackend,BackendUnavailable,WIN_LIST,WIN_READ,valid_name,get_backend
from netbudget.labels import format_report


def sample(t,rx=None,tx=None,identity='id',bits=64,status='ok'):return Sample(t,None,Counter(status,rx,tx,identity,bits))


class Math(unittest.TestCase):
    def test_exact_rates_and_totals(self):
        a=sample(0,100,200);b=sample(2,500,700);c=sample(3,700,900)
        i=compare(a,b);self.assertEqual(i.status,'observed');self.assertEqual(i.rx_bytes,400);self.assertEqual(i.tx_bytes,500);self.assertEqual(i.rx_bps,200);self.assertEqual(i.tx_bps,250)
        session=Session('fixture','private');[session.add(x) for x in (a,b,c)];self.assertEqual(session.totals()['observed_rx_bytes'],600);self.assertEqual(session.totals()['observed_tx_bytes'],700);self.assertEqual(session.totals()['observed_seconds'],3)
    def test_zero_counter_delta(self):
        i=compare(sample(0,1,1),sample(1,1,1));self.assertEqual(i.rx_bps,0);self.assertEqual(i.tx_bps,0)
    def test_reset_excludes_both_directions(self):
        i=compare(sample(0,10000,500),sample(2,10,600));self.assertEqual(i.status,'counter_discontinuity');self.assertEqual(i.rx_event,'counter_decrease_reset_or_wrap_unknown');self.assertIsNone(i.tx_bytes);self.assertIsNone(i.rx_bps)
    def test_possible_wrap32_candidate_not_counted(self):
        i=compare(sample(0,2**32-10,100,bits=32),sample(1,20,110,bits=32));self.assertEqual(i.rx_event,'possible_wrap_32');self.assertEqual(i.rx_possible_wrap_bytes,30);self.assertIsNone(i.rx_bytes)
    def test_possible_wrap64_candidate(self):
        i=compare(sample(0,100,2**64-4),sample(1,120,5));self.assertEqual(i.tx_event,'possible_wrap_64');self.assertEqual(i.tx_possible_wrap_bytes,9)
    def test_unknown_width_not_guess_wrap(self):
        i=compare(sample(0,2**32-10,1,bits=None),sample(1,20,2,bits=None));self.assertEqual(i.rx_event,'counter_decrease_reset_or_wrap_unknown');self.assertIsNone(i.rx_possible_wrap_bytes)
    def test_identity_change_excludes_monotonic_counters(self):
        i=compare(sample(0,10,10,'old'),sample(1,100,100,'new'));self.assertEqual(i.status,'interface_changed');self.assertIsNone(i.rx_bytes)
    def test_identity_visibility_unknown(self):
        self.assertEqual(compare(sample(0,10,10,None),sample(1,20,20,'known')).status,'identity_visibility_changed');self.assertEqual(compare(sample(0,10,10,None),sample(1,20,20,None)).status,'observed_identity_unknown')
    def test_counter_width_change(self):self.assertEqual(compare(sample(0,1,2,bits=32),sample(1,2,3,bits=64)).status,'counter_width_changed')
    def test_gap_and_rebaseline(self):
        a=sample(0,10,10);gap=sample(1,status='missing');b=sample(2,40,40);c=sample(3,50,60)
        s=Session('fixture','private');[s.add(x) for x in (a,gap,b,c)];self.assertEqual([x.status for x in s.intervals],['observation_gap','baseline_reestablished','observed']);self.assertEqual(s.totals()['observed_rx_bytes'],10);self.assertEqual(s.totals()['excluded_intervals'],2)
    def test_invalid_time(self):self.assertEqual(compare(sample(1,1,1),sample(1,2,3)).status,'invalid_time')
    def test_invalid_counter(self):
        for c in [Counter('ok',-1,2),Counter('ok',True,2),Counter('ok',2**64,2),Counter('ok',2**32,0,bits=32),Counter('ok',1,2,bits=16)]:self.assertEqual(checked(c).status,'read_error')
    def test_report_redaction(self):
        s=Session('fixture','private-interface');s.add(sample(0,10,20,'secret-guid'));s.add(sample(2,30,40,'secret-guid'))
        raw=s.to_json();self.assertNotIn('private-interface',raw);self.assertNotIn('secret-guid',raw);self.assertIn('selected-interface',raw);self.assertIn('not a provider bill',format_report(s,'en'))


class Csv(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
    def tearDown(self):self.tmp.cleanup()
    def file(self,text):p=self.root/'manual.csv';p.write_text(text,encoding='utf-8');return p
    def test_manual_valid(self):
        p=self.file('seconds,rx_bytes,tx_bytes,identity\n0,100,200,a\n2,500,700,a\n');s=import_csv(p,64);self.assertEqual(s.totals()['observed_rx_bytes'],400);self.assertNotIn('manual.csv',s.to_json())
    def test_manual_unknown_identity(self):
        s=import_csv(self.file('seconds,rx_bytes,tx_bytes\n0,1,2\n1,2,3\n'));self.assertEqual(s.intervals[0].status,'observed_identity_unknown')
    def test_csv_invalid_time_counter_fields(self):
        for text in ['seconds,rx_bytes,tx_bytes\n0,1,2\n0,3,4\n','seconds,rx_bytes,tx_bytes\nNaN,1,2\n','seconds,rx_bytes,tx_bytes\n0,-1,2\n','seconds,rx_bytes,tx_bytes\n0,18446744073709551616,2\n','a,b,c\n0,1,2\n','seconds,rx_bytes,tx_bytes\n0,1,2,3\n','seconds,rx_bytes,tx_bytes\n']:
            with self.subTest(text=text),self.assertRaises(ValueError):import_csv(self.file(text))
    def test_csv_size_limit(self):
        p=self.file('x'*(256*1024+1));
        with self.assertRaises(ValueError):import_csv(p)
    def test_csv_link_rejected(self):
        original=self.file('seconds,rx_bytes,tx_bytes\n0,1,2\n');p=self.root/'link.csv'
        try:p.symlink_to(original)
        except OSError:self.skipTest('links unavailable')
        with self.assertRaises(ValueError):import_csv(p)
    def test_cli_manual_actual(self):
        p=self.file('seconds,rx_bytes,tx_bytes,identity\n0,100,200,private\n1,200,500,private\n');r=subprocess.run([sys.executable,'-m','netbudget','analyze',str(p),'--json'],capture_output=True,text=True,timeout=5)
        self.assertEqual(r.returncode,0);self.assertEqual(json.loads(r.stdout)['totals']['observed_tx_bytes'],300);self.assertNotIn('private',r.stdout);self.assertNotIn(str(p),r.stdout)


class Backends(unittest.TestCase):
    def test_sysfs_fixture(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);stats=root/'eth-test'/'statistics';stats.mkdir(parents=True);(stats/'rx_bytes').write_text('123\n');(stats/'tx_bytes').write_text('456\n');(stats.parent/'ifindex').write_text('7\n');b=SysfsBackend(root)
            self.assertEqual(b.interfaces(),('eth-test',));self.assertEqual(b.read('eth-test'),Counter('ok',123,456,'7',64));self.assertEqual(b.read('missing').status,'missing');self.assertEqual(b.read('../etc').status,'read_error')
    def test_windows_safe_static_scripts(self):
        calls=[]
        def runner(script,environment=None):
            calls.append((script,environment));return subprocess.CompletedProcess([],0,'["Wi-Fi 2"]' if script==WIN_LIST else '{"status":"ok","rx":100,"tx":200,"identity":"secret-guid"}','')
        b=WindowsBackend(runner);self.assertEqual(b.interfaces(),('Wi-Fi 2',));self.assertEqual(b.read('Wi-Fi 2'),Counter('ok',100,200,'secret-guid',64));self.assertEqual(calls[1][1],{'NETBUDGET_INTERFACE':'Wi-Fi 2'});self.assertNotIn('Wi-Fi 2',calls[1][0]);self.assertIn('Get-NetAdapterStatistics',WIN_READ);self.assertNotIn('Get-NetTCPConnection',WIN_READ);self.assertNotIn('Set-NetAdapter',WIN_READ)
    def test_windows_reject_wildcard(self):
        b=WindowsBackend(lambda *_:self.fail('No query'));self.assertEqual(b.read('*').status,'read_error')
    def test_windows_unavailable_and_permission(self):
        self.assertEqual(WindowsBackend(lambda *_:None).read('Wi-Fi').status,'unavailable');self.assertEqual(WindowsBackend(lambda *_:subprocess.CompletedProcess([],1,'','Access denied')).read('Wi-Fi').status,'permission_denied')
    def test_psutil_no_nowrap_or_addresses(self):
        calls=[]
        class Fake:
            def net_io_counters(self,**kw):calls.append(kw);return {'test':SimpleNamespace(bytes_recv=123,bytes_sent=456)}
        b=PsutilBackend(Fake());self.assertEqual(b.interfaces(),('test',));
        with patch('netbudget.backends.socket.if_nametoindex',return_value=9):self.assertEqual(b.read('test'),Counter('ok',123,456,'9',None))
        self.assertEqual(calls,[{'pernic':True,'nowrap':False},{'pernic':True,'nowrap':False}])
    def test_name_validation(self):
        for name in ('','..','../eth0','a/b','a\\b','*','x?','bad\nname'):
            self.assertFalse(valid_name(name))
        self.assertTrue(valid_name('Беспроводная сеть'))


class Monitoring(unittest.TestCase):
    def test_validate_session(self):
        for interval,n in ((0,1),(3601,1),(float('nan'),1),(1,0),(1,241)):
            with self.assertRaises(ValueError):validate_session(interval,n)
    def test_actual_monotonic_delta(self):
        timestamps=iter([10,11,14,18]);waits=[];observed=[]
        class Stop:
            def is_set(self):return False
            def wait(self,n):waits.append(n);return False
        class Backend:
            label='fixture'
            def __init__(self):self.current=0
            def read(self,name):self.current+=100;return Counter('ok',self.current,self.current,'id',64)
        session=monitor(Backend(),'selected',5,3,Stop(),observed.append,lambda:next(timestamps));self.assertEqual(waits,[5,5]);self.assertEqual(len(observed),3);self.assertEqual(session.intervals[0].duration,3);self.assertAlmostEqual(session.intervals[0].rx_bps,100/3);self.assertEqual(session.totals()['observed_rx_bytes'],200)
    def test_stop_before_sample(self):
        class Backend:
            label='fixture'
            def read(self,name):raise AssertionError('No query')
        stop=threading.Event();stop.set();self.assertFalse(monitor(Backend(),'a',1,2,stop).samples)
    def test_actual_cli_one_local_metadata_sample(self):
        try:backend=get_backend();interfaces=backend.interfaces()
        except BackendUnavailable:self.skipTest('No live local counter backend')
        if not interfaces:self.skipTest('No interfaces exposed')
        r=subprocess.run([sys.executable,'-m','netbudget','monitor',interfaces[0],'--backend','auto','--samples','1','--json'],capture_output=True,text=True,timeout=20)
        self.assertIn(r.returncode,(0,1));payload=json.loads(r.stdout);self.assertEqual(payload['interface'],'selected-interface');self.assertEqual(len(payload['samples']),1)
    def test_backend_exception_read_error(self):
        class Backend:
            label='fixture'
            def read(self,name):raise OSError('private')
        session=monitor(Backend(),'a',1,1);self.assertEqual(session.samples[0].counter.status,'read_error');self.assertNotIn('private',session.to_json())

if __name__=='__main__':unittest.main()
