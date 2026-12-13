---
name: gemini-gpt-flow
description: Gemini × GPT 双模型协同开发与对抗互审编排技能（基于 Antigravity × Codex CLI）。支持完整闭环模式（Gemini 规划 + 人工审核 -> Codex/GPT ⇄ Gemini 多轮互审对抗与人话转译 + 人工审核 -> Codex 隔离执行 -> Gemini 验收）与直通执行模式（先审后执行 / 纯直通 + 轻量验收），支持多层级可配置的 GPT 模型与推理强度，并强制只读/可写权限隔离与同仓库串行写约束。
---

# Gemini × GPT Flow 协同编排指南

本技能定义 **Gemini（Antigravity 主控端）** 与 **GPT（通过 Codex CLI 协作 Agent）** 双模型协同开发的标准编排流程、可配置运行参数、权限隔离与全过程人工审核门禁。

## 一、入口路由与双运行模式选择

进入本技能后，首先判断用户意图：

### 0. 配置模式（可视化面板 + 对话点选向导）
当用户表达「配置 / 设置 / 修改模型或推理强度 / 查看当前配置 / 打开设置面板」等意图时（例如 `@gemini-gpt-flow 设置`、`@gemini-gpt-flow 配置`），**仅执行配置流程，不启动代码修改任务**：

1. **优先支持可视化面板（MCP App）**：
   - 若用户要求打开可视化界面、图形设置或直接查看调整，调用本插件 MCP 工具 **`open_settings`**（位于 `gemini-gpt-flow` 插件的 `settings` MCP 服务），在 Antigravity 侧边栏或对话中直接渲染交互式配置面板（用户也可随时从左侧栏或右侧辅助面板 `+` 菜单打开 `Gemini × GPT Flow`）。
2. **对话内点选式配置向导（当用户希望在对话中直接点选，或 MCP 服务未开启时）**：
   - 先调用 `get_config`（或运行 `scripts/resolve-config.sh --phase review` 与 `--phase exec`）读取并简要展示当前生效配置。
   - 使用 `ask_question` 向用户呈现清晰的交互点选卡片（一次提问完成主要选项，不啰嗦）：
     - **Q1. 默认 GPT 模型**：`gpt-6.2-sol` / `gpt-5.4` / `gpt-5.3-codex` / `auto（跟随本机 ~/.codex/config.toml 默认）`（用户亦可在 Other 输入任意模型名）
     - **Q2. 默认推理强度（`model_reasoning_effort`）**：`xhigh（最强推理，推荐用于审查）` / `high` / `medium` / `low` / `auto（跟随本机默认）`
     - **Q3. 审核与执行阶段策略**：`统一使用上述配置` / `审核 xhigh + 执行 high（推荐：审得严、写得快）` / `审核 xhigh + 执行 medium`
     - **Q4. 最大互审对抗轮次**：`3 轮（推荐）` / `2 轮` / `4 轮`
   - 收集用户选择后，优先调用 MCP 工具 **`save_config`**（若不可用则直接写入 `~/.gemini/config/gemini-gpt-flow.json`），最后展示保存路径与审核/执行两阶段的最终生效参数预览。

### 1. 研发协同双运行模式
确认不是配置请求后，根据用户指令确定开发运行模式（若用户未明确说明，用 1 个简短问题确认即可）：

1. **完整闭环模式**（默认用于 `@gemini-gpt-flow` 发起的新需求、跨模块改造、复杂或高风险任务）：
   `1. Gemini 规划 (+人审)` → `2. Codex(GPT) ⇄ Gemini 互审对抗（每次人话转译 + 人审，直至一致）` → `3. Codex(GPT) 隔离执行` → `4. Gemini 验收`
2. **直通执行模式**（适用于用户已有现成方案并要求交给 Codex / GPT 执行，跳过规划与多轮对抗）：
   先整理方案到 `codex-plan.md`，再按用户偏好走以下两条子路径之一：
   - **先审后执行**：先让 Codex（GPT）只读审一遍方案（`-s read-only`）再决定是否执行。
   - **纯直通执行**：跳过方案审核，直接交 Codex（GPT）执行。
   - 两条子路径均默认保留**轻量 Gemini 验收**（核查 `git diff` + 实测输出 + 可选 `codex exec review --uncommitted`）。

---

## 二、可配置的 Codex 运行参数与隔离机制

### 1. 模型、推理强度与轮次解析（禁止写死，必须先解析配置）

