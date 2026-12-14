import base64
import http.client
import json
from pathlib import Path
import tempfile
import threading
import unittest
from api_documentos import create_server


class Integration(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / 'docs.sqlite3'
        self.server = create_server('127.0.0.1', 0, self.path, 'r' * 40, 'w' * 40)
        self.thread = threading.Thread(target=self.server.serve_forever)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.temp.cleanup()

    def request(self, method, path, data=None, token='r' * 40):
        conn = http.client.HTTPConnection(*self.server.server_address, timeout=5)
        headers = {'Content-Type': 'application/json'}
        if token is not None:
            headers['Authorization'] = 'Bearer ' + token
        conn.request(method, path, json.dumps(data) if data is not None else None, headers)
        res = conn.getresponse()
        status, headers, body = res.status, dict(res.getheaders()), res.read()
        conn.close()
        return status, headers, body

    def payload(self, content=b'Obligacion: entregar el informe.', mime='text/plain'):
        return dict(nombre='Contrato de prueba', tipo='contrato', mime_type=mime,
                    archivo_b64=base64.b64encode(content).decode())

    def upload(self, payload=None):
        status, _, body = self.request('POST', '/api/documentos', payload or self.payload(), 'w' * 40)
        self.assertEqual(status, 201, body)
        return json.loads(body)

    def test_authentication_and_roles(self):
        for token in (None, 'wrong'):
            self.assertEqual(self.request('GET', '/api/documentos', token=token)[0], 401)
            self.assertEqual(self.request('GET', '/api/documentos/00000000-0000-0000-0000-000000000000/archivo', token=token)[0], 401)
        self.assertEqual(self.request('POST', '/api/documentos', self.payload())[0], 403)
        self.assertEqual(self.request('GET', '/health')[0], 200)

    def test_roundtrip_list_detail_file(self):
        item = self.upload()
        self.assertEqual(item['texto'], 'Obligacion: entregar el informe.')
        status, _, body = self.request('GET', '/api/documentos?limit=1&offset=0')
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)['documentos'][0], item)
        self.assertEqual(json.loads(self.request('GET', '/api/documentos/' + item['id'])[2]), item)
        status, headers, body = self.request('GET', item['archivo_url'])
        self.assertEqual(status, 200)
        self.assertEqual(body, b'Obligacion: entregar el informe.')
        self.assertEqual(headers['Content-Type'], 'text/plain')
        self.assertEqual(json.loads(self.request('GET', '/api/documentos?offset=1')[2])['documentos'], [])

    def test_pdf_download_exact_bytes(self):
        pdf = b'%PDF-1.4\n% test fixture\n%%EOF'
        item = self.upload(self.payload(pdf, 'application/pdf'))
        self.assertIsNone(item['texto'])
        self.assertEqual(self.request('GET', item['archivo_url'])[2], pdf)

    def test_invalid_documents(self):
        for change in ({'archivo_b64': '!!'}, {'tipo': 'invalid'}, {'nombre': ''},
                       {'mime_type': 'text/html'}, {'mime_type': 'application/pdf'},
                       {'archivo_b64': base64.b64encode(b'\xff').decode()}):
            self.assertEqual(self.request('POST', '/api/documentos', self.payload() | change, 'w' * 40)[0], 400)
        self.assertEqual(self.request('POST', '/api/documentos', [], 'w' * 40)[0], 400)
        self.assertEqual(self.request('POST', '/api/documentos', self.payload(b''), 'w' * 40)[0], 413)

    def test_bad_routes_and_pagination(self):
        for path in ('/api/documentos?limit=0', '/api/documentos?offset=-1', '/api/documentos?limit=x'):
            self.assertEqual(self.request('GET', path)[0], 400)
        for path in ('/api/documentos/../../etc/passwd', '/api/documentos/00000000-0000-0000-0000-000000000000'):
            self.assertEqual(self.request('GET', path)[0], 404)

    def test_persistence(self):
        item = self.upload()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.server = create_server('127.0.0.1', 0, self.path, 'r' * 40, 'w' * 40)
        self.thread = threading.Thread(target=self.server.serve_forever)
        self.thread.start()
        self.assertEqual(self.request('GET', item['archivo_url'])[0], 200)


if __name__ == '__main__':
    unittest.main()
