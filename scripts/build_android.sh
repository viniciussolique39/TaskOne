#!/usr/bin/env bash
# Compila o APK do TaskOne com o Flet (requer Flutter SDK e Android SDK).
#
# Assinatura: defina as variáveis abaixo (nunca versione a keystore):
#   FLET_ANDROID_SIGNING_KEY_STORE, FLET_ANDROID_SIGNING_KEY_STORE_PASSWORD,
#   FLET_ANDROID_SIGNING_KEY_ALIAS, FLET_ANDROID_SIGNING_KEY_PASSWORD
# A mesma chave deve ser usada em todas as versões para permitir atualização
# do APK sem desinstalação.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
STAGE="$ROOT/build/android-src"
rm -rf "$STAGE"
mkdir -p "$STAGE"

# O aplicativo importa o pacote compartilhado; ambos vão para o pacote final.
cp -r "$ROOT/mobile" "$STAGE/mobile"
cp -r "$ROOT/shared" "$STAGE/shared"
cp -r "$ROOT/mobile/assets" "$STAGE/assets"
cp "$ROOT/mobile/pyproject.toml" "$STAGE/pyproject.toml"
cat > "$STAGE/main.py" <<'PY'
import flet as ft

from mobile.app import main

ft.run(main, assets_dir="assets")
PY
find "$STAGE" -name "__pycache__" -type d -prune -exec rm -rf {} +

cd "$STAGE"
flet build apk --yes --verbose "$@"
mkdir -p "$ROOT/dist"
cp build/apk/*.apk "$ROOT/dist/"
echo "APK gerado em $ROOT/dist"
