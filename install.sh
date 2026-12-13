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
      mkdir -p "${TARGET_DIR}"
      cp "${SCRIPT_DIR}/plugin.json" "${TARGET_DIR}/"
      [ -f "${SCRIPT_DIR}/README.md" ] && cp "${SCRIPT_DIR}/README.md" "${TARGET_DIR}/"
      [ -f "${SCRIPT_DIR}/config.example.json" ] && cp "${SCRIPT_DIR}/config.example.json" "${TARGET_DIR}/"
      cp -R "${SCRIPT_DIR}/rules" "${TARGET_DIR}/"
      cp -R "${SCRIPT_DIR}/skills" "${TARGET_DIR}/"
      [ -d "${SCRIPT_DIR}/scripts" ] && cp -R "${SCRIPT_DIR}/scripts" "${TARGET_DIR}/"
      [ -d "${SCRIPT_DIR}/assets" ] && cp -R "${SCRIPT_DIR}/assets" "${TARGET_DIR}/"
      [ -f "${TARGET_DIR}/scripts/resolve-config.sh" ] && chmod +x "${TARGET_DIR}/scripts/resolve-config.sh"
      echo "✓ Installed ${PLUGIN_NAME} to ${TARGET_DIR}"
    fi
  fi
else
  if [ "${MODE}" = "link" ]; then
    ln -s "${SCRIPT_DIR}" "${TARGET_DIR}"
    echo "✓ Symlinked ${PLUGIN_NAME} -> ${TARGET_DIR}"
  else
    mkdir -p "${TARGET_DIR}"
    cp "${SCRIPT_DIR}/plugin.json" "${TARGET_DIR}/"
    [ -f "${SCRIPT_DIR}/README.md" ] && cp "${SCRIPT_DIR}/README.md" "${TARGET_DIR}/"
    [ -f "${SCRIPT_DIR}/config.example.json" ] && cp "${SCRIPT_DIR}/config.example.json" "${TARGET_DIR}/"
    cp -R "${SCRIPT_DIR}/rules" "${TARGET_DIR}/"
    cp -R "${SCRIPT_DIR}/skills" "${TARGET_DIR}/"
    [ -d "${SCRIPT_DIR}/scripts" ] && cp -R "${SCRIPT_DIR}/scripts" "${TARGET_DIR}/"
    [ -d "${SCRIPT_DIR}/assets" ] && cp -R "${SCRIPT_DIR}/assets" "${TARGET_DIR}/"
    [ -f "${TARGET_DIR}/scripts/resolve-config.sh" ] && chmod +x "${TARGET_DIR}/scripts/resolve-config.sh"
    echo "✓ Installed ${PLUGIN_NAME} to ${TARGET_DIR}"
  fi
fi

if [ "${INIT_CONFIG}" -eq 1 ] && [ -x "${TARGET_DIR}/scripts/resolve-config.sh" ]; then
  "${TARGET_DIR}/scripts/resolve-config.sh" --init
fi

echo ""
echo "Done! Start a new turn in Antigravity and mention @gemini-gpt-flow to use it."
if [ ! -f "${USER_CONFIG}" ]; then
  echo "Tip: Customize GPT model & reasoning effort anytime by running:"
  echo "  ${TARGET_DIR}/scripts/resolve-config.sh --init"
  echo "  # then edit ${USER_CONFIG}"
fi
