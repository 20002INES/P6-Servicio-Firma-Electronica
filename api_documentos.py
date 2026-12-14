#!/usr/bin/env python3
"""API de documentos Makle/P2. Solo biblioteca estándar de Python."""
import argparse
import base64
import binascii
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import sqlite3
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs

MAX_FILE = 10 * 1024 * 1024
MAX_BODY = 15 * 1024 * 1024


def connect(path):
    db = sqlite3.connect(path, timeout=15)
    db.row_factory = sqlite3.Row
    return db


def initialize(path):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with connect(path) as db:
        db.execute('''CREATE TABLE IF NOT EXISTS documentos (
            id TEXT PRIMARY KEY, nombre TEXT NOT NULL, tipo TEXT NOT NULL,
            mime_type TEXT NOT NULL, contenido BLOB NOT NULL, texto TEXT,
            sha256 TEXT NOT NULL, creado_en TEXT NOT NULL)''')
    path.chmod(0o600)


def metadata(row):
    return {"id": row["id"], "nombre": row["nombre"], "tipo": row["tipo"],
            "mime_type": row["mime_type"], "tamano_bytes": row["tamano_bytes"],
            "sha256": row["sha256"], "creado_en": row["creado_en"],
            "texto": row["texto"], "archivo_url": f'/api/documentos/{row["id"]}/archivo'}


SELECT = 'SELECT id,nombre,tipo,mime_type,length(contenido) AS tamano_bytes,texto,sha256,creado_en FROM documentos'


