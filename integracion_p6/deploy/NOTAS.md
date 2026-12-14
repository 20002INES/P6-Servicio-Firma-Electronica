# Notas de servicio systemd

- Plantillas para el usuario `guille`, si la carpeta está en `~/firma_electronica/firmad_prototipo`.
- Los archivos usan unidades **de usuario**, no unidades del sistema: `systemctl --user`.
- `p6-firmad.service` ejecuta el programa original C; `p6-api.service` depende de él.
- `p6-api.service` lee `integracion_p6/.env.p6` sin escribir tokens en el repositorio.
- No ejecutar manualmente `./firmad` o `python3 -m integracion_p6.api` simultáneamente con estos servicios.
- Primero validar todo manualmente; después habilitar arranque automático. Ver `README_P6.md`.
- Cerrar una terminal no detiene un servicio systemd de usuario. Pero si la VM se apaga, ambos servicios quedan fuera de línea.
