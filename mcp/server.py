#!/usr/bin/env python3
"""
Zero-dependency stdio MCP App server for Gemini x GPT Flow (v0.4.0).

Exposes:
- open_settings (MCP App UI with 3 tabs: settings / history / doctor)
- get_config / save_config (Schema v2, backward-compatible with v1)
- run_doctor (environment diagnostics)
- list_runs / get_run_detail / record_run (local task ledger)
"""

from __future__ import annotations

import json
import os
import re
import shlex
import sys
import tempfile
from pathlib import Path
from typing import Any

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = PLUGIN_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import doctor as doctor_mod  # noqa: E402
import history as history_mod  # noqa: E402

DEFAULT_HTML_PATH = PLUGIN_ROOT / "ui" / "settings-app.html"
APP_URI = "ui://gemini-gpt-flow/settings.html"
APP_MIME = "text/html;profile=mcp-app"

DEFAULT_MODEL = "gpt-6.2-sol"
DEFAULT_EFFORT = "xhigh"
DEFAULT_MAX_ROUNDS = 3
VALID_EFFORTS = {"", "auto", "default", "low", "medium", "high", "xhigh"}
VALID_LENSES = ("security", "concurrency", "db_migration", "api_compat", "performance")


def get_user_config_path() -> Path:
    env_path = os.environ.get("GEMINI_GPT_FLOW_CONFIG", "").strip()
    if env_path:
        return Path(env_path).expanduser()
    return Path.home() / ".gemini" / "config" / "gemini-gpt-flow.json"


def read_codex_cli_defaults() -> dict[str, Any]:
    codex_home = Path(os.environ.get("CODEX_HOME", str(Path.home() / ".codex"))).expanduser()
    cfg_file = codex_home / "config.toml"
    info: dict[str, Any] = {
        "exists": False,
        "path": str(cfg_file),
        "model": None,
        "reasoning_effort": None,
    }
    if not cfg_file.is_file():
        return info
    try:
        text = cfg_file.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return info

    info["exists"] = True
    top_lines = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("["):
            break
        top_lines.append(stripped)
    top_text = "\n".join(top_lines)

    m_model = re.search(r'^model\s*=\s*"([^"]+)"', top_text, re.MULTILINE)
    if m_model:
        info["model"] = m_model.group(1)
    m_effort = re.search(r'^model_reasoning_effort\s*=\s*"([^"]+)"', top_text, re.MULTILINE)
    if m_effort:
        info["reasoning_effort"] = m_effort.group(1)
    return info


def load_json_config(path: Path) -> tuple[dict[str, Any] | None, str | None]:
    if not path.is_file():
        return None, None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return None, f"Config at {path} must be a JSON object"
        return raw, None
    except Exception as exc:  # noqa: BLE001
        return None, f"Failed to parse {path}: {exc}"


