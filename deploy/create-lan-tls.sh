#!/usr/bin/env bash
# Run as root on the host. A dedicated CA key is NEVER mounted into Docker.
set -euo pipefail
umask 077
test "$(id -u)" = 0
ip="$1"
python3 - "$ip" <<'PY'
import ipaddress,sys
ip=ipaddress.IPv4Address(sys.argv[1])
assert any(ip in ipaddress.ip_network(n) for n in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16'))
PY
ca=/etc/shieldhub/ca
tls=/srv/docker/shieldhub-live/tls
test ! -e "$ca"
test ! -e "$tls"
install -d -m 700 "$ca" "$tls"
openssl req -x509 -newkey rsa:3072 -nodes -sha256 -days 3650 \
  -subj '/CN=Shield Hub Local CA' \
  -addext 'basicConstraints=critical,CA:TRUE,pathlen:0' \
  -addext 'keyUsage=critical,keyCertSign,cRLSign' \
  -keyout "$ca/ca.key" -out "$ca/ca.crt"
openssl req -new -newkey rsa:2048 -nodes -subj "/CN=$ip" \
  -keyout "$tls/server.key" -out "$ca/server.csr"
printf 'basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth\nsubjectAltName=IP:%s\n' "$ip" > "$ca/extensions"
openssl x509 -req -in "$ca/server.csr" -CA "$ca/ca.crt" -CAkey "$ca/ca.key" \
  -CAcreateserial -days 365 -sha256 -extfile "$ca/extensions" -out "$tls/server.crt"
openssl verify -CAfile "$ca/ca.crt" -verify_ip "$ip" "$tls/server.crt"
chown -R 10001:10001 "$tls"
chmod 700 "$tls"
chmod 600 "$tls/server.key" "$tls/server.crt"
echo "Public CA certificate: $ca/ca.crt (never export ca.key)"