**每次调用 Codex 前，必须先解析当前生效的配置**，并在向用户汇报阶段进展时注明实际使用的模型与推理强度。

配置按以下优先级生效（从高到低）：
1. **当次对话显式指定**（最高优先级）：用户在当前对话直接指定模型、推理强度（如 `low` / `medium` / `high` / `xhigh` / `auto`）或最大轮次（支持分别指定审核阶段和执行阶段）。
2. **环境变量**：
   - 通用：`GEMINI_GPT_FLOW_MODEL`、`GEMINI_GPT_FLOW_REASONING_EFFORT`、`GEMINI_GPT_FLOW_MAX_REVIEW_ROUNDS`
   - 分阶段覆盖：`GEMINI_GPT_FLOW_REVIEW_MODEL` / `GEMINI_GPT_FLOW_REVIEW_EFFORT`、`GEMINI_GPT_FLOW_EXEC_MODEL` / `GEMINI_GPT_FLOW_EXEC_EFFORT`
3. **项目级配置文件**：`<repo_root>/.gemini-gpt-flow.json`
4. **用户级持久化配置**：`~/.gemini/config/gemini-gpt-flow.json`（插件升级时自动保留）
5. **内置默认兜底**：`model = "gpt-6.2-sol"`、`reasoning_effort = "xhigh"`、`max_review_rounds = 3`

> **特殊值 `"auto"` / `"default"`**：
> - `model` 设为 `"auto"` 时省略 `-m` 参数，自动沿用用户本机 `~/.codex/config.toml` 的默认模型；
> - `reasoning_effort` 设为 `"auto"` 时省略 `-c model_reasoning_effort=...`。

**优先使用插件自带的配置解析脚本获取精确参数**（插件路径通常位于 `~/.gemini/config/plugins/gemini-gpt-flow/scripts/resolve-config.sh`）：

```bash
# 查看当前生效的完整配置与来源（JSON）
~/.gemini/config/plugins/gemini-gpt-flow/scripts/resolve-config.sh \
  --phase review \
  --repo "<repo_root>"

# 直接获取可直接拼入 codex exec 的安全参数串（若用户当次有指定，传入 --model / --effort）
REVIEW_FLAGS="$(~/.gemini/config/plugins/gemini-gpt-flow/scripts/resolve-config.sh --phase review --repo "<repo_root>" --format args)"
EXEC_FLAGS="$(~/.gemini/config/plugins/gemini-gpt-flow/scripts/resolve-config.sh --phase exec --repo "<repo_root>" --format args)"
DIFF_REVIEW_FLAGS="$(~/.gemini/config/plugins/gemini-gpt-flow/scripts/resolve-config.sh --phase diff-review --repo "<repo_root>" --format args)"
```

> 若用户希望永久修改默认模型或强度，可帮其运行 `resolve-config.sh --init` 生成 `~/.gemini/config/gemini-gpt-flow.json` 并按需修改，切勿擅自硬编码改动插件源码。

### 2. 权限与并发隔离（强制）
- **审核阶段固定只读**：任何方案审核或代码审查都必须固定 `-s read-only`，严禁授予写权限。
- **执行阶段才开启可写**：仅在方案经过人工确认进入执行阶段（S3）时，才使用 `-s workspace-write`。
- **禁止绕过沙箱**：严禁使用 `--dangerously-bypass-approvals-and-sandbox` 或 `-s danger-full-access`（除非用户在知悉风险后显式书面要求）。
- **同仓库禁止并发写**：**同一 Git 仓库绝对禁止并发运行多个 `-s workspace-write` 的 Codex 进程**。多任务必须串行执行，或使用独立 `git worktree` / `--worktree` 物理隔离。
- **显式指定工作目录**：每次调用必须传入 `-C <repo_root>`，避免路径漂移。
- **强制非持久化会话**：所有调用始终携带 `--ephemeral`（`codex exec` 额外携带 `--color never`）。

### 3. 临时过程文件管理
- 过程文件包括 `codex-plan.md`（实施方案）与 `gemini-review.md`（Gemini 审评与人话转译记录），以及可选的 `codex-review.md`（Codex 原始审核输出）。
- 默认存放在当前会话的临时/产物目录（例如会话 Artifact 目录下的 `scratch/`，或 `/tmp/gemini-gpt-flow/<task-id>/`），**绝不允许把这些过程文件误提交到目标业务仓库**。若因上下文需要临时放在仓库内，必须在验收阶段清理干净并确认 `git status` 无残留。

