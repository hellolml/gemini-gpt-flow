---
name: gemini-gpt-flow
description: Gemini × GPT 双模型协同开发编排技能（基于 Antigravity × Codex CLI）。Gemini 站前台负责沟通、规划、假阳性过滤、人话转译与验收；GPT（Codex）站后台负责红队只读审查、根因诊断与沙箱落地。支持完整闭环模式（@gemini-gpt-flow）与口语触发的直通模式（让 Codex 帮我审/查/改…，含审核、先审后执行、纯执行、救急诊断 4 条子路径），并提供可视化配置、环境体检、无侵入快照回滚、运行看板、会话续跑/转交终端与前后端域路由。
---

# Gemini × GPT Flow 协同编排指南（v0.4.0）

**分工原则**：Gemini（Antigravity 主控端）好聊但落地不够严谨 → 站前台；GPT（Codex CLI）能干但不说人话 → 站后台。所有 Codex 输出必须经 Gemini 核验与人话转译后才呈现给用户。

插件根目录（下文记作 `$GGF`）：`~/.gemini/config/plugins/gemini-gpt-flow`
本插件 MCP 服务：`gemini-gpt-flow_settings`（工具：`open_settings`、`get_config`、`save_config`、`run_doctor`、`list_runs`、`get_run_detail`、`record_run`）。MCP 不可用时，用 `$GGF/scripts/` 下的同名脚本兜底。

---

## 一、入口路由（先判断意图，再选模式）

| 用户意图 | 典型说法 | 进入 |
| :--- | :--- | :--- |
| 新功能 / 跨模块重构 / 高风险改造 | `@gemini-gpt-flow 帮我重构 xxx` | **完整闭环模式**（第三节） |
| 只审代码不写代码 | `让 Codex 帮我审一下当前改动` / `对比 main 审一下` / `审一下最近一次 commit` | **直通 · A 审核**（第四节） |
| 已有方案，先防坑再实现 | `让 Codex 先审一下这个方案再实现：…` | **直通 · B 先审后执行** |
| 方案明确，直接干 | `让 Codex 直接帮我改 xxx` / `按下面方案让 Codex 实现` | **直通 · C 纯执行** |
| 卡 Bug / 单测偶发失败 / 死循环 | `让 Codex 帮我排查/救急：xxx` | **直通 · D 救急诊断** |
| 配置 | `@gemini-gpt-flow 配置` / `打开设置面板` | **工具模式 · 配置**（第五节） |
| 体检 | `@gemini-gpt-flow 体检` | **工具模式 · 体检** |
| 查历史 | `看下最近的互审记录` / `打开运行看板` | **工具模式 · 运行看板** |
| 反悔 | `回滚刚才 Codex 的改动` | **工具模式 · 回滚** |
| 续跑 / 接管 | `继续上次任务` / `转交终端` | **工具模式 · 续跑与转交** |

意图不明确时，用 1 个简短问题确认，不要猜。

---

## 二、公共机制（所有调用 Codex 的路径都必须遵守）

### 1. 先解析配置（禁止硬编码模型与强度）
```bash
REPO="<repo_root>"
REVIEW_FLAGS="$($GGF/scripts/resolve-config.sh --phase review --repo "$REPO" --format args)"
EXEC_FLAGS="$($GGF/scripts/resolve-config.sh --phase exec --repo "$REPO" --format args)"
DIFF_REVIEW_FLAGS="$($GGF/scripts/resolve-config.sh --phase diff-review --repo "$REPO" --format args)"
LENS_PROMPT="$($GGF/scripts/resolve-config.sh --phase review --repo "$REPO" --format prompt-lenses)"
CFG_JSON="$($GGF/scripts/resolve-config.sh --phase exec --repo "$REPO")"   # 含 safety / session / routing / history
```
- 用户当次口头指定的模型/强度/轮次/审查视角，用 `--model` / `--effort` / `--max-rounds` / `--lenses a,b` 传入（最高优先级）。
- 用户说「可续传模式」时追加 `--persistent`。
- 向用户汇报阶段进展时注明实际使用的模型与强度。

