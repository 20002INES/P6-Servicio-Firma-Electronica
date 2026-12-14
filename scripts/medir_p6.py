#!/usr/bin/env python3
"""Prueba real HTTP -> C con documento sintético. No imprime secretos ni firmas."""
import argparse, base64, json, os, statistics, subprocess, time, uuid
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--env',type=Path,default=Path('/etc/p6-firma/api.env'))
p.add_argument('--n',type=int,default=10,choices=range(1,101),metavar='1..100')
p.add_argument('--salida',type=Path,default=Path('resultados_p6.json'))
a=p.parse_args()
config=dict(line.strip().split('=',1) for line in a.env.read_text().splitlines() if line.strip() and not line.startswith('#'))
if config.get('P6_REQUIRE_EDGE_PAIR','0') != '0':
    raise SystemExit('Este script mide el despliegue local de laboratorio (modo 0).')
base='http://127.0.0.1:'+config.get('P6_HTTP_PORT','8056')
def call(path, group, data=None, token=None):
    headers={'Authorization':'Bearer '+(config['P6_'+group+'_TOKEN'] if token is None else token)}
    if data is not None: headers['Content-Type']='application/json'
    req=Request(base+'/api/v1/'+path,data=None if data is None else json.dumps(data).encode(),headers=headers)
    t=time.perf_counter()
    with urlopen(req,timeout=15) as r: result=json.load(r)
    return result,(time.perf_counter()-t)*1000

def body(data): return {'request_id':uuid.uuid4().hex,'data_b64':base64.b64encode(data).decode()}
def proc(unit):
    fields=['MainPID','MemoryCurrent','CPUUsageNSec','NRestarts','CPUQuotaPerSecUSec','MemoryMax']
    raw=subprocess.check_output(['systemctl','show',unit,*[f'--property={x}' for x in fields]],text=True)
    vals=dict(line.split('=',1) for line in raw.splitlines() if '=' in line)
    pid=int(vals.get('MainPID','0'))
    if pid:
        vals['proc_status']=[x for x in Path(f'/proc/{pid}/status').read_text().splitlines() if x.startswith(('VmRSS:','Threads:'))]
    return vals
units=['p6-firmad.service','p6-api.service']
before={u:proc(u) for u in units}
checks=[]; timings={}
for group in ('G2','G10'):
    result,_=call('health',group); assert result['firmad_tcp']=='reachable'
    sign_ms=[]; verify_ms=[]
    data=b'Contrato sintetico P6: version 1.'
    for _ in range(a.n):
        signed,ms=call('sign',group,body(data)); assert signed['status']=='OK' and signed['alg']=='Ed25519'; sign_ms.append(ms)
        sig=signed['signature_b64']; assert len(base64.b64decode(sig,validate=True))==64
        v,ms=call('verify',group,{**body(data),'signature_b64':sig}); assert v['valid'] is True; verify_ms.append(ms)
        invalid,_=call('verify',group,{**body(data+b' alterado'),'signature_b64':sig}); assert invalid['valid'] is False
    checks.append({'grupo':group,'originales_validos':a.n,'alterados_rechazados':a.n})
    timings[group]={name:{'n':len(xs),'mediana_ms':round(statistics.median(xs),3),'max_ms':round(max(xs),3)} for name,xs in [('firmar',sign_ms),('verificar',verify_ms)]}
try:
    call('health','G2',token='invalido')
    raise AssertionError('Token inválido aceptado')
except HTTPError as e:
    assert e.code==401
report={'alcance':'Prueba local real; consumidores simulados, no frontend IHC','fecha':time.strftime('%Y-%m-%d %H:%M:%S %z'),'documento_bytes':len(data),'integridad':checks,'token_invalido_http':401,'latencia':timings,'recursos_antes':before,'recursos_despues':{u:proc(u) for u in units}}
a.salida.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(report,ensure_ascii=False,indent=2))
