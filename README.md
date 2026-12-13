# codex-collab

Antigravity 全局插件：实现 **Gemini × Codex** 双模式协同开发、多轮互审对抗、全过程人工拍板与受控沙箱执行。

## 目录结构

```text
codex-collab/
├── plugin.json                  # 插件清单与描述
├── README.md                    # 使用说明（不参与 Agent 上下文加载）
├── rules/
│   └── AGENTS.md                # 常驻触发守卫规则（严格门禁 + 保守提醒）
└── skills/
    └── codex-collab/
        └── SKILL.md             # 核心编排说明书（双模式、Codex 参数、权限隔离、人工门禁）
```

## 核心能力

1. **严格触发门禁（不乱触发）**
   - 仅在对话中明确出现 `@codex-collab`（`@[plugin:codex-collab]`）或用户明确确认启用时启动，绝不擅自拉起。
   - 日常开发、单模块改动或问答零打扰；仅在重大跨模块架构改造、方案争议或高风险/不可逆变更前轻声询问一次。
2. **双运行模式**
   - **完整闭环模式**：Gemini 规划（+人审）→ Codex ⇄ Gemini 互审对抗（每次人话转译 + 人审，最多 2~3 轮直至一致）→ Codex 执行 → Gemini 验收。
   - **直通执行模式**：已有现成方案时跳过规划与多轮对抗，支持「先让 Codex 只读审一遍方案再执行」或「纯直通执行」，默认保留轻量 Gemini 验收（可选 `codex exec review --uncommitted`）。
3. **全过程人工控制**
   - 初版方案产出后、每次 Gemini 审核并人话转译 Codex 意见后、直通先审发现阻塞风险时，以及遇到需求歧义/实质分歧/高风险取舍时，都会暂停等待人工拍板。
4. **统一的 Codex 运行参数与隔离机制**
   - 统一强制使用 `-m gpt-6.2-sol -c 'model_reasoning_effort="xhigh"' --ephemeral --color never`。
   - 审核阶段固定 `-s read-only`，执行阶段才开启 `-s workspace-write`；同一仓库禁止并发多个写模式进程。

## 安装为全局插件

将本仓库软链接到 Antigravity 全局插件目录即可实时生效：

```bash
mkdir -p ~/.gemini/config/plugins
ln -s "$(pwd)" ~/.gemini/config/plugins/codex-collab
```