def normalize_config(raw: dict[str, Any] | None) -> dict[str, Any]:
    raw = raw or {}
    review_raw = raw.get("review") if isinstance(raw.get("review"), dict) else {}
    exec_raw = raw.get("exec") if isinstance(raw.get("exec"), dict) else {}
    safety_raw = raw.get("safety") if isinstance(raw.get("safety"), dict) else {}
    session_raw = raw.get("session") if isinstance(raw.get("session"), dict) else {}
    routing_raw = raw.get("routing") if isinstance(raw.get("routing"), dict) else {}
    history_raw = raw.get("history") if isinstance(raw.get("history"), dict) else {}

    def clean_str(val: Any) -> str:
        return val.strip() if isinstance(val, str) else ""

    max_rounds = raw.get("max_review_rounds", DEFAULT_MAX_ROUNDS)
    if isinstance(max_rounds, bool) or not isinstance(max_rounds, int) or not (1 <= max_rounds <= 10):
        max_rounds = DEFAULT_MAX_ROUNDS

    extra_raw = raw.get("extra_args", [])
    extra_args = [str(x).strip() for x in extra_raw if str(x).strip()] if isinstance(extra_raw, list) else []

    lenses_raw = raw.get("review_lenses", [])
    review_lenses = (
        [str(x).strip() for x in lenses_raw if str(x).strip() in VALID_LENSES]
        if isinstance(lenses_raw, list)
        else []
    )
    # Deduplicate preserving order
    review_lenses = list(dict.fromkeys(review_lenses))

    custom_raw = raw.get("custom_review_rules", [])
    custom_rules = [str(x).strip() for x in custom_raw if str(x).strip()] if isinstance(custom_raw, list) else []

    auto_snapshot = safety_raw.get("auto_snapshot")
    if not isinstance(auto_snapshot, bool):
        auto_snapshot = True
    isolation_mode = safety_raw.get("isolation_mode")
    if isolation_mode not in ("in_place", "worktree"):
        isolation_mode = "in_place"

    persistent = session_raw.get("persistent")
    if not isinstance(persistent, bool):
        persistent = False

    routing_enabled = routing_raw.get("enabled")
    if not isinstance(routing_enabled, bool):
        routing_enabled = False
    frontend_owner = routing_raw.get("frontend_owner") if routing_raw.get("frontend_owner") in ("gemini", "codex") else "gemini"
    backend_owner = routing_raw.get("backend_owner") if routing_raw.get("backend_owner") in ("gemini", "codex") else "codex"

    hist_enabled = history_raw.get("enabled")
    if not isinstance(hist_enabled, bool):
        hist_enabled = True
    max_entries = history_raw.get("max_entries", 50)
    if isinstance(max_entries, bool) or not isinstance(max_entries, int) or not (5 <= max_entries <= 500):
        max_entries = 50

    return {
        "model": clean_str(raw.get("model")) or DEFAULT_MODEL,
        "reasoning_effort": clean_str(raw.get("reasoning_effort")) or DEFAULT_EFFORT,
        "max_review_rounds": max_rounds,
        "review": {
            "model": clean_str(review_raw.get("model")),
            "reasoning_effort": clean_str(review_raw.get("reasoning_effort")),
        },
        "exec": {
            "model": clean_str(exec_raw.get("model")),
            "reasoning_effort": clean_str(exec_raw.get("reasoning_effort")),
        },
        "extra_args": extra_args,
        "review_lenses": review_lenses,
        "custom_review_rules": custom_rules,
        "safety": {
            "auto_snapshot": auto_snapshot,
            "isolation_mode": isolation_mode,
        },
        "session": {
            "persistent": persistent,
        },
        "routing": {
            "enabled": routing_enabled,
            "frontend_owner": frontend_owner,
            "backend_owner": backend_owner,
        },
        "history": {
            "enabled": hist_enabled,
            "max_entries": max_entries,
        },
    }


