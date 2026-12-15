#!/bin/sh
set -eu
# Debian source is fetched through the signed APT repository, not an arbitrary binary.
cd /build
apt-get source --only-source ffmpeg
cd ffmpeg-*/
dpkg-parsechangelog --show-field Version > /tmp/ffmpeg-source-version
./configure --prefix=/usr/local \
  --disable-autodetect --disable-network --disable-doc --disable-debug \
  --disable-ffplay --disable-ffprobe --disable-avdevice \
  --disable-everything --disable-shared --enable-static --disable-x86asm \
  --enable-ffmpeg --enable-demuxer=matroska \
  --enable-muxer=hls,mpegts,mov,adts \
  --enable-parser=h264,aac --enable-decoder=h264,aac \
  --enable-bsf=h264_mp4toannexb,aac_adtstoasc \
  --enable-protocol=file,pipe
make -j2 ffmpeg
install -D -m 755 ffmpeg /out/ffmpeg
install -m 644 /tmp/ffmpeg-source-version /out/ffmpeg-source-version
cp COPYING.LGPLv2.1 /out/FFmpeg-COPYING.LGPLv2.1
