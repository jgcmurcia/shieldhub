FROM node:22-bookworm-slim AS frontend
WORKDIR /build
RUN npm install --ignore-scripts --no-audit --no-fund --save-exact hls.js@1.6.19
FROM debian:trixie-slim AS fetch
RUN apt-get update && apt-get upgrade -y && apt-get install -y --no-install-recommends ca-certificates curl && rm -rf /var/lib/apt/lists/*
RUN curl -fsSL https://github.com/Genymobile/scrcpy/releases/download/v4.1/scrcpy-linux-x86_64-v4.1.tar.gz -o /tmp/s.tar.gz && echo 'ad56ae8bfeedf41e824945c11dbf55fcb092b3e615b9b486f48a50e30d389635  /tmp/s.tar.gz' | sha256sum -c - && mkdir /opt/scrcpy && tar -xzf /tmp/s.tar.gz -C /opt/scrcpy --strip-components=1
FROM debian:trixie-slim
RUN apt-get update && apt-get upgrade -y && apt-get install -y --no-install-recommends adb ffmpeg python3 libsdl3-0 libusb-1.0-0 libgl1 libx11-6 libxext6 libxrandr2 libxcursor1 libxi6 libxfixes3 libxss1 libwayland-client0 libwayland-cursor0 libwayland-egl1 libxkbcommon0 libasound2t64 libpulse0 libdrm2 libgbm1 && rm -rf /var/lib/apt/lists/* && useradd -u 10001 -m shield
COPY --from=fetch /opt/scrcpy /opt/scrcpy
COPY app.py /app/
COPY web /app/web
COPY --from=frontend /build/node_modules/hls.js/dist/hls.min.js /app/web/hls.min.js
COPY --from=frontend /build/node_modules/hls.js/LICENSE /app/hls.js-LICENSE
ENV PYTHONDONTWRITEBYTECODE=1 HOME=/home/shield ADB=/usr/bin/adb SCRCPY_SERVER_PATH=/opt/scrcpy/scrcpy-server
USER 10001:10001
RUN /opt/scrcpy/scrcpy --version
EXPOSE 8097
CMD ["python3","-u","/app/app.py"]
