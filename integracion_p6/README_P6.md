# Avance P6 — Integración de firmas con G2 y G10

**Curso:** Sistemas Operativos — UNAMBA
**Fecha de preparación:** 9 de diciembre de 2026
**Alcance:** firmar y verificar documentos desde dos aplicaciones web. **Sin** almacenamiento documental, gestión de usuarios de IHC, OCR ni RAG.

## 1. Arquitectura

```text
G2 (web, asignación 3002) ─┐
                           ├── HTTPS / API P6 (puerto interno 8056)
G10 (web, asignación 3010) ┘           │
                                       │ TCP/JSON en 127.0.0.1:5050
                                       ▼
                              firmad (C, OpenSSL/Ed25519)
```

La API solo traduce HTTP a nuestro protocolo TCP existente. La clave privada permanece en `keys/private.pem`, utilizada exclusivamente por `firmad`. G2 y G10 deben conservar los documentos y aplicar sus reglas de usuarios y acceso. P6 protege sus claves y limita qué sistemas pueden solicitar una firma.

**Puertos 3002/3010:** identifican los sistemas de IHC; no son nuestros endpoints de firma. La API P6 se prepara en **8056**, distinto de la API documental P2 que figura en el repositorio. El número se puede configurar.

## 2. Alcance exacto del avance

- ✅ API HTTP `POST /api/v1/sign` y `POST /api/v1/verify`, usando JSON/Base64.
- ✅ `GET /api/v1/health` para revisar disponibilidad de transporte.
- ✅ Token secreto **independiente por aplicación**: uno para G2 y otro para G10.
- ✅ Verificación de JSON, firmas Ed25519 de 64 bytes, tipos y tamaño máximo.
- ✅ Ningún documento se guarda en el servidor de la pasarela.
- ✅ Cliente HTTP de demostración y 12 pruebas automáticas aisladas.
- ✅ Dos plantillas para ejecutar `firmad` y la API como servicios `systemd --user`.
- ⏳ Pendiente: ejecutar las pruebas end-to-end con el `firmad` REAL del Ubuntu del usuario.
- ⏳ Pendiente: obtener la URL y backend de G2/G10 y preparar acceso HTTPS seguro.
- ⏳ Pendiente: comprobar archivos reales PDF, DOCX y XLSX y sus tamaños.

**Límite actual de P6:** hasta 10 MiB por documento, 15 MiB por solicitud JSON HTTP y 15 MiB por línea JSON del servidor C. Los formatos PDF/DOCX/XLSX se firman como bytes sin incrustar firmas dentro de los archivos.

## 3. Instalar en la carpeta existente de Ubuntu

Este ZIP debe extraerse **dentro** de la raíz donde ya están `src/firmad.c`, `cliente.py` y `Makefile`. Por ejemplo:

```bash
cd ~/firma_electronica/firmad_prototipo
ls -l Makefile src/firmad.c cliente.py
```

No sobrescribir ni borrar el proyecto previo. Descomprime el ZIP solo cuando hayas comprobado la carpeta correcta:

```bash
unzip -n /ruta/del/archivo/P6_Avance_Integracion_Web.zip -d ~/firma_electronica/firmad_prototipo
```

Debe aparecer `integracion_p6/` junto a `cliente.py`, **no** dentro de `src` ni dentro de otra carpeta `P6_Avance_...`.

En Windows puedes descargar el ZIP y copiarlo a Ubuntu mediante una carpeta compartida de VirtualBox, o descargarlo directamente desde el navegador de Ubuntu.

## 4. Preparar tokens sin mostrarlos

En Ubuntu, desde la raíz del proyecto:

```bash
python3 -m integracion_p6.configurar
ls -l integracion_p6/.env.p6
```

El archivo debe tener permisos `-rw-------` (600). El generador **no sobrescribe** un archivo existente.

Carga las variables para esta sesión:

```bash
set -a
. integracion_p6/.env.p6
set +a
```

**No subas `.env.p6` a GitHub, no captures su contenido en evidencias y no compartas ambos tokens con el mismo grupo.** Al implementar la integración entrega solo su token a cada backend mediante un canal privado.

## 5. Demostración local completa: tres terminales