def resolve_phase(
    phase: str,
    user_cfg: dict[str, Any] | None,
    user_cfg_path: Path,
    repo_cfg: dict[str, Any] | None,
    repo_cfg_path: Path | None,
) -> dict[str, Any]:
    config_stage = "review" if phase == "diff-review" else phase

    def pick(cfg: dict[str, Any] | None, field: str) -> str | None:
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

    model, model_source = DEFAULT_MODEL, "default"
    effort, effort_source = DEFAULT_EFFORT, "default"
    max_rounds, max_rounds_source = DEFAULT_MAX_ROUNDS, "default"
    extra_args: list[str] = []
    persistent = False

    for cfg, label in (
        (user_cfg, f"user:{user_cfg_path}"),
        (repo_cfg, f"repo:{repo_cfg_path}" if repo_cfg_path else ""),
    ):
        if not cfg:
            continue
        v = pick(cfg, "model")
        if v:
            model, model_source = v, label
        v = pick(cfg, "reasoning_effort")
        if v:
            effort, effort_source = v, label
        if isinstance(cfg.get("max_review_rounds"), int) and not isinstance(cfg.get("max_review_rounds"), bool) and cfg["max_review_rounds"] > 0:
            max_rounds, max_rounds_source = cfg["max_review_rounds"], label
        if isinstance(cfg.get("extra_args"), list):
            extra_args = [str(x).strip() for x in cfg["extra_args"] if str(x).strip()]
        if isinstance(cfg.get("session"), dict) and isinstance(cfg["session"].get("persistent"), bool):
            persistent = cfg["session"]["persistent"]

    env_phase_model_key = f"GEMINI_GPT_FLOW_{config_stage.upper()}_MODEL"
    env_phase_effort_key = f"GEMINI_GPT_FLOW_{config_stage.upper()}_EFFORT"
    for key in ("GEMINI_GPT_FLOW_MODEL", env_phase_model_key):
        val = os.environ.get(key, "").strip()
        if val:
            model, model_source = val, f"env:{key}"
    for key in ("GEMINI_GPT_FLOW_REASONING_EFFORT", env_phase_effort_key):
        val = os.environ.get(key, "").strip()
        if val:
            effort, effort_source = val, f"env:{key}"
    env_rounds = os.environ.get("GEMINI_GPT_FLOW_MAX_REVIEW_ROUNDS", "").strip()
    if env_rounds.isdigit() and int(env_rounds) > 0:
        max_rounds, max_rounds_source = int(env_rounds), "env:GEMINI_GPT_FLOW_MAX_REVIEW_ROUNDS"
    env_persist = os.environ.get("GEMINI_GPT_FLOW_PERSISTENT", "").strip().lower()
    if env_persist in ("1", "true", "yes"):
        persistent = True
    elif env_persist in ("0", "false", "no"):
        persistent = False

    is_auto_model = model.lower() in ("auto", "default")
    is_auto_effort = effort.lower() in ("auto", "default")

    flags: list[str] = []
    if not is_auto_model:
        flags.extend(["-m", model])
    if not is_auto_effort:
        flags.extend(["-c", f'model_reasoning_effort="{effort}"'])
    if not persistent:
        flags.append("--ephemeral")
    if phase != "diff-review":
        flags.extend(["--color", "never"])
    flags.extend(extra_args)

    return {
        "phase": phase,
        "model": "auto" if is_auto_model else model,
        "model_source": model_source,
        "reasoning_effort": "auto" if is_auto_effort else effort,
        "reasoning_effort_source": effort_source,
        "max_review_rounds": max_rounds,
        "max_review_rounds_source": max_rounds_source,
        "persistent": persistent,
        "extra_args": extra_args,
        "codex_flags_shell": " ".join(shlex.quote(x) for x in flags),
    }


def build_state_payload(repo: str | None = None, initial_tab: str | None = None) -> dict[str, Any]:
    user_path = get_user_config_path()
    user_raw, user_err = load_json_config(user_path)

    repo_path: Path | None = None
    repo_raw: dict[str, Any] | None = None
    repo_err: str | None = None
    if repo and isinstance(repo, str) and repo.strip():
        repo_path = Path(repo.strip()).expanduser() / ".gemini-gpt-flow.json"
        repo_raw, repo_err = load_json_config(repo_path)

    warnings = [w for w in (user_err, repo_err) if w]
    env_overrides = {
        k: os.environ[k]
        for k in (
            "GEMINI_GPT_FLOW_MODEL",
            "GEMINI_GPT_FLOW_REASONING_EFFORT",
            "GEMINI_GPT_FLOW_REVIEW_MODEL",
            "GEMINI_GPT_FLOW_REVIEW_EFFORT",
            "GEMINI_GPT_FLOW_EXEC_MODEL",
            "GEMINI_GPT_FLOW_EXEC_EFFORT",
            "GEMINI_GPT_FLOW_MAX_REVIEW_ROUNDS",
            "GEMINI_GPT_FLOW_PERSISTENT",
            "GEMINI_GPT_FLOW_ISOLATION_MODE",
        )
        if os.environ.get(k, "").strip()
    }

    payload: dict[str, Any] = {
        "userConfigPath": str(user_path),
        "userConfigExists": user_path.is_file(),
        "repoConfigPath": str(repo_path) if repo_path else None,
        "repoConfigExists": bool(repo_path and repo_path.is_file()),
        "config": normalize_config(user_raw),
        "codexCliDefaults": read_codex_cli_defaults(),
        "envOverrides": env_overrides,
        "warnings": warnings,
        "resolved": {
            "review": resolve_phase("review", user_raw, user_path, repo_raw, repo_path),
            "exec": resolve_phase("exec", user_raw, user_path, repo_raw, repo_path),
            "diffReview": resolve_phase("diff-review", user_raw, user_path, repo_raw, repo_path),
        },
        "defaults": {
            "model": DEFAULT_MODEL,
            "reasoning_effort": DEFAULT_EFFORT,
            "max_review_rounds": DEFAULT_MAX_ROUNDS,
        },
    }
    if initial_tab in ("settings", "history", "doctor"):
        payload["initialTab"] = initial_tab
    return payload


def atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".gemini-gpt-flow-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def validate_and_save_config(args: dict[str, Any]) -> dict[str, Any]:
    scope = str(args.get("scope", "user")).strip().lower()
    repo = args.get("repo")

    if scope == "repo":
        if not isinstance(repo, str) or not repo.strip():
            raise ValueError("repo path is required when scope is 'repo'")
        target_path = Path(repo.strip()).expanduser() / ".gemini-gpt-flow.json"
    elif scope == "user":
        target_path = get_user_config_path()
    else:
        raise ValueError("scope must be 'user' or 'repo'")

    if args.get("reset") is True:
        new_cfg = normalize_config({})
    else:
        existing_raw, _ = load_json_config(target_path)
        current = normalize_config(existing_raw)

        def pick_str(key: str, default: str) -> str:
            if key not in args or args[key] is None:
                return default
            if not isinstance(args[key], str):
                raise ValueError(f"{key} must be a string")
            return args[key].strip()

        def pick_bool(key: str, default: bool) -> bool:
            if key not in args or args[key] is None:
                return default
            if not isinstance(args[key], bool):
                raise ValueError(f"{key} must be a boolean")
            return args[key]

        model = pick_str("model", current["model"]) or DEFAULT_MODEL
        effort = pick_str("reasoning_effort", current["reasoning_effort"]) or DEFAULT_EFFORT
        if effort.lower() not in VALID_EFFORTS:
            raise ValueError(f"Invalid reasoning_effort: {effort}. Allowed: low, medium, high, xhigh, auto")

        review_model = pick_str("review_model", current["review"]["model"])
        review_effort = pick_str("review_effort", current["review"]["reasoning_effort"])
        if review_effort.lower() not in VALID_EFFORTS:
            raise ValueError(f"Invalid review_effort: {review_effort}")

        exec_model = pick_str("exec_model", current["exec"]["model"])
        exec_effort = pick_str("exec_effort", current["exec"]["reasoning_effort"])
        if exec_effort.lower() not in VALID_EFFORTS:
            raise ValueError(f"Invalid exec_effort: {exec_effort}")

        max_rounds = current["max_review_rounds"]
        if "max_review_rounds" in args and args["max_review_rounds"] is not None:
            raw_rounds = args["max_review_rounds"]
            if isinstance(raw_rounds, bool) or not isinstance(raw_rounds, int) or not (1 <= raw_rounds <= 10):
                raise ValueError("max_review_rounds must be an integer between 1 and 10")
            max_rounds = raw_rounds

        extra_args = current["extra_args"]
        if "extra_args" in args and args["extra_args"] is not None:
            raw_extra = args["extra_args"]
            if isinstance(raw_extra, str):
                extra_args = shlex.split(raw_extra) if raw_extra.strip() else []
            elif isinstance(raw_extra, list):
                extra_args = [str(x).strip() for x in raw_extra if str(x).strip()]
            else:
                raise ValueError("extra_args must be an array of strings or a shell-style string")

        review_lenses = current["review_lenses"]
        if "review_lenses" in args and args["review_lenses"] is not None:
            raw_lenses = args["review_lenses"]
            if not isinstance(raw_lenses, list):
                raise ValueError("review_lenses must be an array of lens keys")
            cleaned = []
            for item in raw_lenses:
                k = str(item).strip()
                if k not in VALID_LENSES:
                    raise ValueError(f"Unknown review lens: {k}. Allowed: {', '.join(VALID_LENSES)}")
                if k not in cleaned:
                    cleaned.append(k)
            review_lenses = cleaned

        custom_rules = current["custom_review_rules"]
        if "custom_review_rules" in args and args["custom_review_rules"] is not None:
            raw_rules = args["custom_review_rules"]
            if isinstance(raw_rules, str):
                custom_rules = [ln.strip() for ln in raw_rules.splitlines() if ln.strip()]
            elif isinstance(raw_rules, list):
                custom_rules = [str(x).strip() for x in raw_rules if str(x).strip()]
            else:
                raise ValueError("custom_review_rules must be an array of strings or newline-separated string")

        auto_snapshot = pick_bool("auto_snapshot", current["safety"]["auto_snapshot"])
        isolation_mode = pick_str("isolation_mode", current["safety"]["isolation_mode"]) or "in_place"
        if isolation_mode not in ("in_place", "worktree"):
            raise ValueError("isolation_mode must be 'in_place' or 'worktree'")

        persistent = pick_bool("persistent_session", current["session"]["persistent"])
        routing_enabled = pick_bool("routing_enabled", current["routing"]["enabled"])
        history_enabled = pick_bool("history_enabled", current["history"]["enabled"])

        new_cfg = {
            "model": model,
            "reasoning_effort": effort,
            "max_review_rounds": max_rounds,
            "review": {
                "model": review_model,
                "reasoning_effort": review_effort,
            },
            "exec": {
                "model": exec_model,
                "reasoning_effort": exec_effort,
            },
            "extra_args": extra_args,
            "review_lenses": review_lenses,
            "custom_review_rules": custom_rules,
            "safety": {
                "auto_snapshot": auto_snapshot,
                "isolation_mode": isolation_mode,
            },
            "session": {
                "persistent": persistent,
            },
            "routing": {
                "enabled": routing_enabled,
                "frontend_owner": current["routing"]["frontend_owner"],
                "backend_owner": current["routing"]["backend_owner"],
            },
            "history": {
                "enabled": history_enabled,
                "max_entries": current["history"]["max_entries"],
            },
        }

    atomic_write_json(target_path, new_cfg)
    payload = build_state_payload(repo=repo if isinstance(repo, str) else None)
    payload["savedPath"] = str(target_path)
    return payload


