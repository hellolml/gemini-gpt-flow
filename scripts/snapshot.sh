#!/usr/bin/env bash
set -euo pipefail

# Non-intrusive pre-execution safety snapshot & rollback + optional worktree isolation.
# Uses `git stash create` (dangling tree object) so it NEVER pollutes the user's `git stash list`.

HISTORY_ROOT="${GEMINI_GPT_FLOW_HISTORY_DIR:-${HOME}/.gemini/config/gemini-gpt-flow-history}"

usage() {
  cat <<'EOF'
Usage:
  snapshot.sh create  --repo <dir> [--run-id <id>]
  snapshot.sh restore --run-id <id> [--repo <dir>]
  snapshot.sh show    --run-id <id>
  snapshot.sh worktree-create  --repo <dir> --run-id <id>
  snapshot.sh worktree-cleanup --repo <dir> --path <worktree_dir>
EOF
}

if [ $# -lt 1 ]; then
  usage >&2
  exit 1
fi

CMD="$1"
shift

REPO=""
RUN_ID=""
WT_PATH=""

while [ $# -gt 0 ]; do
  case "$1" in
    --repo) REPO="${2:-}"; shift 2 ;;
    --run-id) RUN_ID="${2:-}"; shift 2 ;;
    --path) WT_PATH="${2:-}"; shift 2 ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; exit 1 ;;
  esac
done

case "${CMD}" in
  create)
    [ -n "${REPO}" ] || { echo "--repo is required" >&2; exit 1; }
    REPO_TOP="$(git -C "${REPO}" rev-parse --show-toplevel)"
    if [ -z "${RUN_ID}" ]; then
      RUN_ID="$(date +%Y%m%d-%H%M%S)-$$"
    fi
    RUN_DIR="${HISTORY_ROOT}/runs/${RUN_ID}"
    mkdir -p "${RUN_DIR}"

    HEAD_SHA="$(git -C "${REPO_TOP}" rev-parse HEAD 2>/dev/null || echo "")"
    BRANCH="$(git -C "${REPO_TOP}" rev-parse --abbrev-ref HEAD 2>/dev/null || echo "HEAD")"
    # Dangling commit object capturing staged + unstaged tracked changes without touching stash@{0}
    STASH_OID="$(git -C "${REPO_TOP}" stash create || true)"

    python3 - "${REPO_TOP}" "${RUN_ID}" "${HEAD_SHA}" "${BRANCH}" "${STASH_OID}" "${RUN_DIR}/snapshot.json" <<'PY'
import json, subprocess, sys
from datetime import datetime, timezone

repo_top, run_id, head_sha, branch, stash_oid, out_path = sys.argv[1:7]

def git_lines(*args):
    out = subprocess.check_output(["git", "-C", repo_top, *args], text=True)
    return [line for line in out.splitlines() if line]

untracked = git_lines("ls-files", "--others", "--exclude-standard")
staged = git_lines("diff", "--cached", "--name-only")
unstaged = git_lines("diff", "--name-only")

snap = {
    "run_id": run_id,
    "created_at": datetime.now(timezone.utc).isoformat(),
    "repo": repo_top,
    "branch": branch,
    "head_sha": head_sha,
    "stash_oid": stash_oid or None,
    "baseline_untracked": untracked,
    "baseline_staged": staged,
    "baseline_unstaged": unstaged,
}
with open(out_path, "w", encoding="utf-8") as f:
    json.dump(snap, f, ensure_ascii=False, indent=2)
    f.write("\n")
print(json.dumps(snap, ensure_ascii=False, indent=2))
PY
    ;;

  show)
    [ -n "${RUN_ID}" ] || { echo "--run-id is required" >&2; exit 1; }
    SNAP_FILE="${HISTORY_ROOT}/runs/${RUN_ID}/snapshot.json"
    [ -f "${SNAP_FILE}" ] || { echo "Snapshot not found: ${SNAP_FILE}" >&2; exit 1; }
    cat "${SNAP_FILE}"
    ;;

  restore)
    [ -n "${RUN_ID}" ] || { echo "--run-id is required" >&2; exit 1; }
    SNAP_FILE="${HISTORY_ROOT}/runs/${RUN_ID}/snapshot.json"
    [ -f "${SNAP_FILE}" ] || { echo "Snapshot not found: ${SNAP_FILE}" >&2; exit 1; }

    python3 - "${SNAP_FILE}" "${REPO}" <<'PY'
