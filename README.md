<div align="center">

<img src="assets/banner.jpg" alt="Gemini × GPT Flow - Dual-Model Adversarial Review & Sandboxed Coding Workflow" width="100%" />

# Gemini × GPT Flow

**Gemini × GPT 双模型协同开发与对抗互审工作流（Antigravity + Codex CLI 全局插件）**

*Dual-Model AI Coding Workflow — Plan & Verify with Gemini (Antigravity), Adversarially Review & Execute with GPT (Codex CLI), Decide at Every Human Gate.*

[![Release](https://img.shields.io/github/v/release/hellolml/gemini-gpt-flow?style=flat-square&color=10B981&label=Release)](https://github.com/hellolml/gemini-gpt-flow/releases/latest)
[![Antigravity Plugin](https://img.shields.io/badge/Antigravity-Global%20Plugin-38BDF8?style=flat-square)](https://github.com/hellolml/gemini-gpt-flow)
[![Codex CLI](https://img.shields.io/badge/Codex%20CLI-gpt--6.2--sol%20xhigh-6366F1?style=flat-square)](https://github.com/openai/codex)
[![License: MIT](https://img.shields.io/badge/License-MIT-F59E0B?style=flat-square)](LICENSE)

[**快速下载 Release**](https://github.com/hellolml/gemini-gpt-flow/releases/latest) · [**核心特性**](#-核心能力亮点) · [**工作流程图**](#-双模式完整工作流) · [**30 秒安装**](#-30-秒快速安装) · [**使用示例**](#-实战使用示例) · [**常见问题**](#-常见问题-faq)

</div>

---

## 为什么需要 Gemini × GPT Flow？

在用 AI 做复杂工程开发时，单模型和无序多模型都有明显痛点：

- **单模型盲区**：只靠一个模型做跨模块重构或核心架构改动，容易沿着错误假设一路写到底，改完才发现漏了边界条件或兼容性问题。
- **过度编排很烦人**：很多多模型工作流不分轻重一律拉起冗长流程，改两行小 bug 也要等半天、白烧 token。
- **审查意见看不懂 / 没人拍板**：模型互审吐出几千字英文日志，人根本看不下去，甚至没确认就直接改坏工作区。

**`gemini-gpt-flow`** 通过 **Antigravity（主控 Agent · Gemini）** 与 **Codex CLI（协作 Agent · `gpt-6.2-sol` `xhigh`）** 的清晰分工，把两大顶级模型编排成一套**克制、透明、可控、可验收**的双模型工程工作流：

> **Gemini 负责全局规划、人话转译与最终验收 × GPT（Codex）负责只读对抗挑刺与沙箱落地 —— 日常开发零打扰，关键决策全由你拍板。**

---

## ✨ 核心能力亮点

| 能力模块 | 解决什么问题 | 核心机制 |
| :--- | :--- | :--- |
| **🛡️ 严格触发门禁** | 不乱触发、不打扰日常任务 | 仅在对话显式 `@gemini-gpt-flow`（`@[plugin:gemini-gpt-flow]`）、用户确认启用或要求把现成方案交 Codex 执行时启动；日常单模块改动零打扰，仅在重大跨模块/高风险变更前**轻声询问一次**。 |
| **⚡ 双运行模式** | 兼顾深度架构设计与高效落地 | **完整闭环模式**（规划 → 多轮互审对抗 → 执行 → 验收）与 **直通执行模式**（已有方案直接“先审后执行”或“纯直通”，保留轻量验收）。 |
| **🧑‍💻 全过程人工拍板 + 人话转译** | 拒绝黑盒失控与晦涩日志 | 初版方案产出后、每次 Gemini 审核并**人话转译** GPT（Codex）意见后、遇到需求歧义/实质分歧/高风险取舍时，都会强制暂停等你确认。 |
| **🔒 统一参数与权限隔离** | 杜绝审核误写与并发写冲突 | 强制 `-m gpt-6.2-sol -c 'model_reasoning_effort="xhigh"' --ephemeral --color never`；审核阶段固定 `-s read-only`，执行阶段才开启 `-s workspace-write`；**同一仓库禁止并发写**。 |

---

## 🔄 双模式完整工作流

```mermaid
flowchart TD
    Start([用户发起任务]) --> Guard{触发守卫 AGENTS.md}

    Guard -->|日常 / 单模块任务| Solo[主控端 Gemini 单独处理]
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
    Gate1 -->|通过| P2a[2a. Codex/GPT 只读审核 -s read-only, gpt-6.2-sol xhigh]

    P2a --> P2b[2b. Gemini 审核与人话转译 写 gemini-review.md / 修订方案]
    P2b --> Gate2{展示意见与修订并暂停人工审核}
    Gate2 -->|未一致 / 需复审 最多 2~3 轮| P2a
    Gate2 -->|双方一致且人工确认 / 人工直接拍板| S3

    %% 统一执行与验收
    S3[3. Codex/GPT 隔离执行 -s workspace-write 同仓串行] --> P4[4. Gemini 验收 核查 git diff + 实测输出 + 可选 review --uncommitted]
    P4 --> Report([向用户汇报改动与验证结果])
```

---

## 📦 30 秒快速安装

### 前置条件

1. 已安装 **Google Antigravity**（支持全局插件目录 `~/.gemini/config/plugins/`）。
2. 本机已安装并登录 **OpenAI Codex CLI**（终端可执行 `codex --version`）。

### 方式一：下载 GitHub Release 压缩包安装（推荐）

前往 [**Releases 页面**](https://github.com/hellolml/gemini-gpt-flow/releases/latest) 下载 `gemini-gpt-flow-v0.1.0.tar.gz`（或 `.zip`），解压并运行安装脚本：

```bash
tar -xzf gemini-gpt-flow-v0.1.0.tar.gz
cd gemini-gpt-flow-v0.1.0
./install.sh
```

> 默认会将插件完整复制到 `~/.gemini/config/plugins/gemini-gpt-flow/`，无需重启 Antigravity，下一轮对话自动生效。

### 方式二：Git Clone + 软链接安装（适合持续更新 / 二次定制）

```bash
git clone https://github.com/hellolml/gemini-gpt-flow.git
cd gemini-gpt-flow
./install.sh --link
```

使用 `--link` 会将仓库软链接至 `~/.gemini/config/plugins/gemini-gpt-flow`，后续执行 `git pull` 或本地修改 `SKILL.md` / `AGENTS.md` 均实时生效。

### 方式三：一行命令快速拉取并安装最新 Release

```bash
curl -fsSL https://github.com/hellolml/gemini-gpt-flow/releases/latest/download/gemini-gpt-flow-v0.1.0.tar.gz \
  | tar -xz -C /tmp && /tmp/gemini-gpt-flow-v0.1.0/install.sh
```

---

## 🚀 实战使用示例

安装完成后，在 Antigravity 对话框中直接输入即可（无需任何额外配置）：

### 1. 完整闭环模式（推荐用于核心重构、跨模块需求、高风险变更）

```text
@gemini-gpt-flow 帮我重构订单服务的并发扣减与幂等设计，走完整闭环模式
```

你会依次体验到：
1. **Gemini 规划**：先读真实代码产出 `codex-plan.md` → **暂停等你审阅拍板**；
2. **GPT 对抗审校 + Gemini 人话转译**：Codex（`gpt-6.2-sol xhigh`）以 `-s read-only` 深度挑刺（边界条件、锁粒度、回滚漏洞）→ Gemini 独立复核并用**人话**总结分歧与调整方案 → **暂停等你拍板**（最多 2~3 轮收敛）；
3. **Codex 沙箱执行**：达成一致后，开启 `-s workspace-write` 串行落地代码；
4. **Gemini 实检验收**：逐行核查 `git diff` + 跑真实测试命令（可选再跑 `codex exec review --uncommitted`）→ 交付清晰验收报告。

### 2. 直通执行 · 先审后执行（已有明确方案，想让 GPT 兜底防坑）

```text
@gemini-gpt-flow 我已经定好了下面的修改方案，先让 Codex 只读审一遍有没有阻塞漏洞，没问题就直接执行并验收：
1. ...
2. ...
```

### 3. 直通执行 · 纯直通 + 轻量验收（方案已非常确定，追求效率）

```text
@gemini-gpt-flow 按我给的方案直接交 Codex 执行，做完后由 Gemini 核查 git diff 和单测结果即可。
```

---

## 📊 两种运行模式对比

| 维度 | 完整闭环模式 | 直通执行模式（先审后执行） | 直通执行模式（纯直通） |
| :--- | :---: | :---: | :---: |
| **适用场景** | 跨模块改造、核心架构设计、高风险变更 | 已有现成方案、需快速排雷 | 方案极其明确、追求执行速度 |
| **Gemini 规划** | ✅ 深度调研并生成方案 | ⚡ 仅整理既有方案 | ⚡ 仅整理既有方案 |
| **GPT (Codex) 只读审核** | ✅ 多轮互审对抗（≤ 2~3 轮） | ✅ 单轮只读排雷 | ⏭️ 跳过 |
| **人工审核门禁** | 初版方案 + 每轮互审 + 分歧拍板 | 仅发现阻塞漏洞/高风险时暂停 | 直接执行 |
| **Codex 隔离执行** | ✅ `-s workspace-write` 串行 | ✅ `-s workspace-write` 串行 | ✅ `-s workspace-write` 串行 |
| **Gemini 验收** | ✅ 全量 diff + 实测 + 可选 review | ✅ 轻量 diff + 实测 + 可选 review | ✅ 轻量 diff + 实测 + 可选 review |

---

## ⚙️ 内置 Codex 参数与安全隔离规范

插件在 [skills/gemini-gpt-flow/SKILL.md](skills/gemini-gpt-flow/SKILL.md) 中强制统一了所有 Codex CLI（GPT）调用参数：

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

> **如何自定义 GPT 模型或推理深度？**
> 直接编辑 [skills/gemini-gpt-flow/SKILL.md](skills/gemini-gpt-flow/SKILL.md) 中的 `-m gpt-6.2-sol` 与 `model_reasoning_effort="xhigh"`，保存后下一轮对话立即生效。

---

## 📁 插件目录结构

```text
gemini-gpt-flow/
├── plugin.json                  # Antigravity 插件清单、图标与推荐启动词
├── install.sh                   # 一键安装脚本（支持 --copy 与 --link）
├── assets/
│   ├── logo.svg                 # Antigravity 插件卡片矢量图标
│   └── banner.jpg               # 项目架构宣传 Banner
├── rules/
│   └── AGENTS.md                # 常驻触发守卫规则（严格门禁 + 保守提醒）
├── skills/
│   └── gemini-gpt-flow/
│       └── SKILL.md             # 核心编排说明书（双模式、参数、隔离与门禁）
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
<summary><b>2. 过程中生成的 <code>codex-plan.md</code> 和 <code>gemini-review.md</code> 会污染我的业务 Git 仓库吗？</b></summary>

不会。`SKILL.md` 强制要求过程文档默认写入当前会话临时目录（或 `/tmp/gemini-gpt-flow/`），绝不允许误提交到目标业务仓库；并在验收阶段通过 `git status` 二次核查无残留。

</details>

<details>
<summary><b>3. 如何临时停用或卸载插件？</b></summary>

- **临时停用**：在 Antigravity 的 **Customizations → Plugins** 页面找到 `Gemini × GPT Flow` 一键开关，实时生效。
- **彻底卸载**：直接删除 `~/.gemini/config/plugins/gemini-gpt-flow` 即可（软链接模式下不会删除你的源码仓库）。

</details>

---

## 🤝 Contributing & License

欢迎提交 Issue 或 Pull Request 一起打磨更好用的 Gemini × GPT 双模型协同工作流！如果这个插件对你有帮助，欢迎点一个 ⭐ **Star** 让更多开发者看到。

本项目基于 [MIT License](LICENSE) 开源。
