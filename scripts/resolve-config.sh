#!/usr/bin/env bash
set -euo pipefail

# Resolve effective Codex CLI configuration (Schema v2, backward-compatible with v1)
# Priority (highest -> lowest):
#   1. CLI flags (--model / --effort / --max-rounds / --persistent / --ephemeral / --lenses)
#   2. Environment variables:
#        GEMINI_GPT_FLOW_REVIEW_MODEL / GEMINI_GPT_FLOW_EXEC_MODEL / GEMINI_GPT_FLOW_MODEL
#        GEMINI_GPT_FLOW_REVIEW_EFFORT / GEMINI_GPT_FLOW_EXEC_EFFORT / GEMINI_GPT_FLOW_REASONING_EFFORT
#        GEMINI_GPT_FLOW_MAX_REVIEW_ROUNDS / GEMINI_GPT_FLOW_PERSISTENT / GEMINI_GPT_FLOW_ISOLATION_MODE
#   3. Repo-level config: <repo>/.gemini-gpt-flow.json
#   4. User-level config: ~/.gemini/config/gemini-gpt-flow.json
#   5. Built-in defaults

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PLUGIN_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
USER_CONFIG="${GEMINI_GPT_FLOW_CONFIG:-${HOME}/.gemini/config/gemini-gpt-flow.json}"

PHASE="review"
REPO_DIR=""
CLI_MODEL=""
CLI_EFFORT=""
CLI_MAX_ROUNDS=""
CLI_PERSISTENT=""
CLI_LENSES=""
OUTPUT_FORMAT="json"
DO_INIT=0

usage() {
  cat <<'EOF'
Usage: resolve-config.sh [OPTIONS]

Options:
  --phase <review|exec|diff-review>
                            Stage to resolve (default: review; diff-review omits --color)
  --repo <dir>              Target git repository root (checks <repo>/.gemini-gpt-flow.json)
  --model <name|auto>       Per-turn model override (use "auto" for Codex CLI default)
  --effort <level|auto>     Per-turn reasoning effort override (low|medium|high|xhigh|auto)
  --max-rounds <N>          Per-turn max review rounds override
  --persistent              Force persistent session (omit --ephemeral for resume/transfer)
  --ephemeral               Force ephemeral session (include --ephemeral)
  --lenses <a,b,c>          Comma-separated review lens overrides (security,concurrency,db_migration,api_compat,performance)
  --format <json|args|prompt-lenses>
                            Output format: json (default), shell-quoted codex flags, or review lens prompt block
  --init                    Create ~/.gemini/config/gemini-gpt-flow.json from template if missing
  --help, -h                Show this help
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --phase) PHASE="${2:-}"; shift 2 ;;
    --repo) REPO_DIR="${2:-}"; shift 2 ;;
    --model) CLI_MODEL="${2:-}"; shift 2 ;;
    --effort) CLI_EFFORT="${2:-}"; shift 2 ;;
    --max-rounds) CLI_MAX_ROUNDS="${2:-}"; shift 2 ;;
    --persistent) CLI_PERSISTENT="true"; shift ;;
    --ephemeral) CLI_PERSISTENT="false"; shift ;;
    --lenses) CLI_LENSES="${2:-}"; shift 2 ;;
    --format) OUTPUT_FORMAT="${2:-}"; shift 2 ;;
    --init) DO_INIT=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; exit 1 ;;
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

python3 - "${PHASE}" "${REPO_DIR}" "${USER_CONFIG}" "${CLI_MODEL}" "${CLI_EFFORT}" "${CLI_MAX_ROUNDS}" "${CLI_PERSISTENT}" "${CLI_LENSES}" "${OUTPUT_FORMAT}" <<'PY'
import json
import os
import shlex
import sys

(
    phase,
    repo_dir,
    user_config_path,
    cli_model,
    cli_effort,
    cli_max_rounds,
    cli_persistent,
    cli_lenses,
    out_format,
) = sys.argv[1:10]

if phase not in ("review", "exec", "diff-review"):
    sys.stderr.write(f"Invalid --phase: {phase} (expected review, exec, or diff-review)\n")
    sys.exit(1)

