#!/usr/bin/env bash
# Real ADB daemon startup with a dedicated read-only key, no network/device.
set -euo pipefail
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
chmod 755 "$tmp"
docker run --rm --network none --user "$(id -u):$(id -g)" -e HOME=/tmp -v "$tmp:/keys" --entrypoint adb shieldhub:ci keygen /keys/adbkey
chmod 600 "$tmp/adbkey" "$tmp/adbkey.pub"
sudo chown -R 10001:10001 "$tmp"
sudo chmod 700 "$tmp"
docker run --rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges --tmpfs /tmp:rw,nosuid,nodev,noexec,size=32m,uid=10001,gid=10001 --mount "type=bind,src=$tmp,dst=/home/shield/.android,readonly" --entrypoint sh shieldhub:ci -ec 'test -r "$HOME/.android/adbkey"; adb start-server; adb devices -l; adb kill-server'
sudo chown -R "$(id -u):$(id -g)" "$tmp"
