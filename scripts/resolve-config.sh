#!/usr/bin/env bash
set -euo pipefail

# Resolve effective Codex CLI configuration for gemini-gpt-flow.
# Priority (highest -> lowest):
#   1. CLI flags (--model / --effort / --max-rounds) - e.g. per-turn user override
#   2. Environment variables:
#        GEMINI_GPT_FLOW_REVIEW_MODEL / GEMINI_GPT_FLOW_EXEC_MODEL / GEMINI_GPT_FLOW_MODEL
#        GEMINI_GPT_FLOW_REVIEW_EFFORT / GEMINI_GPT_FLOW_EXEC_EFFORT / GEMINI_GPT_FLOW_REASONING_EFFORT
#        GEMINI_GPT_FLOW_MAX_REVIEW_ROUNDS
#   3. Repo-level config: <repo>/.gemini-gpt-flow.json
#   4. User-level config: ~/.gemini/config/gemini-gpt-flow.json (preserved across plugin upgrades)
#   5. Built-in defaults: model=gpt-6.2-sol, reasoning_effort=xhigh, max_review_rounds=3
#
# Special values:
#   - model: "auto" or "default" -> omit -m so Codex CLI uses ~/.codex/config.toml default
#   - reasoning_effort: "auto" or "default" -> omit -c model_reasoning_effort=...

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PLUGIN_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
USER_CONFIG="${GEMINI_GPT_FLOW_CONFIG:-${HOME}/.gemini/config/gemini-gpt-flow.json}"

PHASE="review"
REPO_DIR=""
CLI_MODEL=""
CLI_EFFORT=""
CLI_MAX_ROUNDS=""
OUTPUT_FORMAT="json"
DO_INIT=0

usage() {
  cat <<'EOF'
Usage: resolve-config.sh [OPTIONS]

Options:
  --phase <review|exec|diff-review>
                            Stage to resolve (default: review; diff-review omits --color for `codex exec review`)
  --repo <dir>              Target git repository root (checks <repo>/.gemini-gpt-flow.json)
  --model <name|auto>       Per-turn model override (use "auto" for Codex CLI default)
  --effort <level|auto>     Per-turn reasoning effort override (low|medium|high|xhigh|auto)
  --max-rounds <N>          Per-turn max review rounds override
  --format <json|args>      Output format: json (default) or shell-quoted codex CLI flags
  --init                    Create ~/.gemini/config/gemini-gpt-flow.json from template if missing
  --help, -h                Show this help
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --phase)
      PHASE="${2:-}"
      shift 2
      ;;
    --repo)
      REPO_DIR="${2:-}"
      shift 2
      ;;
    --model)
      CLI_MODEL="${2:-}"
      shift 2
      ;;
    --effort)
      CLI_EFFORT="${2:-}"
      shift 2
      ;;
    --max-rounds)
      CLI_MAX_ROUNDS="${2:-}"
      shift 2
      ;;
    --format)
      OUTPUT_FORMAT="${2:-}"
      shift 2
      ;;
    --init)
      DO_INIT=1
      shift
      ;;
    --help|-h)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      exit 1
      ;;
  esac
done

if [ "${DO_INIT}" -eq 1 ]; then
  mkdir -p "$(dirname "${USER_CONFIG}")"
  if [ -f "${USER_CONFIG}" ]; then
    echo "Config already exists (kept unchanged): ${USER_CONFIG}"
  else
    cp "${PLUGIN_ROOT}/config.example.json" "${USER_CONFIG}"
    echo "Created user config: ${USER_CONFIG}"
  fi
  exit 0
fi

python3 - "${PHASE}" "${REPO_DIR}" "${USER_CONFIG}" "${CLI_MODEL}" "${CLI_EFFORT}" "${CLI_MAX_ROUNDS}" "${OUTPUT_FORMAT}" <<'PY'
import json
import os
import shlex
import sys

phase, repo_dir, user_config_path, cli_model, cli_effort, cli_max_rounds, out_format = sys.argv[1:8]

if phase not in ("review", "exec", "diff-review"):
    sys.stderr.write(f"Invalid --phase: {phase} (expected review, exec, or diff-review)\n")
    sys.exit(1)

config_stage = "review" if phase == "diff-review" else phase

if out_format not in ("json", "args"):
    sys.stderr.write(f"Invalid --format: {out_format} (expected json or args)\n")
    sys.exit(1)

def load_json(path):
    if not path or not os.path.isfile(path):
        return None
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError(f"Config must be a JSON object: {path}")
    return data