### 2. 权限与并发隔离（强制）
- 审核、诊断：固定 `-s read-only`。
- 写代码：仅在人工确认后的执行阶段（S3）使用 `-s workspace-write`。
- 严禁 `--dangerously-bypass-approvals-and-sandbox` 与 `-s danger-full-access`（除非用户知悉风险后书面要求）。
- **同一仓库禁止并发多个写模式 Codex 进程**。
- 每次调用必须带 `-C "$REPO"`。

### 3. 执行前安全快照（S3 前，`safety.auto_snapshot=true` 时必做）
```bash
RUN_ID="$(date +%Y%m%d-%H%M%S)-<short-slug>"
$GGF/scripts/snapshot.sh create --repo "$REPO" --run-id "$RUN_ID"
```
- 基于 `git stash create` 生成悬空对象，**不污染用户 `git stash list`**，并记录基线 untracked 文件。
- **`safety.isolation_mode=worktree` 时**：
  1. `$GGF/scripts/snapshot.sh worktree-create --repo "$REPO" --run-id "$RUN_ID"` 获得 `worktree_path`；
  2. Codex 以 `-C "<worktree_path>" -s workspace-write` 执行，Prompt 中**明确禁止 `git commit`**（避免 macOS 沙箱无法写主仓 `.git/worktrees/` 锁文件）；
  3. 验收通过后由主控端在 worktree 内 `git diff HEAD --binary`（含新增文件需先 `git add -N .`）并在主仓 `git apply`；
  4. `$GGF/scripts/snapshot.sh worktree-cleanup --repo "$REPO" --path "<worktree_path>"`。

### 4. 假阳性过滤协议（所有 Codex 审查输出都必须过一遍）
对 Codex 报出的每条 `[BLOCKER]` / `[MAJOR]`，Gemini 必须打开真实源码核对调用链、上游校验、锁、事务与框架约束，再归为三类用人话汇报：
- **✅ 实锤真问题**：文件:行号、触发条件、实际后果、修复建议；
- **⚠️ 待业务确认**：需要用户拍板的取舍；
- **❌ 假阳性已过滤**：折叠简述误报原因与源码证据。
**禁止**把原始审稿日志直接甩给用户。

### 5. 过程文件与运行看板
- 过程文件（`codex-plan.md`、`codex-review-r<N>.md`、`gemini-review.md`、`rescue-brief.md`）写入 `/tmp/gemini-gpt-flow/<RUN_ID>/` 或会话 scratch 目录，**绝不提交到业务仓库**。
- 任务结束（无论成功、失败或用户中止）且 `history.enabled=true` 时，调用 MCP `record_run`（或 `$GGF/scripts/history.py record ...`）写入运行看板：`run_id`、`mode`（`full-loop` / `direct-review` / `direct-plan-exec` / `direct-exec` / `direct-rescue`）、`repo`、`title`、`status`、`model`、`reasoning_effort`、`review_rounds`、`duration_seconds`、`verified_issues`、`filtered_false_positives`、`session_id`、`snapshot_run_id`、`summary` 及方案/审稿 markdown 正文。

### 6. 可恢复会话（`session.persistent=true` 时）
- 解析出的参数会自动省略 `--ephemeral`。
- 调用时追加 `--json`，从事件流中提取会话 ID（`thread_id` / `session_id` 字段），写入运行看板 `session_id`。
- 未开启时保持 `--ephemeral`，运行看板中 `session_id` 为空。

### 7. 标准命令模板
**只读审查 / 诊断：**
```bash
eval "codex exec -C \"$REPO\" -s read-only ${REVIEW_FLAGS} -o \"$WORK/codex-review-r1.md\" -" <<EOF
<红队或诊断 Prompt>
$LENS_PROMPT
EOF
```
**受控执行：**
```bash
eval "codex exec -C \"$REPO\" -s workspace-write ${EXEC_FLAGS} -o \"$WORK/codex-exec-summary.md\" -" <<'EOF'
请严格按照已批准方案完成修改与必要测试：不得扩大范围；改动最小可回滚；完成后运行相关测试；最终列出修改文件、关键改动、验证命令与结果、遗留风险。
<方案内容>
EOF
```
**未提交变更复核（可选）：**
```bash
(cd "$REPO" && eval "codex exec review --uncommitted ${DIFF_REVIEW_FLAGS} -o \"$WORK/codex-uncommitted-review.md\"")
```
`codex exec review` 也支持 `--base <branch>` 与 `--commit <sha>`。