def load_ui_html() -> str:
    override = os.environ.get("GEMINI_GPT_FLOW_APP_HTML", "").strip()
    html_path = Path(override).expanduser() if override else DEFAULT_HTML_PATH
    if not html_path.is_file():
        raise FileNotFoundError(f"Settings UI HTML not found: {html_path}")
    return html_path.read_text(encoding="utf-8")


TOOLS_DEF = [
    {
        "name": "open_settings",
        "title": "Gemini × GPT Flow",
        "description": (
            "Open the 3-tab interactive visual console for Gemini × GPT Flow "
            "(Settings & Review Lenses, Run History Ledger, and Environment Doctor)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "repo": {
                    "type": "string",
                    "description": "Optional target git repository path.",
                },
                "tab": {
                    "type": "string",
                    "enum": ["settings", "history", "doctor"],
                    "description": "Optional initial tab to open (default: settings).",
                },
            },
            "additionalProperties": False,
        },
        "_meta": {
            "ui": {"resourceUri": APP_URI},
            "com.google.antigravity/ui": {
                "entrypoints": [
                    {"type": "aux_pane", "title": "Gemini × GPT Flow"},
                    {"type": "global", "title": "Gemini × GPT Flow"},
                ]
            },
        },
    },
    {
        "name": "get_config",
        "title": "Get Gemini × GPT Flow Config",
        "description": (
            "Read current Schema v2 configuration, local Codex CLI defaults, "
            "and resolved CLI flags for review, exec, and diff-review phases."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "repo": {"type": "string", "description": "Optional target git repository path."}
            },
            "additionalProperties": False,
        },
        "_meta": {"ui": {"visibility": ["model", "app"]}},
    },
    {
        "name": "save_config",
        "title": "Save Gemini × GPT Flow Config",
        "description": (
            "Validate and persist Gemini × GPT Flow settings (model, reasoning_effort, stage overrides, "
            "review_lenses, custom_review_rules, safety, session persistence, routing, history) to user or repo config."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "scope": {"type": "string", "enum": ["user", "repo"]},
                "repo": {"type": "string"},
                "model": {"type": "string"},
                "reasoning_effort": {"type": "string", "enum": ["low", "medium", "high", "xhigh", "auto"]},
                "max_review_rounds": {"type": "integer", "minimum": 1, "maximum": 10},
                "review_model": {"type": "string"},
                "review_effort": {"type": "string", "enum": ["", "low", "medium", "high", "xhigh", "auto"]},
                "exec_model": {"type": "string"},
                "exec_effort": {"type": "string", "enum": ["", "low", "medium", "high", "xhigh", "auto"]},
                "extra_args": {
                    "oneOf": [{"type": "array", "items": {"type": "string"}}, {"type": "string"}]
                },
                "review_lenses": {
                    "type": "array",
                    "items": {"type": "string", "enum": list(VALID_LENSES)},
                },
                "custom_review_rules": {
                    "oneOf": [{"type": "array", "items": {"type": "string"}}, {"type": "string"}]
                },
                "auto_snapshot": {"type": "boolean"},
                "isolation_mode": {"type": "string", "enum": ["in_place", "worktree"]},
                "persistent_session": {"type": "boolean"},
                "routing_enabled": {"type": "boolean"},
                "history_enabled": {"type": "boolean"},
                "reset": {"type": "boolean"},
            },
            "additionalProperties": False,
        },
        "_meta": {"ui": {"visibility": ["model", "app"]}},
    },
    {
        "name": "run_doctor",
        "title": "Run Gemini × GPT Flow Doctor",
        "description": (
            "Run environment diagnostics checking Codex CLI version, auth/config, "
            "plugin JSON validity, env overrides, integrity, and optional git/network health."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "repo": {"type": "string", "description": "Optional target git repo root to diagnose."},
                "check_network": {"type": "boolean", "description": "Also check connectivity to api.openai.com (default false)."},
            },
            "additionalProperties": False,
        },
        "_meta": {"ui": {"visibility": ["model", "app"]}},
    },
    {
        "name": "list_runs",
        "title": "List Run History",
        "description": "List recent Gemini × GPT Flow workflow runs from local history ledger.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "minimum": 1, "maximum": 100},
                "repo": {"type": "string"},
                "mode": {"type": "string"},
            },
            "additionalProperties": False,
        },
        "_meta": {"ui": {"visibility": ["model", "app"]}},
    },
    {
        "name": "get_run_detail",
        "title": "Get Run Detail",
        "description": "Read metadata, codex-plan.md, gemini-review.md, snapshot, and resume command for a specific run.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "run_id": {"type": "string", "description": "Run ID from list_runs."}
            },
            "required": ["run_id"],
            "additionalProperties": False,
        },
        "_meta": {"ui": {"visibility": ["model", "app"]}},
    },
    {
        "name": "record_run",
        "title": "Record Workflow Run",
        "description": "Persist a workflow run entry and optional plan/review markdown artifacts into local history ledger.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "run_id": {"type": "string"},
                "mode": {"type": "string"},
                "repo": {"type": "string"},
                "title": {"type": "string"},
                "status": {"type": "string"},
                "model": {"type": "string"},
                "reasoning_effort": {"type": "string"},
                "review_rounds": {"type": "integer"},
                "duration_seconds": {"type": "number"},
                "verified_issues": {"type": "integer"},
                "filtered_false_positives": {"type": "integer"},
                "session_id": {"type": "string"},
                "snapshot_run_id": {"type": "string"},
                "summary": {"type": "string"},
                "plan_md": {"type": "string"},
                "gemini_review_md": {"type": "string"},
                "codex_review_md": {"type": "string"},
            },
            "additionalProperties": False,
        },
        "_meta": {"ui": {"visibility": ["model", "app"]}},
    },
]