if out_format not in ("json", "args", "prompt-lenses"):
    sys.stderr.write(f"Invalid --format: {out_format} (expected json, args, or prompt-lenses)\n")
    sys.exit(1)

config_stage = "review" if phase == "diff-review" else phase

LENS_DEFINITIONS = {
    "security": (
        "安全与鉴权（Security）",
        "重点排查越权/鉴权绕过、注入风险、敏感信息或密钥泄露、输入边界未校验、危险默认权限与 SSRF/路径穿越。",
    ),
    "concurrency": (
        "并发与幂等（Concurrency & Idempotency）",
        "重点排查竞态条件、锁粒度与死锁、重试幂等性、事务边界与部分失败一致性、并发写覆盖。",
    ),
    "db_migration": (
        "数据库迁移与回滚（DB Migration）",
        "重点排查锁表/长事务风险、大表 DDL 兼容性、灰度/双写期新旧版本兼容、索引影响与可回滚性。",
    ),
    "api_compat": (
        "API 与契约兼容（API Compatibility）",
        "重点排查破坏性字段删改、序列化默认值变化、错误码与状态语义漂移、老客户端向后兼容。",
    ),
    "performance": (
        "性能与资源管理（Performance）",
        "重点排查 N+1 查询、内存/连接/文件句柄泄漏、热路径复杂度退化、无界集合或缓存膨胀。",
    ),
}

def load_json(path):
    if not path or not os.path.isfile(path):
        return None
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError(f"Config must be a JSON object: {path}")
    return data

def pick_stage_str(cfg, field):
    if not cfg:
        return None
    stage = cfg.get(config_stage)
    if isinstance(stage, dict):
        v = stage.get(field)
        if isinstance(v, str) and v.strip():
            return v.strip()
    v = cfg.get(field)
    if isinstance(v, str) and v.strip():
        return v.strip()
    return None

user_cfg = load_json(user_config_path)
repo_cfg_path = os.path.join(repo_dir, ".gemini-gpt-flow.json") if repo_dir else ""
repo_cfg = load_json(repo_cfg_path)

# Defaults (Schema v2)
model, model_source = "gpt-6.2-sol", "default"
effort, effort_source = "xhigh", "default"
max_rounds, max_rounds_source = 3, "default"
extra_args = []
review_lenses = []
custom_review_rules = []
auto_snapshot = True
isolation_mode = "in_place"
persistent = False
persistent_source = "default"
routing = {"enabled": False, "frontend_owner": "gemini", "backend_owner": "codex"}
history = {"enabled": True, "max_entries": 50}

def apply_layer(cfg, label):
    global model, model_source, effort, effort_source, max_rounds, max_rounds_source
    global extra_args, review_lenses, custom_review_rules
    global auto_snapshot, isolation_mode, persistent, persistent_source, routing, history
    if not cfg:
        return
    v = pick_stage_str(cfg, "model")
    if v:
        model, model_source = v, label
    v = pick_stage_str(cfg, "reasoning_effort")
    if v:
        effort, effort_source = v, label
    if isinstance(cfg.get("max_review_rounds"), int) and not isinstance(cfg.get("max_review_rounds"), bool) and cfg["max_review_rounds"] > 0:
        max_rounds, max_rounds_source = cfg["max_review_rounds"], label
    if isinstance(cfg.get("extra_args"), list):
        extra_args = [str(x).strip() for x in cfg["extra_args"] if str(x).strip()]
    if isinstance(cfg.get("review_lenses"), list):
        review_lenses = [str(x).strip() for x in cfg["review_lenses"] if str(x).strip() in LENS_DEFINITIONS]
    if isinstance(cfg.get("custom_review_rules"), list):
        custom_review_rules = [str(x).strip() for x in cfg["custom_review_rules"] if str(x).strip()]
    if isinstance(cfg.get("safety"), dict):
        s = cfg["safety"]
        if isinstance(s.get("auto_snapshot"), bool):
            auto_snapshot = s["auto_snapshot"]
        if s.get("isolation_mode") in ("in_place", "worktree"):
            isolation_mode = s["isolation_mode"]
    if isinstance(cfg.get("session"), dict):
        if isinstance(cfg["session"].get("persistent"), bool):
            persistent, persistent_source = cfg["session"]["persistent"], label
    if isinstance(cfg.get("routing"), dict):
        r = cfg["routing"]
        if isinstance(r.get("enabled"), bool):
            routing["enabled"] = r["enabled"]
        if r.get("frontend_owner") in ("gemini", "codex"):
            routing["frontend_owner"] = r["frontend_owner"]
        if r.get("backend_owner") in ("gemini", "codex"):
            routing["backend_owner"] = r["backend_owner"]
    if isinstance(cfg.get("history"), dict):
        h = cfg["history"]
        if isinstance(h.get("enabled"), bool):
            history["enabled"] = h["enabled"]
        if isinstance(h.get("max_entries"), int) and not isinstance(h.get("max_entries"), bool) and h["max_entries"] > 0:
            history["max_entries"] = h["max_entries"]

