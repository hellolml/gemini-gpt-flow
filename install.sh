#!/usr/bin/env bash
set -euo pipefail

PLUGIN_NAME="gemini-gpt-flow"
PLUGINS_DIR="${HOME}/.gemini/config/plugins"
TARGET_DIR="${PLUGINS_DIR}/${PLUGIN_NAME}"
USER_CONFIG="${HOME}/.gemini/config/gemini-gpt-flow.json"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

MODE="copy"
INIT_CONFIG=0
for arg in "$@"; do
  case "$arg" in
    --link|-l)
      MODE="link"
      ;;
    --copy|-c)
      MODE="copy"
      ;;
    --init-config)
      INIT_CONFIG=1
      ;;
    --help|-h)
      cat <<'EOF'
Usage: ./install.sh [--copy | --link] [--init-config]

Options:
  --copy, -c     Copy plugin files to ~/.gemini/config/plugins/gemini-gpt-flow (default, ideal for Release tarball/zip)
  --link, -l     Symlink this repository to ~/.gemini/config/plugins/gemini-gpt-flow (ideal for git clone & development)
  --init-config  Also initialize ~/.gemini/config/gemini-gpt-flow.json if it does not exist (never overwrites existing config)
EOF
      exit 0
      ;;
    *)
      echo "Unknown option: $arg" >&2
      exit 1
      ;;
  esac
done

mkdir -p "${PLUGINS_DIR}"

install_copy() {
  mkdir -p "${TARGET_DIR}"
  cp "${SCRIPT_DIR}/plugin.json" "${TARGET_DIR}/"
  [ -f "${SCRIPT_DIR}/mcp_config.json" ] && cp "${SCRIPT_DIR}/mcp_config.json" "${TARGET_DIR}/"
  [ -f "${SCRIPT_DIR}/README.md" ] && cp "${SCRIPT_DIR}/README.md" "${TARGET_DIR}/"
  [ -f "${SCRIPT_DIR}/config.example.json" ] && cp "${SCRIPT_DIR}/config.example.json" "${TARGET_DIR}/"
  cp -R "${SCRIPT_DIR}/rules" "${TARGET_DIR}/"
  cp -R "${SCRIPT_DIR}/skills" "${TARGET_DIR}/"
  [ -d "${SCRIPT_DIR}/scripts" ] && cp -R "${SCRIPT_DIR}/scripts" "${TARGET_DIR}/"
  [ -d "${SCRIPT_DIR}/mcp" ] && cp -R "${SCRIPT_DIR}/mcp" "${TARGET_DIR}/"
  if [ -d "${SCRIPT_DIR}/ui" ]; then
    mkdir -p "${TARGET_DIR}/ui"
    [ -f "${SCRIPT_DIR}/ui/settings-app.html" ] && cp "${SCRIPT_DIR}/ui/settings-app.html" "${TARGET_DIR}/ui/"
  fi
  [ -d "${SCRIPT_DIR}/assets" ] && cp -R "${SCRIPT_DIR}/assets" "${TARGET_DIR}/"
  if [ -d "${TARGET_DIR}/scripts" ]; then
    find "${TARGET_DIR}/scripts" -type f \( -name '*.sh' -o -name '*.py' \) -exec chmod +x {} +
  fi
  [ -f "${TARGET_DIR}/mcp/server.py" ] && chmod +x "${TARGET_DIR}/mcp/server.py"
  find "${TARGET_DIR}" -name '__pycache__' -type d -prune -exec rm -rf {} + 2>/dev/null || true
  echo "✓ Installed ${PLUGIN_NAME} to ${TARGET_DIR}"
}

if [ -L "${TARGET_DIR}" ] || [ -e "${TARGET_DIR}" ]; then
  if [ "${MODE}" = "link" ] && [ -L "${TARGET_DIR}" ] && [ "$(readlink "${TARGET_DIR}")" = "${SCRIPT_DIR}" ]; then
    echo "✓ ${PLUGIN_NAME} is already linked to ${SCRIPT_DIR}"
  else
    echo "Updating existing installation at ${TARGET_DIR} ..."
    rm -rf "${TARGET_DIR}"
    if [ "${MODE}" = "link" ]; then
      ln -s "${SCRIPT_DIR}" "${TARGET_DIR}"
      echo "✓ Symlinked ${PLUGIN_NAME} -> ${TARGET_DIR}"
    else
      install_copy
    fi
  fi
else
  if [ "${MODE}" = "link" ]; then
    ln -s "${SCRIPT_DIR}" "${TARGET_DIR}"
    echo "✓ Symlinked ${PLUGIN_NAME} -> ${TARGET_DIR}"
  else
    install_copy
  fi
fi

if [ "${INIT_CONFIG}" -eq 1 ] && [ -x "${TARGET_DIR}/scripts/resolve-config.sh" ]; then
  "${TARGET_DIR}/scripts/resolve-config.sh" --init
fi

echo ""
echo "Done! Start a new turn in Antigravity:"
echo "  - '@gemini-gpt-flow 帮我重构 xxx'   -> full loop workflow"
echo "  - '让 Codex 帮我审一下当前改动'       -> direct mode (review / plan+exec / exec / rescue)"
echo "  - Open 'Gemini × GPT Flow' console from the sidebar / '+' pane menu"
echo "  - Run doctor: ${TARGET_DIR}/scripts/doctor.py"
if [ ! -f "${USER_CONFIG}" ]; then
  echo "  - Or run: ${TARGET_DIR}/scripts/resolve-config.sh --init"
fi
