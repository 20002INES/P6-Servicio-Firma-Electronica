# Contrato de integración P6 para G2 y G10 (versión candidata 1.0)

## Arquitectura

- **Nuestro servicio**: P6, API HTTP puente para el núcleo de firma C y Ed25519.
- **Consumidores**: backends de G2 (Generador de Contratos, asignación 3002) y G10 (Centro de Conciliación, asignación 3010).
- **URL de laboratorio local**: `http://127.0.0.1:8056` (no accesible remotamente).
- **URL externa definitiva**: pendiente de definir y probar con HTTPS.
- **Autenticación**: `Authorization: Bearer <TOKEN_EXCLUSIVO_DE_ESE_GRUPO>` en todas las peticiones.
- **Contenido**: `Content-Type: application/json` para peticiones POST.
- **Transporte**: HTTPS obligatorio antes de enviar tokens/documentos por una red no confiable.
- **Tamaño máximo actual**: 10 MiB por documento; 15 MiB por solicitud JSON. No hay carga de archivos mediante `multipart/form-data` en esta versión.

El contrato no expone endpoints para listar documentos, descargar contratos ni extraer texto: esas funciones pertenecen a G2/G10, no al P6.

## 1. Comprobar salud (GET)

`GET /api/v1/health`

```json
{"status":"OK","api":"P6","firmad_tcp":"reachable"}
```

`reachable` indica conexión TCP al puerto configurado; **no** certifica el éxito de una operación Ed25519. Un núcleo no disponible responde HTTP 503 con `SIGNER_UNAVAILABLE`.

## 2. Firmar documento (POST)

`POST /api/v1/sign`

```json
{
  "request_id": "g2-contrato-0001",
  "data_b64": "SG9sYQ=="
}
```

- `request_id`: identificador de solicitud de 1 a 64 caracteres.
- `data_b64`: bytes **completos del archivo** codificados en Base64 estándar, sin prefijo `data:`; `SG9sYQ==` es solo un ejemplo con texto `Hola`.
- La API inserta internamente `op: SIGN` y `key_id: demo-local`, y delega a `firmad`.

Respuesta de firma HTTP 200 (`signature_b64` será un valor real calculado, **no** el marcador de ejemplo):

```json
{
  "request_id": "g2-contrato-0001",
  "status": "OK",
  "alg": "Ed25519",
  "key_id": "demo-local",
  "signature_b64": "<firma_Base64_real_generada_por_firmad>"
}
```

El backend de IHC debe asociar y conservar esa firma con **los mismos bytes y versión del documento**, por ejemplo, en su base de datos o repositorio documental. P6 no guarda el archivo ni la firma.

## 3. Verificar documento (POST)

`POST /api/v1/verify`

```json
{
  "request_id": "g10-acta-0002",
  "data_b64": "SG9sYQ==",
  "signature_b64": "<firma_Base64_obtenida_en_SIGN>"
}
```

Respuesta HTTP 200 para verificación válida:

```json
{"request_id":"g10-acta-0002","status":"OK","valid":true}
```

Si el documento cambió, HTTP 200 con `"valid": false`: **no es un error del servidor**.

## 4. Errores importantes

| HTTP | Código JSON | Causa |
| --- | --- | --- |
| 400 | `BAD_REQUEST` | JSON, campo o Base64 inválido |
| 401 | `UNAUTHORIZED` | Token ausente/incorrecto |
| 404 | `NOT_FOUND` | Endpoint inexistente |
| 411 | `LENGTH_REQUIRED` | Falta Content-Length válido |
| 413 | `TOO_LARGE` | Archivo/solicitud excede límite |
| 415 | `UNSUPPORTED_MEDIA_TYPE` | No se recibió JSON |
| 422 | `BAD_REQUEST` / `KEY_NOT_FOUND` | Solicitud rechazada por el núcleo C |
| 502 | `BAD_GATEWAY` | Respuesta inconsistente del núcleo C |
| 503 | `SIGNER_UNAVAILABLE` | Núcleo C fuera de servicio |

## 5. Requisitos propuestos para IHC (pendientes de confirmación)

1. El backend de G2/G10 genera o recibe documentos PDF, DOCX o XLSX.
2. Codifica sus bytes originales en Base64 y llama a `POST /api/v1/sign`.
3. Conserva **por su cuenta** los bytes del archivo y `signature_b64`, sin alterar el archivo luego de firmarlo.
4. Para comprobar una firma envía los mismos bytes y la firma a `POST /api/v1/verify`.
5. El token nunca se incluye en el código HTML/JavaScript ni en repositorios públicos.
6. Cada backend gestiona sus usuarios y autorización; P6 solo autentica el sistema consumidor.

**Limitaciones:** firmado separado, sin firma visual incrustada, sin certificado institucional, sin identificación personal del firmante. Su cumplimiento legal no está demostrado.
