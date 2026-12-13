<div align="center">

<img src="assets/banner.jpg" alt="Codex Collab - Gemini × Codex Dual-Mode Collaborative Workflow for Antigravity" width="100%" />

# Codex Collab

**Gemini × Codex 双模式协同开发与对抗互审插件（Antigravity Global Plugin）**

*Dual-Model AI Coding Orchestrator for Google Antigravity — Plan with Gemini, Adversarially Review & Execute with Codex, Decide at Every Human Gate.*

[![Release](https://img.shields.io/github/v/release/hellolml/codex-collab?style=flat-square&color=10B981&label=Release)](https://github.com/hellolml/codex-collab/releases/latest)
[![Antigravity Plugin](https://img.shields.io/badge/Antigravity-Global%20Plugin-38BDF8?style=flat-square)](https://github.com/hellolml/codex-collab)
[![Codex CLI](https://img.shields.io/badge/Codex%20CLI-gpt--6.2--sol%20xhigh-6366F1?style=flat-square)](https://github.com/openai/codex)
[![License: MIT](https://img.shields.io/badge/License-MIT-F59E0B?style=flat-square)](LICENSE)

[**快速下载 Release**](https://github.com/hellolml/codex-collab/releases/latest) · [**核心特性**](#-核心能力亮点) · [**工作流程图**](#-双模式完整工作流) · [**30 秒安装**](#-30-秒快速安装) · [**使用示例**](#-实战使用示例) · [**常见问题**](#-常见问题-faq)

</div>

---

## 为什么需要 Codex Collab？

在日常使用 AI 辅助编程时，你可能遇到过这些痛点：

- **单模型盲区**：只靠一个模型做复杂重构或核心架构改动时，很容易沿着错误假设一路写到底，改完才发现漏掉边界条件或破坏了兼容性。
- **过度编排很烦人**：很多多 Agent 工作流不管三七二十一就拉起一长串流程，改两行小 bug 也要等半天、白烧 token。
- **审查意见看不懂 / 没人拍板**：模型之间互相输出几千字英文审稿日志，用户难以判断该听谁的，甚至在没确认前就直接改坏了工作区。

**`codex-collab`** 用极简的声明式 Antigravity 插件结构，将 **Gemini 的全局规划 + 人话转译 + 验收能力** 与 **Codex CLI（`gpt-6.2-sol` `xhigh`）的深度代码审查 + 受控沙箱落地能力** 结合起来：

> **日常开发零打扰，关键任务双模型对抗把关，每一步关键决策都由你拍板，执行与审核权限严格物理隔离。**

---

## ✨ 核心能力亮点

| 能力模块 | 解决什么问题 | 核心机制 |
| :--- | :--- | :--- |
| **🛡️ 严格触发门禁** | 不乱触发、不打扰日常任务 | 仅在对话显式 `@codex-collab`（`@[plugin:codex-collab]`）、用户确认启用或要求把现成方案交 Codex 执行时启动；日常单模块改动零打扰，仅在重大跨模块/高风险变更前**轻声询问一次**。 |
| **⚡ 双运行模式** | 兼顾深度架构设计与高效落地 | **完整闭环模式**（规划 → 多轮互审对抗 → 执行 → 验收）与 **直通执行模式**（已有方案直接“先审后执行”或“纯直通”，保留轻量验收）。 |
| **🧑‍💻 全过程人工拍板 + 人话转译** | 拒绝黑盒失控与晦涩日志 | 初版方案产出后、每次 Gemini 审核并**人话转译** Codex 意见后、遇到需求歧义/实质分歧/高风险取舍时，都会强制暂停等你确认。 |
| **🔒 统一参数与权限隔离** | 杜绝审核误写与并发写冲突 | 强制 `-m gpt-6.2-sol -c 'model_reasoning_effort="xhigh"' --ephemeral --color never`；审核阶段固定 `-s read-only`，执行阶段才开启 `-s workspace-write`；**同一仓库禁止并发写**。 |

---

## 🔄 双模式完整工作流

```mermaid
flowchart TD
    Start([用户发起任务]) --> Guard{触发守卫 AGENTS.md}

    Guard -->|日常 / 单模块任务| Solo[Gemini 单独处理]
    Guard -->|重大 / 高风险且未指定| Ask[轻声询问是否启用 @codex-collab]
    Guard -->|已有方案并要求交 Codex 执行| Mode{模式选择 SKILL.md}

    Ask -->|拒绝 / 忽略| Solo
    Ask -->|同意 / 已显式 @codex-collab| Mode

    %% 直通执行模式
    Mode -->|直通执行模式| FastPlan[整理方案到 codex-plan.md]
    FastPlan -->|纯直通| S3
    FastPlan -->|要求先审方案| FastReview[Codex 只读审核 -s read-only]
    FastReview -->|APPROVED 无阻塞| S3
    FastReview -->|发现阻塞漏洞 / 高风险| FastGate{人话转译并暂停人工拍板}
    FastGate -->|确认 / 修订后| S3

    %% 完整闭环模式
    Mode -->|完整闭环模式| P1[1. Gemini 规划 生成 codex-plan.md]
    P1 --> Gate1{展示方案并暂停人工审核}
    Gate1 -->|修改意见| P1
    Gate1 -->|通过| P2a[2a. Codex 只读审核 -s read-only, gpt-6.2-sol xhigh]

    P2a --> P2b[2b. Gemini 审核与人话转译 写 gemini-review.md / 修订方案]
    P2b --> Gate2{展示意见与修订并暂停人工审核}
    Gate2 -->|未一致 / 需复审 最多 2~3 轮| P2a
    Gate2 -->|双方一致且人工确认 / 人工直接拍板| S3

    %% 统一执行与验收
    S3[3. Codex 隔离执行 -s workspace-write 同仓串行] --> P4[4. Gemini 验收 核查 git diff + 实测输出 + 可选 review --uncommitted]
    P4 --> Report([向用户汇报改动与验证结果])
```

---

## 📦 30 秒快速安装

### 前置条件

1. 已安装 **Google Antigravity**（支持全局插件目录 `~/.gemini/config/plugins/`）。
2. 本机已安装并登录 **OpenAI Codex CLI**（终端可执行 `codex --version`）。

### 方式一：下载 GitHub Release 压缩包安装（推荐）

前往 [**Releases 页面**](https://github.com/hellolml/codex-collab/releases/latest) 下载 `codex-collab-v0.1.0.tar.gz`（或 `.zip`），解压并运行安装脚本：

```bash
tar -xzf codex-collab-v0.1.0.tar.gz
cd codex-collab-v0.1.0
./install.sh
```

> 默认会将插件完整复制到 `~/.gemini/config/plugins/codex-collab/`，无需重启 Antigravity，下一轮对话自动生效。

### 方式二：Git Clone + 软链接安装（适合持续更新 / 二次定制）

```bash
git clone https://github.com/hellolml/codex-collab.git
cd codex-collab
./install.sh --link
```

使用 `--link` 会将仓库软链接至 `~/.gemini/config/plugins/codex-collab`，后续执行 `git pull` 或本地修改 `SKILL.md` / `AGENTS.md` 均实时生效。

### 方式三：一行命令快速拉取并安装最新 Release

```bash
curl -fsSL https://github.com/hellolml/codex-collab/releases/latest/download/codex-collab-v0.1.0.tar.gz \
  | tar -xz -C /tmp && /tmp/codex-collab-v0.1.0/install.sh
```

---

## 🚀 实战使用示例

安装完成后，在 Antigravity 对话框中直接输入即可（无需任何额外配置）：

### 1. 完整闭环模式（推荐用于核心重构、跨模块需求、高风险变更）

```text
@codex-collab 帮我重构订单服务的并发扣减与幂等设计，走完整闭环模式
```

你会依次体验到：
1. Gemini 先读代码给出 `codex-plan.md` → **暂停等你审阅拍板**；
2. Codex 以 `-s read-only` 深度挑刺（边界条件、锁粒度、回滚漏洞）→ Gemini 独立复核并用**人话**总结分歧与调整方案 → **暂停等你拍板**（最多 2~3 轮收敛）；
3. 达成一致后，Codex 以 `-s workspace-write` 落地代码；
4. Gemini 逐行核查 `git diff` + 跑真实测试命令（可选再跑一次 `codex exec review --uncommitted`）→ 交付清晰验收报告。

### 2. 直通执行 · 先审后执行（已有明确方案，想让 Codex 兜底防坑）

```text
@codex-collab 我已经定好了下面的修改方案，先让 Codex 只读审一遍有没有阻塞漏洞，没问题就直接执行并验收：
1. ...
2. ...
```

### 3. 直通执行 · 纯直通 + 轻量验收（方案已非常确定，追求效率）

```text
@codex-collab 按我给的方案直接交 Codex 执行，做完后由 Gemini 核查 git diff 和单测结果即可。
```

---

## 📊 两种运行模式对比

| 维度 | 完整闭环模式 | 直通执行模式（先审后执行） | 直通执行模式（纯直通） |
| :--- | :---: | :---: | :---: |
| **适用场景** | 跨模块改造、核心架构设计、高风险变更 | 已有现成方案、需快速排雷 | 方案极其明确、追求执行速度 |
| **Gemini 规划** | ✅ 深度调研并生成方案 | ⚡ 仅整理既有方案 | ⚡ 仅整理既有方案 |
| **Codex 只读审核** | ✅ 多轮互审对抗（≤ 2~3 轮） | ✅ 单轮只读排雷 | ⏭️ 跳过 |
| **人工审核门禁** | 初版方案 + 每轮互审 + 分歧拍板 | 仅发现阻塞漏洞/高风险时暂停 | 直接执行 |
| **Codex 隔离执行** | ✅ `-s workspace-write` 串行 | ✅ `-s workspace-write` 串行 | ✅ `-s workspace-write` 串行 |
| **Gemini 验收** | ✅ 全量 diff + 实测 + 可选 review | ✅ 轻量 diff + 实测 + 可选 review | ✅ 轻量 diff + 实测 + 可选 review |

---

## ⚙️ 内置 Codex 参数与安全隔离规范

插件在 [skills/codex-collab/SKILL.md](skills/codex-collab/SKILL.md) 中强制统一了所有 Codex CLI 调用参数：

```bash
# 审核阶段（严格只读）
codex exec -C "<repo_root>" \
  -m gpt-6.2-sol -c 'model_reasoning_effort="xhigh"' \
  -s read-only --ephemeral --color never

# 执行阶段（仅人工确认后开启工作区写入，同仓严禁并发）
codex exec -C "<repo_root>" \
  -m gpt-6.2-sol -c 'model_reasoning_effort="xhigh"' \
  -s workspace-write --ephemeral --color never

# 验收阶段（可选二次审查未提交变更）
codex exec review --uncommitted \
  -m gpt-6.2-sol -c 'model_reasoning_effort="xhigh"' \
  --ephemeral --color never
```

> **如何自定义模型或推理深度？**
> 直接编辑 [skills/codex-collab/SKILL.md](skills/codex-collab/SKILL.md) 中的 `-m gpt-6.2-sol` 与 `model_reasoning_effort="xhigh"`，保存后下一轮对话立即生效。

---

## 📁 插件目录结构

```text
codex-collab/
├── plugin.json                  # Antigravity 插件清单、图标与推荐启动词
├── install.sh                   # 一键安装脚本（支持 --copy 与 --link）
├── assets/
│   ├── logo.svg                 # Antigravity 插件卡片矢量图标
│   └── banner.jpg               # 项目架构宣传 Banner
├── rules/
│   └── AGENTS.md                # 常驻触发守卫规则（严格门禁 + 保守提醒）
├── skills/
│   └── codex-collab/
│       └── SKILL.md             # 核心编排说明书（双模式、参数、隔离与门禁）
├── LICENSE                      # MIT License
└── README.md
```

---

## ❓ 常见问题 FAQ

<details>
<summary><b>1. 安装后会影响我平时普通问答或简单修 bug 吗？</b></summary>

完全不会。`rules/AGENTS.md` 设定了严格的零打扰门禁：日常开发、单模块改动、代码解释或问答全部直接由 Gemini 单独处理，绝不会自动拉起 Codex。只有在你显式写出 `@codex-collab`，或者面对重大跨模块/高风险变更并同意启用时才会启动。

</details>

<details>
<summary><b>2. 过程中生成的 <code>codex-plan.md</code> 和 <code>gemini-review.md</code> 会污染我的业务 Git 仓库吗？</b></summary>

不会。`SKILL.md` 强制要求过程文档默认写入当前会话临时目录（或 `/tmp/codex-collab/`），绝不允许误提交到目标业务仓库；并在验收阶段通过 `git status` 二次核查无残留。

</details>

<details>
<summary><b>3. 如何临时停用或卸载插件？</b></summary>

- **临时停用**：在 Antigravity 的 **Customizations → Plugins** 页面找到 `Codex Collab` 一键开关，实时生效。
- **彻底卸载**：直接删除 `~/.gemini/config/plugins/codex-collab` 即可（软链接模式下不会删除你的源码仓库）。

</details>

---

## 🤝 Contributing & License

欢迎提交 Issue 或 Pull Request 一起打磨更顺手的双模型协同工作流！如果这个插件对你有帮助，欢迎点一个 ⭐ **Star** 让更多开发者看到。

本项目基于 [MIT License](LICENSE) 开源。
