"""Optional Windows LAN rule. Show a command for administrator review, never apply it."""
from pathlib import Path
import ipaddress
import os
import json

def rule(home):
    cfg=json.loads((home/'settings.json').read_text('utf-8-sig'))
    lan=cfg.get('lan') or {}
    if not lan.get('enabled') or lan.get('protocol','https')!='https' or not lan.get('subnet'):
        raise ValueError('请先配置带证书和指定子网的 HTTPS 入口')
    net=ipaddress.IPv4Network(lan['subnet'],strict=True)
    ip=ipaddress.IPv4Address(lan['address'])
    if ip not in net or not any(net.subnet_of(ipaddress.IPv4Network(q)) for q in
                                ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16')):
        raise ValueError('只允许指定专用网段')
    program=Path(cfg['node']).resolve(strict=True)
    if program.name.lower()!='node.exe' or not 1024<=int(cfg['port'])<=65535:
        raise ValueError('请核实服务路径及端口')
    name='DrawingPortal-Private-'+str(int(cfg['port']))
    return ("New-NetFirewallRule -Name '{0}' -DisplayName '{0}' -Direction Inbound -Action Allow "
            "-Protocol TCP -Profile Private -LocalAddress {1} -LocalPort {2} -RemoteAddress {3} "
            "-Program '{4}'").format(name,ip,int(cfg['port']),net,str(program).replace("'","''"))

if __name__=='__main__':
    print(rule(Path(os.environ.get('DRAWING_PORTAL_HOME') or Path(__file__).resolve().parent.with_name('workstation-data'))))
