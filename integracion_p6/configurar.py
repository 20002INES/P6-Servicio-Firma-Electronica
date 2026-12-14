#!/usr/bin/env python3
"""Genera dos tokens de aplicación para G2/G10; no muestra los secretos."""
import os
import secrets
from pathlib import Path

ruta = Path(__file__).resolve().parent / ".env.p6"
os.umask(0o077)
contenido = (f"P6_G2_TOKEN={secrets.token_urlsafe(48)}\n"
             f"P6_G10_TOKEN={secrets.token_urlsafe(48)}\n"
             "P6_HTTP_HOST=127.0.0.1\nP6_HTTP_PORT=8056\n"
             "P6_TCP_HOST=127.0.0.1\nP6_TCP_PORT=5050\n")
try:
    with ruta.open("x", encoding="ascii") as archivo:
        archivo.write(contenido)
    os.chmod(ruta, 0o600)
    print("Configuración creada:", ruta)
    print("Tokens independientes generados. No subir ni enviar este archivo.")
except FileExistsError:
    print("La configuración ya existe; se conserva sin cambios:", ruta)
