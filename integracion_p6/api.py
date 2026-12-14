#!/usr/bin/env python3
"""Pasarela HTTP local y autenticada para el servidor C firmad.

No almacena archivos, no identifica personas y no genera firmas criptográficas.
La firma/verificación sucede exclusivamente en el servidor C con OpenSSL.
"""
import base64
import binascii
import hmac
import json
import os
import socket
from pathlib import Path
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

# P6 actualizado: 10 MiB por documento y 15 MiB por solicitud JSON y línea TCP.
MAX_FILE = 10 * 1024 * 1024
MAX_BODY = 15 * 1024 * 1024
MAX_RESPONSE = 1024 * 1024


@dataclass(frozen=True)
class Config:
    http_host: str
    http_port: int
    tcp_host: str
    tcp_port: int
    g2_token: str
    g10_token: str
    edge_g2_key: str = ""
    edge_g10_key: str = ""
    require_edge_pair: bool = False


def leer_configuracion():
    g2, g10 = os.getenv("P6_G2_TOKEN", ""), os.getenv("P6_G10_TOKEN", "")
    if len(g2) < 32 or len(g10) < 32 or hmac.compare_digest(g2, g10):
        raise ValueError("Configure P6_G2_TOKEN y P6_G10_TOKEN distintos, con 32+ caracteres")
    modo = os.getenv("P6_REQUIRE_EDGE_PAIR", "0")
    if modo not in ("0", "1"):
        raise ValueError("P6_REQUIRE_EDGE_PAIR debe ser 0 o 1")

    edge_g2 = edge_g10 = ""
    if modo == "1":
        carpeta = Path.home() / ".config" / "p6_ngrok"
        edge_g2 = (carpeta / "clave_g2.txt").read_text().strip()
        edge_g10 = (carpeta / "clave_g10.txt").read_text().strip()

        if (
            len(edge_g2) < 32
            or len(edge_g10) < 32
            or hmac.compare_digest(edge_g2, edge_g10)
        ):
            raise ValueError("Claves externas G2/G10 invalidas")

    return Config(
        http_host=os.getenv("P6_HTTP_HOST", "127.0.0.1"),
        http_port=int(os.getenv("P6_HTTP_PORT", "8056")),
        tcp_host=os.getenv("P6_TCP_HOST", "127.0.0.1"),
        tcp_port=int(os.getenv("P6_TCP_PORT", "5050")),
        g2_token=g2,
        g10_token=g10,
        edge_g2_key=edge_g2,
        edge_g10_key=edge_g10,
        require_edge_pair=(modo == "1"),
    )


def validar_base64(texto, max_bytes=None):
    if not isinstance(texto, str) or len(texto) % 4:
        raise ValueError("Campo Base64 inválido")
    if len(texto) > MAX_BODY:
        raise ValueError("Campo Base64 demasiado grande")
    try:
        datos = base64.b64decode(texto, validate=True)
    except (binascii.Error, ValueError) as e:
        raise ValueError("Campo Base64 inválido") from e
    if base64.b64encode(datos).decode("ascii") != texto:
        raise ValueError("Base64 no canónico")
    if max_bytes is not None and len(datos) > max_bytes:
        raise OverflowError("Archivo demasiado grande para el prototipo actual")
    return datos


def consultar_firmad(config, solicitud):
    linea = (json.dumps(solicitud, separators=(",", ":")) + "\n").encode("utf-8")
    if len(linea) > MAX_BODY:
        raise OverflowError("Solicitud demasiado grande para firmad")
    with socket.create_connection((config.tcp_host, config.tcp_port), timeout=5) as conexion:
        conexion.settimeout(10)
        conexion.sendall(linea)
        with conexion.makefile("rb") as salida:
            respuesta = salida.readline(MAX_RESPONSE + 1)
    if not respuesta.endswith(b"\n") or len(respuesta) > MAX_RESPONSE:
        raise RuntimeError("Respuesta incompleta de firmad")
    objeto = json.loads(respuesta)
    if not isinstance(objeto, dict) or objeto.get("status") not in ("OK", "ERROR"):
        raise RuntimeError("Respuesta inesperada de firmad")
    return objeto


class P6Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, config):
        self.config = config
        super().__init__((config.http_host, config.http_port), P6Handler)


