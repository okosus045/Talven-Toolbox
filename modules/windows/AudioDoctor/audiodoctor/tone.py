"""A short, gentle, original non-musical test tone for the DEFAULT output only."""
from __future__ import annotations
import io
import math
import os
import platform
import shutil
import struct
import subprocess
import tempfile
import wave


def make_tone(frequency: float = 440, duration: float = .65, rate: int = 22050) -> bytes:
    """Fixed-amplitude diagnostic test. Fade edges to avoid clicks, no microphone IO."""
    if not 200 <= frequency <= 1200 or not .1 <= duration <= 2 or not 8000 <= rate <= 48000:
        raise ValueError('Test tone parameters outside safe diagnostic range')
    out=io.BytesIO();frames=int(duration*rate);fade=max(1,int(rate*.05))
    with wave.open(out,'wb') as wav:
        wav.setnchannels(1);wav.setsampwidth(2);wav.setframerate(rate)
        pcm=bytearray()
        for i in range(frames):
            envelope=min(1.,i/fade,(frames-i-1)/fade)
            pcm+=struct.pack('<h',round(32767*.05*envelope*math.sin(2*math.pi*frequency*i/rate)))
        wav.writeframes(pcm)
    return out.getvalue()


def play_test_tone() -> str:
    """User-initiated only. Returns playback API result, never claims tone was heard."""
    payload=make_tone()
    system=platform.system()
    if system=='Windows':
        try:
            import winsound
            winsound.PlaySound(payload,winsound.SND_MEMORY|winsound.SND_SYNC|winsound.SND_NODEFAULT)
            return 'playback_command_completed'
        except (RuntimeError,OSError,ImportError):return 'playback_failed'
    program = 'paplay' if system=='Linux' else 'afplay' if system=='Darwin' else None
    if not program or not shutil.which(program): return 'playback_unavailable'
    path=None
    try:
        with tempfile.NamedTemporaryFile(prefix='audiodoctor-tone-',suffix='.wav',delete=False) as handle:
            path=handle.name;handle.write(payload)
        result=subprocess.run([program,path],stdin=subprocess.DEVNULL,capture_output=True,timeout=5,shell=False)
        return 'playback_command_completed' if result.returncode==0 else 'playback_failed'
    except (OSError,subprocess.TimeoutExpired):return 'playback_failed'
    finally:
        if path:
            try:os.unlink(path)
            except OSError:pass
