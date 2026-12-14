#!/usr/bin/env python3
"""
Zero-dependency environment diagnostics (Doctor) for gemini-gpt-flow.
Usable both as a standalone CLI and as an imported module from mcp/server.py.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
VALID_EFFORTS = {"", "auto", "default", "low", "medium", "high", "xhigh"}
VALID_LENSES = {"security", "concurrency", "db_migration", "api_compat", "performance"}


def get_user_config_path() -> Path:
    env_path = os.environ.get("GEMINI_GPT_FLOW_CONFIG", "").strip()
    if env_path:
        return Path(env_path).expanduser()
    return Path.home() / ".gemini" / "config" / "gemini-gpt-flow.json"


def _run_cmd(cmd: list[str], cwd: str | None = None, timeout: int = 5) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(
            cmd,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return proc.returncode, proc.stdout.strip(), proc.stderr.strip()
    except FileNotFoundError:
        return 127, "", "command not found"
    except subprocess.TimeoutExpired:
        return 124, "", f"timed out after {timeout}s"
    except Exception as exc:  # noqa: BLE001
        return 1, "", str(exc)


def _check_codex_cli() -> dict[str, Any]:
    codex_bin = shutil.which("codex")
    if not codex_bin:
        return {
            "id": "codex_cli",
            "title": "Codex CLI 安装状态",
            "status": "error",
            "summary": "未在 PATH 中找到 codex 命令",
            "hint": "请安装 OpenAI Codex CLI（例如 npm i -g @openai/codex）并确保其在 PATH 中可用。",
        }
    code, out, err = _run_cmd([codex_bin, "--version"])
    if code != 0:
        return {
            "id": "codex_cli",
            "title": "Codex CLI 安装状态",
            "status": "error",
            "summary": f"找到 {codex_bin} 但执行 --version 失败：{err or out}",
            "hint": "请检查 codex 二进制权限或重新安装 Codex CLI。",
        }
    return {
        "id": "codex_cli",
        "title": "Codex CLI 安装状态",
        "status": "ok",
        "summary": f"{out} ({codex_bin})",
        "hint": "",
    }


def _check_codex_auth_and_defaults() -> dict[str, Any]:
    codex_home = Path(os.environ.get("CODEX_HOME", str(Path.home() / ".codex"))).expanduser()
    cfg_file = codex_home / "config.toml"
    auth_file = codex_home / "auth.json"
    has_api_key = bool(os.environ.get("OPENAI_API_KEY", "").strip())

    model = None
    effort = None
    if cfg_file.is_file():
        try:
            top_lines = []
            for line in cfg_file.read_text(encoding="utf-8", errors="ignore").splitlines():
                s = line.strip()
                if s.startswith("["):
                    break
                top_lines.append(s)
            top = "\n".join(top_lines)
            m = re.search(r'^model\s*=\s*"([^"]+)"', top, re.MULTILINE)
            if m:
                model = m.group(1)
            e = re.search(r'^model_reasoning_effort\s*=\s*"([^"]+)"', top, re.MULTILINE)
            if e:
                effort = e.group(1)
        except OSError:
            pass

    has_auth = auth_file.is_file() or has_api_key
    details = []
    if auth_file.is_file():
        details.append("已检测到 ~/.codex/auth.json")
    if has_api_key:
        details.append("已设置 OPENAI_API_KEY")
    if model or effort:
        details.append(f"默认配置: model={model or '未显式指定'}, effort={effort or '未显式指定'}")

    if not has_auth:
        return {
            "id": "codex_auth",
            "title": "Codex 认证与本地配置",
            "status": "warn",
            "summary": "未检测到 auth.json 或 OPENAI_API_KEY（若使用系统钥匙串登录可忽略）",
            "hint": "若调用 Codex 提示未登录，请在终端运行 `codex login` 完成认证。",
        }
    return {
        "id": "codex_auth",
        "title": "Codex 认证与本地配置",
        "status": "ok",
        "summary": "；".join(details) if details else "认证文件就绪",
        "hint": "",
    }


def _validate_config_file(path: Path, label: str) -> tuple[str, list[str]]:
    if not path.is_file():
        return "missing", []
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        return "error", [f"{label} JSON 语法错误: {exc}"]
    if not isinstance(raw, dict):
        return "error", [f"{label} 顶层必须是 JSON 对象"]

    issues: list[str] = []
    eff = raw.get("reasoning_effort", "")
    if isinstance(eff, str) and eff.strip().lower() not in VALID_EFFORTS:
        issues.append(f"reasoning_effort 值非法: {eff}")
    for stage in ("review", "exec"):
        s = raw.get(stage)
        if isinstance(s, dict):
            se = s.get("reasoning_effort", "")
            if isinstance(se, str) and se.strip().lower() not in VALID_EFFORTS:
                issues.append(f"{stage}.reasoning_effort 值非法: {se}")
    rounds = raw.get("max_review_rounds")
    if rounds is not None and (isinstance(rounds, bool) or not isinstance(rounds, int) or not (1 <= rounds <= 10)):
        issues.append(f"max_review_rounds 必须是 1~10 的整数，当前为: {rounds}")
    lenses = raw.get("review_lenses")
    if lenses is not None:
        if not isinstance(lenses, list):
            issues.append("review_lenses 必须是字符串数组")
        else:
            bad = [x for x in lenses if x not in VALID_LENSES]
            if bad:
                issues.append(f"存在未知 review_lenses: {', '.join(map(str, bad))}")
    return ("error" if issues else "ok"), issues


def _check_plugin_configs(repo: str | None) -> dict[str, Any]:
    user_path = get_user_config_path()
    u_state, u_issues = _validate_config_file(user_path, "用户级配置")

    repo_issues: list[str] = []
    repo_note = ""
    if repo:
        rp = Path(repo).expanduser() / ".gemini-gpt-flow.json"
        r_state, repo_issues = _validate_config_file(rp, "项目级配置")
        if r_state == "ok":
            repo_note = f"；已加载项目级配置 {rp}"

    all_issues = u_issues + repo_issues
    if all_issues:
        return {
            "id": "plugin_config",
            "title": "插件配置校验（Schema v2）",
            "status": "error",
            "summary": "；".join(all_issues),
            "hint": f"请检查或通过可视化面板重新保存 {user_path}。",
        }

    if u_state == "missing":
        return {
            "id": "plugin_config",
            "title": "插件配置校验（Schema v2）",
            "status": "warn",
            "summary": f"尚未创建用户配置 {user_path}（当前使用内置默认值）{repo_note}",
            "hint": "在可视化面板点击「保存配置」或运行 `scripts/resolve-config.sh --init` 即可生成持久化配置。",
        }

    return {
        "id": "plugin_config",
        "title": "插件配置校验（Schema v2）",
        "status": "ok",
        "summary": f"配置合法：{user_path}{repo_note}",
        "hint": "",
    }


def _check_env_and_effective(repo: str | None) -> dict[str, Any]:
    env_keys = [
        k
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
    ]
    resolver = PLUGIN_ROOT / "scripts" / "resolve-config.sh"
    cmd = [str(resolver), "--phase", "review"]
    if repo:
        cmd.extend(["--repo", repo])
    code, out, err = _run_cmd(cmd)
    if code != 0:
        return {
            "id": "effective_config",
            "title": "生效参数解析",
            "status": "error",
            "summary": f"配置解析失败：{err or out}",
            "hint": "请检查 scripts/resolve-config.sh 执行权限及配置文件语法。",
        }
    try:
        data = json.loads(out)
        summary = f"Review 生效: {data['model']} · {data['reasoning_effort']}（轮次上限 {data['max_review_rounds']}）"
    except Exception:  # noqa: BLE001
        summary = "参数解析正常"

    if env_keys:
        return {
            "id": "effective_config",
            "title": "生效参数解析",
            "status": "warn",
            "summary": f"{summary}；检测到环境变量覆盖：{', '.join(env_keys)}",
            "hint": "环境变量优先级高于可视化面板保存的用户配置，若修改未生效请检查 shell 环境。",
        }
    return {
        "id": "effective_config",
        "title": "生效参数解析",
        "status": "ok",
        "summary": summary,
        "hint": "",
    }


def _check_plugin_integrity() -> dict[str, Any]:
    required_files = [
        PLUGIN_ROOT / "plugin.json",
        PLUGIN_ROOT / "mcp_config.json",
        PLUGIN_ROOT / "rules" / "AGENTS.md",
        PLUGIN_ROOT / "skills" / "gemini-gpt-flow" / "SKILL.md",
        PLUGIN_ROOT / "mcp" / "server.py",
        PLUGIN_ROOT / "ui" / "settings-app.html",
        PLUGIN_ROOT / "scripts" / "resolve-config.sh",
        PLUGIN_ROOT / "scripts" / "snapshot.sh",
        PLUGIN_ROOT / "scripts" / "history.py",
    ]
    missing = [str(p.relative_to(PLUGIN_ROOT)) for p in required_files if not p.is_file()]
    if missing:
        return {
            "id": "plugin_integrity",
            "title": "插件文件与运行时完整性",
            "status": "error",
            "summary": f"缺少必要文件：{', '.join(missing)}",
            "hint": "请重新运行 `./install.sh` 或重新下载最新 Release 包。",
        }
    py_ver = f"Python {sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    return {
        "id": "plugin_integrity",
        "title": "插件文件与运行时完整性",
        "status": "ok",
        "summary": f"{py_ver}，全部核心脚本、MCP 服务与单文件 UI 完整就绪",
        "hint": "",
    }


def _check_git_repo(repo: str | None) -> dict[str, Any] | None:
    if not repo:
        return None
    repo_path = Path(repo).expanduser()
    if not repo_path.is_dir():
        return {
            "id": "git_repo",
            "title": "目标 Git 仓库健康度",
            "status": "error",
            "summary": f"目录不存在：{repo_path}",
            "hint": "请传入有效的业务 Git 仓库根目录。",
        }
    code, top, err = _run_cmd(["git", "rev-parse", "--show-toplevel"], cwd=str(repo_path))
    if code != 0:
        return {
            "id": "git_repo",
            "title": "目标 Git 仓库健康度",
            "status": "warn",
            "summary": f"不是 Git 仓库（{err or '无法执行 git rev-parse'}）",
            "hint": "非 Git 目录将无法使用快照回滚与 git diff 验收。",
        }
    _, branch, _ = _run_cmd(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=top)
    _, status_out, _ = _run_cmd(["git", "status", "--porcelain"], cwd=top)
    dirty_cnt = len([ln for ln in status_out.splitlines() if ln.strip()])
    _, wt_out, _ = _run_cmd(["git", "worktree", "list"], cwd=top)
    wt_cnt = len([ln for ln in wt_out.splitlines() if ln.strip()])
    return {
        "id": "git_repo",
        "title": "目标 Git 仓库健康度",
        "status": "ok",
        "summary": f"分支 {branch or 'detached'}，未提交变更 {dirty_cnt} 项，Worktree 数 {wt_cnt}",
        "hint": "执行前将自动创建无侵入快照（不污染 git stash list）。" if dirty_cnt else "",
    }


def _check_network() -> dict[str, Any]:
    proxy_vars = {k: os.environ[k] for k in ("https_proxy", "HTTPS_PROXY", "http_proxy", "HTTP_PROXY") if os.environ.get(k)}
    req = urllib.request.Request("https://api.openai.com", method="HEAD")
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:  # noqa: S310
            return {
                "id": "network",
                "title": "网络与代理连通性",
                "status": "ok",
                "summary": f"api.openai.com 可达（HTTP {resp.status}）",
                "hint": "",
            }
    except urllib.error.HTTPError as he:
        # 401/403/404/421 means TCP + TLS reached api.openai.com successfully
        return {
            "id": "network",
            "title": "网络与代理连通性",
            "status": "ok",
            "summary": f"api.openai.com TLS 握手成功（HTTP {he.code}）",
            "hint": "",
        }
    except Exception as exc:  # noqa: BLE001
        proxy_note = f"当前代理环境变量: {proxy_vars}" if proxy_vars else "未设置 https_proxy 环境变量"
        return {
            "id": "network",
            "title": "网络与代理连通性",
            "status": "warn",
            "summary": f"无法直连 api.openai.com：{exc}（{proxy_note}）",
            "hint": "如本机使用代理软件，请确认终端已配置 https_proxy 或代理 TUN 规则放行。",
        }


def run_doctor(repo: str | None = None, check_network: bool = False) -> dict[str, Any]:
    checks = [
        _check_codex_cli(),
        _check_codex_auth_and_defaults(),
        _check_plugin_configs(repo),
        _check_env_and_effective(repo),
        _check_plugin_integrity(),
    ]
    git_check = _check_git_repo(repo)
    if git_check:
        checks.append(git_check)
    if check_network:
        checks.append(_check_network())

    counts = {
        "ok": sum(1 for c in checks if c["status"] == "ok"),
        "warn": sum(1 for c in checks if c["status"] == "warn"),
        "error": sum(1 for c in checks if c["status"] == "error"),
    }
    overall = "error" if counts["error"] else ("warn" if counts["warn"] else "ok")
    return {
        "overall": overall,
        "counts": counts,
        "checks": checks,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Environment diagnostics for gemini-gpt-flow")
    parser.add_argument("--repo", default="", help="Optional target git repository path")
    parser.add_argument("--check-network", action="store_true", help="Also probe network reachability to api.openai.com")
    parser.add_argument("--format", choices=("json", "text"), default="text", help="Output format")
    args = parser.parse_args()

    result = run_doctor(repo=args.repo.strip() or None, check_network=args.check_network)
    if args.format == "json":
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        icons = {"ok": "✓", "warn": "!", "error": "✗"}
        print(f"Gemini × GPT Flow Doctor — 总体状态: {result['overall'].upper()} "
              f"(ok={result['counts']['ok']}, warn={result['counts']['warn']}, error={result['counts']['error']})\n")
        for c in result["checks"]:
            print(f"[{icons.get(c['status'], '?')}] {c['title']}: {c['summary']}")
            if c.get("hint"):
                print(f"    -> 建议: {c['hint']}")
    sys.exit(1 if result["overall"] == "error" else 0)


if __name__ == "__main__":
    main()