apply_layer(user_cfg, f"user:{user_config_path}")
apply_layer(repo_cfg, f"repo:{repo_cfg_path}")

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

env_persist = os.environ.get("GEMINI_GPT_FLOW_PERSISTENT", "").strip().lower()
if env_persist in ("1", "true", "yes"):
    persistent, persistent_source = True, "env:GEMINI_GPT_FLOW_PERSISTENT"
elif env_persist in ("0", "false", "no"):
    persistent, persistent_source = False, "env:GEMINI_GPT_FLOW_PERSISTENT"

env_iso = os.environ.get("GEMINI_GPT_FLOW_ISOLATION_MODE", "").strip().lower()
if env_iso in ("in_place", "worktree"):
    isolation_mode = env_iso

# Layer 1: CLI overrides
if cli_model.strip():
    model, model_source = cli_model.strip(), "cli:--model"
if cli_effort.strip():
    effort, effort_source = cli_effort.strip(), "cli:--effort"
if cli_max_rounds.strip().isdigit() and int(cli_max_rounds.strip()) > 0:
    max_rounds, max_rounds_source = int(cli_max_rounds.strip()), "cli:--max-rounds"
if cli_persistent == "true":
    persistent, persistent_source = True, "cli:--persistent"
elif cli_persistent == "false":
    persistent, persistent_source = False, "cli:--ephemeral"
if cli_lenses.strip():
    review_lenses = [x.strip() for x in cli_lenses.split(",") if x.strip() in LENS_DEFINITIONS]

is_auto_model = model.lower() in ("auto", "default")
is_auto_effort = effort.lower() in ("auto", "default")

flags = []
if not is_auto_model:
    flags.extend(["-m", model])
if not is_auto_effort:
    flags.extend(["-c", f'model_reasoning_effort="{effort}"'])
if not persistent:
    flags.append("--ephemeral")
if phase != "diff-review":
    flags.extend(["--color", "never"])
flags.extend(extra_args)

if out_format == "args":
    print(" ".join(shlex.quote(x) for x in flags))
elif out_format == "prompt-lenses":
    lines = []
    if review_lenses or custom_review_rules:
        lines.append("专项审查聚焦清单（请逐项重点核查）：")
        for key in review_lenses:
            title, desc = LENS_DEFINITIONS[key]
            lines.append(f"- [{title}] {desc}")
        for idx, rule in enumerate(custom_review_rules, 1):
            lines.append(f"- [项目自定义规则 #{idx}] {rule}")
    print("\n".join(lines))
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
        "review_lenses": review_lenses,
        "custom_review_rules": custom_review_rules,
        "safety": {
            "auto_snapshot": auto_snapshot,
            "isolation_mode": isolation_mode,
        },
        "session": {
            "persistent": persistent,
            "source": persistent_source,
        },
        "routing": routing,
        "history": history,
        "codex_flags": flags,
        "codex_flags_shell": " ".join(shlex.quote(x) for x in flags),
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
PY
