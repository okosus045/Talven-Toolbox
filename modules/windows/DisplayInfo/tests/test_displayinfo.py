import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

import displayinfo as di

XRANDR='''Screen 0: minimum 8 x 8, current 4480 x 1440, maximum 16384 x 16384
DP-1 connected primary 2560x1440+1920+0 (normal left inverted right x axis y axis) 598mm x 336mm
   2560x1440     144.00*+  120.00   60.00
   1920x1080      60.00
HDMI-1 connected 1920x1080-1920+0 (normal left inverted right x axis y axis) 510mm x 290mm
   1920x1080      59.94*+  60.00
   1920x1080i     50.00
DP-2 connected (normal left inverted right x axis y axis)
   1024x768       60.00+
HDMI-2 disconnected (normal left inverted right x axis y axis)
'''


def checksum(block):block[127]=(-sum(block[:127]))%256;return bytes(block)

def dtd(interlaced=False):
    row=bytearray(18);row[:2]=(14850).to_bytes(2,'little');ha,hb,va,vb=1920,280,1080,45
    row[2]=ha&255;row[3]=hb&255;row[4]=((ha>>8)<<4)|(hb>>8);row[5]=va&255;row[6]=vb&255;row[7]=((va>>8)<<4)|(vb>>8);row[17]=0x80 if interlaced else 0
    return bytes(row)

def fixture(extensions=0,interlaced=False):
    b=bytearray(128);b[:8]=di.EDID_HEADER;b[8:10]=((1<<10)|(2<<5)|3).to_bytes(2,'big');b[10:12]=(0x1234).to_bytes(2,'little');b[12:16]=(0xDEADBEEF).to_bytes(4,'little');b[18:20]=bytes([1,4]);b[20]=0xa0;b[21:23]=bytes([53,30]);b[38:54]=bytes([1,1])*8;b[38:40]=bytes([129,0xc0]);b[54:72]=dtd(interlaced);b[72:90]=bytes([0,0,0,0xff,0])+b'PRIVATE-DEMO!';b[126]=extensions
    return checksum(b)


class EDIDTests(unittest.TestCase):
    def test_valid_base_declared_timing(self):
        r=di.parse_edid(fixture());self.assertTrue(r['valid']);self.assertEqual(r['base']['manufacturer_code'],'ABC');self.assertEqual(r['base']['product_code_hex'],'1234');self.assertEqual(r['base']['declared_bits_per_color'],8);self.assertEqual(r['base']['physical_size_mm'],[530,300]);m=r['detailed_timings'][0];self.assertEqual((m['width'],m['height'],m['nominal_refresh_hz']),(1920,1080,60.0));self.assertEqual(r['standard_timings'][0]['height'],720);self.assertIsNone(r['unknown_capabilities']['measured_actual_refresh_hz'])
    def test_serial_and_raw_descriptor_not_reported(self):
        r=json.dumps(di.parse_edid(fixture()));self.assertNotIn('PRIVATE-DEMO',r);self.assertNotIn('3735928559',r);self.assertNotIn('DEADBEEF',r.upper())
    def test_checksum_invalid(self):
        b=bytearray(fixture());b[30]^=1;r=di.parse_edid(bytes(b));self.assertFalse(r['valid']);self.assertFalse(r['block_checksums'][0]['checksum_valid']);self.assertIsNone(r['base'])
    def test_header_invalid_even_with_checksum(self):
        b=bytearray(fixture());b[0]=1;r=di.parse_edid(checksum(b));self.assertFalse(r['header_valid']);self.assertFalse(r['valid']);self.assertIsNone(r['base'])
    def test_truncated(self):
        r=di.parse_edid(fixture()[:100]);self.assertFalse(r['valid']);self.assertIsNone(r['base'])
    def test_extension_count_mismatch(self):
        r=di.parse_edid(fixture(1));self.assertFalse(r['valid']);self.assertEqual(r['expected_bytes'],256);self.assertIsNotNone(r['base'])
    def test_cta_dtd(self):
        ext=bytearray(128);ext[0:3]=bytes([2,3,4]);ext[4:22]=dtd();r=di.parse_edid(fixture(1)+checksum(ext));self.assertTrue(r['valid']);self.assertEqual(len(r['detailed_timings']),2);self.assertEqual(r['extensions'][0]['kind'],'CTA extension')
    def test_bad_cta_offset(self):
        ext=bytearray(128);ext[:3]=bytes([2,3,2]);r=di.parse_edid(fixture(1)+checksum(ext));self.assertFalse(r['valid']);self.assertTrue(any('offset' in x for x in r['errors']))
    def test_invalid_extension_skipped(self):
        ext=bytearray(128);ext[:3]=bytes([2,3,4]);ext[4:22]=dtd();r=di.parse_edid(fixture(1)+bytes(ext));self.assertFalse(r['valid']);self.assertEqual(len(r['detailed_timings']),1)
    def test_interlaced_rate_unknown(self):
        m=di.parse_edid(fixture(interlaced=True))['detailed_timings'][0];self.assertTrue(m['interlaced']);self.assertIsNone(m['nominal_refresh_hz'])
    def test_unknown_capability_no_guess(self):
        r=di.parse_edid(fixture());self.assertTrue(all(v is None for v in r['unknown_capabilities'].values()))
    def test_real_cli_and_worker(self):
        with tempfile.TemporaryDirectory() as name:
            path=Path(name)/'synthetic.edid';path.write_bytes(fixture());script=Path(di.__file__).resolve();r=subprocess.run([sys.executable,str(script),'edid','--file',str(path),'--json'],capture_output=True,text=True,timeout=20);self.assertEqual(r.returncode,0,r.stderr);self.assertTrue(json.loads(r.stdout)['valid']);self.assertNotIn('PRIVATE-DEMO',r.stdout);path.write_bytes(b'broken');r=subprocess.run([sys.executable,str(script),'edid','--file',str(path)],capture_output=True,text=True,timeout=20);self.assertEqual(r.returncode,1)
    def test_maximum_file_limit(self):
        with tempfile.TemporaryDirectory() as name:
            p=Path(name)/'large.bin';p.write_bytes(b'x'*(di.MAX_EDID+1))
            with self.assertRaises(ValueError):di.inspect_file(p)


