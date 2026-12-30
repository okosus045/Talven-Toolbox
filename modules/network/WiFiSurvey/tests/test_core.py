import json,subprocess,sys,threading,unittest
from unittest.mock import patch
from wifisurvey.core import (Adapter,Cancelled,History,Snapshot,band_from_frequency,capture,changes,channel_from_frequency,decode_output,linux_status,monitor,parse_bitrate,parse_iw_devices,parse_iw_link,parse_netsh,parse_nmcli_status,split_nmcli,validate_monitor,windows_status)
from wifisurvey.labels import finding,snapshot_text

STAMP='2026-01-02T03:04:05+00:00'


def snapshot(*adapters,status='ok',backend='netsh'):return Snapshot(STAMP,backend,status,adapters)

WIN='''There is 1 interface on the system:\n    Name : Wi-Fi\n    Description : adapter\n    GUID : secret identifier\n    Physical address : aa:bb:cc:dd:ee:ff\n    State : connected\n    SSID : Sensitive Network\n    BSSID : 01:02:03:04:05:06\n    Radio type : 802.11ac\n    Channel : 36\n    Band : 5 GHz\n    Receive rate (Mbps) : 866.7\n    Transmit rate (Mbps) : 433.3\n    Signal : 87%\n    Profile : Profile Should Not Be Read\n'''
RUS='''Имя : Беспроводная сеть\nСостояние : подключено\nSSID : Сеть\nBSSID : 01:02:03:04:05:06\nКанал : 6\nДиапазон : 2,4 ГГц\nСкорость приёма (Мбит/с) : 72,2\nСкорость передачи (Мбит/с) : 65,0\nСигнал : 42%\nRSSI : -67 dBm\n'''
IW_DEV='''phy#0\n    Interface wlan0\n        ifindex 3\n        addr aa:bb:cc:dd:ee:ff\n        type managed\n        channel 149 (5745 MHz), width: 80 MHz\n    Interface p2p0\n        type P2P-device\n'''
IW_LINK='''Connected to 01:02:03:04:05:06 (on wlan0)\n    SSID: Sensitive Network\n    freq: 5745\n    signal: -64 dBm\n    rx bitrate: 300.0 MBit/s MCS 7\n    tx bitrate: 1.2 GBit/s\n'''


class WindowsFixtures(unittest.TestCase):
    def test_english(self):
        a=parse_netsh(WIN)[0];self.assertEqual(a.name,'Wi-Fi');self.assertEqual(a.state,'connected');self.assertEqual(a.signal_percent,87);self.assertIsNone(a.rssi_dbm);self.assertEqual(a.channel,36);self.assertEqual(a.rx_mbps,866.7);self.assertEqual(a.tx_mbps,433.3);self.assertEqual(a.band,'5 GHz')
    def test_russian_oem(self):
        decoded=decode_output(RUS.encode('cp866',errors='replace'),True,866);a=parse_netsh(decoded)[0]
        self.assertEqual(a.state,'connected');self.assertEqual(a.channel,6);self.assertEqual(a.rx_mbps,72.2);self.assertEqual(a.tx_mbps,65);self.assertEqual(a.rssi_dbm,-67);self.assertEqual(a.band,'2.4 GHz')
    def test_utf16(self):self.assertEqual(decode_output(WIN.encode('utf-16'),True),WIN)
    def test_two_interfaces_disconnected_does_not_inherit_metrics(self):
        results=parse_netsh(WIN+'Name : Other\nState : disconnected\nSSID : Stale\nSignal : 90%\n');self.assertEqual(len(results),2);self.assertIsNone(results[1].ssid);self.assertIsNone(results[1].signal_percent)
    def test_dont_assume_rssi_from_percent(self):self.assertIsNone(parse_netsh(WIN)[0].rssi_dbm)
    def test_invalid_values_unknown(self):
        a=parse_netsh('Name : Wi-Fi\nState : connected\nSignal : 999%\nRSSI : 99 dBm\nChannel : 1000\nBSSID : nope')[0];self.assertIsNone(a.signal_percent);self.assertIsNone(a.rssi_dbm);self.assertIsNone(a.channel);self.assertIsNone(a.bssid)
    def test_status_command_exact(self):
        calls=[]
        def runner(args,timeout,windows):calls.append((args,timeout,windows));return subprocess.CompletedProcess(args,0,WIN,'')
        with patch('wifisurvey.core.windows_system_directory',return_value=r'C:\Windows\System32'):
            state,adapters,warnings=windows_status(runner=runner)
        self.assertEqual(state,'ok');self.assertEqual(calls,[([r'C:\Windows\System32\netsh.exe','wlan','show','interfaces'],5,True)])
    def test_system_path_unavailable_no_fallback(self):
        with patch('wifisurvey.core.windows_system_directory',return_value=None):
            self.assertEqual(windows_status(runner=lambda *_:self.fail('No fallback command'))[0],'backend_unavailable')
    def test_permission_distinct(self):
        result=windows_status(runner=lambda *_:subprocess.CompletedProcess([],1,'','Location permission is required'));self.assertEqual(result[0],'permission_denied')
    def test_ssid_not_misclassified_as_permission(self):
        result=windows_status(runner=lambda *_:subprocess.CompletedProcess([],0,WIN.replace('Sensitive Network','Location permission required'),''));self.assertEqual(result[0],'ok')
    def test_no_interfaces_vs_unknown_output(self):
        self.assertEqual(windows_status(runner=lambda *_:subprocess.CompletedProcess([],0,'There is no wireless interface on the system.',''))[0],'no_managed_adapters')
        self.assertEqual(windows_status(runner=lambda *_:subprocess.CompletedProcess([],0,'unrecognized output',''))[0],'partial')
    def test_backend_timeout(self):self.assertEqual(windows_status(runner=lambda *_:None)[0],'backend_unavailable')