def format_summary_text(payload: dict[str, Any], saved: bool = False) -> str:
    rev = payload["resolved"]["review"]
    exe = payload["resolved"]["exec"]
    cfg = payload["config"]
    prefix = f"Saved settings to {payload.get('savedPath')}.\n" if saved else ""
    lenses = ", ".join(cfg["review_lenses"]) if cfg["review_lenses"] else "通用全面"
    return (
        f"{prefix}"
        f"Config file: {payload['userConfigPath']} (exists={payload['userConfigExists']})\n"
        f"- Review stage: model={rev['model']} ({rev['model_source']}), effort={rev['reasoning_effort']} ({rev['reasoning_effort_source']})\n"
        f"- Exec stage:   model={exe['model']} ({exe['model_source']}), effort={exe['reasoning_effort']} ({exe['reasoning_effort_source']})\n"
        f"- Max rounds: {rev['max_review_rounds']} | Lenses: {lenses}\n"
        f"- Safety: auto_snapshot={cfg['safety']['auto_snapshot']}, isolation={cfg['safety']['isolation_mode']} | "
        f"Persistent session: {cfg['session']['persistent']} | Domain routing: {cfg['routing']['enabled']}"
    )


def format_doctor_text(res: dict[str, Any]) -> str:
    icons = {"ok": "✓", "warn": "!", "error": "✗"}
    lines = [
        f"Doctor overall: {res['overall'].upper()} "
        f"(ok={res['counts']['ok']}, warn={res['counts']['warn']}, error={res['counts']['error']})"
    ]
    for c in res["checks"]:
        lines.append(f"[{icons.get(c['status'], '?')}] {c['title']}: {c['summary']}")
        if c.get("hint"):
            lines.append(f"    -> {c['hint']}")
    return "\n".join(lines)