class LiveTests(unittest.TestCase):
    def test_xrandr_session_geometry_and_mode(self):
        rows=di.parse_xrandr(XRANDR);self.assertEqual(len(rows),4);a,b,c,d=rows;self.assertTrue(a['primary']);self.assertEqual(a['current_mode']['refresh_hz'],144.0);self.assertEqual(a['physical_size_mm'],[598,336]);self.assertIsNone(a['scale_percent']);self.assertEqual(b['desktop_geometry']['x'],-1920);self.assertEqual(b['current_mode']['refresh_hz'],59.94);self.assertTrue(b['advertised_modes'][-1]['interlaced']);self.assertIsNone(c['current_mode']);self.assertEqual(d['status'],'disconnected')
    def test_geometry_not_inferred_as_clock_mode(self):
        r=di.parse_xrandr('DP-1 connected 1920x1080+0+0\n   1920x1080 60.00\n')[0];self.assertIsNone(r['current_mode']);self.assertEqual(r['desktop_geometry']['width'],1920)
    def test_sysfs_read_only_no_raw_edid(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name);p=root/'card0-DP-1';p.mkdir();(p/'status').write_text('connected\n');(p/'enabled').write_text('enabled\n');(p/'modes').write_text('1920x1080\n1920x1080\n1280x720\ninvalid\n');(p/'edid').write_bytes(fixture());q=root/'card0-HDMI-A-1';q.mkdir();(q/'status').write_text('disconnected')
            with mock.patch('displayinfo.readsmall',wraps=di.readsmall) as read:r=di.read_sysfs(root)
            self.assertEqual(len(r),2);self.assertFalse(any(args[0][0].name=='edid' for args in read.call_args_list));connected=[x for x in r if x['status']=='connected'][0];self.assertEqual(len(connected['advertised_modes']),2);self.assertIsNone(connected['current_mode']);self.assertIsNone(connected['advertised_modes'][0]['refresh_hz']);self.assertIsNone(connected['scale_percent']);self.assertEqual(connected['link_enabled'],'enabled')
    def test_xrandr_command_is_query_only(self):
        with mock.patch.object(di.sys,'platform','linux'),mock.patch.dict(os.environ,{'DISPLAY':':demo','XDG_SESSION_TYPE':'wayland'}),mock.patch('displayinfo.shutil.which',return_value='/usr/bin/xrandr'),mock.patch('displayinfo.subprocess.run') as run,mock.patch('displayinfo.read_sysfs',return_value=[]):
            run.return_value.returncode=0;run.return_value.stdout=XRANDR.encode();r=di.live_report();self.assertEqual(run.call_args.args[0],['/usr/bin/xrandr','--current','--query']);self.assertTrue(any('Wayland' in x for x in r['notes']));self.assertEqual(len(r['session_displays']),4)
    def test_missing_session_no_claim_of_no_hardware(self):
        with mock.patch.object(di.sys,'platform','linux'),mock.patch.dict(os.environ,{},clear=True),mock.patch('displayinfo.shutil.which',return_value=None),mock.patch('displayinfo.read_sysfs',return_value=[]):r=di.live_report();self.assertFalse(r['session_displays']);self.assertTrue(any('not proof' in x for x in r['notes']))
    def test_worker_actual_live_shape(self):
        r=di.run_report('live');self.assertEqual(r['source'],'live');self.assertIn('session_displays',r);self.assertIsNone(r['unknown_capabilities']['hdr_active'])
    def test_cancel_before_worker(self):
        event=threading.Event();event.set()
        with self.assertRaises(di.Cancelled):di.run_report('live',cancel=event)
    def test_worker_timeout(self):
        with mock.patch('displayinfo.subprocess.Popen') as popen:
            proc=popen.return_value;proc.poll.return_value=None
            with self.assertRaisesRegex(ValueError,'timed out'):di.run_report('live',timeout=0)
            proc.kill.assert_called_once()
    @unittest.skipUnless(os.name=='nt','Windows API only')
    def test_real_read_only_windows_query_when_available(self):
        from win32_display import collect
        rows,notes=collect();self.assertIsInstance(rows,list);self.assertIsInstance(notes,list)
        for row in rows:self.assertNotIn('serial',row);self.assertIn('current_mode',row)

try:import tkinter as tk;import gui
except ImportError:tk=gui=None

@unittest.skipIf(gui is None,'Tk not installed')
class GuiTest(unittest.TestCase):
    def test_real_gui_edid_when_display_available(self):
        import time
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest('No native display: '+str(exc))
        try:
            with tempfile.TemporaryDirectory() as name:
                path=Path(name)/'synthetic.edid';path.write_bytes(fixture());app=gui.App(root);app.start('edid',path);deadline=time.monotonic()+15
                while time.monotonic()<deadline and app.edid is None:root.update();time.sleep(.02)
                self.assertTrue(app.edid['valid']);self.assertNotIn('PRIVATE-DEMO',app.edid_info.get('1.0','end'));app.worker.join(2)
        finally:root.destroy()

if __name__=='__main__':unittest.main()