### 4. 标准命令模板

**只读审核模板（阶段 2a / 直通先审）：**
```bash
REVIEW_FLAGS="$(~/.gemini/config/plugins/gemini-gpt-flow/scripts/resolve-config.sh \
  --phase review --repo "<repo_root>" --format args)"

eval "codex exec -C \"<repo_root>\" -s read-only ${REVIEW_FLAGS} -o \"<work_dir>/codex-review-r<N>.md\" -" <<'EOF'
请作为严格的代码与架构审查专家，结合仓库现有代码只读审阅以下实施方案。
要求：
1. 核对方案中涉及的文件路径、符号、接口假设是否与真实代码一致；
2. 按严重程度列出问题：[BLOCKER] 阻塞漏洞/高风险、[MAJOR] 重要缺陷/遗漏、[MINOR] 可选优化；
3. 若存在方案缺陷，给出具体可执行修改建议；
4. 在末尾明确给出审查结论：VERDICT: APPROVED 或 VERDICT: CHANGES_REQUESTED。

方案文件：<work_dir>/codex-plan.md
（或在此直接附上完整方案内容）
EOF
```

**受控执行模板（阶段 S3）：**
```bash
EXEC_FLAGS="$(~/.gemini/config/plugins/gemini-gpt-flow/scripts/resolve-config.sh \
  --phase exec --repo "<repo_root>" --format args)"

eval "codex exec -C \"<repo_root>\" -s workspace-write ${EXEC_FLAGS} -o \"<work_dir>/codex-exec-summary.md\" -" <<'EOF'
请严格按照已批准的实施方案完成代码修改与必要测试。
要求：
1. 严格遵守方案范围，不得顺手重构无关文件；
2. 保持改动最小、清晰、可回滚；
3. 完成后运行相关测试/构建命令验证改动；
4. 在最终输出中列出：修改文件清单、关键改动说明、实际执行的验证命令与结果、未解决的风险（如有）。

已批准方案：
<粘贴或引用 codex-plan.md 完整内容>
EOF
```

**可选未提交变更审查模板（阶段 4 验收可选）：**
```bash
DIFF_REVIEW_FLAGS="$(~/.gemini/config/plugins/gemini-gpt-flow/scripts/resolve-config.sh \
  --phase diff-review --repo "<repo_root>" --format args)"

(cd "<repo_root>" && eval "codex exec review --uncommitted ${DIFF_REVIEW_FLAGS} -o \"<work_dir>/codex-uncommitted-review.md\"")
```

---

## 三、完整闭环模式执行流程

### 阶段 1：Gemini 规划（生成 `codex-plan.md`）
1. 充分阅读目标仓库相关代码、配置与测试，禁止拍脑袋假设接口或文件位置。
2. 生成结构化的 `codex-plan.md`，至少包含：
   - **任务目标与非目标**（明确边界，防范围蔓延）
   - **现状分析与约束**（引用真实文件路径与关键逻辑）
   - **改动方案与文件清单**（逐文件说明改动点与核心设计）
   - **边界条件、兼容性与风险评估**（含回滚思路）
   - **验收标准与实测命令**（单测、集成测试、构建、lint 等）
3. **【人工审核门禁 1】**：
   - 向用户清晰展示方案核心内容、关键取舍与风险点，**暂停并等待用户拍板**。
   - 若用户提出修改意见 → 修订 `codex-plan.md` 后再次展示确认。
   - 仅在用户明确通过后，才进入阶段 2。

### 阶段 2：Codex(GPT) ⇄ Gemini 互审对抗（上限由 `max_review_rounds` 控制，默认 2~3 轮）
- **2a. Codex 只读审核**：
  - 先解析 `review` 阶段配置，使用只读审核模板调用 Codex（`-s read-only`）审查 `codex-plan.md`。
- **2b. Gemini 审核与人话转译（写 `gemini-review.md` / 修订方案）**：
  - Gemini 结合代码库独立复核 Codex 的每条意见：
    - 区分 **采纳**、**部分采纳**、**驳回（给出代码证据与技术理由）**；
    - 将审查判断写入 `gemini-review.md`，并将确认采纳的改动同步修订到 `codex-plan.md`。
  - **人话转译原则**：严禁把冗长晦涩的原始审查日志直接甩给用户。必须用直白、精炼的中文向用户讲清：
    1. Codex（GPT）发现了什么核心问题（重点标出阻塞项/高风险）；
    2. 这个问题在实际运行中会导致什么后果；
    3. Gemini 的专业判断是什么（同意哪里、不同意哪里、原因是什么）；
    4. 方案准备怎么调整，以及有哪些需要用户拍板的取舍。