def pick_from_cfg(cfg, field):
    if not cfg:
        return None
    stage = cfg.get(config_stage)
    if isinstance(stage, dict):
        val = stage.get(field)
        if isinstance(val, str) and val.strip():
            return val.strip()
    val = cfg.get(field)
    if isinstance(val, str) and val.strip():
        return val.strip()
    return None

user_cfg = load_json(user_config_path)
repo_cfg_path = os.path.join(repo_dir, ".gemini-gpt-flow.json") if repo_dir else ""
repo_cfg = load_json(repo_cfg_path)

# Default values
model = "gpt-6.2-sol"
model_source = "default"
effort = "xhigh"
effort_source = "default"
max_rounds = 3
max_rounds_source = "default"
extra_args = []

# Layer 4: user config
if user_cfg:
    v = pick_from_cfg(user_cfg, "model")
    if v:
        model, model_source = v, f"user:{user_config_path}"
    v = pick_from_cfg(user_cfg, "reasoning_effort")
    if v:
        effort, effort_source = v, f"user:{user_config_path}"
    if isinstance(user_cfg.get("max_review_rounds"), int) and user_cfg["max_review_rounds"] > 0:
        max_rounds, max_rounds_source = user_cfg["max_review_rounds"], f"user:{user_config_path}"
    if isinstance(user_cfg.get("extra_args"), list):
        extra_args = [str(x) for x in user_cfg["extra_args"] if str(x).strip()]

# Layer 3: repo config
if repo_cfg:
    v = pick_from_cfg(repo_cfg, "model")
    if v:
        model, model_source = v, f"repo:{repo_cfg_path}"
    v = pick_from_cfg(repo_cfg, "reasoning_effort")
    if v:
        effort, effort_source = v, f"repo:{repo_cfg_path}"
    if isinstance(repo_cfg.get("max_review_rounds"), int) and repo_cfg["max_review_rounds"] > 0:
        max_rounds, max_rounds_source = repo_cfg["max_review_rounds"], f"repo:{repo_cfg_path}"
    if isinstance(repo_cfg.get("extra_args"), list):
        extra_args = [str(x) for x in repo_cfg["extra_args"] if str(x).strip()]

# Layer 2: environment variables
env_phase_model_key = f"GEMINI_GPT_FLOW_{config_stage.upper()}_MODEL"
env_phase_effort_key = f"GEMINI_GPT_FLOW_{config_stage.upper()}_EFFORT"
for env_key in ("GEMINI_GPT_FLOW_MODEL", env_phase_model_key):
    val = os.environ.get(env_key, "").strip()
    if val:
        model, model_source = val, f"env:{env_key}"

for env_key in ("GEMINI_GPT_FLOW_REASONING_EFFORT", env_phase_effort_key):
    val = os.environ.get(env_key, "").strip()
    if val:
        effort, effort_source = val, f"env:{env_key}"

env_rounds = os.environ.get("GEMINI_GPT_FLOW_MAX_REVIEW_ROUNDS", "").strip()
if env_rounds.isdigit() and int(env_rounds) > 0:
    max_rounds, max_rounds_source = int(env_rounds), "env:GEMINI_GPT_FLOW_MAX_REVIEW_ROUNDS"

# Layer 1: CLI flags (per-turn user override)
if cli_model.strip():
    model, model_source = cli_model.strip(), "cli:--model"
if cli_effort.strip():
    effort, effort_source = cli_effort.strip(), "cli:--effort"
if cli_max_rounds.strip().isdigit() and int(cli_max_rounds.strip()) > 0:
    max_rounds, max_rounds_source = int(cli_max_rounds.strip()), "cli:--max-rounds"

# Normalize "auto" / "default"
is_auto_model = model.lower() in ("auto", "default")
is_auto_effort = effort.lower() in ("auto", "default")

# Build codex CLI flags
flags = []
if not is_auto_model:
    flags.extend(["-m", model])
if not is_auto_effort:
    flags.extend(["-c", f'model_reasoning_effort="{effort}"'])
flags.append("--ephemeral")
if phase != "diff-review":
    flags.extend(["--color", "never"])
flags.extend(extra_args)

if out_format == "args":
    print(" ".join(shlex.quote(x) for x in flags))
else:
    result = {
        "phase": phase,
        "model": "auto (Codex CLI default)" if is_auto_model else model,
        "model_source": model_source,
        "reasoning_effort": "auto (Codex CLI default)" if is_auto_effort else effort,
        "reasoning_effort_source": effort_source,
        "max_review_rounds": max_rounds,
        "max_review_rounds_source": max_rounds_source,
        "extra_args": extra_args,
        "codex_flags": flags,
        "codex_flags_shell": " ".join(shlex.quote(x) for x in flags),
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
PY
