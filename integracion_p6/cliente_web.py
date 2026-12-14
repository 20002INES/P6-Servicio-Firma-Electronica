#!/usr/bin/env python3
"""Cliente de demostración HTTP para G2/G10; no almacena documentos."""
import argparse
import base64
import json
import os
import sys
import uuid
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from urllib.parse import urlsplit

from .api import MAX_FILE


def enviar(base_url, ruta, token, edge_key, cuerpo):
    direccion = urlsplit(base_url)
    if direccion.scheme != "https" and not (
        direccion.scheme == "http"
        and direccion.hostname in ("127.0.0.1", "localhost", "::1")
    ):
        raise ValueError("Se requiere HTTPS para servidores remotos")
    req = Request(base_url.rstrip("/") + ruta,
                  data=json.dumps(cuerpo, separators=(",", ":")).encode("utf-8"),
                  headers={"Authorization": "Bearer " + token,
                           "X-P6-Edge-Key": edge_key,
                           "Content-Type": "application/json"},
                  method="POST")
    try:
        with urlopen(req, timeout=15) as response:
            return json.load(response)
    except HTTPError as exc:
        detalle = exc.read(1024).decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code}: {detalle}") from exc


def main():
    parser = argparse.ArgumentParser(description="Prueba HTTP de firmas P6 para G2 y G10")
    parser.add_argument("operacion", choices=["firmar", "verificar"])
    parser.add_argument("archivo", type=Path)
    parser.add_argument("--grupo", choices=["G2", "G10"], default="G2")
    parser.add_argument("--base-url", default="http://127.0.0.1:8056")
    parser.add_argument("--salida", type=Path, default=Path("firma_p6.json"))
    parser.add_argument("--firma", type=Path, default=Path("firma_p6.json"))
    args = parser.parse_args()
    secreto = os.getenv("P6_" + args.grupo + "_TOKEN", "")
    if not secreto:
        raise ValueError("No se ha cargado el token de " + args.grupo)

    clave_externa = os.getenv("P6_" + args.grupo + "_EDGE_KEY", "")
    if not clave_externa and (os.getenv("P6_REQUIRE_EDGE_PAIR", "0") == "1" or urlsplit(args.base_url).scheme == "https"):
        raise ValueError(
            "No se ha cargado la clave externa de " + args.grupo
        )
    if not args.archivo.is_file():
        raise ValueError("No existe el archivo solicitado")
    tamano = args.archivo.stat().st_size
    if tamano > MAX_FILE:
        raise ValueError(f"Archivo de {tamano} bytes supera el limite actual de {MAX_FILE} bytes")
    documento = base64.b64encode(args.archivo.read_bytes()).decode("ascii")
    solicitud = {"request_id": "p6-" + uuid.uuid4().hex[:24], "data_b64": documento}
    ruta = "/api/v1/sign" if args.operacion == "firmar" else "/api/v1/verify"
    if args.operacion == "verificar":
        firma = json.loads(args.firma.read_text(encoding="utf-8"))
        solicitud["signature_b64"] = firma["signature_b64"]
    res = enviar(args.base_url, ruta, secreto, clave_externa, solicitud)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    if res.get("status") != "OK":
        return 1
    if args.operacion == "firmar":
        args.salida.write_text(json.dumps({
            "key_id": res["key_id"], "alg": res["alg"],
            "signature_b64": res["signature_b64"]}, indent=2) + "\n", encoding="utf-8")
        print("Firma separada guardada:", args.salida)
    elif res.get("valid") is False:
        print("FIRMA INVALIDA: el archivo no coincide con el firmado")
        return 2
    else:
        print("FIRMA VALIDA")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, RuntimeError, URLError, json.JSONDecodeError) as exc:
        print("Error:", exc, file=sys.stderr)
        sys.exit(1)