---

## 三、完整闭环模式（`@gemini-gpt-flow` + 开发任务）

1. **Gemini 规划**：读真实代码，写 `codex-plan.md`（目标与非目标、现状与约束、逐文件改动、边界与风险含回滚思路、验收命令）。
   - **`routing.enabled=true` 时**：为每个子任务标注 `[Frontend / UI]`（组件、样式、交互、文案、静态资源 → Gemini 主写 + Codex 只读审）或 `[Backend / Core]`（服务端逻辑、并发、数据库、算法、安全 → Codex 沙箱落地 + Gemini 验收），并给出分工表。
   - **【门禁 1】** 展示方案要点与风险，**暂停等用户拍板**；有意见则修订后再确认。
2. **互审对抗（≤ `max_review_rounds` 轮）**：
   - 2a. Codex 只读审方案（注入 `$LENS_PROMPT`，要求按 BLOCKER/MAJOR/MINOR 输出并给出 `VERDICT: APPROVED` 或 `VERDICT: CHANGES_REQUESTED`）。
   - 2b. Gemini 按假阳性过滤协议逐条复核，写 `gemini-review.md`，同步修订方案。
   - **【门禁 2】** 人话汇报（Codex 发现了什么 / 实际后果 / Gemini 判断 / 方案怎么调 / 需要你拍板什么），**暂停等用户确认**。未收敛且未超轮次 → 回 2a；超轮次或遇到高风险取舍 → 整理选项交用户直接拍板。
3. **执行（S3）**：确认无其他写模式 Codex 进程 → 打快照（或建 worktree）→ Codex 按方案落地。路由开启时按域**串行**执行：前端子任务由 Gemini 直接写，后端子任务交 Codex。
4. **Gemini 验收**：亲自 `git status` / `git diff` 对照方案；亲自运行测试/构建/lint；可选 `codex exec review --uncommitted`；轻微问题直接修，较大问题回退 Codex 修后重验。
5. **汇报与记录**：改动清单、核心变更、实际模型/强度、验证命令与结果、快照 `RUN_ID`（提示可回滚）；写入运行看板（mode=`full-loop`）。

---

## 四、直通模式（点名 Codex 即触发）

### A. 审核（红队只读审查）—— mode=`direct-review`
1. 识别审查范围：未提交改动（默认）/ `--base <branch>` / `--commit <sha>` / 用户指定的文件或方案。
2. Codex 以 `-s read-only` 执行红队审查，Prompt 要求「假设代码存在隐蔽缺陷」，注入 `$LENS_PROMPT`（用户口头点名的视角用 `--lenses` 覆盖）。可直接用 `codex exec review` 或自定义 `codex exec` 只读 Prompt。
3. Gemini 执行**假阳性过滤协议**，按 ✅ / ⚠️ / ❌ 三栏人话汇报。
4. 询问后续：仅保留报告 / Gemini 顺手小修 / 转 S3 交 Codex 修复（转修复时先打快照）。
5. 记录到运行看板（记录 `verified_issues` 与 `filtered_false_positives`）。

### B. 先审后执行 —— mode=`direct-plan-exec`
1. 将用户方案整理为 `codex-plan.md`（忠实保留用户决策，只补路径、步骤、验收命令）。
2. Codex 只读审核：`APPROVED` 且无阻塞 → 直接进 S3；发现阻塞/高风险 → 人话转译后**暂停等用户拍板**。
3. 打快照 → S3 执行 → 轻量验收（`git diff` + 关键测试 + 可选 uncommitted review）→ 记录到运行看板。

### C. 纯执行 —— mode=`direct-exec`
1. 整理方案 → 打快照 → S3 执行 → 轻量验收 → 记录到运行看板。

