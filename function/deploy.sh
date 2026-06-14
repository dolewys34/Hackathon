#!/usr/bin/env bash
# Empaqueta engine/report/data dentro de function/ y publica a la Azure Function.
# Prerrequisito: az login (<your-subscription>) + func core tools (~/.npm-global/bin/func).
set -e
cd "$(dirname "$0")"
echo "Empaquetando engine + report + data…"
rm -rf engine report data
cp -r ../engine ../report ../data .
rm -rf engine/__pycache__ report/__pycache__ data/__pycache__ 2>/dev/null || true
rm -f report/out/*.html 2>/dev/null || true
export PATH="$HOME/.npm-global/bin:$PATH"
echo "Publicando a <your-function-app> (build remoto)…"
func azure functionapp publish <your-function-app> --python --build remote
