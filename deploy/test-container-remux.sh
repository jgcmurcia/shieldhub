#!/usr/bin/env bash
# Tests the actual remux binary shipped in the candidate image; no Shield required.
set -euo pipefail
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
chmod 755 "$tmp"
ffmpeg -nostdin -hide_banner -loglevel error -f lavfi -i testsrc2=size=320x180:rate=25 -f lavfi -i sine=frequency=440:sample_rate=48000 -t 8 -c:v libx264 -preset ultrafast -g 25 -c:a aac -f matroska "$tmp/fixture.mkv"
chmod 644 "$tmp/fixture.mkv"
docker run --rm -i --network none --read-only --cap-drop ALL --security-opt no-new-privileges --tmpfs /live:rw,nosuid,nodev,noexec,size=32m,uid=10001,gid=10001,mode=0700 --mount "type=bind,src=$tmp/fixture.mkv,dst=/fixture.mkv,readonly" --entrypoint python3 shieldhub:ci - >"$tmp/segment.ts" <<'PY'
import os, shutil, subprocess, sys, threading
from pathlib import Path
sys.path.insert(0,'/app')
import app
folder=Path('/live'); fifo=folder/'stream.mkv'
os.mkfifo(fifo,0o600)
p=subprocess.Popen(app.ffmpeg_command(fifo,folder))
def send():
    with open('/fixture.mkv','rb') as src, open(fifo,'wb') as dst:
        shutil.copyfileobj(src,dst)
t=threading.Thread(target=send,daemon=True);t.start()
try:
    if p.wait(timeout=30): raise RuntimeError('Container FFmpeg failed')
    t.join(timeout=3)
    assert not t.is_alive()
    assert '#EXTINF:' in (folder/'live.m3u8').read_text()
    sys.stdout.buffer.write(next(folder.glob('seg*.ts')).read_bytes())
finally:
    app.terminate(p)
PY
codecs=$(ffprobe -v error -show_entries stream=codec_name -of csv=p=0 "$tmp/segment.ts")
grep -q h264 <<<"$codecs"
grep -q aac <<<"$codecs"
# Explicitly record linked libraries and source version.
docker run --rm --network none --entrypoint sh shieldhub:ci -c 'if test -f /usr/share/doc/shieldhub/ffmpeg-source-version; then cat /usr/share/doc/shieldhub/ffmpeg-source-version; else dpkg-query -W ffmpeg; fi; ldd "$(command -v ffmpeg)"; ldd /opt/scrcpy/scrcpy; ffmpeg -version; /opt/scrcpy/scrcpy --version'
