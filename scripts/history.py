#!/usr/bin/env python3
"""
Zero-dependency local task history ledger for gemini-gpt-flow.
Stores run metadata and review/plan artifacts under ~/.gemini/config/gemini-gpt-flow-history/
so business git repositories stay completely clean and history survives plugin upgrades.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_MAX_ENTRIES = 50


def get_history_root() -> Path:
    env_dir = os.environ.get("GEMINI_GPT_FLOW_HISTORY_DIR", "").strip()
    if env_dir:
        return Path(env_dir).expanduser()
    return Path.home() / ".gemini" / "config" / "gemini-gpt-flow-history"


def _atomic_write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".ggf-hist-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(content)
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _load_index(root: Path) -> list[dict[str, Any]]:
    idx_file = root / "runs.jsonl"
    if not idx_file.is_file():
        return []
    entries: list[dict[str, Any]] = []
    for line in idx_file.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
            if isinstance(obj, dict) and obj.get("run_id"):
                entries.append(obj)
        except json.JSONDecodeError:
            continue
    return entries


def _save_index(root: Path, entries: list[dict[str, Any]]) -> None:
    content = "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in entries)
    _atomic_write_text(root / "runs.jsonl", content)


def record_run(
    *,
    run_id: str | None = None,
    mode: str = "full-loop",
    repo: str = "",
    title: str = "",
    status: str = "completed",
    model: str = "",
    reasoning_effort: str = "",
    review_rounds: int = 0,
    duration_seconds: float | None = None,
    verified_issues: int | None = None,
    filtered_false_positives: int | None = None,
    session_id: str = "",
    snapshot_run_id: str = "",
    summary: str = "",
    plan_md: str | None = None,
    gemini_review_md: str | None = None,
    codex_review_md: str | None = None,
    max_entries: int = DEFAULT_MAX_ENTRIES,
) -> dict[str, Any]:
    root = get_history_root()
    now_iso = datetime.now(timezone.utc).isoformat()
    rid = (run_id or "").strip() or datetime.now().strftime("%Y%m%d-%H%M%S")
    # Prevent path traversal in run_id
    if not rid or "/" in rid or "\\" in rid or ".." in rid:
        raise ValueError(f"Invalid run_id: {rid}")

    run_dir = root / "runs" / rid
    run_dir.mkdir(parents=True, exist_ok=True)

    meta_path = run_dir / "meta.json"
    existing_meta: dict[str, Any] = {}
    if meta_path.is_file():
        try:
            existing_meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            existing_meta = {}

    repo_clean = repo.strip()
    repo_name = Path(repo_clean).name if repo_clean else existing_meta.get("repo_name", "")

    meta: dict[str, Any] = {
        "run_id": rid,
        "created_at": existing_meta.get("created_at") or now_iso,
        "updated_at": now_iso,
        "mode": mode or existing_meta.get("mode") or "full-loop",
        "repo": repo_clean or existing_meta.get("repo", ""),
        "repo_name": repo_name,
        "title": title.strip() or existing_meta.get("title") or f"{mode} task",
        "status": status or existing_meta.get("status") or "completed",
        "model": model.strip() or existing_meta.get("model", ""),
        "reasoning_effort": reasoning_effort.strip() or existing_meta.get("reasoning_effort", ""),
        "review_rounds": review_rounds if review_rounds is not None else existing_meta.get("review_rounds", 0),
        "duration_seconds": duration_seconds if duration_seconds is not None else existing_meta.get("duration_seconds"),
        "verified_issues": verified_issues if verified_issues is not None else existing_meta.get("verified_issues"),
        "filtered_false_positives": (
            filtered_false_positives
            if filtered_false_positives is not None
            else existing_meta.get("filtered_false_positives")
        ),
        "session_id": session_id.strip() or existing_meta.get("session_id", ""),
        "snapshot_run_id": snapshot_run_id.strip() or existing_meta.get("snapshot_run_id", ""),
        "summary": summary.strip() or existing_meta.get("summary", ""),
    }

    if plan_md is not None:
        _atomic_write_text(run_dir / "codex-plan.md", plan_md)
    if gemini_review_md is not None:
        _atomic_write_text(run_dir / "gemini-review.md", gemini_review_md)
    if codex_review_md is not None:
        _atomic_write_text(run_dir / "codex-review.md", codex_review_md)

    meta["has_plan"] = (run_dir / "codex-plan.md").is_file()
    meta["has_gemini_review"] = (run_dir / "gemini-review.md").is_file()
    meta["has_codex_review"] = (run_dir / "codex-review.md").is_file()
    meta["has_snapshot"] = (run_dir / "snapshot.json").is_file() or bool(meta["snapshot_run_id"])

    _atomic_write_text(meta_path, json.dumps(meta, ensure_ascii=False, indent=2) + "\n")

    # Upsert in runs.jsonl and prune beyond max_entries
    entries = [e for e in _load_index(root) if e.get("run_id") != rid]
    entries.insert(0, meta)
    limit = max(1, int(max_entries or DEFAULT_MAX_ENTRIES))
    overflow = entries[limit:]
    entries = entries[:limit]
    _save_index(root, entries)

    for old in overflow:
        old_id = old.get("run_id", "")
        if old_id and "/" not in old_id and ".." not in old_id:
            shutil.rmtree(root / "runs" / old_id, ignore_errors=True)

    return meta


def list_runs(limit: int = 20, repo: str | None = None, mode: str | None = None) -> dict[str, Any]:
    root = get_history_root()
    entries = _load_index(root)
    if repo and repo.strip():
        target = str(Path(repo.strip()).expanduser())
        entries = [e for e in entries if e.get("repo") == target or e.get("repo_name") == Path(target).name]
    if mode and mode.strip():
        entries = [e for e in entries if e.get("mode") == mode.strip()]
    total = len(entries)
    entries = entries[: max(1, min(limit, 100))]
    return {
        "historyDir": str(root),
        "total": total,
        "runs": entries,
    }


def get_run_detail(run_id: str) -> dict[str, Any]:
    if not run_id or "/" in run_id or "\\" in run_id or ".." in run_id:
        raise ValueError(f"Invalid run_id: {run_id}")
    root = get_history_root()
    run_dir = root / "runs" / run_id
    meta_path = run_dir / "meta.json"
    if not meta_path.is_file():
        raise ValueError(f"Run not found: {run_id}")

    meta = json.loads(meta_path.read_text(encoding="utf-8"))

    def read_opt(name: str, max_chars: int = 120_000) -> str | None:
        p = run_dir / name
        if not p.is_file():
            return None
        txt = p.read_text(encoding="utf-8", errors="replace")
        if len(txt) > max_chars:
            return txt[:max_chars] + "\n\n... [truncated]"
        return txt

    snapshot = None
    snap_path = run_dir / "snapshot.json"
    if snap_path.is_file():
        try:
            snapshot = json.loads(snap_path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            snapshot = None

    session_id = meta.get("session_id") or ""
    return {
        "meta": meta,
        "plan_md": read_opt("codex-plan.md"),
        "gemini_review_md": read_opt("gemini-review.md"),
        "codex_review_md": read_opt("codex-review.md"),
        "snapshot": snapshot,
        "resume_command": f"codex resume {session_id}" if session_id else None,
        "exec_resume_command": f"codex exec resume {session_id}" if session_id else None,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Manage gemini-gpt-flow local run history")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_list = sub.add_parser("list")
    p_list.add_argument("--limit", type=int, default=20)
    p_list.add_argument("--repo", default="")
    p_list.add_argument("--mode", default="")

    p_get = sub.add_parser("get")
    p_get.add_argument("--run-id", required=True)

    p_latest = sub.add_parser("latest-session")
    p_latest.add_argument("--repo", default="")

    p_rec = sub.add_parser("record")
    p_rec.add_argument("--run-id", default="")
    p_rec.add_argument("--mode", default="full-loop")
    p_rec.add_argument("--repo", default="")
    p_rec.add_argument("--title", default="")
    p_rec.add_argument("--status", default="completed")
    p_rec.add_argument("--model", default="")
    p_rec.add_argument("--effort", default="")
    p_rec.add_argument("--rounds", type=int, default=0)
    p_rec.add_argument("--duration", type=float, default=None)
    p_rec.add_argument("--verified-issues", type=int, default=None)
    p_rec.add_argument("--filtered-fp", type=int, default=None)
    p_rec.add_argument("--session-id", default="")
    p_rec.add_argument("--snapshot-run-id", default="")
    p_rec.add_argument("--summary", default="")
    p_rec.add_argument("--plan-file", default="")
    p_rec.add_argument("--gemini-review-file", default="")
    p_rec.add_argument("--codex-review-file", default="")
    p_rec.add_argument("--max-entries", type=int, default=DEFAULT_MAX_ENTRIES)

    args = parser.parse_args()
    if args.cmd == "list":
        print(json.dumps(list_runs(args.limit, args.repo or None, args.mode or None), ensure_ascii=False, indent=2))
    elif args.cmd == "get":
        print(json.dumps(get_run_detail(args.run_id), ensure_ascii=False, indent=2))
    elif args.cmd == "latest-session":
        data = list_runs(limit=50, repo=args.repo or None)
        found = next((r for r in data["runs"] if r.get("session_id")), None)
        print(json.dumps(found or {}, ensure_ascii=False, indent=2))
    elif args.cmd == "record":
        def read_file_opt(p: str) -> str | None:
            if not p:
                return None
            return Path(p).expanduser().read_text(encoding="utf-8", errors="replace")

        meta = record_run(
            run_id=args.run_id or None,
            mode=args.mode,
            repo=args.repo,
            title=args.title,
            status=args.status,
            model=args.model,
            reasoning_effort=args.effort,
            review_rounds=args.rounds,
            duration_seconds=args.duration,
            verified_issues=args.verified_issues,
            filtered_false_positives=args.filtered_fp,
            session_id=args.session_id,
            snapshot_run_id=args.snapshot_run_id,
            summary=args.summary,
            plan_md=read_file_opt(args.plan_file),
            gemini_review_md=read_file_opt(args.gemini_review_file),
            codex_review_md=read_file_opt(args.codex_review_file),
            max_entries=args.max_entries,
        )
        print(json.dumps(meta, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
