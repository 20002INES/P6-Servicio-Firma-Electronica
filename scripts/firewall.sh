#!/usr/bin/env bash
# Regla defensiva opcional. No activa UFW ni toca SSH.
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo 'Requiere sudo'; exit 1; }
ufw deny in 5050/tcp
ufw deny in 8056/tcp
ufw status verbose
# Si hay proxy HTTPS autorizado, el administrador configura 443 y conserva SSH.
