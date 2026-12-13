#!/usr/bin/env bash
set -euo pipefail

# Rebuild self-contained ui/settings-app.html with @modelcontextprotocol/ext-apps inlined.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TMP_BUILD="$(mktemp -d)"
trap 'rm -rf "${TMP_BUILD}"' EXIT

cd "${TMP_BUILD}"
npm init -y >/dev/null 2>&1
npm install --no-audit --no-fund @modelcontextprotocol/ext-apps esbuild >/dev/null

cp "${SCRIPT_DIR}/src/app.ts" "${TMP_BUILD}/app.ts"

./node_modules/.bin/esbuild "${TMP_BUILD}/app.ts" \
  --bundle \
  --format=esm \
  --minify \
  --target=es2022 \
  --outfile="${TMP_BUILD}/bundle.js"

python3 - "${SCRIPT_DIR}/src/template.html" "${TMP_BUILD}/bundle.js" "${SCRIPT_DIR}/settings-app.html" <<'PY'
import sys
tpl_path, bundle_path, out_path = sys.argv[1:4]
tpl = open(tpl_path, "r", encoding="utf-8").read()
bundle = open(bundle_path, "r", encoding="utf-8").read()
# Prevent accidental </script> termination inside inlined JS
bundle = bundle.replace("</script>", "<\\/script>")
marker = "/* __INLINED_APP_BUNDLE__ */"
assert marker in tpl, "Template marker missing"
out = tpl.replace(marker, bundle, 1)
open(out_path, "w", encoding="utf-8").write(out)
print(f"Built {out_path} ({len(out)} bytes)")
PY