class Handler(BaseHTTPRequestHandler):
    server_version = 'MakleP2/1.0'

    def setup(self):
        super().setup()
        self.connection.settimeout(15)

    def log_message(self, fmt, *args):
        # No registrar tokens, cuerpos ni nombres de documentos.
        pass

    def send_json(self, status, data):
        body = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        if status == 401:
            self.send_header('WWW-Authenticate', 'Bearer')
        self.end_headers()
        self.wfile.write(body)

    def authorized(self, write=False):
        values = self.headers.get_all('Authorization', [])
        header = values[0] if len(values) == 1 else ''
        token = header[7:] if header.startswith('Bearer ') else ''
        admin = hmac.compare_digest(token.encode(), self.server.write_token.encode())
        reader = hmac.compare_digest(token.encode(), self.server.read_token.encode())
        if not (admin or reader):
            self.send_json(401, {'error': 'Token Bearer ausente o invalido'})
            return False
        if write and not admin:
            self.send_json(403, {'error': 'Se requiere el token de escritura'})
            return False
        return True

    def do_GET(self):
        if not self.authorized():
            return
        try:
            self.get_document()
        except (ValueError, UnicodeError):
            self.send_json(400, {'error': 'Parametros invalidos'})
        except sqlite3.Error:
            self.send_json(503, {'error': 'Almacenamiento no disponible'})

    def get_document(self):
        url = urlsplit(self.path)
        if url.path == '/health':
            with connect(self.server.db_path) as db:
                db.execute('SELECT 1 FROM documentos LIMIT 1')
            return self.send_json(200, {'status': 'ok', 'version': 'makle-p2-v1'})
        if url.path == '/api/documentos':
            query = parse_qs(url.query)
            limit = int(query.get('limit', ['50'])[0])
            offset = int(query.get('offset', ['0'])[0])
            if not 1 <= limit <= 100 or offset < 0:
                raise ValueError()
            with connect(self.server.db_path) as db:
                total = db.execute('SELECT count(*) FROM documentos').fetchone()[0]
                rows = db.execute(SELECT + ' ORDER BY creado_en,id LIMIT ? OFFSET ?', (limit, offset)).fetchall()
            return self.send_json(200, {'documentos': [metadata(r) for r in rows],
                                       'total': total, 'limit': limit, 'offset': offset})
        match = re.fullmatch(r'/api/documentos/([0-9a-f-]{36})(/archivo)?', url.path)
        if not match:
            return self.send_json(404, {'error': 'Ruta no encontrada'})
        with connect(self.server.db_path) as db:
            row = db.execute(SELECT + ' WHERE id=?', (match[1],)).fetchone()
            if row is None:
                return self.send_json(404, {'error': 'Documento no encontrado'})
            if not match[2]:
                return self.send_json(200, metadata(row))
            content = db.execute('SELECT contenido FROM documentos WHERE id=?', (match[1],)).fetchone()[0]
        self.send_response(200)
        self.send_header('Content-Type', row['mime_type'])
        self.send_header('Content-Length', str(len(content)))
        extension = 'pdf' if row['mime_type'] == 'application/pdf' else 'txt'
        self.send_header('Content-Disposition', f'attachment; filename="{row["id"]}.{extension}"')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(content)

    def do_POST(self):
        if not self.authorized(write=True):
            return
        if urlsplit(self.path).path != '/api/documentos':
            return self.send_json(404, {'error': 'Ruta no encontrada'})
        if self.headers.get('Content-Type', '').split(';')[0].strip().lower() != 'application/json':
            return self.send_json(415, {'error': 'Se requiere application/json'})
        try:
            if self.headers.get('Transfer-Encoding') or len(self.headers.get_all('Content-Length', [])) != 1:
                raise ValueError('Se requiere un unico Content-Length; chunked no soportado')
            size = int(self.headers['Content-Length'])
            if not 0 < size <= MAX_BODY:
                return self.send_json(413, {'error': 'Cuerpo excedido o vacio'})
            raw = self.rfile.read(size)
            if len(raw) != size:
                raise ValueError('Cuerpo incompleto')
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise ValueError('Se requiere un objeto JSON')
            name = data.get('nombre')
            kind = data.get('tipo')
            mime = data.get('mime_type')
            encoded = data.get('archivo_b64')
            if not isinstance(name, str) or not name.strip() or len(name) > 255 or any(ord(c) < 32 for c in name):
                raise ValueError('nombre invalido (1 a 255 caracteres)')
            if kind not in ('contrato', 'cv', 'oferta', 'otro'):
                raise ValueError('tipo debe ser contrato, cv, oferta u otro')
            if mime not in ('application/pdf', 'text/plain'):
                raise ValueError('mime_type debe ser application/pdf o text/plain')
            if not isinstance(encoded, str):
                raise ValueError('archivo_b64 requerido')
            content = base64.b64decode(encoded, validate=True)
            if not 0 < len(content) <= MAX_FILE:
                return self.send_json(413, {'error': 'Archivo vacio o mayor a 10 MiB'})
            if mime == 'application/pdf' and not content.startswith(b'%PDF-'):
                raise ValueError('El archivo no tiene cabecera PDF')
            # Para PDF, P2 extrae el texto del original. No aceptar texto alterno no verificado.
            text = content.decode('utf-8') if mime == 'text/plain' else None
            identifier = str(uuid.uuid4())
            created = datetime.now(timezone.utc).isoformat()
            with connect(self.server.db_path) as db:
                db.execute('INSERT INTO documentos VALUES (?,?,?,?,?,?,?,?)',
                           (identifier, name.strip(), kind, mime, content, text,
                            hashlib.sha256(content).hexdigest(), created))
                row = db.execute(SELECT + ' WHERE id=?', (identifier,)).fetchone()
            self.send_json(201, metadata(row))
        except (ValueError, UnicodeError, binascii.Error):
            self.send_json(400, {'error': 'JSON o documento invalido; revise los campos y la codificacion'})
        except (TimeoutError, OSError):
            self.send_json(408, {'error': 'Carga no completada'})
        except sqlite3.Error:
            self.send_json(503, {'error': 'Almacenamiento no disponible'})


def create_server(host, port, db_path, read_token, write_token):
    if min(len(read_token), len(write_token)) < 32 or read_token == write_token:
        raise ValueError('Configure dos tokens diferentes de al menos 32 caracteres')
    initialize(db_path)
    server = ThreadingHTTPServer((host, port), Handler)
    server.db_path, server.read_token, server.write_token = db_path, read_token, write_token
    return server


if __name__ == '__main__':
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=3002)
    parser.add_argument('--db', type=Path, default=Path('data/documentos.sqlite3'))
    args = parser.parse_args()
    server = create_server(args.host, args.port, args.db,
                           os.environ.get('P2_READ_TOKEN', ''), os.environ.get('P2_WRITE_TOKEN', ''))
    print(f'Makle P2: http://{args.host}:{args.port}', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