class LinuxFixtures(unittest.TestCase):
    def test_device_parse_managed_only(self):self.assertEqual(parse_iw_devices(IW_DEV),(('wlan0',149,5745),))
    def test_link_rates_units(self):
        a=parse_iw_link('wlan0',IW_LINK);self.assertEqual(a.bssid,'01:02:03:04:05:06');self.assertEqual(a.rssi_dbm,-64);self.assertEqual(a.tx_mbps,1200);self.assertEqual(a.rx_mbps,300);self.assertEqual(a.channel,149);self.assertIsNone(a.signal_percent)
    def test_bitrate_requires_unit(self):self.assertIsNone(parse_bitrate('50 invalid'));self.assertEqual(parse_bitrate('300 KBit/s'),.3)
    def test_frequency_map(self):
        for f,c,b in [(2412,1,'2.4 GHz'),(2484,14,'2.4 GHz'),(5180,36,'5 GHz'),(5745,149,'5 GHz'),(5955,1,'6 GHz'),(5935,2,'6 GHz')]:self.assertEqual(channel_from_frequency(f),c);self.assertEqual(band_from_frequency(f),b)
        self.assertIsNone(channel_from_frequency(1234))
    def test_disconnected(self):self.assertEqual(parse_iw_link('wlan0','Not connected.').state,'disconnected')
    def test_nmcli_escape_and_status_only(self):
        self.assertEqual(split_nmcli(r'wifi\:1:wifi:connected'),['wifi:1','wifi','connected']);adapters=parse_nmcli_status('eth0:ethernet:connected\nwlan0:wifi:connected\nwlan1:wifi:unavailable');self.assertEqual(len(adapters),2);self.assertIsNone(adapters[0].ssid);self.assertIsNone(adapters[0].rssi_dbm)
    def test_iw_commands_no_scans(self):
        calls=[]
        def runner(args,timeout):calls.append(args);return subprocess.CompletedProcess(args,0,IW_DEV if args==['iw','dev'] else IW_LINK,'')
        state,adapters,warnings=linux_status(runner=runner);self.assertEqual(state,'ok');self.assertEqual(calls,[['iw','dev'],['iw','dev','wlan0','link']])
    def test_fallback_only_nmcli_status(self):
        calls=[]
        def runner(args,timeout):calls.append(args);return None if args[0]=='iw' else subprocess.CompletedProcess(args,0,'wlan0:wifi:connected','')
        state,adapters,warnings=linux_status(runner=runner);self.assertEqual(state,'partial');self.assertEqual(calls[-1],['nmcli','-t','--escape','yes','-f','DEVICE,TYPE,STATE','device','status']);self.assertIn('metrics_unavailable_status_only',warnings)
    def test_link_permission_partial(self):
        def runner(args,timeout):return subprocess.CompletedProcess(args,0,IW_DEV,'') if args==['iw','dev'] else subprocess.CompletedProcess(args,1,'','Operation not permitted')
        state,adapters,warnings=linux_status(runner=runner);self.assertEqual(state,'partial');self.assertEqual(adapters[0].state,'unknown');self.assertIn('status_permission_denied',warnings)
    def test_cancel_between_queries(self):
        calls=[]
        def runner(*_):calls.append(1);return subprocess.CompletedProcess([],0,IW_DEV,'')
        with self.assertRaises(Cancelled):linux_status(lambda:bool(calls),runner=runner)
        self.assertEqual(len(calls),1)
    def test_backend_unavailable_not_no_adapter(self):self.assertEqual(linux_status(runner=lambda *_:None)[0],'backend_unavailable')
    def test_no_managed_wifi(self):
        def runner(args,timeout):return None if args[0]=='iw' else subprocess.CompletedProcess(args,0,'eth0:ethernet:connected','')
        self.assertEqual(linux_status(runner=runner)[0],'no_managed_adapters')


