FROM node:22-bookworm-slim@sha256:bb1bfa8eeb0ecbb463fc52f1b689d147b73f53cc57ab6cf0d22eb27504e27070 AS frontend
WORKDIR /build
RUN npm install --ignore-scripts --no-audit --no-fund --save-exact hls.js@1.6.19
FROM debian:trixie-slim@sha256:8aa5a7bf5a1955bddbe7d74fcdd0b91ab30e74362a8b73af672b0481b35b44a0 AS fetch
RUN apt-get update && apt-get upgrade -y && apt-get install -y --no-install-recommends ca-certificates curl && rm -rf /var/lib/apt/lists/*
RUN curl -fsSL https://github.com/Genymobile/scrcpy/releases/download/v4.1/scrcpy-linux-x86_64-v4.1.tar.gz -o /tmp/s.tar.gz && echo 'ad56ae8bfeedf41e824945c11dbf55fcb092b3e615b9b486f48a50e30d389635  /tmp/s.tar.gz' | sha256sum -c - && mkdir /opt/scrcpy && tar -xzf /tmp/s.tar.gz -C /opt/scrcpy --strip-components=1
FROM ubuntu:24.04@sha256:168a88cc61bdd95c8f871e3903d4e0a525e340c2b28a70dadd6d1503ecc7c391
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get upgrade -y && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends adb python3 ffmpeg libudev1 libcap2 && rm -rf /var/lib/apt/lists/* && useradd -u 10001 -m shield
COPY --from=fetch /opt/scrcpy /opt/scrcpy
COPY app.py direct.py /app/
COPY web /app/web
COPY --from=frontend /build/node_modules/hls.js/dist/hls.min.js /app/web/hls.min.js
COPY --from=frontend /build/node_modules/hls.js/LICENSE /app/hls.js-LICENSE
COPY --from=frontend /build/package-lock.json /app/vendor/hls-package-lock.json
COPY --from=frontend /build/package.json /app/vendor/package.json
COPY --from=frontend /build/node_modules/hls.js/package.json /app/vendor/hls-package.json
ENV PYTHONDONTWRITEBYTECODE=1 HOME=/home/shield ADB=/usr/bin/adb SCRCPY_SERVER_PATH=/opt/scrcpy/scrcpy-server
USER 10001:10001
RUN /opt/scrcpy/scrcpy --version && ffmpeg -version && adb version
EXPOSE 8097
CMD ["python3","-u","/app/app.py"]