### D. 救急诊断 —— mode=`direct-rescue`
1. Gemini 整理 `rescue-brief.md`：复现命令、真实报错日志、相关文件路径、环境信息、**已尝试且无效的排查方向**。
2. Codex 以 `-s read-only` 独立定位根因，要求输出：根因与因果链证据、最小修复方案、验证方式；**禁止直接改代码**。
3. Gemini 核验因果链（必要时补跑复现命令），人话汇报「真正原因 + 怎么修 + 风险」→ **用户拍板**。
4. 确认后打快照 → 修复（小改 Gemini 直接改，较大改动交 Codex S3）→ 复跑复现命令与测试 → 记录到运行看板。

---

## 五、工具模式

### 1. 配置
- **可视化面板**：调用 MCP `open_settings`（可传 `tab: "settings"`）。用户也可从 Antigravity 左侧栏或右侧 `+` 菜单打开 `Gemini × GPT Flow`。
- **对话点选向导**：先 `get_config` 展示当前生效配置，再用 `ask_question` 一次提问：
  - Q1 默认模型：`gpt-6.2-sol` / `gpt-5.4` / `gpt-5.3-codex` / `auto（跟随本机 Codex）`
  - Q2 默认推理强度：`xhigh` / `high` / `medium` / `low` / `auto`
  - Q3 审核与执行策略：`统一` / `审 xhigh + 写 high` / `审 xhigh + 写 medium`
  - Q4 专项审查视角（多选）：安全与鉴权 / 并发与幂等 / 数据库迁移 / API 兼容性 / 性能与资源
  - Q5 工程开关（多选）：执行前自动快照 / Worktree 隔离 / 可恢复会话 / 前后端域路由
  - 然后调用 `save_config` 保存，展示保存路径与两阶段生效参数。

### 2. 体检
调用 MCP `run_doctor`（传 `repo`，用户提到网络问题时 `check_network: true`），或运行 `$GGF/scripts/doctor.py --repo "$REPO"`。按 ✓ / ! / ✗ 汇总，并逐条给出修复建议。也可 `open_settings` 并传 `tab: "doctor"`。

### 3. 运行看板
调用 `list_runs` 列出最近记录（可按 `repo` / `mode` 过滤），`get_run_detail` 查看方案、Gemini 转译与 Codex 原始审稿。也可 `open_settings` 并传 `tab: "history"`。

### 4. 回滚
1. 从运行看板或本轮上下文找到对应 `snapshot_run_id`（未指定时取当前仓库最近一次含快照的记录）。
2. 先展示将被撤销的改动（`git status` / `git diff --stat`）以及将删除的新增文件，**获得用户明确确认**。
3. 执行 `$GGF/scripts/snapshot.sh restore --run-id "<id>"`：删除执行后新增的 untracked 文件 → 还原到基线 HEAD → 重新应用用户执行前已有的未提交改动。
4. 汇报还原结果，并更新运行看板 `status=rolled_back`。

### 5. 续跑与转交终端
- **续跑**：`$GGF/scripts/history.py latest-session --repo "$REPO"` 找到最近的 `session_id`，执行 `codex exec resume <session_id>`（附上「继续完成剩余步骤并汇报」的提示），完成后照常验收与记录。
- **转交终端**：输出 `codex resume <session_id>` 与当前进度摘要，用户粘贴即可在原生 Codex CLI 接管。
- 若无可用 `session_id`，说明需开启「可恢复会话」后下次任务才可续跑。

---

## 六、必须暂停等待人工拍板的节点
1. 完整闭环初版方案产出后；
2. 每次互审经 Gemini 转译后；
3. 需求歧义、实质分歧、超轮次未收敛、高风险/不可逆取舍；
4. 直通先审或救急诊断发现阻塞/高风险时；
5. 执行回滚之前。

## 七、工程纪律
- 只读与可写严格分离，同仓单写。
- 配置透明，不暗中覆盖用户偏好。
- 不盲从也不护短，一切以真实代码为准。
- 「已完成 / 已通过」必须有真实 `git diff` 与命令输出支撑。
- 最小必要改动，清理临时文件，保持业务仓库整洁。
