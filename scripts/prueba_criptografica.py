#!/usr/bin/env python3
"""Prueba independiente de OpenSSL con claves temporales; no prueba API ni daemon."""
import subprocess, tempfile, time, statistics
from pathlib import Path

def run(*args):
    return subprocess.run(['openssl',*args],capture_output=True,check=False)
with tempfile.TemporaryDirectory() as tmp:
    d=Path(tmp); priv=d/'private.pem'; pub=d/'public.pem'; doc=d/'doc.txt'; changed=d/'changed.txt'; sig=d/'sig.bin'
    doc.write_bytes(b'Contrato sintetico P6: version 1.')
    changed.write_bytes(doc.read_bytes()+b' alterado')
    assert run('genpkey','-algorithm','Ed25519','-out',str(priv)).returncode==0
    assert run('pkey','-in',str(priv),'-pubout','-out',str(pub)).returncode==0
    times=[]; good=bad=0
    for i in range(10):
        start=time.perf_counter()
        assert run('pkeyutl','-sign','-inkey',str(priv),'-rawin','-in',str(doc),'-out',str(sig)).returncode==0
        times.append((time.perf_counter()-start)*1000)
        assert sig.stat().st_size==64
        good+=run('pkeyutl','-verify','-pubin','-inkey',str(pub),'-rawin','-in',str(doc),'-sigfile',str(sig)).returncode==0
        bad+=run('pkeyutl','-verify','-pubin','-inkey',str(pub),'-rawin','-in',str(changed),'-sigfile',str(sig)).returncode==1
    print('Prueba independiente OpenSSL CLI; no es medición de P6 ni de IHC.')
    print(run('version').stdout.decode().strip())
    print(f'Originales válidos: {good}/10; alterados rechazados: {bad}/10; firma: 64 bytes')
    print(f'Mediana de firma CLI (incluye arranque del proceso): {statistics.median(times):.3f} ms')
    assert good==bad==10
