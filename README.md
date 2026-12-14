# P6 | Servicio de Firma Electrónica Interna

Proyecto académico de Sistemas Operativos – EPIIS, UNAMBA. Base del equipo: [repositorio original](https://github.com/Guille0208/servicio-firma-electronica-interna), commit del ZIP `c39ee2f014c8f77a57b10650f8165a3d6a078e12`. Paquete reorganizado para la entrega del 13/12/2026. **Versión candidata: integración real y evidencias de Ubuntu pendientes.** No se incluye interfaz propia: G2 y G10 aportan la interfaz IHC.

## Arquitectura
G2 Contratos (:3002) y G10 Conciliación (:3010) → backend Astro → HTTPS (proxy autorizado, pendiente) → API P6 `127.0.0.1:8056` (Python, JSON) → `firmad` C `127.0.0.1:5050` (TCP/JSON) → Ed25519/OpenSSL. P6 no almacena documentos; cada IHC conserva bytes y firma separada. La clave de laboratorio no acredita identidad personal ni constituye firma certificada.

## Organización
- `src/firmad.c`: núcleo. `integracion_p6/`: pasarela, cliente de demostración, contrato y tests originales.
- `systemd/`: nuevas unidades de sistema, usuarios separados, reinicio automático y límites cgroups.
- `scripts/`: instalación, reglas UFW opcionales, medición y recuperación, prueba independiente OpenSSL.
- `docs/`: informe PDF y editable, registros de pruebas. `slides/`: presentación ejecutiva.
- `deploy/`, `api_documentos.py`, `P2_INTEGRACION.md`: módulo documental histórico P2, independiente; no se instala con P6. `README_ORIGINAL.md` y `integracion_p6/deploy/` preservan la configuración anterior de usuario; **no mezclar con las unidades nuevas**.

## Despliegue Ubuntu Server (VM de laboratorio nueva)
Se requieren permisos sudo, Internet para apt, systemd y puertos locales 5050/8056 libres. Si ya existen servicios de usuario P6, detenerlos con `systemctl --user stop p6-api p6-firmad` desde su cuenta antes de instalar. La instalación crea un nuevo par de laboratorio en `/opt/p6-firma/keys`; si se necesita conservar firmas anteriores, el administrador debe migrar el par original de forma segura **antes** de iniciar, nunca publicarlo. No ejecutar en servidor de producción sin autorización.

```bash
sudo bash scripts/setup.sh
sudo systemctl status p6-firmad p6-api --no-pager
sudo ss -ltnp | grep -E ':5050|:8056'
sudo systemctl show p6-firmad -p MainPID -p MemoryCurrent -p CPUUsageNSec -p MemoryMax -p CPUQuotaPerSecUSec
sudo systemctl show p6-api -p MainPID -p MemoryCurrent -p CPUUsageNSec -p MemoryMax -p CPUQuotaPerSecUSec
sudo stat -c '%a %U %n' /opt/p6-firma/keys/private.pem /etc/p6-firma/api.env
```

La API usa tokens diferentes por grupo; modo local `P6_REQUIRE_EDGE_PAIR=0`, sin exponer HTTP a Internet. El usuario p6api no puede leer la clave privada de p6firmad. `CPUQuota=100%` equivale a un núcleo lógico por unidad; 256 MiB y 512 MiB son límites configurados, no consumo medido. `Restart=always` con espera 2 s es política, no tiempo observado. El núcleo acepta un cliente a la vez; no se garantiza escalabilidad ni menor latencia.

## Pruebas locales y evidencia
```bash
python3 -m unittest -v integracion_p6.tests.test_api integracion_p6.tests.test_aislamiento
python3 scripts/prueba_criptografica.py
sudo python3 scripts/medir_p6.py --n 10
sudo bash scripts/recuperacion.sh --confirmar
sudo journalctl -u p6-firmad -u p6-api -n 40 --no-pager
```
El script de medición usa solicitudes reales HTTP con documentos sintéticos, ambos tokens, firma/validación/alteración y rechazo 401; guarda `resultados_p6.json` con medianas y máximos, memoria y CPU acumulada antes/después. **No equivale a medir IHC real.** La recuperación mata únicamente el proceso principal P6 del laboratorio y espera un PID distinto y puerto accesible; después repetir la medición. No publicar credenciales ni capturas que las muestren. Capturar estado, recursos, resultado de medición, recuperación y flujo real IHC.

## Integración IHC
Los puertos :3002 y :3010 corresponden a las aplicaciones, no a P6. `GET /api/v1/health`, `POST /api/v1/sign`, `POST /api/v1/verify`. JSON: `request_id`, `data_b64`; verify añade `signature_b64`. Firma retorna `status`, `alg`, `key_id`, `signature_b64`; verificar retorna `valid`. Máximo 10 MiB por documento, 15 MiB JSON. Bearer exclusivo por grupo; el backend debe asociar los mismos bytes a su firma. Consultar `integracion_p6/CONTRATO_API.md` y la guía de conexión. En modo estricto el API original requiere además `X-P6-Edge-Key` correspondiente. El nuevo despliegue local no configura ese modo ni TLS: coordinar con administrador una pasarela HTTPS, adaptar configuración de claves externas y probar desde los backends antes de exponer. **No publicar 5050/8056 ni enviar tokens al navegador.** Reglas UFW opcionales `sudo bash scripts/firewall.sh` (no activa UFW ni modifica SSH). No se afirma que UFW/TLS estén activos.

## Estado y entrega
20 pruebas automáticas de API/aislamiento pasaron en el entorno de preparación (TCP simulado). La prueba OpenSSL CLI independiente usa claves desechables y verifica integridad; no valida el demonio. La compilación del C aquí quedó bloqueada por ausencia de `libjansson-dev`; instalar con setup en Ubuntu. El equipo reportó pruebas HTTPS el 10/12; no se reprodujeron en este entorno. Falta: completar integrantes/docente/URL nueva, ejecutar setup y pruebas reales, confirmar arranque tras reinicio, obtener evidencia de IHC G2/G10 y medir antes/después real. No declarar resultados no medidos. Coordinar repositorio oficial con el equipo y congelar el commit acordado. Mantener atribución al código original; no publicar claves, tokens, archivos reales o resultados sensibles.
