#!/usr/bin/env bash
set -euo pipefail

OUT_DIR="${1:-/tmp/scrumboard-certs}"
mkdir -p "$OUT_DIR"

MSYS_NO_PATHCONV=1 openssl req -x509 -nodes -newkey rsa:2048 \
  -keyout "$OUT_DIR/key.pem" \
  -out    "$OUT_DIR/cert.pem" \
  -days   365 \
  -subj   "/C=AR/ST=Buenos_Aires/L=Buenos_Aires/O=ScrumBoard-AI/CN=localhost"

echo "Certificates written to: $OUT_DIR"
