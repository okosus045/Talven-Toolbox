import io
import json
from pathlib import Path
import struct
import subprocess
import sys
import unittest
import wave
from unittest.mock import patch

from audiodoctor.core import (Cancelled,Diagnosis,Endpoint,Inventory,analyze,diagnose,parse_pulse_endpoints,pulse_inventory,safe_label,virtual_hint)
from audiodoctor.labels import FINDINGS,local_report
from audiodoctor.tone import make_tone,play_test_tone
from audiodoctor.winmm import GUID,PROPVARIANT,state_name


def endpoint(name='Device',flow='render',state='active',roles=(),virtual=False,monitor=False):
    return Endpoint('opaque-device-id-'+name,name,flow,state,roles,virtual,monitor)


class InventoryTests(unittest.TestCase):
    def test_virtual_hints(self):
        for name in ['VB-Audio Cable','Voicemeeter AUX Input','BlackHole 2ch','Virtual Audio Device','CABLE Output']:
            self.assertTrue(virtual_hint(name))
        self.assertFalse(virtual_hint('USB Headphones'))
    def test_label_controls_sanitized(self):
        self.assertEqual(safe_label('A\x1b[2J\u202eB\nC'),'A[2JBC')
        self.assertEqual(len(safe_label('x'*200)),180)
    def test_linux_parse_output(self):
        result=parse_pulse_endpoints(json.dumps([{'name':'sink0','description':'Headphones','state':'SUSPENDED','properties':{'device.class':'sound'}}]),'render','sink0')
        self.assertEqual(result,(Endpoint('sink0','Headphones','render','suspended',('default',)),))
    def test_linux_capture_monitor(self):
        result=parse_pulse_endpoints(json.dumps([{'name':'s0.monitor','description':'Monitor','state':'IDLE','monitor_of_sink':0},{'name':'mic','description':'Microphone','state':'RUNNING','monitor_of_sink':4294967295}]),'capture','s0.monitor')
        self.assertTrue(result[0].monitor);self.assertFalse(result[1].monitor)
        self.assertEqual(result[0].roles,('default',))
    def test_linux_unknown_state(self):
        self.assertEqual(parse_pulse_endpoints('[{"name":"x","state":"invalid"}]','render',None)[0].state,'unknown')
    def test_linux_invalid_data(self):
        for data in ['{}','null','[{}]','[42]', 'bad json']:
            with self.subTest(data=data),self.assertRaises((ValueError,TypeError)):parse_pulse_endpoints(data,'render',None)
    def test_linux_inventory_complete(self):
        mapping={('-f','json','list','sinks'):'[{"name":"sink","state":"RUNNING"}]', ('-f','json','list','sources'):'[{"name":"mic","state":"IDLE"}]',('get-default-sink',):'sink',('get-default-source',):'mic'}
        result=pulse_inventory(lambda a:mapping.get(tuple(a)))
        self.assertTrue(result.complete);self.assertEqual(len(result.endpoints),2)
    def test_linux_fallback_info(self):
        mapping={('-f','json','list','sinks'):'[{"name":"x","state":"IDLE"}]', ('-f','json','list','sources'):'[]',('info',):'Default Sink: x\nDefault Source: none'}
        result=pulse_inventory(lambda a:mapping.get(tuple(a)))
        self.assertTrue(result.complete);self.assertEqual(result.endpoints[0].roles,('default',))
    def test_linux_no_backend_not_missing_device(self):
        result=analyze(pulse_inventory(lambda a:None));self.assertFalse(result.inventory.complete)
        self.assertNotIn('no_render_available',result.findings);self.assertIn('render_availability_unknown',result.findings)
    def test_linux_cancel(self):
        calls=[]
        def command(a):calls.append(a);return '[]'
        with self.assertRaises(Cancelled):pulse_inventory(command,lambda:bool(calls))
        self.assertEqual(len(calls),1)
    def test_windows_state_codes(self):
        self.assertEqual([state_name(v) for v in (1,2,4,8,0,3)],['active','disabled','not_present','unplugged','unknown','unknown'])
    def test_guid_layout(self):
        import ctypes
        self.assertEqual(ctypes.sizeof(GUID),16);self.assertEqual(ctypes.sizeof(GUID.parse('a95664d2-9614-4f35-a746-de8db63617e6')),16)
        self.assertIn(ctypes.sizeof(PROPVARIANT),(16,24))


