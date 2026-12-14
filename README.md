<div align="center">

<img src="assets/banner.jpg" alt="Gemini × GPT Flow - Dual-Model Adversarial Review & Sandboxed Coding Workflow" width="100%" />

# Gemini × GPT Flow

**Gemini × GPT 双模型协同开发工作流（Antigravity + Codex CLI 插件）**

*Gemini talks, plans and verifies. GPT (Codex) red-teams and executes in a sandbox. You decide at every gate.*

[![Release](https://img.shields.io/github/v/release/hellolml/gemini-gpt-flow?style=flat-square&color=10B981&label=Release)](https://github.com/hellolml/gemini-gpt-flow/releases/latest)
[![Antigravity Plugin](https://img.shields.io/badge/Antigravity-Plugin%20%2B%20MCP%20App-38BDF8?style=flat-square)](#-可视化控制台)
[![Codex CLI](https://img.shields.io/badge/Codex%20CLI-Configurable%20Model%20%26%20Effort-6366F1?style=flat-square)](#-配置)
[![License: MIT](https://img.shields.io/badge/License-MIT-F59E0B?style=flat-square)](LICENSE)

[**下载 Release**](https://github.com/hellolml/gemini-gpt-flow/releases/latest) · [**怎么用**](#-开发时怎么触发) · [**核心能力**](#-核心能力) · [**工作流程**](#-工作流程) · [**安装**](#-30-秒安装) · [**FAQ**](#-常见问题)

</div>

---

## 为什么需要 Gemini × GPT Flow？

用过 Gemini 和 GPT（Codex）写代码的开发者，几乎都会感受到两者鲜明的能力反差：

- **Gemini 很好聊，但落地不够严谨**：和人对齐需求、梳理全局架构、把复杂逻辑讲清楚非常丝滑舒服；但纯靠它直接改复杂跨模块代码时，容易在边界条件、细节约束或执行纪律上“掉链子”。
- **GPT（Codex）很能干，但经常“不说人话”**：挑漏洞极其毒辣、工程执行严谨扎实、改代码稳健靠谱；但沟通体验偏生硬晦涩，动不动甩出大段密密麻麻的技术审稿文本，直接和它来回磨方案非常累。
- **无序混用又容易失控**：如果缺乏克制的编排，要么改两行小 bug 也拉起冗长流程白烧 token，要么模型之间自顾自拉锯、没等你拍板就直接把工作区改乱。

**`gemini-gpt-flow`** 的核心理念就是**扬长避短、各司其职**——让 **Antigravity（Gemini）站前台**，让 **Codex CLI（GPT）站后台**：

> **让「好聊的」Gemini 负责需求沟通、全局规划、把 GPT 的硬核意见翻译成人话并在最后严格验收；让「能干的」GPT（Codex）负责只读深度排雷与沙箱严谨落地 —— 日常小活零打扰，关键节点全由你拍板。**

---

## 🗣️ 开发时怎么触发

不用记命令，**说人话就行**。只有两种模式：

### 1. 完整闭环模式 —— 写 `@gemini-gpt-flow`
适合新功能、跨模块重构、高风险改造。

```text
@gemini-gpt-flow 帮我重构订单服务的并发扣减和幂等设计
```

Gemini 规划 →（你拍板）→ Codex 只读挑刺 + Gemini 过滤误报并转成人话 →（你拍板）→ 自动快照 → Codex 沙箱落地 → Gemini 跑测试验收。

### 2. 直通模式 —— 说「让 Codex 帮我……」
只要点名 Codex，就自动走插件的直通模式（统一配置、沙箱隔离、快照、误报过滤、人话转译）：

| 子路径 | 你这么说 | 会发生什么 |
| :--- | :--- | :--- |
| **审核** | `让 Codex 帮我审一下当前改动`<br>`让 Codex 对比 main 做一次红队审查，重点看安全` | Codex 只读红队审查 → Gemini 逐条查源码，分成 ✅实锤 / ⚠️待确认 / ❌误报已过滤 三栏 |
| **先审后执行** | `让 Codex 先审一下这个方案再实现：…` | 无阻塞直接执行；有阻塞先停下来给你讲清楚 |
| **纯执行** | `让 Codex 直接帮我改 xxx` | 快照 → 执行 → 轻量验收 |
| **救急诊断** | `让 Codex 帮我排查，这个单测偶发超时` | Gemini 打包现场与已试过的思路 → Codex 只读找根因 → 你拍板后再修 |

### 3. 工具类口令

| 想做什么 | 你这么说 |
| :--- | :--- |
| 改模型 / 强度 / 审查视角 | `@gemini-gpt-flow 配置` 或 `打开设置面板` |
| 环境体检 | `@gemini-gpt-flow 体检` |
| 看历史互审记录 | `看下最近的互审记录` |
| 反悔 | `回滚刚才 Codex 的改动` |
| 中断后续跑 / 切到终端 | `继续上次任务` / `转交终端` |

> 既没写 `@gemini-gpt-flow`、也没提 Codex 的普通任务，插件**完全不介入**。

---

## ✨ 核心能力

| 能力 | 说明 |
| :--- | :--- |
| **🛡️ 克制的触发门禁** | 完整闭环只认 `@gemini-gpt-flow`；直通模式只认「点名 Codex」；日常任务零打扰，仅在高风险大改前轻声问一次。 |
| **🎯 假阳性过滤 + 人话转译** | Codex 报的每条问题，Gemini 都会对照真实源码复核，误报折叠说明、真问题附文件行号与修复建议。 |
| **🔍 专项审查视角** | 可勾选 安全与鉴权 / 并发与幂等 / 数据库迁移 / API 兼容性 / 性能与资源，并支持团队自定义审查条款。 |
| **🧯 无侵入快照 + 一键回滚** | 执行前用 `git stash create` 留底（**不污染你的 `git stash list`**），回滚时只撤销 Codex 的改动，保留你原本未提交的代码。 |
| **🌳 可选 Worktree 隔离** | 在独立 worktree 里执行，由主控端合回，并规避 macOS 沙箱写 `.git/worktrees/` 锁文件的坑。 |
| **🩺 一键环境体检** | 检查 Codex CLI 版本、登录状态、配置合法性、环境变量覆盖、插件完整性、Git 状态和网络。 |
| **📒 运行看板** | 每次任务的模式、模型、轮次、耗时、实锤/误报数量和方案/审稿文档都记录在本地，可在面板里回看。 |
| **⏯️ 会话续跑 / 转交终端** | 开启可恢复会话后记录 `session_id`，支持 `codex exec resume` 续跑或 `codex resume` 在终端接管。 |
| **🧭 前后端域路由（可选）** | 前端/UI 由 Gemini 主写 + Codex 审；后端核心由 Codex 落地 + Gemini 验收。 |
| **🔒 严格权限隔离** | 审查/诊断固定 `-s read-only`，写入仅在你确认后用 `-s workspace-write`，同仓禁止并发写。 |

---

## 🔄 工作流程

```mermaid
flowchart TD
    Start([用户发起请求]) --> Guard{触发守卫 AGENTS.md}

    Guard -->|未写 @ 也未点名 Codex| Solo[主控端直接处理 零打扰]
    Guard -->|高风险大改 且未指定| Ask[轻声询问一次]
    Ask -->|拒绝| Solo
    Ask -->|同意| Full
    Guard -->|@gemini-gpt-flow + 开发任务| Full[完整闭环模式]
    Guard -->|让 Codex 帮我...| Direct{直通模式}
    Guard -->|配置 体检 看板 回滚 续跑| Tools[工具模式 / 3-Tab 控制台]

    Full --> P1[Gemini 规划 codex-plan.md] --> G1{你拍板}
    G1 -->|修改| P1
    G1 -->|通过| P2[Codex 只读审方案 + 审查视角]
    P2 --> P3[Gemini 假阳性过滤 + 人话转译] --> G2{你拍板}
    G2 -->|需复审 未超轮次| P2
    G2 -->|一致 / 直接拍板| S3

    Direct -->|审核| R1[Codex 只读红队审查] --> R2[Gemini 三栏汇报 实锤/待确认/误报] --> R3{仅报告 / 小修 / 交 Codex 修}
    R3 -->|交 Codex 修| S3
    Direct -->|先审后执行| B1[Codex 只读审方案] -->|APPROVED| S3
    B1 -->|有阻塞| BG{你拍板} --> S3
    Direct -->|纯执行| S3
    Direct -->|救急诊断| D1[打包故障现场] --> D2[Codex 只读定位根因] --> DG{你拍板} --> S3

    S3[自动快照 / 可选 Worktree] --> EX[Codex 沙箱执行 workspace-write 同仓串行]
    EX --> V[Gemini 验收 git diff + 实测 + 可选 review]
    V --> Rec([汇报 + 记录到运行看板 + 可一键回滚])
```

---

## 🖥️ 可视化控制台

在 Antigravity **左侧栏** 或 **右侧面板 `+` 菜单** 打开 **`Gemini × GPT Flow`**（或说 `@gemini-gpt-flow 打开设置面板`），共 3 个 Tab：

- **模型与策略**：快速预设、模型与推理强度、互审轮次、专项审查视角、自定义条款、快照/Worktree/可恢复会话/域路由开关、分阶段覆盖、实时命令预览。
- **运行看板**：按模式筛选最近任务，查看 Gemini 人话转译、实施方案、Codex 原始审稿，以及一键转交终端命令。
- **环境体检**：一键运行体检，绿 / 黄 / 红逐项展示并给出修复建议。

也可以在对话里说 `@gemini-gpt-flow 配置`，用点选卡片完成同样的设置。

---

## ⚙️ 配置

配置按 5 层优先级生效（高 → 低）：**对话内指定 → 环境变量 → 项目级 `<repo>/.gemini-gpt-flow.json` → 用户级 `~/.gemini/config/gemini-gpt-flow.json` → 内置默认**。用户级配置独立于插件目录，升级不丢失；老版本配置自动兼容。

```json
{
  "model": "gpt-6.2-sol",
  "reasoning_effort": "xhigh",
  "max_review_rounds": 3,
  "review": { "model": "", "reasoning_effort": "" },
  "exec":   { "model": "", "reasoning_effort": "high" },
  "extra_args": [],
  "review_lenses": ["security", "concurrency"],
  "custom_review_rules": ["所有对外接口必须有幂等键校验"],
  "safety":  { "auto_snapshot": true, "isolation_mode": "in_place" },
  "session": { "persistent": false },
  "routing": { "enabled": false, "frontend_owner": "gemini", "backend_owner": "codex" },
  "history": { "enabled": true, "max_entries": 50 }
}
```

| 字段 | 说明 | 默认 |
| :--- | :--- | :--- |
| `model` / `reasoning_effort` | GPT 模型与推理强度，设为 `auto` 则跟随本机 `~/.codex/config.toml` | `gpt-6.2-sol` / `xhigh` |
| `review` / `exec` | 审查阶段、执行阶段的单独覆盖，留空继承全局 | 空 |
| `review_lenses` | `security` `concurrency` `db_migration` `api_compat` `performance` | `[]` |
| `custom_review_rules` | 团队自定义审查条款，适合放在项目级配置里随仓库提交 | `[]` |
| `safety.auto_snapshot` | 执行前自动无侵入快照 | `true` |
| `safety.isolation_mode` | `in_place` 原地串行 / `worktree` 隔离执行 | `in_place` |
| `session.persistent` | 保留 Codex 会话以支持续跑和转交终端 | `false` |
| `routing.enabled` | 前后端域智能路由 | `false` |
| `history` | 本地运行看板记录开关与保留条数 | `true` / `50` |

环境变量：`GEMINI_GPT_FLOW_MODEL`、`GEMINI_GPT_FLOW_REASONING_EFFORT`、`GEMINI_GPT_FLOW_{REVIEW,EXEC}_{MODEL,EFFORT}`、`GEMINI_GPT_FLOW_MAX_REVIEW_ROUNDS`、`GEMINI_GPT_FLOW_PERSISTENT`、`GEMINI_GPT_FLOW_ISOLATION_MODE`。

<details>
<summary><b>命令行工具</b></summary>

```bash
GGF=~/.gemini/config/plugins/gemini-gpt-flow

# 查看生效参数 / 审查视角 Prompt
$GGF/scripts/resolve-config.sh --phase review --repo "$(pwd)"
$GGF/scripts/resolve-config.sh --phase review --format prompt-lenses

# 环境体检
$GGF/scripts/doctor.py --repo "$(pwd)" --check-network

# 快照与回滚
$GGF/scripts/snapshot.sh create  --repo "$(pwd)" --run-id demo
$GGF/scripts/snapshot.sh restore --run-id demo

# 运行看板记录
$GGF/scripts/history.py list
$GGF/scripts/history.py latest-session --repo "$(pwd)"
```
</details>

---

## 📦 30 秒安装

**前置条件**：Google Antigravity、已登录的 OpenAI Codex CLI（`codex --version` 可用）、系统自带 `python3`。

**方式一：下载 Release（推荐，无需构建）**

```bash
tar -xzf gemini-gpt-flow-v0.4.0.tar.gz
cd gemini-gpt-flow-v0.4.0
./install.sh --init-config
```

**方式二：Git Clone + 软链接（适合跟随更新 / 二次开发）**

```bash
git clone https://github.com/hellolml/gemini-gpt-flow.git
cd gemini-gpt-flow
./install.sh --link --init-config
```

**方式三：一行命令**

```bash
curl -fsSL https://github.com/hellolml/gemini-gpt-flow/releases/latest/download/gemini-gpt-flow-v0.4.0.tar.gz \
  | tar -xz -C /tmp && /tmp/gemini-gpt-flow-v0.4.0/install.sh --init-config
```

安装后无需重启 Antigravity，下一轮对话即生效。建议先说一句 `@gemini-gpt-flow 体检` 确认环境。

---

## 📁 目录结构

```text
gemini-gpt-flow/
├── plugin.json              # 插件清单
├── mcp_config.json          # MCP App 服务声明
├── config.example.json      # 配置模板（Schema v2）
├── install.sh               # 安装脚本（--copy / --link / --init-config）
├── rules/AGENTS.md          # 触发门禁
├── skills/gemini-gpt-flow/SKILL.md   # 编排说明书
├── mcp/server.py            # 零依赖 MCP 服务（7 个工具）
├── scripts/
│   ├── resolve-config.sh    # 配置解析
│   ├── doctor.py            # 环境体检
│   ├── snapshot.sh          # 快照 / 回滚 / worktree
│   └── history.py           # 运行看板存储
├── ui/
│   ├── settings-app.html    # 预构建 3-Tab 控制台
│   ├── build.sh             # 重新打包脚本
│   └── src/                 # TypeScript / HTML 源码
└── assets/                  # logo 与 banner
```

---

## ❓ 常见问题

<details>
<summary><b>会影响我平时的普通对话吗？</b></summary>

不会。没写 `@gemini-gpt-flow`、也没点名 Codex 的任务，插件完全不介入。
</details>

<details>
<summary><b>我的账号没有 <code>gpt-6.2-sol</code> 怎么办？</b></summary>

在控制台点「跟随本机 Auto」预设并保存，或把 `model` 设为 `auto`，就会沿用你本机 Codex 的默认模型。
</details>

<details>
<summary><b>回滚会弄丢我自己没提交的代码吗？</b></summary>

不会。快照记录了执行前的状态：回滚只删除 Codex 新增的文件、撤销 Codex 的修改，然后把你原本的已暂存/未暂存改动原样还原，且不会往 `git stash list` 里加任何东西。回滚前也会先让你确认。
</details>

<details>
<summary><b>过程文件会污染业务仓库吗？</b></summary>

不会。方案与审稿写在临时目录，运行看板记录存放在 `~/.gemini/config/gemini-gpt-flow-history/`，与业务仓库和插件目录都隔离。
</details>

<details>
<summary><b>如何停用或卸载？</b></summary>

在 Antigravity **Customizations → Plugins** 中关闭 `Gemini × GPT Flow`；彻底卸载删除 `~/.gemini/config/plugins/gemini-gpt-flow`，如需清理数据再删除 `~/.gemini/config/gemini-gpt-flow.json` 与 `~/.gemini/config/gemini-gpt-flow-history/`。
</details>

---

## 🤝 Contributing & License

欢迎 Issue 和 PR。如果对你有帮助，点个 ⭐ **Star** 让更多人看到。

本项目基于 [MIT License](LICENSE) 开源。
