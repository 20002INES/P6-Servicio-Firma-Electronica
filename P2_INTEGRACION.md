# Versión Makle — P2documentos

Esta rama agrega una API HTTP de documentos al prototipo de firma. El daemon
`firmad` y su cliente siguen disponibles por separado. **Cargar un documento en
esta API no lo firma ni comprueba su firma.** El SHA-256 identifica el contenido;
no acredita identidad ni sustituye una firma. El límite de firma existente sigue
siendo 720 KiB; el repositorio documental admite hasta 10 MiB por archivo.

## Contrato para P2

- Base en el servidor: `http://127.0.0.1:3002`.
- Listado: `GET /api/documentos?limit=50&offset=0` (limit 1–100).
- Detalle: `GET /api/documentos/{id}`.
- Original: `GET /api/documentos/{id}/archivo`.
- Salud: `GET /health`.
- Todas requieren `Authorization: Bearer <P2_READ_TOKEN>`.
- `archivo_url` es relativa a la base. La descarga también requiere el token.
- PDF: `texto` es null; P2 descarga el original y extrae texto/OCR.
- TXT UTF-8: `texto` contiene el contenido, además de ofrecer la descarga.
- ID UUID estable, `sha256` para deduplicar y fecha UTC `creado_en`.
- Lista paginada: `{ "documentos": [...], "total": 1, "limit": 50, "offset": 0 }`.
- Cada token de lectura accede a **todos los documentos de esta instancia**.
  Usar una instancia dedicada al conjunto de documentos autorizado para P2.
  No hay permisos por usuario, borrado ni actualización en esta versión.

`ejemplo_respuesta_p2.json` contiene una respuesta real de esta instalación para
un documento sintético. No incluye credenciales ni documentos personales.

## Acceso remoto protegido

La API escucha en loopback. Desde una computadora con SSH autorizado:

```bash
ssh -N -L 3002:127.0.0.1:3002 gaaa@192.168.122.87
```

En esa computadora la base será `http://127.0.0.1:3002`. Si el puerto local está
ocupado, usar `-L 13002:127.0.0.1:3002` y base `http://127.0.0.1:13002`.
La IP de la VM debe ser alcanzable desde la computadora que abre el túnel.
El acceso desde computadoras de P2 aún debe verificarse; la red virtual puede
requerir puente, VPN o un salto SSH por el anfitrión. No compartir la cuenta
administrativa del servidor con todo el equipo: preparar acceso dedicado.

Para un despliegue compartido permanente, colocar la API detrás de un proxy
HTTPS con límites de conexiones y mantenerla en loopback. El servidor HTTP de
la biblioteca estándar es para esta integración académica, no un frontend
público de producción. No enviar tokens por HTTP sin túnel en una red compartida.

## Configuración y ejecución

Python 3.10 o superior, sin dependencias externas. Configurar dos tokens aleatorios
diferentes, de al menos 32 caracteres. No introducir sus valores en Git.

```bash
python3 -m unittest -v test_api_documentos
set -a
. ./.env.p2
set +a
python3 api_documentos.py
```

`.env.p2` contiene `P2_READ_TOKEN` y `P2_WRITE_TOKEN` y debe tener permisos 600.
Entregar solo el de lectura a P2 por un canal privado. El token de escritura
también permite lectura y queda bajo control del administrador. Cambiar tokens
requiere reiniciar el servicio. No registrar headers Authorization.

La base SQLite `data/documentos.sqlite3` almacena metadatos y archivos juntos,
de manera transaccional. Respaldar mediante la API de backup de SQLite o con el
servicio detenido. Vigilar el disco: no hay cuota total ni política de retención.
Un PDF se comprueba por su cabecera, no con un analizador completo ni antivirus;
P2 debe procesar documentos no confiables en un entorno aislado.

## Cargar documentos

```bash
set -a
. ./.env.p2
set +a
python3 cargar_documento.py contrato.pdf --nombre 'Contrato de servicios' --tipo contrato
```

También se admite `POST /api/documentos`, con token de escritura y JSON:

```json
{
  "nombre": "Contrato de servicios",
  "tipo": "contrato",
  "mime_type": "application/pdf",
  "archivo_b64": "BASE64_DEL_ARCHIVO"
}
```

`tipo`: contrato, cv, oferta u otro. MIME: application/pdf o text/plain.
No hay extracción automática, carga multipart ni firma automática.
Respuestas: 201 carga; 200 lectura; 400 datos inválidos; 401 token ausente/incorrecto;
403 lector intentando cargar; 404 no encontrado; 413 tamaño; 415 Content-Type;
503 almacenamiento no disponible. Tamaño máximo del JSON: 15 MiB.

## Consumo de P2

```python
import json, os
from urllib.request import Request, urlopen
from urllib.parse import urljoin

base = 'http://127.0.0.1:3002/'  # extremo local del túnel
headers = {'Authorization': 'Bearer ' + os.environ['P2_READ_TOKEN']}
offset = 0
while True:
    req = Request(urljoin(base, f'api/documentos?limit=50&offset={offset}'), headers=headers)
    with urlopen(req, timeout=30) as response:
        page = json.load(response)
    for doc in page['documentos']:
        if doc['texto'] is None:
            with urlopen(Request(urljoin(base, doc['archivo_url']), headers=headers), timeout=30) as response:
                pdf = response.read()  # extraer texto/OCR e indexar en Qdrant
        else:
            texto = doc['texto']
        # Usar doc['id'] y doc['sha256'] para evitar duplicados.
    offset += len(page['documentos'])
    if not page['documentos'] or offset >= page['total']:
        break
```

Consultas propuestas para acordar con P2: buscar cláusulas de confidencialidad,
resumir obligaciones, identificar fechas de vencimiento y comparar condiciones.
P2 debe devolver referencias al ID/documento y evitar atribuir validez de firma
a partir de una respuesta RAG.

## Servicio de usuario

Se incluye `deploy/makle-p2.service`. Instalar como
`~/.config/systemd/user/makle-p2.service`, luego:

```bash
systemctl --user daemon-reload
systemctl --user enable --now makle-p2
systemctl --user status makle-p2
```

La plantilla presupone `~/proyecto/servicio-firma-electronica-interna`.
Para arrancar sin iniciar sesión, un administrador debe habilitar:
`sudo loginctl enable-linger gaaa`. Sin linger el servicio de usuario puede
detenerse al cerrar la última sesión. Revisar con `loginctl show-user gaaa -p Linger`.
