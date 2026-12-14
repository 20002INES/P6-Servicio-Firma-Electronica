# M.m — Firma electrónica interna y API de documentos para P2

Proyecto académico de Sistemas Operativos (UNAMBA) con dos servicios independientes:

| Componente | Función | Dirección predeterminada |
| --- | --- | --- |
| `firmad` (C + OpenSSL/Jansson) | Firmar y verificar bytes con Ed25519 por TCP | `127.0.0.1:5050` |
| API documental Makle (Python + SQLite) | Cargar, consultar y descargar PDF/TXT para el equipo P2 | `http://127.0.0.1:3002` |

La API de documentos ya está integrada en **`main`**; su desarrollo está en
`P2documentos`. P2 puede descargar documentos para extraer texto e indexarlo en
Qdrant. La extracción, el OCR, Qdrant y las respuestas RAG pertenecen al servicio
de P2 y no están implementados en este repositorio.

**Cargar un documento no lo firma.** La firma se genera por separado con
`cliente.py` y se guarda en un JSON externo; no se incrusta una firma en el PDF.
El hash SHA-256 de la API permite identificar contenido, no certificar al firmante.

## API de documentos: inicio rápido

Requiere Python 3.10 o superior, sin paquetes Python adicionales. Desde la raíz
del repositorio, genera la configuración una sola vez (no sobrescribe tokens):

```bash
python3 - <<'PY'
import os
import secrets
os.umask(0o077)
with open('.env.p2', 'x') as config:
    config.write('P2_READ_TOKEN=' + secrets.token_urlsafe(48) + '\n')
    config.write('P2_WRITE_TOKEN=' + secrets.token_urlsafe(48) + '\n')
PY
set -a
. ./.env.p2
set +a
python3 api_documentos.py
```

Si `.env.p2` ya existe, conserva ese archivo y ejecuta solamente los pasos de
carga de variables y arranque. No inicies otro proceso si systemd ya usa el puerto.
Los tokens y `data/` están excluidos de Git. Comparte con P2 únicamente el token
de lectura, por un canal privado; permite consultar todos los documentos de esta
instancia. El token de escritura permite cargar y consultar.

### Cargar y consultar documentos

En otra terminal, carga las variables de `.env.p2` como se indica arriba:

```bash
python3 cargar_documento.py contrato.pdf --nombre 'Contrato de servicios' --tipo contrato
curl -H "Authorization: Bearer $P2_READ_TOKEN" http://127.0.0.1:3002/api/documentos
```

Tipos admitidos: `contrato`, `cv`, `oferta`, `otro`. Archivos: PDF o TXT UTF-8,
hasta 10 MiB. SQLite almacena metadatos y bytes originales en una transacción.

| Método y ruta | Resultado | Acceso |
| --- | --- | --- |
| `GET /health` | Estado de la API y conexión con SQLite | Lectura o escritura |
| `GET /api/documentos?limit=50&offset=0` | Lista paginada, total y metadatos | Lectura o escritura |
| `GET /api/documentos/{id}` | Metadatos de un documento | Lectura o escritura |
| `GET /api/documentos/{id}/archivo` | Archivo original | Lectura o escritura |
| `POST /api/documentos` | Carga JSON con archivo en Base64 | Escritura |

Todas las rutas requieren `Authorization: Bearer <token>`, incluida la descarga.
Cada documento tiene `id`, `nombre`, `tipo`, `mime_type`, `tamano_bytes`, `sha256`,
`creado_en`, `texto` y `archivo_url`. La URL del archivo es relativa a la base.
En TXT, `texto` contiene el contenido; en PDF es `null` y P2 debe descargarlo.

Consulta el [contrato completo para P2](P2_INTEGRACION.md) y la
[respuesta real de un documento sintético](ejemplo_respuesta_p2.json).

### Acceso desde otra computadora

La API escucha solo dentro del servidor. Si tienes acceso SSH autorizado:

```bash
ssh -N -L 3002:127.0.0.1:3002 gaaa@192.168.122.87
```

Desde esa computadora usa `http://127.0.0.1:3002` con el token de lectura.
La IP corresponde a la VM de esta instalación y puede cambiar. La conectividad
desde las computadoras de P2 aún debe comprobarse; una red virtual privada no
garantiza acceso desde la red de los compañeros. Para exposición compartida
permanente, prepara HTTPS y un proxy; no expongas este servidor HTTP de laboratorio
directamente a Internet ni envíes tokens por HTTP sin un túnel protegido.

### Servicio y pruebas de la API

La plantilla presupone el proyecto en `~/proyecto/servicio-firma-electronica-interna`:

```bash
mkdir -p ~/.config/systemd/user
cp deploy/makle-p2.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now makle-p2
systemctl --user status makle-p2
python3 -m unittest -v test_api_documentos
```

Para mantener el servicio sin una sesión abierta, el administrador puede ejecutar
`sudo loginctl enable-linger gaaa` (adapta el usuario en otras instalaciones).
Las seis pruebas de integración usan una base temporal y comprueban permisos,
listado/detalle/descarga, bytes PDF, entradas inválidas y persistencia tras reinicio.

## Servicio de firma Ed25519

El daemon de firma es secuencial y acepta un cliente a la vez. Se ejecuta por
separado de la API documental; conserva el protocolo y cliente del prototipo.

> **Alcance:** es un proyecto de laboratorio, no una firma institucional certificada. No lo expongas a redes externas ni uses sus claves de demostración para documentos reales.

## Requisitos

En Ubuntu o Debian, instala el compilador, las bibliotecas de desarrollo y las herramientas utilizadas para generar las claves:

```bash
sudo apt update
sudo apt install -y build-essential pkg-config libssl-dev libjansson-dev python3 openssl
```

El cliente y las pruebas usan la biblioteca estándar de Python; no hay un archivo de dependencias de Python que instalar.

## Compilar y preparar las claves

Desde la raíz del repositorio, crea un par de claves Ed25519 local y compila el servidor:

```bash
mkdir -p keys
chmod 700 keys
openssl genpkey -algorithm Ed25519 -out keys/private.pem
openssl pkey -in keys/private.pem -pubout -out keys/public.pem
chmod 600 keys/private.pem
chmod 644 keys/public.pem
make
```

El servidor espera ambos archivos en `keys/`, comprueba que la clave privada pertenezca al usuario actual y que no tenga permisos para grupo u otros, y verifica que las claves coincidan. `keys/`, los archivos PEM y el ejecutable `firmad` están excluidos de Git. No compartas ni subas la clave privada. Para volver a compilar, ejecuta `make`; para eliminar el ejecutable generado, `make clean`.

## Ejecutar

Inicia el servidor desde la raíz del repositorio:

```bash
./firmad
```

Déjalo activo y, en otra terminal ubicada en la misma raíz, firma y verifica el documento de ejemplo:

```bash
python3 cliente.py firmar ejemplo_informe.txt --salida firma.json
python3 cliente.py verificar ejemplo_informe.txt --firma firma.json
```

El cliente guarda la firma en un archivo JSON separado del documento. Para comprobar que una modificación invalida la firma:

```bash
cp ejemplo_informe.txt documento_alterado.txt
printf 'Contenido modificado\n' >> documento_alterado.txt
python3 cliente.py verificar documento_alterado.txt --firma firma.json
```

En el último comando, `valid: false` y el código de salida `2` indican que la verificación funcionó correctamente: el archivo ya no coincide con el firmado.

## Pruebas

Con `firmad` en ejecución y las claves preparadas, ejecuta la suite básica:

```bash
python3 pruebas.py
```

Para las pruebas adicionales, primero crea una firma para el documento de ejemplo; el script la lee desde `firma.json` y también usa `keys/public.pem` para la verificación independiente con OpenSSL:

