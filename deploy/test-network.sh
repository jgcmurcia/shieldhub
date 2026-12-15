#!/usr/bin/env bash
# CI-only isolated test. Do not execute on a production server.
set -euo pipefail
tmp=$(mktemp -d)
cleanup() {
  docker rm -f shield-guard-test >/dev/null 2>&1 || true
  docker network rm shield-guard-ci >/dev/null 2>&1 || true
  sudo nft delete table inet shieldhub_guard 2>/dev/null || true
  for p in $(sudo ip netns pids shield-ci 2>/dev/null); do sudo kill "$p" 2>/dev/null || true; done
  sudo ip netns del shield-ci 2>/dev/null || true
  sudo ip link del shield-ci-host 2>/dev/null || true
  rm -rf "$tmp"
}
trap cleanup EXIT
sudo ip netns add shield-ci
sudo ip link add shield-ci-host type veth peer name shield-ci-peer
sudo ip link set shield-ci-peer netns shield-ci
sudo ip addr add 10.253.254.1/24 dev shield-ci-host
sudo ip link set shield-ci-host up
sudo ip netns exec shield-ci ip addr add 10.253.254.2/24 dev shield-ci-peer
sudo ip netns exec shield-ci ip link set shield-ci-peer up
sudo ip netns exec shield-ci ip link set lo up
sudo ip netns exec shield-ci ip route add default via 10.253.254.1
sudo ip netns exec shield-ci python3 -m http.server 5555 --bind 10.253.254.2 >"$tmp/allowed" 2>&1 &
sudo ip netns exec shield-ci python3 -m http.server 5556 --bind 10.253.254.2 >"$tmp/denied" 2>&1 &
# Avoid a race: wait for BOTH mock servers to listen before testing.
for port in 5555 5556; do
  for i in {1..30}; do
    if sudo ip netns exec shield-ci python3 -c "import socket; socket.create_connection(('10.253.254.2',$port),1).close()"; then break; fi
    sleep .2
  done
  sudo ip netns exec shield-ci python3 -c "import socket; socket.create_connection(('10.253.254.2',$port),1).close()"
done
docker network create --driver bridge --opt com.docker.network.bridge.name=br-shieldhub --opt com.docker.network.bridge.enable_icc=false shield-guard-ci
python3 deploy/render_guard.py 10.253.254.2:5555 10.253.254.1 10.253.254.0/24 shield-ci-host 18097 >"$tmp/guard.nft"
sudo nft -c -f "$tmp/guard.nft"
sudo nft -f "$tmp/guard.nft"
docker run -d --name shield-guard-test --network shield-guard-ci --cap-drop ALL --security-opt no-new-privileges -p 10.253.254.1:18097:8097 --entrypoint python3 shieldhub:ci -m http.server 8097 --bind 0.0.0.0
# Verify the published port is reachable from the allowed LAN namespace.
for i in {1..20}; do
  if sudo ip netns exec shield-ci curl --noproxy '*' -fsS --max-time 2 http://10.253.254.1:18097/ >/dev/null; then break; fi
  sleep .2
done
sudo ip netns exec shield-ci curl --noproxy '*' -fsS --max-time 3 http://10.253.254.1:18097/ >/dev/null
# Confirm permitted target works, and forbidden target port is unreachable.
docker exec shield-guard-test python3 -c 'import socket; socket.create_connection(("10.253.254.2",5555),5).close()'
docker exec shield-guard-test python3 -c 'import socket; 
try: socket.create_connection(("10.253.254.2",5556),2).close()
except OSError: pass
else: raise SystemExit("Forbidden destination port reachable")'
# Check real packet counter (not merely an absent service).
sudo nft list chain inet shieldhub_guard forward_guard
sudo nft list chain inet shieldhub_guard forward_guard | grep -E 'counter packets [1-9][0-9]* bytes [0-9]+ drop'
