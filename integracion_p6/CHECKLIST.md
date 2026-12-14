# P6 — Checklist de avance para integración

## Realizado en este paquete

- [x] Revisión de `src/firmad.c`, `cliente.py`, `pruebas.py`, `pruebasextra.py` del repositorio.
- [x] API HTTP separada, con POST SIGN/VERIFY y GET health.
- [x] Tokens distintos para G2 y G10, sin claves secretas precargadas en el código.
- [x] Validación de tamaño, Base64, firma, JSON y cabeceras.
- [x] Cliente de demostración HTTP y 12 pruebas de pasarela con núcleo TCP simulado.
- [x] Plantillas systemd y contrato de API candidato.
- [x] Mantener intactos archivos existentes y no modificar la API documental de P2.

## Lista inicial de instalacion e integracion (historica)

Esta lista conserva los pasos planteados inicialmente.
Algunas actividades ya fueron verificadas parcialmente.
Consultar la seccion de estado verificado al final
del documento para conocer la situacion actual.


- [x] Copiar `integracion_p6` a la carpeta real del proyecto en VirtualBox.
- [ ] Verificar que `make`, `./firmad` y las claves locales funcionen.
- [ ] Generar `.env.p6` con permisos 600; activar API HTTP local.
- [ ] Ejecutar firma + verificación + documento alterado con **firmad real**.
- [ ] Repetir prueba como G2 y como G10 con tokens diferentes.
- [ ] Ejecutar pruebas previas de `pruebas.py` y `pruebasextra.py` sobre la versión local.
- [ ] Realizar pruebas con PDF, DOCX y XLSX reales de tamaños dentro del límite.
- [ ] Instalar unidades systemd, comprobar arranque tras reiniciar la VM y logs.
- [ ] Definir con G2 y G10 si sus backends pueden realizar solicitudes HTTP protegidas.
- [ ] Configurar exposición segura HTTPS o red privada; no publicar 8056 directamente.
- [ ] Comprobar integración extremo a extremo con contratos y actas de prueba.
- [x] Ampliados los límites a 10 MiB por documento y 15 MiB por solicitud/línea JSON; realizadas pruebas de límites, firma y verificación.

**Criterio de proyecto terminado:** G2 y G10 pueden firmar/verificar documentos de prueba desde sus propias aplicaciones y recibir una respuesta fiable de P6, con autorización y comunicación protegida. No se requiere que P6 almacene documentos ni integre RAG.


## Estado verificado en Ubuntu - 10/12/2026

### Componentes comprobados

- [x] Servidor TCP `firmad` escuchando en 127.0.0.1:5050.
- [x] API HTTP Python escuchando en 127.0.0.1:8056.
- [x] Servicios `p6-firmad.service` y `p6-api.service` activos mediante systemd --user.
- [x] Servicio cloudflared activo.
- [x] Variable P6_REQUIRE_EDGE_PAIR=1 presente en el proceso de la API.
- [x] Codigo de autenticacion por parejas G2/G10 revisado.
- [x] Pruebas automatizadas de API y aislamiento: 20/20.
- [x] Repositorio GitHub vinculado a origin/main.

### Resultados registrados en el reporte

- Pruebas HTTPS de autenticacion: 7/7.
- Pruebas HTTPS con PDF, DOCX y XLSX: 9/9.
- Limite por documento: 10 MB.
- Limite por solicitud HTTP JSON: 15 MB.

### Verificaciones pendientes

- [ ] Confirmar el arranque automatico despues de reiniciar Ubuntu.
- [ ] Verificar los permisos de los archivos de credenciales.
- [ ] Confirmar la ruta HTTPS publica actualmente utilizada.
- [ ] Rotar las credenciales expuestas anteriormente.
- [ ] Validar la integracion con los backends reales de G2 y G10.
- [ ] Revisar y publicar los cambios finales de GitHub.

Los resultados documentados no sustituyen las pruebas
de integracion extremo a extremo con aplicaciones reales.


## Validaciones finales HTTPS - 10/12/2026

- [x] Rotar las cuatro credenciales de G2 y G10.
- [x] Comprobar el rechazo de credenciales antiguas.
- [x] Eliminar el respaldo temporal de credenciales antiguas.
- [x] Verificar autenticacion HTTPS con ngrok: 3/3.
- [x] Verificar firma e integridad TXT: 6/6.
- [x] Verificar PDF, DOCX y XLSX por HTTPS: 18/18.
- [ ] Comprobar integracion desde el backend real de G2.
- [ ] Comprobar integracion desde el backend real de G10.
- [ ] Registrar las actas de integracion de ambos grupos.
