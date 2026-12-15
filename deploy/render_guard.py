"""Render the dedicated nftables rule file; does not execute nft or modify host."""
import ipaddress, pathlib, sys
if len(sys.argv)!=2: raise SystemExit("usage: render_guard.py IPv4:port")
host, sep, port=sys.argv[1].partition(':')
ip=ipaddress.IPv4Address(host)
if not sep or not port.isdecimal() or not 1<=int(port)<=65535 or not any(ip in ipaddress.ip_network(n) for n in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16')):
    raise SystemExit("private IPv4 and valid TCP port required")
template=pathlib.Path(__file__).with_name('guard.nft.example').read_text()
print(template.replace('SHIELD_IPV4',str(ip)).replace('SHIELD_PORT',str(int(port))),end='')
