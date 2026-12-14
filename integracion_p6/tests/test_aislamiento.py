"""Pruebas del aislamiento G2/G10 en modo estricto."""

import base64
import json
import socketserver
import threading
import unittest

from urllib.request import Request, urlopen
from urllib.error import HTTPError

from integracion_p6.api import Config, P6Server
from integracion_p6.tests.test_api import (
    FakeSigner, TOKEN_G2, TOKEN_G10
)

EDGE_G2 = "edge_g2_" + "c" * 48
EDGE_G10 = "edge_g10_" + "d" * 48


class TestsAislamiento(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.fake = socketserver.ThreadingTCPServer(
            ("127.0.0.1", 0), FakeSigner
        )
        cls.fake.daemon_threads = True

        threading.Thread(
            target=cls.fake.serve_forever,
            daemon=True
        ).start()

        config = Config(
            http_host="127.0.0.1",
            http_port=0,
            tcp_host="127.0.0.1",
            tcp_port=cls.fake.server_address[1],
            g2_token=TOKEN_G2,
            g10_token=TOKEN_G10,
            edge_g2_key=EDGE_G2,
            edge_g10_key=EDGE_G10,
            require_edge_pair=True
        )

        cls.api = P6Server(config)

        threading.Thread(
            target=cls.api.serve_forever,
            daemon=True
        ).start()

        cls.url = (
            f"http://127.0.0.1:{cls.api.server_address[1]}"
        )

    @classmethod
    def tearDownClass(cls):
        cls.api.shutdown()
        cls.api.server_close()
        cls.fake.shutdown()
        cls.fake.server_close()

    def consultar(self, bearer=None, edge=None,
                  ruta="/api/v1/health", datos=None):

        headers = {}

        if bearer is not None:
            headers["Authorization"] = "Bearer " + bearer

        if edge is not None:
            headers["X-P6-Edge-Key"] = edge

        cuerpo = None
        if datos is not None:
            cuerpo = json.dumps(datos).encode()
            headers["Content-Type"] = "application/json"

        solicitud = Request(
            self.url + ruta,
            headers=headers,
            data=cuerpo
        )

        try:
            with urlopen(solicitud, timeout=5) as r:
                return r.status, json.load(r)
        except HTTPError as e:
            with e:
                return e.code, json.load(e)

    def test_01_g2_correcto(self):
        codigo, _ = self.consultar(TOKEN_G2, EDGE_G2)
        self.assertEqual(codigo, 200)

    def test_02_g10_correcto(self):
        codigo, _ = self.consultar(TOKEN_G10, EDGE_G10)
        self.assertEqual(codigo, 200)

    def test_03_edge_g2_bearer_g10(self):
        codigo, _ = self.consultar(TOKEN_G10, EDGE_G2)
        self.assertEqual(codigo, 401)

    def test_04_edge_g10_bearer_g2(self):
        codigo, _ = self.consultar(TOKEN_G2, EDGE_G10)
        self.assertEqual(codigo, 401)

    def test_05_sin_clave_externa(self):
        codigo, _ = self.consultar(TOKEN_G2)
        self.assertEqual(codigo, 401)

    def test_06_clave_externa_incorrecta(self):
        codigo, _ = self.consultar(
            TOKEN_G2, "clave-incorrecta"
        )
        self.assertEqual(codigo, 401)

    def test_07_sin_bearer(self):
        codigo, _ = self.consultar(edge=EDGE_G2)
        self.assertEqual(codigo, 401)

    def test_08_firma_y_verificacion_g2(self):
        datos = base64.b64encode(b"contrato P6").decode()

        codigo, firma = self.consultar(
            TOKEN_G2, EDGE_G2,
            "/api/v1/sign",
            {"request_id": "seg-01", "data_b64": datos}
        )

        self.assertEqual(codigo, 200)
        self.assertEqual(firma["status"], "OK")

        codigo, resultado = self.consultar(
            TOKEN_G2, EDGE_G2,
            "/api/v1/verify",
            {
                "request_id": "seg-02",
                "data_b64": datos,
                "signature_b64": firma["signature_b64"]
            }
        )

        self.assertEqual(codigo, 200)
        self.assertTrue(resultado["valid"])


if __name__ == "__main__":
    unittest.main()