def handle_request(msg: dict[str, Any]) -> dict[str, Any] | None:
    method = msg.get("method")
    req_id = msg.get("id")
    params = msg.get("params") if isinstance(msg.get("params"), dict) else {}

    if req_id is None:
        return None

    def ok(result: Any) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": req_id, "result": result}

    def err(code: int, message: str) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}

    try:
        if method == "initialize":
            client_proto = params.get("protocolVersion") or "2025-03-26"
            return ok(
                {
                    "protocolVersion": client_proto,
                    "capabilities": {
                        "tools": {"listChanged": False},
                        "resources": {"subscribe": False, "listChanged": False},
                    },
                    "serverInfo": {
                        "name": "gemini-gpt-flow-settings",
                        "version": "0.4.0",
                    },
                }
            )

        if method == "ping":
            return ok({})

        if method == "resources/list":
            return ok(
                {
                    "resources": [
                        {
                            "uri": APP_URI,
                            "name": "Gemini × GPT Flow Console",
                            "description": "3-Tab console for settings, run history, and environment diagnostics.",
                            "mimeType": APP_MIME,
                            "_meta": {"ui": {"prefersBorder": False}},
                        }
                    ]
                }
            )

        if method == "resources/read":
            uri = params.get("uri")
            if uri != APP_URI:
                return err(-32602, f"Unknown resource URI: {uri}")
            html = load_ui_html()
            return ok(
                {
                    "contents": [
                        {
                            "uri": APP_URI,
                            "mimeType": APP_MIME,
                            "text": html,
                            "_meta": {"ui": {"prefersBorder": False}},
                        }
                    ]
                }
            )

        if method == "tools/list":
            return ok({"tools": TOOLS_DEF})

        if method == "tools/call":
            tool_name = params.get("name")
            arguments = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}

            if tool_name in ("open_settings", "get_config"):
                repo = arguments.get("repo") if isinstance(arguments.get("repo"), str) else None
                tab = arguments.get("tab") if isinstance(arguments.get("tab"), str) else None
                payload = build_state_payload(repo=repo, initial_tab=tab)
                return ok(
                    {
                        "content": [{"type": "text", "text": format_summary_text(payload)}],
                        "structuredContent": payload,
                    }
                )

            if tool_name == "save_config":
                payload = validate_and_save_config(arguments)
                return ok(
                    {
                        "content": [{"type": "text", "text": format_summary_text(payload, saved=True)}],
                        "structuredContent": payload,
                    }
                )

            if tool_name == "run_doctor":
                repo = arguments.get("repo") if isinstance(arguments.get("repo"), str) else None
                check_net = bool(arguments.get("check_network", False))
                res = doctor_mod.run_doctor(repo=repo, check_network=check_net)
                return ok(
                    {
                        "content": [{"type": "text", "text": format_doctor_text(res)}],
                        "structuredContent": res,
                    }
                )

            if tool_name == "list_runs":
                limit = int(arguments.get("limit", 20)) if isinstance(arguments.get("limit"), int) else 20
                repo = arguments.get("repo") if isinstance(arguments.get("repo"), str) else None
                mode = arguments.get("mode") if isinstance(arguments.get("mode"), str) else None
                data = history_mod.list_runs(limit=limit, repo=repo, mode=mode)
                summary = f"Found {data['total']} recorded run(s) in {data['historyDir']}."
                return ok(
                    {
                        "content": [{"type": "text", "text": summary}],
                        "structuredContent": data,
                    }
                )

            if tool_name == "get_run_detail":
                run_id = str(arguments.get("run_id", "")).strip()
                detail = history_mod.get_run_detail(run_id)
                meta = detail["meta"]
                txt = (
                    f"Run {meta['run_id']} ({meta['mode']} | {meta['status']}): {meta['title']}\n"
                    f"Repo: {meta.get('repo') or '-'} | Model: {meta.get('model') or '-'} ({meta.get('reasoning_effort') or '-'})\n"
                    f"Resume: {detail.get('resume_command') or 'ephemeral'}"
                )
                return ok(
                    {
                        "content": [{"type": "text", "text": txt}],
                        "structuredContent": detail,
                    }
                )

            if tool_name == "record_run":
                user_raw, _ = load_json_config(get_user_config_path())
                cfg = normalize_config(user_raw)
                meta = history_mod.record_run(
                    run_id=arguments.get("run_id"),
                    mode=str(arguments.get("mode", "full-loop")),
                    repo=str(arguments.get("repo", "")),
                    title=str(arguments.get("title", "")),
                    status=str(arguments.get("status", "completed")),
                    model=str(arguments.get("model", "")),
                    reasoning_effort=str(arguments.get("reasoning_effort", "")),
                    review_rounds=int(arguments.get("review_rounds", 0)),
                    duration_seconds=arguments.get("duration_seconds"),
                    verified_issues=arguments.get("verified_issues"),
                    filtered_false_positives=arguments.get("filtered_false_positives"),
                    session_id=str(arguments.get("session_id", "")),
                    snapshot_run_id=str(arguments.get("snapshot_run_id", "")),
                    summary=str(arguments.get("summary", "")),
                    plan_md=arguments.get("plan_md"),
                    gemini_review_md=arguments.get("gemini_review_md"),
                    codex_review_md=arguments.get("codex_review_md"),
                    max_entries=cfg["history"]["max_entries"],
                )
                return ok(
                    {
                        "content": [{"type": "text", "text": f"Recorded run {meta['run_id']} ({meta['status']})."}],
                        "structuredContent": {"meta": meta},
                    }
                )

            return err(-32602, f"Unknown tool: {tool_name}")

        return err(-32601, f"Method not found: {method}")

    except ValueError as ve:
        if method == "tools/call":
            return ok({"isError": True, "content": [{"type": "text", "text": str(ve)}]})
        return err(-32602, str(ve))
    except Exception as exc:  # noqa: BLE001
        sys.stderr.write(f"[gemini-gpt-flow-settings] Error handling {method}: {exc}\n")
        sys.stderr.flush()
        return err(-32603, f"Internal error: {exc}")


def main() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError as exc:
            resp = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Parse error: {exc}"},
            }
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
            continue
        if not isinstance(msg, dict):
            continue
        response = handle_request(msg)
        if response is not None:
            sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
