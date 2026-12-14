"""Pruebas de la PASARELA, con un servidor TCP SIMULADO.
No prueban OpenSSL, Ed25519 real ni la conexión con G2/G10.
"""
import base64
import hashlib
import json
import socketserver
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from integracion_p6.api import Config, MAX_FILE, P6Server

TOKEN_G2 = "g2_" + "a" * 50
TOKEN_G10 = "g10_" + "b" * 50


class FakeSigner(socketserver.StreamRequestHandler):
    def handle(self):
        recibido = self.rfile.readline(1024 * 1024 + 1)
        if not recibido:
            return
        msg = json.loads(recibido)
        raw = base64.b64decode(msg["data_b64"])
        # Es una firma falsa de 64 bytes para probar el transporte, NO Ed25519.
        fake_sig = hashlib.sha512(b"solo-prueba-" + raw).digest()
        if msg["op"] == "SIGN":
            respuesta = {"request_id": msg["request_id"], "status": "OK",
                         "alg": "Ed25519", "key_id": "demo-local",
                         "signature_b64": base64.b64encode(fake_sig).decode()}
        else:
            respuesta = {"request_id": msg["request_id"], "status": "OK",
                         "valid": base64.b64decode(msg["signature_b64"]) == fake_sig}
        self.wfile.write((json.dumps(respuesta) + "\n").encode())


class TestsPasarela(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fake = socketserver.ThreadingTCPServer(("127.0.0.1", 0), FakeSigner)
        cls.fake.daemon_threads = True
        cls.fake_thread = threading.Thread(target=cls.fake.serve_forever, daemon=True)
        cls.fake_thread.start()
        cls.conf = Config("127.0.0.1", 0, "127.0.0.1", cls.fake.server_address[1], TOKEN_G2, TOKEN_G10)
        cls.api = P6Server(cls.conf)
        cls.api_thread = threading.Thread(target=cls.api.serve_forever, daemon=True)
        cls.api_thread.start()
        cls.url = "http://127.0.0.1:" + str(cls.api.server_address[1])

    @classmethod
    def tearDownClass(cls):
        cls.api.shutdown(); cls.api.server_close()
        cls.fake.shutdown(); cls.fake.server_close()

    def request(self, ruta, objeto=None, token=TOKEN_G2, ctype="application/json", metodo=None):
        body = None if objeto is None else json.dumps(objeto).encode()
        headers = {"Authorization": "Bearer " + token}
        if body is not None:
            headers["Content-Type"] = ctype
        req = Request(self.url + ruta, data=body, headers=headers, method=metodo)
        try:
            with urlopen(req, timeout=3) as response:
                return response.status, json.load(response)
        except HTTPError as error:
            return error.code, json.load(error)

    def test_01_health(self):
        code, body = self.request("/api/v1/health")
        self.assertEqual((code, body["firmad_tcp"]), (200, "reachable"))

    def test_02_firma_y_verificacion_g2(self):
        datos = base64.b64encode(b"contrato de prueba").decode()
        code, firmado = self.request("/api/v1/sign", {"request_id":"g2-1", "data_b64": datos})
        self.assertEqual(code, 200)
        self.assertEqual(firmado["status"], "OK")
        code, verificado = self.request("/api/v1/verify", {"request_id":"g2-2", "data_b64": datos,
                                                            "signature_b64": firmado["signature_b64"]})
        self.assertEqual(code, 200)
        self.assertTrue(verificado["valid"])

    def test_03_documento_modificado(self):
        base = {"request_id":"mod", "data_b64": base64.b64encode(b"original").decode()}
        _, firmado = self.request("/api/v1/sign", base)
        base["data_b64"] = base64.b64encode(b"alterado").decode()
        base["signature_b64"] = firmado["signature_b64"]
        _, verificado = self.request("/api/v1/verify", base)
        self.assertIs(verificado["valid"], False)

    def test_04_acceso_g10(self):
        code, data = self.request("/api/v1/sign", {"request_id":"g10", "data_b64":"QQ=="}, token=TOKEN_G10)
        self.assertEqual((code, data["status"]), (200, "OK"))

    def test_05_token_invalido(self):
        code, data = self.request("/api/v1/health", token="incorrecto")
        self.assertEqual((code, data["code"]), (401, "UNAUTHORIZED"))

    def test_06_json_incorrecto(self):
        code, data = self.request("/api/v1/sign", {"data_b64":"QQ=="})
        self.assertEqual((code, data["code"]), (400, "BAD_REQUEST"))

    def test_07_base64_invalido(self):
        code, data = self.request("/api/v1/sign", {"request_id":"a", "data_b64":"AB=="})
        self.assertEqual((code, data["code"]), (400, "BAD_REQUEST"))

    def test_08_firma_mal_formada(self):
        code, data = self.request("/api/v1/verify", {"request_id":"a", "data_b64":"QQ==",
                                                        "signature_b64":"QQ=="})
        self.assertEqual((code, data["code"]), (400, "BAD_REQUEST"))

    def test_09_tipo_incorrecto(self):
        code, data = self.request("/api/v1/sign", {"request_id":"a", "data_b64":"QQ=="}, ctype="text/plain")
        self.assertEqual((code, data["code"]), (415, "UNSUPPORTED_MEDIA_TYPE"))

    def test_10_extension_binaria_no_se_procesa(self):
        datos = b"PK\x03\x04" + b"datos excel o docx" * 10
        code, firmado = self.request("/api/v1/sign", {"request_id":"docx", "data_b64":base64.b64encode(datos).decode()})
        self.assertEqual(code, 200)
        self.assertEqual(len(base64.b64decode(firmado["signature_b64"])), 64)

    def test_11_archivo_mayor_720kib(self):
        datos = base64.b64encode(b"x" * (MAX_FILE + 1)).decode()
        code, data = self.request("/api/v1/sign", {"request_id":"grande", "data_b64":datos})
        self.assertEqual((code, data["code"]), (413, "TOO_LARGE"))

    def test_12_ruta_no_existente(self):
        code, data = self.request("/api/documentos")
        self.assertEqual((code, data["code"]), (404, "NOT_FOUND"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