class P6Handler(BaseHTTPRequestHandler):
    server_version = "P6-Firma-HTTP/1.0"
    sys_version = ""

    def log_message(self, formato, *args):
        # Solo método, estado y ruta: nunca registrar contenido o tokens.
        pass

    def respuesta(self, codigo, datos):
        cuerpo = json.dumps(datos, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(cuerpo)
        self.close_connection = True

    def autorizado(self):
        valores_bearer = self.headers.get_all("Authorization", [])
        if len(valores_bearer) != 1:
            return False

        valor = valores_bearer[0]
        if not valor.startswith("Bearer "):
            return False

        token = valor[7:]
        cfg = self.server.config

        es_g2 = hmac.compare_digest(token, cfg.g2_token)
        es_g10 = hmac.compare_digest(token, cfg.g10_token)

        if not cfg.require_edge_pair:
            return es_g2 or es_g10

        valores_edge = self.headers.get_all("X-P6-Edge-Key", [])
        if len(valores_edge) != 1:
            return False

        clave = valores_edge[0]

        return (
            (es_g2 and hmac.compare_digest(clave, cfg.edge_g2_key))
            or
            (es_g10 and hmac.compare_digest(clave, cfg.edge_g10_key))
        )

    def comprobar_autorizacion(self):
        if self.autorizado():
            return True
        self.respuesta(401, {"status": "ERROR", "code": "UNAUTHORIZED", "message": "Token requerido o inválido"})
        return False

    def do_GET(self):
        if not self.comprobar_autorizacion():
            return
        if urlsplit(self.path).path != "/api/v1/health":
            self.respuesta(404, {"status": "ERROR", "code": "NOT_FOUND"})
            return
        cfg = self.server.config
        try:
            # Solo prueba que el puerto TCP sea accesible, no valida claves o firmas.
            with socket.create_connection((cfg.tcp_host, cfg.tcp_port), timeout=2):
                pass
            self.respuesta(200, {"status": "OK", "api": "P6", "firmad_tcp": "reachable"})
        except OSError:
            self.respuesta(503, {"status": "ERROR", "code": "SIGNER_UNAVAILABLE"})

    def do_POST(self):
        if not self.comprobar_autorizacion():
            return
        ruta = urlsplit(self.path).path
        if ruta not in ("/api/v1/sign", "/api/v1/verify"):
            self.respuesta(404, {"status": "ERROR", "code": "NOT_FOUND"})
            return
        if self.headers.get("Transfer-Encoding"):
            self.respuesta(400, {"status": "ERROR", "code": "BAD_REQUEST", "message": "No se admite Transfer-Encoding"})
            return
        if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
            self.respuesta(415, {"status": "ERROR", "code": "UNSUPPORTED_MEDIA_TYPE"})
            return
        try:
            longitud = int(self.headers.get("Content-Length", ""))
        except ValueError:
            self.respuesta(411, {"status": "ERROR", "code": "LENGTH_REQUIRED"})
            return
        if longitud < 0:
            self.respuesta(400, {"status": "ERROR", "code": "BAD_REQUEST"})
            return
        if longitud > MAX_BODY:
            self.respuesta(413, {"status": "ERROR", "code": "TOO_LARGE"})
            return
        try:
            self.connection.settimeout(10)
            contenido = self.rfile.read(longitud)
            if len(contenido) != longitud:
                raise ValueError("Cuerpo incompleto")
            solicitud = json.loads(contenido)
            if not isinstance(solicitud, dict):
                raise ValueError("Se espera un objeto JSON")
            identificador = solicitud.get("request_id")
            if not isinstance(identificador, str) or not (1 <= len(identificador) <= 64):
                raise ValueError("request_id debe tener de 1 a 64 caracteres")
            permitidas = {"request_id", "data_b64"}
            if ruta == "/api/v1/verify":
                permitidas.add("signature_b64")
            if set(solicitud) != permitidas:
                raise ValueError("Campos obligatorios faltantes o desconocidos")
            validar_base64(solicitud["data_b64"], MAX_FILE)
            if ruta == "/api/v1/verify":
                if len(validar_base64(solicitud["signature_b64"])) != 64:
                    raise ValueError("La firma Ed25519 debe contener 64 bytes")
            interno = {"request_id": identificador, "key_id": "demo-local",
                       "op": "SIGN" if ruta.endswith("/sign") else "VERIFY",
                       "data_b64": solicitud["data_b64"]}
            if ruta.endswith("/verify"):
                interno["signature_b64"] = solicitud["signature_b64"]
            resultado = consultar_firmad(self.server.config, interno)
        except OverflowError as e:
            self.respuesta(413, {"status": "ERROR", "code": "TOO_LARGE", "message": str(e)})
            return
        except (ValueError, TypeError, KeyError, UnicodeDecodeError, json.JSONDecodeError) as e:
            self.respuesta(400, {"status": "ERROR", "code": "BAD_REQUEST", "message": str(e)})
            return
        except (OSError, TimeoutError):
            self.respuesta(503, {"status": "ERROR", "code": "SIGNER_UNAVAILABLE"})
            return
        except RuntimeError:
            self.respuesta(502, {"status": "ERROR", "code": "BAD_GATEWAY"})
            return
        if resultado.get("status") == "ERROR":
            codigo = 422 if resultado.get("code") in ("BAD_REQUEST", "KEY_NOT_FOUND", "TOO_LARGE") else 502
        else:
            codigo = 200
        self.respuesta(codigo, resultado)


def main():
    configuracion = leer_configuracion()
    servidor = P6Server(configuracion)
    print(f"P6 API en http://{configuracion.http_host}:{configuracion.http_port} (solo red local del servidor por defecto)", flush=True)
    print(f"Núcleo C esperado: {configuracion.tcp_host}:{configuracion.tcp_port}", flush=True)
    try:
        servidor.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        pass
    finally:
        servidor.server_close()


if __name__ == "__main__":
    try:
        main()
    except ValueError as error:
        raise SystemExit(f"Configuración inválida: {error}")
