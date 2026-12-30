# MediaDoctor 0.2.0 — native C++17

[Русский](README.ru.md)

Local selected audio/video technical metadata and optional packet walk with trusted FFprobe. No media playback, extraction, conversion, re-encoding, file content copy or network request.

## Build/run

C++17, CMake 3.16+, platform SDK, installed trusted FFprobe. No Python runtime (optional integration test uses Python). No automatic downloads/installations.

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
g++ -std=c++17 -O2 -pthread src/main.cpp -o mediadoctor
./mediadoctor video.mp4
./mediadoctor video.mp4 --packet-check --timeout 60
./mediadoctor sound.wav --json --output media.report.json
python tests/check_cli.py ./mediadoctor
```

Linux default trusted fixed candidates /usr/bin/ffprobe and /usr/local/bin/ffprobe. Windows default system-directory ffprobe.exe only; if absent, explicitly choose your trusted installed tool's absolute path with --ffprobe or GUI Select tool, e.g. C:/Program Files/ffmpeg/bin/ffprobe.exe. No PATH/current/media-directory search. Only exact ffprobe basename accepted, ordinary non-linked absolute local path, excludes current/media directory by identity; explicit path must be trusted by you.

Windows: compiled MediaDoctorDesktop.exe (native Win32, no .cmd) or mediadoctor.exe gui. File/tool selection, optional packet check, timeout, Inspect, Cancel and save new JSON. Linux CLI-only; prior Tk UI not carried forward. Native UI English, bilingual docs.

## Evidence and bounds

- Explicit ordinary local file only, links/reparse/UNC refused, ancestor checks, metadata identity/size/version checked before/after. Linux x86_64 descriptor-pinned input /proc/self/fd/N prevents pathname re-open from switching selected file; Windows read-only metadata handle denies write/delete sharing while FFprobe reads path. Use stable trusted paths; still not a full sandbox against concurrent directory replacement or all parser behavior.
- Fixed allowlisted demuxers by supported extension: MP4/MOV/M4A/M4V/3GP/3G2, MKV/WebM, AVI, WAV/FLAC/MP3/Ogg/Opus/AAC/AIFF, WMA/WMV, FLV, TS/M2TS. No playlists/arbitrary demuxers/URLs. Fixed protocol whitelist file, format whitelist, MOV external references and absolute data paths disabled. Parser process spawned directly without shell. No playback/FFmpeg conversion or extracted content.
- FFprobe may internally invoke media parsers. 1–120 second timeout, 2 MiB stdout/256 KiB stderr, 128 streams, max allocation 64 MiB per allocation, bounded probe/analyze options. Stop terminates owned FFprobe process, not any unrelated processes. External parser is **not a security sandbox**; use current trusted FFmpeg and avoid malicious media. Mounted storage may use OS network access.
- Only allowlisted technical fields parsed from flat FFprobe output: container, actual file length, duration/bitrate, stream index/type/codec/profile, dimensions, pixel format, average/reported FPS, color, rotation, sample rate/channels/layout, stream duration/rates/frame/packet counts when available. Missing unknown, not zero. Arbitrary tags, comments, titles, filenames, paths and raw stderr omitted.
- Optional packet walk asks FFprobe to count packets; does not intentionally play/decode/extract/encode. Uncommon codec/pixel format, HDR, rotation, multichannel, missing metadata and diagnostics are review hints, not compatibility, full integrity/decode or safety proof. No successful probe establishes synchronization or playability.
- Reports explicitly new-only (POSIX 0600), no overwrite, telemetry or automatic upload. Review technical metadata before sharing; original media not altered.

CLI exit 0 parsed without risk/error-level diagnostic (not proof of integrity), 1 invalid input/timeout/parse or tool failure, 2 parsed risk/diagnostics, 130 cancellation.

## Verification

Linux g++ compiled, 12 native assertions (flat technical allowlist, FPS/numeric bounds, metadata privacy, HDR/rotation/diagnostics, cancellation/output cap) and actual trusted FFprobe 7.1.6 synthetic 0.1s silent WAV packet walk passed, including bad media/playlist/relative-tool refusal and new-only export checks. No sound/media playback or user media. Zig 0.17.1 cross-compiled Windows x64 CLI+GUI PE, GUI subsystem verified. Windows/Wine, actual Windows FFprobe and visual GUI remain unverified.

MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](MediaDoctor-0.2.0-native-source.zip)