- **【人工审核门禁 2】**：
  - 展示人话转译后的双方意见与修订结果，**暂停并等待用户审核**。
  - **分支流转**：
    - 双方尚未一致且需要复审（且未超出 `max_review_rounds`）：按用户指示调整后回到 **2a** 进行下一轮复审。
    - 已达轮次上限仍有实质分歧，或遇到需求歧义/高风险取舍：不再无限拉锯，直接整理清晰选项交由用户拍板。
    - 当**双方一致且人工确认**，或**人工直接拍板**后，进入阶段 3（S3）。

### 阶段 3：Codex(GPT) 执行（S3，`-s workspace-write`）
1. 确认当前仓库没有其他正在运行的写模式 Codex 进程。
2. 确认工作区干净或已记录原有未提交改动，避免混淆 diff。
3. 解析 `exec` 阶段配置，使用受控执行模板调用 Codex（`-s workspace-write`）按批准的 `codex-plan.md` 实施代码改动。
4. 收集 Codex 的执行输出与改动摘要，准备进入阶段 4。

### 阶段 4：Gemini 验收
1. **核查 Diff**：亲自执行 `git status` 和 `git diff`（含新增文件），逐项对照 `codex-plan.md` 检查：
   - 是否完整覆盖方案要求；
   - 是否混入无关改动、调试代码、敏感信息或临时过程文件；
   - 是否存在明显边界漏洞或回归风险。
2. **核验实测输出**：亲自运行（或核对真实终端输出）测试、构建、类型检查或 lint 命令，绝不凭口头声明“已通过”放行。
3. **可选二次审查**：若改动复杂或用户要求，在仓库目录使用 `diff-review` 参数执行 `codex exec review --uncommitted` 做最终 diff 复核。
4. **问题闭环**：
   - 若验收发现问题：明确列出缺陷；轻微问题可直接修复并复测，较大问题回退给 Codex 修复后重新走阶段 4 验收。
5. **汇报交付**：向用户清晰汇报最终改动文件清单、核心变更摘要、实际使用的模型/强度配置、实测验证命令与结果，以及任何需要注意的后续事项。

---

## 四、直通执行模式执行流程

当用户已有现成方案并选择直通执行模式时：

1. **整理方案到 `codex-plan.md`**：
   - 忠实保留用户既定决策，仅补全文件路径、清晰步骤与验收命令，不擅自推翻用户方案。
2. **分支执行**：
   - **子路径 A：要求先审方案**
     - 解析 `review` 阶段配置并调用 Codex 只读审核（`-s read-only`）。
     - 若结论为 `APPROVED` 且无阻塞问题 → 直接进入 **S3（Codex 执行）**。
     - 若发现阻塞漏洞或高风险 → 由 Gemini **人话转译**问题与影响，**暂停等待用户拍板**；用户确认（或调整方案）后再进入 **S3**。
   - **子路径 B：纯直通执行**
     - 直接进入 **S3（Codex 执行）**。
3. **轻量 Gemini 验收**：
   - 执行阶段 4 的轻量版：核查 `git status` / `git diff` + 实测关键验证命令 + 按需可选 `codex exec review --uncommitted`。
   - 向用户汇报改动与验证结果。

---

## 五、全过程人工控制与工程原则

### 必须暂停等待人工拍板的 4 类节点
1. 完整闭环模式中，初版 `codex-plan.md` 产出后；
2. 每次 Gemini 审核并人话转译 Codex 意见后；
3. 任何阶段遇到需求歧义、双方实质分歧（或达到 `max_review_rounds` 上限未收敛）以及高风险/不可逆取舍时；
4. 直通先审模式下，Codex 发现阻塞漏洞或高风险问题时。

### 核心工程纪律
- **只读与可写严格分离**：审核永不开写权限，执行严格限定单进程写。
- **配置透明**：实际调用 Codex 前必须先解析配置，不暗中覆盖用户偏好。
- **不盲从也不护短**：Gemini 审核 Codex 意见时必须基于真实代码事实判断，既不无脑附和，也不强行维护原方案。
- **实测为据**：所有“已完成 / 已通过”结论必须有真实 `git diff` 检查与命令执行输出支撑。
- **最小必要改动**：严格按批准方案落地，清理所有临时过程文件，保持仓库整洁。
