"""Render the dedicated nftables rule file; does not execute nft or modify host."""
import ipaddress, pathlib, re, sys
private=tuple(ipaddress.ip_network(n) for n in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16'))
def port_num(value):
    if not value.isdecimal() or not 1<=int(value)<=65535: raise SystemExit("invalid TCP port")
    return str(int(value))
if len(sys.argv)!=6: raise SystemExit("usage: render_guard.py SHIELD_IP:port LAN_IP LAN_CIDR LAN_IF HOST_PORT")
host, sep, port=sys.argv[1].partition(':')
ip=ipaddress.IPv4Address(host); lan_ip=ipaddress.IPv4Address(sys.argv[2]); cidr=ipaddress.IPv4Network(sys.argv[3],strict=True); iface=sys.argv[4]
if not sep or not any(ip in n for n in private) or not any(cidr.subnet_of(n) for n in private) or lan_ip not in cidr or lan_ip==ip or not re.fullmatch(r'[A-Za-z0-9_.-]{1,15}',iface) or iface in ('lo','br-shieldhub'):
    raise SystemExit("invalid private Shield address or LAN configuration")
template=pathlib.Path(__file__).with_name('guard.nft.example').read_text()
for key,value in {'SHIELD_IPV4':str(ip),'SHIELD_PORT':port_num(port),'LAN_IP':str(lan_ip),'LAN_CIDR':str(cidr),'LAN_IF':iface,'HOST_PORT':port_num(sys.argv[5])}.items():
    template=template.replace(key,value)
print(template,end='')
