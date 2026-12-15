FROM debian:trixie-slim@sha256:8aa5a7bf5a1955bddbe7d74fcdd0b91ab30e74362a8b73af672b0481b35b44a0 AS fetch
RUN apt-get update && apt-get upgrade -y && apt-get install -y --no-install-recommends ca-certificates curl unzip && rm -rf /var/lib/apt/lists/*
RUN curl -fsSL --proto '=https' --proto-redir '=https' --retry 2 --max-time 120 https://github.com/Genymobile/scrcpy/releases/download/v4.1/scrcpy-linux-x86_64-v4.1.tar.gz -o /tmp/s.tar.gz && echo 'ad56ae8bfeedf41e824945c11dbf55fcb092b3e615b9b486f48a50e30d389635  /tmp/s.tar.gz' | sha256sum -c - && mkdir /opt/scrcpy && tar -xzf /tmp/s.tar.gz -C /opt/scrcpy --strip-components=1
# Official release archive, not an npm install. Validate before extracting only the browser bundle.
RUN curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' --retry 2 --max-time 120 https://github.com/video-dev/hls.js/releases/download/v1.6.19/release.zip -o /tmp/hls.zip && echo '1ea7ab9d20879b40c3e4d521d800da508d675e835cf5e3e00fd8862fa98ece85  /tmp/hls.zip' | sha256sum -c - && mkdir /opt/hls && entry="$(unzip -Z1 /tmp/hls.zip | grep -E '(^|/)hls\.min\.js@sha256:168a88cc61bdd95c8f871e3903d4e0a525e340c2b28a70dadd6d1503ecc7c391
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get upgrade -y && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends adb python3 ffmpeg libudev1 libcap2 && rm -rf /var/lib/apt/lists/* && useradd -u 10001 -m shield
COPY --from=fetch /opt/scrcpy /opt/scrcpy
COPY app.py direct.py /app/
COPY web /app/web
COPY --from=fetch /opt/hls/hls.min.js /app/web/hls.min.js
COPY vendor/hls.js-LICENSE /app/hls.js-LICENSE
COPY vendor/components.json /app/vendor/components.json
ENV PYTHONDONTWRITEBYTECODE=1 HOME=/home/shield ADB=/usr/bin/adb SCRCPY_SERVER_PATH=/opt/scrcpy/scrcpy-server
USER 10001:10001
RUN /opt/scrcpy/scrcpy --version && ffmpeg -version && adb version
EXPOSE 8097
CMD ["python3","-u","/app/app.py"]
)" && test -n "$entry" && test "$(printf '%s\n' "$entry" | wc -l)" -eq 1 && unzip -p /tmp/hls.zip "$entry" > /opt/hls/hls.min.js && test -s /opt/hls/hls.min.js && rm /tmp/hls.zip
FROM ubuntu:24.04@sha256:168a88cc61bdd95c8f871e3903d4e0a525e340c2b28a70dadd6d1503ecc7c391
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get upgrade -y && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends adb python3 ffmpeg libudev1 libcap2 && rm -rf /var/lib/apt/lists/* && useradd -u 10001 -m shield
COPY --from=fetch /opt/scrcpy /opt/scrcpy
COPY app.py direct.py /app/
COPY web /app/web
ENV PYTHONDONTWRITEBYTECODE=1 HOME=/home/shield ADB=/usr/bin/adb SCRCPY_SERVER_PATH=/opt/scrcpy/scrcpy-server
USER 10001:10001
RUN /opt/scrcpy/scrcpy --version && ffmpeg -version && adb version
EXPOSE 8097
CMD ["python3","-u","/app/app.py"]