```bash
python3 cliente.py firmar ejemplo_informe.txt --salida firma.json
python3 pruebasextra.py
```

`pruebas.py` contiene 8 comprobaciones y `pruebasextra.py` contiene 14. Las pruebas adicionales generan archivos temporales y `resultados_extra.json` en la raíz.

## Protocolo

El cliente envía una solicitud JSON UTF-8 terminada en salto de línea por conexión TCP. El servidor responde con un objeto JSON y cierra la conexión. Cada solicitud requiere `request_id` (de 1 a 64 caracteres), `op`, `key_id` y `data_b64`; para `VERIFY` también requiere `signature_b64`.

```json
{
  "request_id": "ej-local",
  "op": "SIGN",
  "key_id": "demo-local",
  "data_b64": "SG9sYQ=="
}
```

Las operaciones admitidas son `SIGN` y `VERIFY`. La clave del prototipo se identifica como `demo-local`; `data_b64` y `signature_b64` son representaciones Base64, no cifrado. Una firma correcta se responde con `status: "OK"`, `alg: "Ed25519"` y `signature_b64`; una verificación correcta incluye `valid: true` o `valid: false`. Los errores incluyen `status: "ERROR"` y un código, por ejemplo `BAD_REQUEST`, `KEY_NOT_FOUND`, `TOO_LARGE` o `TIMEOUT`.

El servidor limita cada línea JSON a 1 MiB. El cliente limita los archivos a 720 KiB para dejar espacio a la codificación Base64 y al JSON de la solicitud.

## Estructura del repositorio

| Ruta | Descripción |
| --- | --- |
| `src/firmad.c` | Servidor TCP secuencial, manejo del protocolo y operaciones Ed25519 con OpenSSL/Jansson. |
| `cliente.py` | Cliente de consola para firmar y verificar archivos. |
| `pruebas.py` | Ocho pruebas funcionales básicas; requiere que el servidor esté activo. |
| `pruebasextra.py` | Catorce pruebas de casos límite e integración; requiere el servidor, `firma.json` y las claves. |
| `Makefile` | Compilación con GCC y `pkg-config`. |
| `ejemplo_informe.txt` | Documento de ejemplo para probar el cliente. |

## Archivos de la integración P2

| Ruta | Propósito |
| --- | --- |
| `api_documentos.py` | API HTTP autenticada y almacenamiento SQLite |
| `cargar_documento.py` | Cliente de carga de archivos PDF/TXT |
| `test_api_documentos.py` | Seis pruebas de integración aisladas |
| `deploy/makle-p2.service` | Servicio systemd de usuario |
| `P2_INTEGRACION.md` | Contrato técnico, ejemplo de consumo y operación |
| `ejemplo_respuesta_p2.json` | Respuesta real con datos sintéticos |

## Alcance actual y siguientes pasos

- **Integración con P2:** verificar la red de ambos equipos, entregar el token por
  un canal privado y probar la extracción e indexación de un PDF de extremo a extremo.
- **Firma vinculada al documento:** diseñar la relación entre ID, versión del
  archivo y firma; la carga actual no firma ni valida firmas.
- **Operación:** comprobar arranque tras reinicio, respaldos restaurables, espacio
  disponible, cuotas y retención de documentos.
- **Acceso compartido:** permisos por usuario/documento, rotación de credenciales,
  auditoría y HTTPS si se amplía el uso más allá de la integración académica.
- **Procesamiento:** extracción de texto/OCR en P2, deduplicación por ID/hash y
  respuestas RAG con referencias a los documentos fuente.

No hay edición ni eliminación de documentos en esta versión. La comprobación de
PDF valida su cabecera, no su estructura completa ni ausencia de contenido dañino.
La API admite archivos de hasta 10 MiB; el cliente de firma mantiene su límite
de 720 KiB. El proyecto no incluye certificación institucional ni firma PDF PAdES.
