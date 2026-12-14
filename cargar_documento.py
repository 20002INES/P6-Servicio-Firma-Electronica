#!/usr/bin/env python3
"""Carga un documento a la API con P2_WRITE_TOKEN del entorno."""
import argparse
import base64
import json
import os
from pathlib import Path
from urllib.request import Request, urlopen

parser = argparse.ArgumentParser()
parser.add_argument('archivo', type=Path)
parser.add_argument('--nombre', required=True)
parser.add_argument('--tipo', choices=['contrato', 'cv', 'oferta', 'otro'], default='contrato')
parser.add_argument('--url', default='http://127.0.0.1:3002')
args = parser.parse_args()
if args.archivo.suffix.lower() not in ('.txt', '.pdf'):
    parser.error('Solo PDF o TXT UTF-8')
if args.archivo.stat().st_size > 10 * 1024 * 1024:
    parser.error('Maximo 10 MiB')
payload = dict(nombre=args.nombre, tipo=args.tipo,
               mime_type='application/pdf' if args.archivo.suffix.lower() == '.pdf' else 'text/plain',
               archivo_b64=base64.b64encode(args.archivo.read_bytes()).decode())
req = Request(args.url.rstrip('/') + '/api/documentos', data=json.dumps(payload).encode(),
              headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + os.environ['P2_WRITE_TOKEN']})
with urlopen(req, timeout=30) as response:
    print(json.dumps(json.load(response), ensure_ascii=False, indent=2))
