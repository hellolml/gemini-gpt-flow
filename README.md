<div align="center">

<img src="assets/banner.jpg" alt="Gemini × GPT Flow - Dual-Model Adversarial Review & Sandboxed Coding Workflow" width="100%" />

# Gemini × GPT Flow

**Gemini × GPT 双模型协同开发与对抗互审工作流（Antigravity + Codex CLI 全局插件）**

*Dual-Model AI Coding Workflow — Plan & Verify with Gemini (Antigravity), Adversarially Review & Execute with GPT (Codex CLI), Configure Visually, Decide at Every Human Gate.*

[![Release](https://img.shields.io/github/v/release/hellolml/gemini-gpt-flow?style=flat-square&color=10B981&label=Release)](https://github.com/hellolml/gemini-gpt-flow/releases/latest)
[![Antigravity Plugin](https://img.shields.io/badge/Antigravity-Plugin%20%2B%20MCP%20App%20UI-38BDF8?style=flat-square)](#-可视化配置面板--对话配置向导)
[![Codex CLI](https://img.shields.io/badge/Codex%20CLI-Configurable%20Model%20%26%20Effort-6366F1?style=flat-square)](#-可视化配置面板--对话配置向导)
[![License: MIT](https://img.shields.io/badge/License-MIT-F59E0B?style=flat-square)](LICENSE)

[**快速下载 Release**](https://github.com/hellolml/gemini-gpt-flow/releases/latest) · [**核心特性**](#-核心能力亮点) · [**可视化配置**](#-可视化配置面板--对话配置向导) · [**工作流程图**](#-双模式完整工作流) · [**30 秒安装**](#-30-秒快速安装) · [**使用示例**](#-实战使用示例)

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

## ✨ 核心能力亮点

| 能力模块 | 解决什么问题 | 核心机制 |
| :--- | :--- | :--- |
| **🛡️ 严格触发门禁** | 不乱触发、不打扰日常任务 | 仅在对话显式 `@gemini-gpt-flow`（`@[plugin:gemini-gpt-flow]`）、用户确认启用或要求把现成方案交 Codex 执行时启动；日常单模块改动零打扰，仅在重大跨模块/高风险变更前**轻声询问一次**。 |
| **⚡ 双运行模式** | 兼顾深度架构设计与高效落地 | **完整闭环模式**（规划 → 多轮互审对抗 → 执行 → 验收）与 **直通执行模式**（已有方案直接“先审后执行”或“纯直通”，保留轻量验收）。 |
| **🧑‍💻 全过程人工拍板 + 人话转译** | 拒绝黑盒失控与晦涩日志 | 初版方案产出后、每次 Gemini 审核并**人话转译** GPT（Codex）意见后、遇到需求歧义/实质分歧/高风险取舍时，都会强制暂停等你确认。 |
| **🖥️ 原生可视化配置 + 对话向导** | 零手写 JSON，一键配模型与强度 | 内置 **Antigravity 原生 MCP App 设置面板**（自适应深浅主题、零运行时外部依赖）+ **对话内点选向导**，支持审核/执行分阶段配置与 `auto` 自动跟随本机 Codex，升级插件不丢配置。 |
| **🔒 严格权限与并发隔离** | 杜绝审核误写与并发写冲突 | 审核阶段固定 `-s read-only`，执行阶段才开启 `-s workspace-write`；强制 `--ephemeral`，且**同一仓库禁止并发写**。 |

---

## 🔄 双模式完整工作流

```mermaid
flowchart TD
    Start([用户发起任务]) --> Guard{触发守卫 AGENTS.md}

    Guard -->|日常 / 单模块任务| Solo[主控端 Gemini 单独处理]
    Guard -->|配置 / 打开设置面板| Config[可视化面板 MCP App 或 对话点选向导]
    Guard -->|重大 / 高风险且未指定| Ask[轻声询问是否启用 @gemini-gpt-flow]
    Guard -->|已有方案并要求交 Codex 执行| Mode{模式选择 SKILL.md}

    Ask -->|拒绝 / 忽略| Solo
    Ask -->|同意 / 已显式 @gemini-gpt-flow| Mode

    %% 直通执行模式
    Mode -->|直通执行模式| FastPlan[整理方案到 codex-plan.md]
    FastPlan -->|纯直通| S3
    FastPlan -->|要求先审方案| FastReview[Codex/GPT 只读审核 -s read-only]
    FastReview -->|APPROVED 无阻塞| S3
    FastReview -->|发现阻塞漏洞 / 高风险| FastGate{人话转译并暂停人工拍板}
    FastGate -->|确认 / 修订后| S3

    %% 完整闭环模式
    Mode -->|完整闭环模式| P1[1. Gemini 规划 生成 codex-plan.md]
    P1 --> Gate1{展示方案并暂停人工审核}
    Gate1 -->|修改意见| P1
    Gate1 -->|通过| P2a[2a. Codex/GPT 只读审核 -s read-only, 可配模型与强度]

    P2a --> P2b[2b. Gemini 审核与人话转译 写 gemini-review.md / 修订方案]
    P2b --> Gate2{展示意见与修订并暂停人工审核}
    Gate2 -->|未一致 / 需复审 <= max_review_rounds| P2a
    Gate2 -->|双方一致且人工确认 / 人工直接拍板| S3

    %% 统一执行与验收
    S3[3. Codex/GPT 隔离执行 -s workspace-write 同仓串行] --> P4[4. Gemini 验收 核查 git diff + 实测输出 + 可选 review --uncommitted]
    P4 --> Report([向用户汇报改动与验证结果])
```

---

## 📦 30 秒快速安装

### 前置条件

1. 已安装 **Google Antigravity**（支持全局插件目录 `~/.gemini/config/plugins/`）。
2. 本机已安装并登录 **OpenAI Codex CLI**（终端可执行 `codex --version`）与系统自带 `python3`。

### 方式一：下载 GitHub Release 压缩包安装（推荐，零构建依赖）

前往 [**Releases 页面**](https://github.com/hellolml/gemini-gpt-flow/releases/latest) 下载 `gemini-gpt-flow-v0.3.0.tar.gz`（或 `.zip`），解压并运行安装脚本：

```bash
tar -xzf gemini-gpt-flow-v0.3.0.tar.gz
cd gemini-gpt-flow-v0.3.0
./install.sh --init-config
```

> 默认会将插件完整复制到 `~/.gemini/config/plugins/gemini-gpt-flow/`，并在 `~/.gemini/config/gemini-gpt-flow.json` 初始化用户配置（已存在则自动保留不覆盖）。无需重启 Antigravity，下一轮对话自动生效。

### 方式二：Git Clone + 软链接安装（适合持续更新 / 二次定制）

```bash
git clone https://github.com/hellolml/gemini-gpt-flow.git
cd gemini-gpt-flow
./install.sh --link --init-config
```

### 方式三：一行命令快速拉取并安装最新 Release

```bash
curl -fsSL https://github.com/hellolml/gemini-gpt-flow/releases/latest/download/gemini-gpt-flow-v0.3.0.tar.gz \
  | tar -xz -C /tmp && /tmp/gemini-gpt-flow-v0.3.0/install.sh --init-config
```

---

## 🖥️ 可视化配置面板 & 对话配置向导

`v0.3.0` 同时内置 **两种零门槛配置方式**，底层共享同一份用户持久化配置 `~/.gemini/config/gemini-gpt-flow.json`（升级插件永不覆盖）：

### 方式 1：Antigravity 原生可视化配置面板（MCP App）
- **打开入口**：
  - 点击 Antigravity **左侧栏** 或 **右侧辅助面板 `+` 菜单** 中的 **`Gemini × GPT Flow`**；
  - 或在对话中直接输入：`@gemini-gpt-flow 打开可视化设置面板`。
- **支持功能**：
  - 3 套一键预设：**极致严谨（XHigh）**、**审核 XHigh · 执行 High**、**跟随本机 Codex（Auto）**；
  - 全局默认 GPT 模型快捷选择/自由输入、推理强度分段开关（`low` / `medium` / `high` / `xhigh` / `auto`）、最大互审轮次步进器；
  - 审核阶段（`read-only`）与执行阶段（`workspace-write`）分阶段差异化配置；
  - 自动只读探测本机 `~/.codex/config.toml` 默认值、实时预览最终 `codex exec` 命令，点击保存即时生效。

### 方式 2：对话内点选式配置向导
在任意对话中直接输入：
```text
@gemini-gpt-flow 配置
```
Agent 会读取当前生效配置，弹出原生多选题卡片引导你依次点选模型、推理强度、分阶段策略与最大轮次，确认后自动保存并展示生效参数。

### 5 层配置优先级（从高到低）

| 优先级 | 配置方式 | 适用场景 |
| :---: | :--- | :--- |
| **1** | **对话内显式指定** | 单次临时覆盖，例如 `@gemini-gpt-flow 这次审核用 xhigh，执行用 high` |
| **2** | **环境变量** | `GEMINI_GPT_FLOW_MODEL`、`GEMINI_GPT_FLOW_REASONING_EFFORT` 及分阶段变量 |
| **3** | **项目级配置**：`<repo>/.gemini-gpt-flow.json` | 针对单个业务仓库指定专属模型或轮次 |
| **4** | **用户级配置**：`~/.gemini/config/gemini-gpt-flow.json` | 由可视化面板 / 对话向导持久化保存，升级插件不丢失 |
| **5** | **内置兜底默认值** | `model: "gpt-6.2-sol"`、`reasoning_effort: "xhigh"`、`max_review_rounds: 3` |

> **CLI 快速查看当前生效参数**：
> ```bash
> ~/.gemini/config/plugins/gemini-gpt-flow/scripts/resolve-config.sh --phase review --repo "$(pwd)"
> ~/.gemini/config/plugins/gemini-gpt-flow/scripts/resolve-config.sh --phase exec   --repo "$(pwd)"
> ```

---

## 🚀 实战使用示例

### 1. 完整闭环模式（核心重构、跨模块需求、高风险变更）

```text
@gemini-gpt-flow 帮我重构订单服务的并发扣减与幂等设计，走完整闭环模式
```

你会依次体验到：
1. **Gemini 规划**：先读真实代码产出 `codex-plan.md` → **暂停等你审阅拍板**；
2. **GPT 对抗审校 + Gemini 人话转译**：Codex 以 `-s read-only` 深度挑刺 → Gemini 独立复核并用**人话**总结分歧与调整方案 → **暂停等你拍板**；
3. **Codex 沙箱执行**：达成一致后，开启 `-s workspace-write` 串行落地代码；
4. **Gemini 实检验收**：逐行核查 `git diff` + 跑真实测试命令（可选再跑 `codex exec review --uncommitted`）→ 交付清晰验收报告。

### 2. 对话内临时切换模型与强度

```text
@gemini-gpt-flow 这次审查用 gpt-6.2-sol xhigh、执行用 medium，先审一下我这个缓存淘汰重构方案再执行：
1. ...
2. ...
```

### 3. 打开可视化配置面板 / 对话配置

```text
@gemini-gpt-flow 打开可视化设置面板
```

---

## 📊 运行模式对比

| 维度 | 完整闭环模式 | 直通执行模式（先审后执行） | 直通执行模式（纯直通） |
| :--- | :---: | :---: | :---: |
| **适用场景** | 跨模块改造、核心架构设计、高风险变更 | 已有现成方案、需快速排雷 | 方案极其明确、追求执行速度 |
| **Gemini 规划** | ✅ 深度调研并生成方案 | ⚡ 仅整理既有方案 | ⚡ 仅整理既有方案 |
| **GPT (Codex) 只读审核** | ✅ 多轮互审对抗（默认 ≤ 3 轮） | ✅ 单轮只读排雷 | ⏭️ 跳过 |
| **人工审核门禁** | 初版方案 + 每轮互审 + 分歧拍板 | 仅发现阻塞漏洞/高风险时暂停 | 直接执行 |
| **Codex 隔离执行** | ✅ `-s workspace-write` 串行 | ✅ `-s workspace-write` 串行 | ✅ `-s workspace-write` 串行 |
| **Gemini 验收** | ✅ 全量 diff + 实测 + 可选 review | ✅ 轻量 diff + 实测 + 可选 review | ✅ 轻量 diff + 实测 + 可选 review |

---

## 📁 插件目录结构

```text
gemini-gpt-flow/
├── plugin.json                  # Antigravity 插件清单、图标与推荐启动词
├── mcp_config.json              # 原生 MCP App 配置服务声明
├── config.example.json          # 模型与推理强度默认配置模板
├── install.sh                   # 一键安装脚本（支持 --copy / --link / --init-config）
├── mcp/
│   └── server.py                # 零依赖 Python 3 stdio MCP App 服务端
├── ui/
│   ├── settings-app.html        # 预构建单文件自包含设置面板（内联 MCP Apps SDK）
│   ├── build.sh                 # 二次开发重新打包脚本
│   └── src/                     # TypeScript 与 HTML 源码
├── scripts/
│   └── resolve-config.sh        # 多层级配置解析器（支持 review / exec / diff-review）
├── assets/
│   ├── logo.svg                 # Antigravity 插件卡片矢量图标
│   └── banner.jpg               # 项目架构宣传 Banner
├── rules/
│   └── AGENTS.md                # 常驻触发守卫规则（严格门禁 + 保守提醒）
├── skills/
│   └── gemini-gpt-flow/
│       └── SKILL.md             # 核心编排说明书（配置向导 + 双模式 + 权限隔离）
├── LICENSE                      # MIT License
└── README.md
```

---

## ❓ 常见问题 FAQ

<details>
<summary><b>1. 安装后会影响我平时普通问答或简单修 bug 吗？</b></summary>

完全不会。`rules/AGENTS.md` 设定了严格的零打扰门禁：日常开发、单模块改动、代码解释或问答全部直接由主控端单独处理，绝不会自动拉起 Codex。只有在你显式写出 `@gemini-gpt-flow`，或者面对重大跨模块/高风险变更并同意启用时才会启动。

</details>

<details>
<summary><b>2. 我的 Codex 账号没有 <code>gpt-6.2-sol</code> 模型怎么办？</b></summary>

打开左侧栏/辅助面板的 `Gemini × GPT Flow` 可视化设置，点击「跟随本机 Codex (Auto)」预设并保存（或在对话中输入 `@gemini-gpt-flow 配置`），即可自动沿用你本机 `~/.codex/config.toml` 的默认模型，无需改插件代码。

</details>

<details>
<summary><b>3. 过程中生成的 <code>codex-plan.md</code> 和 <code>gemini-review.md</code> 会污染我的业务 Git 仓库吗？</b></summary>

不会。`SKILL.md` 强制要求过程文档默认写入当前会话临时目录（或 `/tmp/gemini-gpt-flow/`），绝不允许误提交到目标业务仓库；并在验收阶段通过 `git status` 二次核查无残留。

</details>

<details>
<summary><b>4. 如何临时停用或卸载插件？</b></summary>

- **临时停用**：在 Antigravity 的 **Customizations → Plugins** 页面找到 `Gemini × GPT Flow` 一键开关，实时生效（停用时也会自动停止配套的本地配置 MCP 服务）。
- **彻底卸载**：直接删除 `~/.gemini/config/plugins/gemini-gpt-flow` 即可（软链接模式下不会删除你的源码仓库；如需清理配置可一并删除 `~/.gemini/config/gemini-gpt-flow.json`）。

</details>

---

## 🤝 Contributing & License

欢迎提交 Issue 或 Pull Request 一起打磨更好用的 Gemini × GPT 双模型协同工作流！如果这个插件对你有帮助，欢迎点一个 ⭐ **Star** 让更多开发者看到。

本项目基于 [MIT License](LICENSE) 开源。
