#!/usr/bin/env python3
"""
Zero-dependency stdio MCP App server for Gemini x GPT Flow settings.

Implements JSON-RPC 2.0 over stdio (MCP + SEP-1865 MCP Apps extension) so users
can visually inspect and edit ~/.gemini/config/gemini-gpt-flow.json directly
inside Antigravity's sidebar, auxiliary pane, or conversation.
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
DEFAULT_HTML_PATH = PLUGIN_ROOT / "ui" / "settings-app.html"
APP_URI = "ui://gemini-gpt-flow/settings.html"
APP_MIME = "text/html;profile=mcp-app"

DEFAULT_MODEL = "gpt-6.2-sol"
DEFAULT_EFFORT = "xhigh"
DEFAULT_MAX_ROUNDS = 3
VALID_EFFORTS = {"", "auto", "default", "low", "medium", "high", "xhigh"}


def get_user_config_path() -> Path:
    env_path = os.environ.get("GEMINI_GPT_FLOW_CONFIG", "").strip()
    if env_path:
        return Path(env_path).expanduser()
    return Path.home() / ".gemini" / "config" / "gemini-gpt-flow.json"


def read_codex_cli_defaults() -> dict[str, Any]:
    """Read-only probe of ~/.codex/config.toml to help users know what 'auto' uses."""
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
    # Only scan top-level keys before the first [table] section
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

    def clean_str(val: Any) -> str:
        return val.strip() if isinstance(val, str) else ""

    max_rounds = raw.get("max_review_rounds", DEFAULT_MAX_ROUNDS)
    if not isinstance(max_rounds, int) or max_rounds < 1 or max_rounds > 10:
        max_rounds = DEFAULT_MAX_ROUNDS

    extra_raw = raw.get("extra_args", [])
    extra_args: list[str] = []
    if isinstance(extra_raw, list):
        extra_args = [str(x).strip() for x in extra_raw if str(x).strip()]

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

    if user_cfg:
        v = pick(user_cfg, "model")
        if v:
            model, model_source = v, f"user:{user_cfg_path}"
        v = pick(user_cfg, "reasoning_effort")
        if v:
            effort, effort_source = v, f"user:{user_cfg_path}"
        if isinstance(user_cfg.get("max_review_rounds"), int) and user_cfg["max_review_rounds"] > 0:
            max_rounds, max_rounds_source = user_cfg["max_review_rounds"], f"user:{user_cfg_path}"
        if isinstance(user_cfg.get("extra_args"), list):
            extra_args = [str(x).strip() for x in user_cfg["extra_args"] if str(x).strip()]

    if repo_cfg and repo_cfg_path:
        v = pick(repo_cfg, "model")
        if v:
            model, model_source = v, f"repo:{repo_cfg_path}"
        v = pick(repo_cfg, "reasoning_effort")
        if v:
            effort, effort_source = v, f"repo:{repo_cfg_path}"
        if isinstance(repo_cfg.get("max_review_rounds"), int) and repo_cfg["max_review_rounds"] > 0:
            max_rounds, max_rounds_source = repo_cfg["max_review_rounds"], f"repo:{repo_cfg_path}"
        if isinstance(repo_cfg.get("extra_args"), list):
            extra_args = [str(x).strip() for x in repo_cfg["extra_args"] if str(x).strip()]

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

    is_auto_model = model.lower() in ("auto", "default")
    is_auto_effort = effort.lower() in ("auto", "default")

    flags: list[str] = []
    if not is_auto_model:
        flags.extend(["-m", model])
    if not is_auto_effort:
        flags.extend(["-c", f'model_reasoning_effort="{effort}"'])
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
        "extra_args": extra_args,
        "codex_flags_shell": " ".join(shlex.quote(x) for x in flags),
    }


def build_state_payload(repo: str | None = None) -> dict[str, Any]:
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
        )
        if os.environ.get(k, "").strip()
    }

    return {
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
            if isinstance(raw_rounds, bool) or not isinstance(raw_rounds, int) or raw_rounds < 1 or raw_rounds > 10:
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
        "title": "Gemini × GPT Flow Settings",
        "description": (
            "Open the interactive visual settings panel for Gemini × GPT Flow "
            "to configure GPT model, reasoning effort, stage overrides (review/exec), "
            "and max review rounds."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "repo": {
                    "type": "string",
                    "description": "Optional target git repository path to also inspect repo-level overrides.",
                }
            },
            "additionalProperties": False,
        },
        "_meta": {
            "ui": {
                "resourceUri": APP_URI,
            },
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
            "Read current persisted Gemini × GPT Flow configuration, local Codex CLI defaults, "
            "and effective resolved CLI flags for review, exec, and diff-review phases."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "repo": {
                    "type": "string",
                    "description": "Optional target git repository path.",
                }
            },
            "additionalProperties": False,
        },
        "_meta": {
            "ui": {
                "visibility": ["model", "app"],
            }
        },
    },
    {
        "name": "save_config",
        "title": "Save Gemini × GPT Flow Config",
        "description": (
            "Validate and persist Gemini × GPT Flow settings (model, reasoning_effort, "
            "per-stage review/exec overrides, max_review_rounds, extra_args) to "
            "~/.gemini/config/gemini-gpt-flow.json or a repo-level .gemini-gpt-flow.json."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "scope": {
                    "type": "string",
                    "enum": ["user", "repo"],
                    "description": "Target config scope (default: user).",
                },
                "repo": {
                    "type": "string",
                    "description": "Repository root path (required when scope is 'repo').",
                },
                "model": {
                    "type": "string",
                    "description": "Default GPT model name or 'auto' to use Codex CLI default.",
                },
                "reasoning_effort": {
                    "type": "string",
                    "enum": ["low", "medium", "high", "xhigh", "auto"],
                    "description": "Default reasoning effort or 'auto'.",
                },
                "max_review_rounds": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 10,
                    "description": "Maximum adversarial review rounds (1-10, default 3).",
                },
                "review_model": {
                    "type": "string",
                    "description": "Optional review-stage model override (empty string inherits global model).",
                },
                "review_effort": {
                    "type": "string",
                    "enum": ["", "low", "medium", "high", "xhigh", "auto"],
                    "description": "Optional review-stage reasoning effort override (empty inherits global).",
                },
                "exec_model": {
                    "type": "string",
                    "description": "Optional exec-stage model override (empty string inherits global model).",
                },
                "exec_effort": {
                    "type": "string",
                    "enum": ["", "low", "medium", "high", "xhigh", "auto"],
                    "description": "Optional exec-stage reasoning effort override (empty inherits global).",
                },
                "extra_args": {
                    "oneOf": [
                        {"type": "array", "items": {"type": "string"}},
                        {"type": "string"},
                    ],
                    "description": "Optional extra CLI arguments passed to codex exec.",
                },
                "reset": {
                    "type": "boolean",
                    "description": "If true, reset config to built-in defaults.",
                },
            },
            "additionalProperties": False,
        },
        "_meta": {
            "ui": {
                "visibility": ["model", "app"],
            }
        },
    },
]


def format_summary_text(payload: dict[str, Any], saved: bool = False) -> str:
    rev = payload["resolved"]["review"]
    exe = payload["resolved"]["exec"]
    prefix = f"Saved settings to {payload.get('savedPath')}.\n" if saved else ""
    return (
        f"{prefix}"
        f"Config file: {payload['userConfigPath']} (exists={payload['userConfigExists']})\n"
        f"- Review stage: model={rev['model']} ({rev['model_source']}), "
        f"effort={rev['reasoning_effort']} ({rev['reasoning_effort_source']})\n"
        f"- Exec stage:   model={exe['model']} ({exe['model_source']}), "
        f"effort={exe['reasoning_effort']} ({exe['reasoning_effort_source']})\n"
        f"- Max review rounds: {rev['max_review_rounds']}"
    )


def handle_request(msg: dict[str, Any]) -> dict[str, Any] | None:
    method = msg.get("method")
    req_id = msg.get("id")
    params = msg.get("params") if isinstance(msg.get("params"), dict) else {}

    # Notifications have no id and expect no response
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
                        "version": "0.3.0",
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
                            "name": "Gemini × GPT Flow Settings",
                            "description": "Visual settings UI for Gemini × GPT Flow plugin.",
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
                payload = build_state_payload(repo=repo)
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

            return err(-32602, f"Unknown tool: {tool_name}")

        return err(-32601, f"Method not found: {method}")

    except ValueError as ve:
        if method == "tools/call":
            return ok(
                {
                    "isError": True,
                    "content": [{"type": "text", "text": str(ve)}],
                }
            )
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