import json, os, shutil, subprocess, sys

snap_file, repo_override = sys.argv[1:3]
snap = json.load(open(snap_file, "r", encoding="utf-8"))
repo = repo_override or snap["repo"]
head_sha = snap.get("head_sha") or ""
stash_oid = snap.get("stash_oid")
baseline_untracked = set(snap.get("baseline_untracked") or [])

def run_git(*args):
    # Keep stdout clean for machine-readable JSON result
    subprocess.run(["git", "-C", repo, *args], check=True, stdout=sys.stderr)

# 1. Remove ONLY newly created untracked files (keep user's baseline untracked files untouched)
cur_untracked = subprocess.check_output(
    ["git", "-C", repo, "ls-files", "--others", "--exclude-standard"], text=True
).splitlines()
removed_untracked = []
repo_real = os.path.realpath(repo)
for rel in cur_untracked:
    if rel and rel not in baseline_untracked:
        abs_path = os.path.join(repo, rel)
        if os.path.isdir(abs_path) and not os.path.islink(abs_path):
            shutil.rmtree(abs_path)
        elif os.path.lexists(abs_path):
            os.unlink(abs_path)
        removed_untracked.append(rel)
        # Prune now-empty parent directories created by Codex (never the repo root)
        parent = os.path.dirname(abs_path)
        while parent and os.path.realpath(parent) != repo_real and os.path.realpath(parent).startswith(repo_real + os.sep):
            try:
                os.rmdir(parent)
            except OSError:
                break
            parent = os.path.dirname(parent)

# 2. Reset tracked files back to baseline HEAD
if head_sha:
    run_git("reset", "--hard", head_sha)

# 3. Re-apply user's baseline tracked changes (staged & unstaged) from dangling stash object
if stash_oid:
    run_git("stash", "apply", "--index", stash_oid)

result = {
    "restored": True,
    "run_id": snap["run_id"],
    "repo": repo,
    "head_sha": head_sha,
    "reapplied_baseline_changes": bool(stash_oid),
    "removed_new_untracked_files": removed_untracked,
}
print(json.dumps(result, ensure_ascii=False, indent=2))
PY
    ;;

  worktree-create)
    [ -n "${REPO}" ] || { echo "--repo is required" >&2; exit 1; }
    [ -n "${RUN_ID}" ] || RUN_ID="$(date +%Y%m%d-%H%M%S)-$$"
    REPO_TOP="$(git -C "${REPO}" rev-parse --show-toplevel)"
    WT_DIR="/tmp/gemini-gpt-flow-wt/${RUN_ID}"
    mkdir -p "$(dirname "${WT_DIR}")"
    git -C "${REPO_TOP}" worktree add --detach "${WT_DIR}" HEAD >/dev/null
    python3 - "${REPO_TOP}" "${WT_DIR}" "${RUN_ID}" <<'PY'
import json, sys
print(json.dumps({
    "run_id": sys.argv[3],
    "repo": sys.argv[1],
    "worktree_path": sys.argv[2],
    "note": "Do NOT run git commit inside sandboxed Codex in this worktree; export diff and apply in main repo via host agent."
}, ensure_ascii=False, indent=2))
PY
    ;;

  worktree-cleanup)
    [ -n "${REPO}" ] && [ -n "${WT_PATH}" ] || { echo "--repo and --path are required" >&2; exit 1; }
    REPO_TOP="$(git -C "${REPO}" rev-parse --show-toplevel)"
    git -C "${REPO_TOP}" worktree remove --force "${WT_PATH}"
    echo "Removed worktree: ${WT_PATH}"
    ;;

  *)
    echo "Unknown command: ${CMD}" >&2
    usage >&2
    exit 1
    ;;
esac