class FindingTests(unittest.TestCase):
    def diagnosis(self,*devices,complete=True):return analyze(Inventory('fixture',complete,devices))
    def test_normal_devices_not_claim_audible(self):
        d=self.diagnosis(endpoint('speakers',roles=('multimedia','communications')),endpoint('mic',flow='capture',roles=('multimedia','communications')))
        self.assertIn('no_obvious_endpoint_issue',d.findings);self.assertIn('app_routing_not_observed',d.findings)
    def test_no_device_confirmed(self):
        d=self.diagnosis(endpoint('speakers',state='disabled'));self.assertIn('no_render_available',d.findings);self.assertIn('no_capture_available',d.findings)
    def test_incomplete_avoids_claim(self):
        d=self.diagnosis(complete=False);self.assertIn('inventory_incomplete',d.findings);self.assertNotIn('no_capture_available',d.findings)
    def test_suspended_normal(self):
        d=self.diagnosis(endpoint('speakers',state='suspended',roles=('default',)));self.assertNotIn('no_render_available',d.findings)
    def test_default_virtual_and_role_mismatch(self):
        d=self.diagnosis(endpoint('speakers',roles=('multimedia',)),endpoint('CABLE Input',roles=('communications',),virtual=True),endpoint('CABLE Output',flow='capture',roles=('multimedia',),virtual=True),endpoint('mic',flow='capture',roles=('communications',)))
        for key in ('render_default_virtual','capture_default_virtual','render_communication_default_differs','capture_communication_default_differs','virtual_cable_routing_hint'):
            self.assertIn(key,d.findings)
    def test_monitor_default_not_physical_microphone(self):
        d=self.diagnosis(endpoint('monitor',flow='capture',monitor=True,roles=('default',)))
        self.assertIn('capture_default_monitor',d.findings);self.assertIn('no_capture_available',d.findings)
    def test_disabled_default(self):
        d=self.diagnosis(endpoint('speakers',state='disabled',roles=('default',)));self.assertIn('render_default_not_available',d.findings)
    def test_redact_share(self):
        d=self.diagnosis(endpoint('Personal headphones',roles=('default',)))
        self.assertNotIn('Personal headphones',d.to_json());self.assertNotIn('opaque-device-id',d.to_json(False))
        self.assertIn('Personal headphones',d.to_json(False));self.assertNotIn('Personal headphones',local_report(d,'ru'))
        self.assertIn('Personal headphones',local_report(d,'en',True))
    def test_translation_coverage(self):
        for complete in (True,False):
            d=self.diagnosis(endpoint('a',state='unknown',roles=('multimedia',),virtual=True),endpoint('b',state='disabled',roles=('communications',)),endpoint('m',flow='capture',monitor=True,roles=('default',)),complete=complete)
            self.assertTrue(set(d.findings)<=set(FINDINGS))
            self.assertIn('AudioDoctor',local_report(d,'ru'))


class ToneTests(unittest.TestCase):
    def test_tone_safe_amplitude_and_fade(self):
        with wave.open(io.BytesIO(make_tone()),'rb') as wav:
            self.assertEqual(wav.getnchannels(),1);self.assertEqual(wav.getsampwidth(),2);self.assertEqual(wav.getframerate(),22050)
            pcm=struct.unpack('<'+'h'*wav.getnframes(),wav.readframes(wav.getnframes()))
            self.assertEqual(pcm[0],0);self.assertEqual(pcm[-1],0);self.assertLessEqual(max(abs(v) for v in pcm),1639)
            self.assertEqual(len(pcm),int(22050*.65))
    def test_invalid_tone_parameter(self):
        for args in [(20000,.5,22050),(440,99,22050),(440,.5,0)]:
            with self.assertRaises(ValueError):make_tone(*args)
    @patch('audiodoctor.tone.platform.system',return_value='Linux')
    @patch('audiodoctor.tone.shutil.which',return_value='/usr/bin/paplay')
    @patch('audiodoctor.tone.subprocess.run')
    def test_output_only_and_temp_cleanup(self,run,*_):
        def play(args,**kwargs):
            self.assertEqual(args[0],'paplay');self.assertTrue(Path(args[1]).exists())
            return subprocess.CompletedProcess(args,0)
        run.side_effect=play
        self.assertEqual(play_test_tone(),'playback_command_completed');self.assertFalse(Path(run.call_args.args[0][1]).exists())
    @patch('audiodoctor.tone.platform.system',return_value='Linux')
    @patch('audiodoctor.tone.shutil.which',return_value=None)
    def test_no_playback_backend(self,*_):self.assertEqual(play_test_tone(),'playback_unavailable')


class CliTests(unittest.TestCase):
    def test_version(self):
        r=subprocess.run([sys.executable,'-m','audiodoctor','--version'],capture_output=True,text=True,timeout=5);self.assertEqual(r.stdout.strip(),'0.1.0')
    def test_actual_inventory_no_external_audio_capture(self):
        r=subprocess.run([sys.executable,'-m','audiodoctor','--json'],capture_output=True,text=True,timeout=45)
        self.assertIn(r.returncode,(0,1));payload=json.loads(r.stdout);self.assertIn('findings',payload);self.assertEqual(payload['schema'],1)
    def test_no_tone_by_default(self):
        from audiodoctor.__main__ import main
        with patch('audiodoctor.__main__.play_test_tone') as player,patch('audiodoctor.__main__.diagnose',return_value=analyze(Inventory('fixture',False,()))),patch('builtins.print'):
            main([]);player.assert_not_called()

if __name__=='__main__':unittest.main()