**Terminal 1 — núcleo original en C:**

```bash
cd ~/firma_electronica/firmad_prototipo
make
./firmad
```

El proyecto debe conservar sus claves `keys/private.pem` y `keys/public.pem` de las pruebas anteriores. Si faltan, no regenerarlas sin revisar el respaldo: eso invalidaría las firmas anteriores.

**Terminal 2 — pasarela HTTP:**

```bash
cd ~/firma_electronica/firmad_prototipo
set -a; . integracion_p6/.env.p6; set +a
python3 -m integracion_p6.api
```

**Terminal 3 — cliente que representa a G2/G10:**

```bash
cd ~/firma_electronica/firmad_prototipo
set -a; . integracion_p6/.env.p6; set +a
python3 -m integracion_p6.cliente_web firmar ejemplo_informe.txt --grupo G2 --salida firma_p6.json
python3 -m integracion_p6.cliente_web verificar ejemplo_informe.txt --grupo G2 --firma firma_p6.json
cp ejemplo_informe.txt documento_alterado_p6.txt
printf '\nCambios sin autorizar\n' >> documento_alterado_p6.txt
python3 -m integracion_p6.cliente_web verificar documento_alterado_p6.txt --grupo G2 --firma firma_p6.json
```

Esperado: firma creada; verificación original `valid: true`; documento alterado `valid: false` (código de salida `2` para verificación inválida, que es un resultado correcto). Repite la firma/verificación con `--grupo G10` para demostrar el segundo token.

Comprobar estado HTTP **sin imprimir tokens**:

```bash
curl -sS -H "Authorization: Bearer $P6_G2_TOKEN" http://127.0.0.1:8056/api/v1/health
```

## 6. Pruebas automáticas incluidas

Desde la raíz del proyecto:

```bash
python3 -m unittest -v integracion_p6.tests.test_api
```

Las **12 pruebas incluidas** utilizan un servidor TCP **simulado** para validar transporte HTTP/TCP, autenticación, integridad lógica del intercambio, errores y límites. No sustituyen las 22 pruebas originales ni prueban el Ed25519 real. Ejecutar después `python3 pruebas.py` y `python3 pruebasextra.py` con el servidor verdadero activo, siguiendo los pasos de su README original.

## 7. Activar ejecución en segundo plano con systemd (después de la prueba manual)

Detén las terminales de `./firmad` y `integracion_p6.api` con `Ctrl+C` para evitar conflictos de puertos. Verifica que `firmad` se encuentre compilado y con las claves existentes. Desde la carpeta del proyecto:

```bash
mkdir -p ~/.config/systemd/user
cp integracion_p6/deploy/p6-firmad.service ~/.config/systemd/user/
cp integracion_p6/deploy/p6-api.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now p6-firmad.service
systemctl --user enable --now p6-api.service
systemctl --user status p6-firmad.service
systemctl --user status p6-api.service
journalctl --user -u p6-api.service -n 30 --no-pager
```

Las plantillas **suponen exactamente** la ruta `~/firma_electronica/firmad_prototipo`; si el proyecto está en otro lugar, ajustar `WorkingDirectory`, `EnvironmentFile` y `ExecStart` **antes** de activarlas.

`systemd --user` mantiene procesos sin una terminal abierta mientras funcione el gestor del usuario. Para iniciarlos sin iniciar sesión puede necesitarse `loginctl enable-linger`; consultar con el docente/administrador antes de habilitarlo. La VM debe permanecer encendida.

## 8. Acceso futuro desde G2 y G10

Actualmente la API escucha solo en `127.0.0.1:8056`. Esto es intencional: no se debe publicar HTTP con tokens en texto plano. Para que dos backends externos consuman P6, primero se necesita **una dirección alcanzable y HTTPS** (por ejemplo, un proxy inverso con TLS, o túneles privados autorizados). La conexión debe hacerse desde el **backend** de cada IHC, no desde JavaScript del navegador con el token visible.

Hasta completar red, HTTPS y el test conjunto, el alcance es **API local preparada**, no integración desplegada.

Consulta `CONTRATO_API.md` para enviar las solicitudes y `CHECKLIST.md` para el seguimiento.