class HistoryTests(unittest.TestCase):
    def test_changes_thresholds_and_nonsecret_roaming(self):
        a=Adapter('private-adapter','connected','First secret','01:02:03:04:05:06',80,-55,36,5180,'5 GHz',100,200)
        b=Adapter('private-adapter','connected','Second secret','01:02:03:04:05:07',65,-63,40,5200,'5 GHz',50,190)
        change=changes(snapshot(a),snapshot(b));codes={c.code for c in change}
        self.assertIn('ssid_changed',codes);self.assertIn('bssid_changed',codes);self.assertIn('rssi_dbm_changed',codes);self.assertIn('tx_mbps_changed',codes);self.assertNotIn('rx_mbps_changed',codes)
        self.assertIsNone(next(c for c in change if c.code=='bssid_changed').old)
    def test_missing_metric_not_zero_change(self):
        a=Adapter('a','connected',signal_percent=80);b=Adapter('a','connected');self.assertNotIn('signal_percent_changed',{c.code for c in changes(snapshot(a),snapshot(b))})
    def test_backend_no_adapter_not_disconnected(self):
        a=snapshot(Adapter('a','connected'));b=snapshot(status='backend_unavailable');self.assertEqual(changes(a,b)[0].code,'adapter_not_observed')
    def test_redacted_export_identifiers(self):
        h=History();h.add(snapshot(parse_netsh(WIN)[0]));h.add(snapshot(Adapter('Wi-Fi','connected','other secret','01:02:03:04:05:07')));data=h.to_json()
        for private in ('Sensitive Network','other secret','01:02:03:04:05:06','01:02:03:04:05:07','Profile Should','secret identifier','Wi-Fi"'):self.assertNotIn(private,data)
        self.assertIn('ssid_changed',data);self.assertIn('bssid_changed',data);self.assertEqual(json.loads(data)['snapshots'][0]['adapters'][0]['adapter'],'adapter-1')
    def test_local_private_text_optional(self):
        s=snapshot(parse_netsh(WIN)[0]);self.assertNotIn('Sensitive Network',snapshot_text(s,'en'));self.assertIn('Sensitive Network',snapshot_text(s,'en',True))
    def test_finding_no_throughput_claim(self):self.assertIn('cause not established',finding(Adapter('a','connected',rssi_dbm=-80),'en'))
    def test_history_bound(self):
        h=History(2)
        for _ in range(3):h.add(snapshot())
        self.assertEqual(len(h.snapshots),2)
    def test_validate_interval_limits(self):
        for interval,n in ((4,1),(3601,1),(float('nan'),1),(5,0),(5,241)):
            with self.assertRaises(ValueError):validate_monitor(interval,n)
    def test_monitor_finite_and_no_overlap(self):
        waits=[];samples=[]
        class Stop:
            def is_set(self):return False
            def wait(self,n):waits.append(n);return False
        history=monitor(5,3,Stop(),samples.append,provider=lambda **kw:snapshot());self.assertEqual(len(samples),3);self.assertEqual(waits,[5,5]);self.assertEqual(len(history.snapshots),3)
    def test_stop_before_sample(self):
        stop=threading.Event();stop.set();history=monitor(5,2,stop,provider=lambda **kw:self.fail('Unexpected query'));self.assertFalse(history.snapshots)
    def test_actual_cli_no_identifiers(self):
        r=subprocess.run([sys.executable,'-m','wifisurvey','--json'],capture_output=True,text=True,timeout=45);self.assertIn(r.returncode,(0,1));payload=json.loads(r.stdout);self.assertEqual(payload['schema'],1);self.assertNotIn('ssid"',r.stdout);self.assertNotIn('bssid"',r.stdout)
    def test_cli_json_identifiers_disallowed(self):
        r=subprocess.run([sys.executable,'-m','wifisurvey','--json','--show-identifiers'],capture_output=True,text=True,timeout=5);self.assertEqual(r.returncode,2)

if __name__=='__main__':unittest.main()
