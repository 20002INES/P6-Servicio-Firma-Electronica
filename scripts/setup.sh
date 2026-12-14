#!/usr/bin/env bash
# Instalación local en Ubuntu Server; no expone puertos ni imprime secretos.
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo 'Ejecuta sudo bash scripts/setup.sh'; exit 1; }
[[ -d /run/systemd/system ]] || { echo 'Se requiere Ubuntu con systemd activo'; exit 1; }
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
apt-get update
apt-get install -y build-essential pkg-config libssl-dev libjansson-dev openssl python3 curl ufw
make
for cuenta in p6firmad p6api; do
    id "$cuenta" >/dev/null 2>&1 || useradd --system --user-group --no-create-home --shell /usr/sbin/nologin "$cuenta"
done
install -d -m 0755 /opt/p6-firma /opt/p6-firma/integracion_p6
install -m 0755 firmad /opt/p6-firma/firmad
install -m 0644 integracion_p6/{__init__,api,cliente_web}.py /opt/p6-firma/integracion_p6/
install -d -o p6firmad -g p6firmad -m 0700 /opt/p6-firma/keys
umask 077
priv=/opt/p6-firma/keys/private.pem
pub=/opt/p6-firma/keys/public.pem
if [[ ! -e $priv && ! -e $pub ]]; then
    openssl genpkey -algorithm Ed25519 -out "$priv"
    openssl pkey -in "$priv" -pubout -out "$pub"
elif [[ ! -f $priv || ! -f $pub ]]; then
    echo 'Par incompleto: recupera las claves existentes; no se regeneran.' >&2; exit 1
fi
chown p6firmad:p6firmad "$priv" "$pub"
chmod 600 "$priv"; chmod 644 "$pub"
install -d -m 0700 /etc/p6-firma
python3 - <<'PY'
from pathlib import Path
import secrets
p=Path('/etc/p6-firma/api.env')
try:
    with p.open('x', encoding='ascii') as f:
        for grupo in ('G2','G10'):
            f.write(f'P6_{grupo}_TOKEN={secrets.token_urlsafe(48)}\n')
        f.write('P6_HTTP_HOST=127.0.0.1\nP6_HTTP_PORT=8056\nP6_TCP_HOST=127.0.0.1\nP6_TCP_PORT=5050\nP6_REQUIRE_EDGE_PAIR=0\n')
except FileExistsError:
    print('Configuración existente conservada.')
p.chmod(0o600)
PY
install -m 0644 systemd/p6-{firmad,api}.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable p6-firmad.service p6-api.service
systemctl restart p6-firmad.service p6-api.service
systemctl is-active p6-firmad.service p6-api.service
printf '\nInstalación local completada. Ejecuta sudo python3 scripts/medir_p6.py.\n'
