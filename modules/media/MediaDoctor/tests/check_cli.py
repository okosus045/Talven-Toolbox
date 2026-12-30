"""Read-only FFprobe synthetic silent WAV; no playback, conversion or private media."""
import json,subprocess,tempfile,sys,wave,os
from pathlib import Path
exe=sys.argv[1]
subprocess.run([exe,'--self-test'],check=True)
with tempfile.TemporaryDirectory() as td:
    p=Path(td)/'synthetic-silent.wav'
    with wave.open(str(p),'wb') as f:f.setnchannels(1);f.setsampwidth(2);f.setframerate(8000);f.writeframes(bytes(1600))
    before=p.read_bytes()
    r=subprocess.run([exe,str(p),'--packet-check','--json'],capture_output=True)
    if r.returncode==1 and b'Trusted FFprobe not found' in r.stderr:print('SKIP actual FFprobe: trusted local executable absent')
    else:
        assert r.returncode==0
        d=json.loads(r.stdout);assert d['container']=='wav' and d['streams'][0]['codec']=='pcm_s16le'
        assert d['streams'][0]['sample_rate']==8000 and d['streams'][0]['packets']>0
        assert td not in json.dumps(d) and p.read_bytes()==before
        out=Path(td)/'report.json';args=[exe,str(p),'--output',str(out)]
        subprocess.run(args,check=True);assert subprocess.run(args,capture_output=True).returncode==1
        bad=Path(td)/'bad.wav';bad.write_bytes(b'not wave')
        assert subprocess.run([exe,str(bad)],capture_output=True).returncode==1
    playlist=Path(td)/'unsafe.m3u8';playlist.write_text('https://example.invalid/never-contact')
    assert subprocess.run([exe,str(playlist)],capture_output=True).returncode==1
    assert subprocess.run([exe,str(p),'--ffprobe','relative/ffprobe'],capture_output=True).returncode==1
print('CLI allowlist, synthetic silent WAV packet metadata and new-only export checks complete')
