#!/usr/bin/env bash
# SOLO laboratorio: provoca caída del demonio P6 y mide su recuperación.
set -euo pipefail
[[ $EUID -eq 0 && ${1:-} == --confirmar ]] || { echo 'Uso: sudo bash scripts/recuperacion.sh --confirmar'; exit 1; }
u=p6-firmad.service
systemctl is-active --quiet "$u"
antes=$(systemctl show "$u" -p MainPID --value)
[[ $antes =~ ^[1-9][0-9]*$ ]] || exit 1
inicio=$(date +%s%3N)
systemctl kill --kill-who=main --signal=SIGKILL "$u"
for i in {1..100}; do
    despues=$(systemctl show "$u" -p MainPID --value)
    if [[ $despues =~ ^[1-9][0-9]*$ && $despues != "$antes" ]] && systemctl is-active --quiet "$u" && python3 -c 'import socket; socket.create_connection(("127.0.0.1",5050),timeout=0.3).close()' 2>/dev/null; then
        echo "PID anterior: $antes | PID nuevo: $despues | recuperación TCP: $(( $(date +%s%3N) - inicio )) ms"
        systemctl show "$u" -p NRestarts -p ActiveState
        exit 0
    fi
    sleep 0.2
done
echo 'No se recuperó dentro del intervalo de observación'; exit 1
