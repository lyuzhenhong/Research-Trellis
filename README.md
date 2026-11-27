# Research-Trellis

**A lightweight, research-oriented overlay on official [Trellis 0.6.17](https://www.npmjs.com/package/@mindfoldhq/trellis/v/0.6.17) for cross-agent task continuity, subagent role separation, and context governance in long-horizon theoretical and computational research.**

[中文完整文档（Detailed Documentation in Chinese）](#一键初始化) · [Provenance & License (AGPL-3.0-only)](NOTICE.md)

## Why Research-Trellis?

Long-horizon theoretical physics and computational research rarely finish inside one session or under one subscription. Researchers routinely work across multiple local coding and research clients—such as **Codex, Claude Code, OpenCode (e.g., DeepSeek / Kimi / GLM), Kiro, Factory Droid, and Pi**—both to pair different models for implementation vs. independent verification and out of practical necessity when quotas or context windows run out.

In real research workflows, this exposes three recurring failure modes:

1. **Awkward mid-task handoffs when switching clients (e.g., Codex quota exhausted -> OpenCode takes over):** Chat histories and session pointers are isolated per client, and a sudden quota cutoff leaves no chance to ask the outgoing model for a clean summary. Without on-disk checkpointing, the incoming agent in OpenCode or Claude Code starts blind—re-running expensive calculations that already passed, mistaking an unanalyzed simulation output for a verified physical conclusion, or drifting outside the authorized scope.
2. **Single-model blind spots vs. multi-agent coordination:** Using a single session to derive equations, write simulation scripts, and check its own work invites correlated algebra, unit, and convention errors. Delegating to role-separated subagents (`implement`, `check`, `research`) across distinct models catches errors earlier—provided every subagent receives the exact task boundaries and research records rather than a blank slate or a noisy full-repo dump.
3. **Software-engineering bloat in stock agent harnesses:** Off-the-shelf orchestrators (including stock Trellis) assume software feature tickets—enforcing `frontend`/`backend` spec layers, mandatory lint/type-check/PR gates, 7-section interface contracts, and automatic task closure at session exit, while their subagent hooks inject software-delivery instructions that conflict with scientific workflows and overshadow personal research skills (such as `research-tree-markdown`).

`Research-Trellis` strips away software-only ceremony while preserving Trellis's task lifecycle, curated context manifests, and lifecycle hooks—turning it into a lightweight coordination and relay layer around a project's own research workspace.

## Architecture: Task Governance vs. Durable Research Knowledge

```mermaid
flowchart TB
    subgraph Clients["Heterogeneous Agent Clients (Switch Anytime)"]
        CX[Codex]
        OC[OpenCode<br/>DeepSeek / Kimi / ...]
        CC[Claude Code / Kiro / ...]
    end

    subgraph Governance["Research-Trellis (Process, Scope & Relay Layer)"]
        PRD["prd.md + implement/check.jsonl<br/>Goal, authorization limits & curated context"]
        HF["handoff.md (<60 lines)<br/>Current breakpoint, running jobs & next step"]
        SA["Native Research Subagents & Hooks<br/>trellis-research · trellis-implement · trellis-check"]
    end

    subgraph Workspace["Project Research Workspace (Durable Knowledge Layer)"]
        RT["Existing Research Tree / Notes (e.g. research-tree-markdown)<br/>Assumptions, derivations, code, RUN_LOGs & evidence labels"]
    end

    CX -->|Checkpoint & quota cutoff| HF
    HF -->|trellis-continue takeover| OC
    HF -->|trellis-continue takeover| CC
    OC --> SA
    SA -->|Curated context from PRD| PRD
    SA <-->|Read & write verified results first| RT
```

## Core Features

### 1. Checkpoint-Driven Cross-Client Handoff (`handoff.md` + `trellis-continue`)
- **Milestone checkpointing before interruptions happen:** After any result-bearing derivation, analysis, or numerical run (and before launching long jobs or pausing), durable scientific results are written to the project's research records first, and `.trellis/tasks/<task>/handoff.md` is overwritten as a concise (<60-line) execution snapshot: task goal and authorization boundary, completed items with links and evidence labels, exact breakpoint (active scripts, PIDs/job IDs, logs), ordered next step, and unverified caveats.
- **Deterministic cross-client takeover:** Because active-task pointers (`.trellis/.runtime/sessions/`) are session-local, `trellis-continue` lets a new client (e.g., OpenCode taking over an interrupted Codex task) bind the existing task directory, read `handoff.md` first, inspect `git status`/`git log` and newer outputs created after the handoff timestamp (treating unverified post-handoff artifacts as `Inferred`), and resume from the exact breakpoint without redoing verified work.
- **Pausing or switching agents ≠ task completion:** Ending a session or switching models keeps the task `in_progress`; finishing and archiving happen only after explicit researcher confirmation.

### 2. Role-Separated Native Research Subagents & De-bloated Context Hooks
- **Three specialized subagent roles** across Claude Code, Codex, OpenCode, and Kiro:
  - `trellis-research`: Read/search-only agent for project notes, run logs, and external papers; persists cited findings and evidence status to `{TASK_DIR}/research/*.md` without touching project code or notes.
  - `trellis-implement`: Executes only the approved derivation, simulation, or code step within `prd.md` limits (blocking unauthorized `git commit`/`push`, scope expansion, or unapproved high-cost production runs).
  - `trellis-check`: Independent verification agent auditing derivations (signs, units, limiting cases), literature provenance, and numerical stability/restart checks against `prd.md` and `.trellis/spec/research/core/index.md`—supporting heterogeneous model assignment (e.g., coding model for `implement`, reasoning model for `check`).
- **End-to-end hook alignment:** Rewrites `workflow.md`, core Trellis skills, agent definitions, **and** the underlying subagent context-injection hooks (`.claude/hooks/inject-subagent-context.py`, `.codex/hooks/inject-subagent-context.py`, `.opencode/plugins/inject-subagent-context.js`, plus Kiro IDE 1.x / CLI V3 `v1` hooks) so subagents receive curated `implement.jsonl` / `check.jsonl` context without conflicting `Run lint and typecheck` or 7-section PR prompts.

### 3. Clean Boundary Between Trellis and Personal Research Skills
- **Single source of truth for science:** Scientific assumptions, derivations, simulation contracts, and run logs stay in the project's own directories (without forcing `Phase_*` renaming or rigid mathematical templates).
- **Explicit `AGENTS.md` dual-block routing:** Appends an independent `RESEARCH-TRELLIS` managed block alongside upstream `TRELLIS` (safe across `trellis update`), explicitly clarifying that `.agents/skills/` hosts both Trellis skills and personal research skills, and routing scientific record maintenance to `research-tree-markdown` while keeping scope, approvals, and handoffs in Trellis.

### 4. One-Command Transactional Multi-Platform Installer (`research-setup`)
- **Off-project staged assembly (`init`, `add-agents`, `--dry-run`):** Stages Git initialization, personal skill installation (from `$HOME/skills` or `github:OWNER/REPO`, excluding `Archived/*` and protecting full personal `research-tree-markdown` over the bundled fallback), official Trellis 0.6.17 initialization, unused `00-bootstrap-guidelines` cleanup, and `.gitignore` audit before touching the target project.
- **Independent platform selection & rollback safety:** Independently configures `--trellis-agents` and `--skills-agents` (defaulting to Claude Code, Codex, OpenCode, Factory Droid, Kiro, and Pi; also supporting Cursor, Devin, and Kilo Code), backed by SHA-256 preflight conflict checks and `.research-trellis-backups/` recovery receipts.

### Quick Start

```bash
git clone https://github.com/lyuzhenhong/Research-Trellis.git
cd Research-Trellis
mkdir -p "$HOME/.local/bin"
ln -s "$(pwd -P)/setup-research.sh" "$HOME/.local/bin/research-setup"

# Preview setup on an existing or new research project directory
research-setup init /path/to/your-research-project --dry-run

# Apply setup (reads personal skills from $HOME/skills by default, or pass --skills-source github:OWNER/REPO)
research-setup init /path/to/your-research-project
```

---

在官方 Trellis **0.6.17** 上安装面向长程理论与计算科研的跨 Agent 接力、子代理分工与上下文治理工作流。重点解决多工具切换（如 Codex 额度耗尽后切到 OpenCode / Claude Code 继续同一课题）时的断点恢复与上下文丢失问题，同时去除原版面向软件开发的强制 lint、type-check、PR 审核和七章节接口规范：科研推导、文献与运行记录留在项目自己的研究目录（由 `research-tree-markdown` 等个人 Skills 管理），Trellis 负责任务边界、按清单注入 `implement` / `check` / `research` 子代理上下文，并通过精简的 `handoff.md` 与 `trellis-continue` 实现跨会话、跨客户端无损接续——不强加固定 `Phase_*` 目录，也不把暂停、换模型或结束会话当作任务完成。

## 一键初始化

`research-setup` 适用于已经存放笔记、论文、参考文献、代码和 Handoff 的项目目录。它在临时目录运行官方 Trellis 和 Skills CLI，验证后逐个安装目标文件。需要 Bash、Python 3.9+、Git 2.28+ 和与 Node.js 兼容的 `npx`。可复用本机的 Trellis 0.6.17，其他情况使用 `npx` 调用固定版本。通过 GitHub 获取来源时使用已认证的 `gh`。

默认启用的 `skills@1.8.1` 要求 Node.js **≥22.20.0**。仅运行 Trellis 0.6.17 时（如 `init --skills-agents none`）要求 Node.js **≥18.17.0**。安装器会在创建临时项目或调用 CLI 前检查 `node --version`。自定义 Skills 版本的安装也使用 npm 的 `--engine-strict`。[Trellis 0.6.17](https://www.npmjs.com/package/@mindfoldhq/trellis/v/0.6.17) · [Skills 1.8.1](https://www.npmjs.com/package/skills/v/1.8.1)

在包含 `setup-research.sh` 的 Research-Trellis 工作副本中，把命令链接到 PATH 上的目录。以下以 `~/.local/bin` 为例。

```bash
mkdir -p "$HOME/.local/bin"
ln -s "$(pwd -P)/setup-research.sh" "$HOME/.local/bin/research-setup"
export PATH="$HOME/.local/bin:$PATH"

research-setup init /path/to/Research_Project --dry-run
research-setup init /path/to/Research_Project
```

在项目根目录可直接运行 `research-setup init .`。已有的独立 Git 仓库、任务、Journal 和项目内容均保留。新 Git 仓库保持无提交。研究目录和计算工作由项目自己管理。

### 全局配置与来源

将 [config.example.json](config.example.json) 复制到 `~/.config/research-setup/config.json` 后按需修改。也可通过 `XDG_CONFIG_HOME` 或 `--config /path/to/config.json` 选择配置位置。命令行覆盖同名字段，未设置的字段使用内建默认值。初次初始化的 `developer` 默认取本机用户名，已有项目的开发者身份保留。

默认同时为 **Claude Code、Codex、OpenCode、Factory/Droid、Kiro、Pi** 初始化 Trellis 并安装个人 Skills；**Cursor、Devin、Kilo Code** 仍受支持，但不默认选中。Kiro 在 Trellis CLI 中的参数为 `kiro`，在 Skills CLI 中为 `kiro-cli`，两者指向同一个 Kiro 平台，并非重复安装。

```bash
research-setup init . \
  --trellis-agents codex,claude,opencode,droid,kiro,pi \
  --skills-agents codex,claude-code,opencode,droid,kiro-cli,pi \
  --skills-mode copy
```

- 默认使用当前初始化器工作副本随附的 Overlay 快照。报告列出内容指纹。可通过 `--overlay-source` 选择本地 Git 工作副本或 `github:OWNER/REPO`，用 `--overlay-ref` 固定完整提交 SHA 或 tag。选择 tag 时报告解析到的 SHA。升级时先预览并审阅冲突。
- 默认从 `$HOME/skills` 选取含 `SKILL.md` 的目录。目录名须与 Skill 的 `name` 一致。`skills_exclude` 支持匹配名称或来源相对路径的 glob，默认排除 `trellis-*` 和 `Archived/*`。重复传 `--skills-exclude GLOB` 可替换这组规则。
- `--skills-source github:OWNER/REPO#TAG_OR_SHA` 支持 GitHub 来源（例如 `--skills-source github:lyuzhenhong/Research-Skills`）。也可省略 `#TAG_OR_SHA` 使用来源仓库的默认分支，锁文件会记录实际检出的提交。`--skills-agents none` 跳过个人 Skills。
- `copy` 使用 Skills CLI 的复制模式。通用平台共用 `.agents/skills`，Claude Code、Devin 和 Kiro CLI 有各自的安装目录。`symlink` 在 `.agents/skills` 保存项目内副本，其他目录使用相对链接。校验覆盖脚本的执行位与文件树，包括 references 和 scripts。支持与 Skills 1.8.1 一致的过滤规则（如 `metadata.json` 与 Python 缓存），遇到源 Skill 内部的链接会报错供审阅。

固定已验证的 Overlay 提交示例。

```bash
research-setup init . --dry-run \
  --overlay-source github:lyuzhenhong/Research-Trellis \
  --overlay-ref <COMMIT_SHA>
```

### 平台标识与增补

以下标识已通过本机 Trellis 0.6.17 和 Skills 1.8.1 的帮助、版本及实际安装核对。

| 平台 | `--trellis-agents` / 官方 `init` 开关 | `--skills-agents` |
| --- | --- | --- |
| Claude Code | `claude` / `--claude` | `claude-code` |
| Codex | `codex` / `--codex` | `codex` |
| OpenCode | `opencode` / `--opencode` | `opencode` |
| Cursor | `cursor` / `--cursor` | `cursor` |
| Devin | `devin` / `--devin` | `devin` |
| Factory Droid | `droid` / `--droid` | `droid` |
| Kilo Code | `kilo` / `--kilo` | `kilo` |
| Kiro | `kiro` / `--kiro` | `kiro-cli` |
| Pi | `pi` / `--pi` | `pi` |

```bash
research-setup add-agents . \
  --trellis-agents cursor,kiro,pi \
  --skills-agents cursor,kiro-cli,pi
```

`add-agents` 仅处理显式指定的一侧或两侧。Trellis 增补通过 0.6.17 的官方平台注册路径执行。上游在空任务目录会回退到完整初始化，因而增补在临时目录中调用。预检比对已有平台注册、模板哈希和新平台文件，任务、Journal 和 Handoff 均在增补写入范围之外。它在临时目录用同版官方解析器读取项目的配置、科研 Spec 和 Workflow，检查 `packages` 和 `phase`。超出范围的写入、文件冲突或解析失败会中止安装。Trellis 0.6.17 之外的版本需要重新验证兼容性。

报告分别记录 Trellis 平台注册、科研 Overlay 文件校验和实际客户端验证状态。Claude Code、Codex、OpenCode 和 Kiro 有平台专用科研 Overlay。Kiro IDE 1.x 与 Kiro CLI V3 共用 `.kiro/skills/` 的个人 Skills；Kiro 的主要 Agent、科研 Skills 和独立的 v1 Hooks 配置由 Overlay 修复官方 Trellis 0.6.17 的旧版 Kiro 配置。Kiro CLI 2.x 的旧 Agent Hook 语法不作为此修复的验证目标。Cursor、Devin、Factory、Kilo、Pi 的平台级配置沿用上游，Pi 可读取共享科研 Skills。安装时的文件与 Trellis 上下文检查不会运行客户端会话，各平台的 Hook 注入、Agent dispatch 与 Handoff 接力仍需在客户端实测。

### 预览、冲突与恢复

`--dry-run` 会完整组装、预检和验证，可能下载固定版本依赖。目标目录保持原样。只有本次临时首次初始化生成、且与官方 0.6.17 默认任务匹配的 Bootstrap 才会被清理，已有同名任务、指南和 Spec 脚手架保留。

`AGENTS.md` 保留由官方 Trellis 管理的 `TRELLIS` 标记块，另由 Research-Trellis 管理 `RESEARCH-TRELLIS` 标记块；两者不能安全地直接合并，未来的 `trellis update` 可能重建官方管理区。科研职责与个人 Skills 路由统一写入 Research-Trellis 管理区：Trellis 负责任务范围、审批与 Handoff，`research-tree-markdown` 负责科研记录和项目已有目录；`.agents/skills/` 同时包含 Trellis Skills 与个人 Skills，不是 Trellis 专有目录。已有规则在 `.gitignore` 和 `.gitattributes` 中保留优先级。已有个人 `research-tree-markdown` 保持原样。选择向共享目录安装个人版时，只有指纹与随附 Overlay 简版一致的单文件 Skill 才会被备份并换为完整个人版。重新执行相同命令会验证已安装内容。

`init` 把缺少的默认忽略规则放在原规则之前，保留原字节和顺序。`init` 和 `add-agents` 都通过 `git check-ignore` 检查暂存规则的效果。检查覆盖项目根目录的 `.env`、常见及现有的 `.env.*`、显式命名的例外和 `.research-trellis-backups/`。生效的用户例外保留并触发警告，`.env.example` 可以继续作为示例跟踪。已被 Git 跟踪的环境文件和备份也会收到警告。

冲突报告提供目标路径和文件指纹。审阅后可对 Overlay 清单内的单一复制文件使用 `--replace PATH`，或用 `--skip PATH` 保留该路径。两项均可重复传入。标记块冲突需手工合并，个人 Skills 冲突可通过明确的排除规则保留原有内容。

#### 中断后核对恢复

安装器先把原文件备份到 `.research-trellis-backups/setup-*/original/`，再写入同级的 `receipt.json`。安装报错时会尝试回滚。若进程被强制停止，`pending` 表示发布可能只完成了一部分，`complete` 表示已写入并校验。若同次备份目录内还没有收据，发布尚未开始。备份可能含私有配置，提交前检查忽略效果。

1. 逐项比较收据 `files` 中的 `before`、`after` 与当前路径。普通文件比较 SHA-256 和权限位，符号链接比较链接文字。当前状态已等于 `before` 时可以跳过。当前状态与两者都不相符时，保留现有内容供人工合并。
2. 只有当前状态等于 `after`，才考虑恢复。若 `before` 为 `null`，该路径是本次新增文件。否则先核对 `original/` 下的同名备份与 `before` 一致，再按原类型和权限恢复。遇到父目录已变成符号链接时先停止核对该路径。
3. `new_directories` 中的目录可从深到浅核对，只移除空目录。`new_git` 为真时，用 `git_after` 核对 `.git` 下的路径列表和文件指纹。遇到较早的收据没有 `git_after`、已有提交或发现后续编辑时，保留该仓库。

可在 Research-Trellis 工作副本的根目录运行以下只读命令，核对单个路径。请替换收据路径和 `.gitignore`。

```bash
python3 -B - /path/to/project/.research-trellis-backups/setup-XXX/receipt.json .gitignore <<'PY'
from dataclasses import asdict
import json
from pathlib import Path
import sys
from install import safe_relative
from research_setup_transaction import Plan

receipt = Path(sys.argv[1]).resolve(strict=True)
relative = safe_relative(sys.argv[2], "receipt entry")
record = json.loads(receipt.read_text())["files"][relative.as_posix()]
current = Plan(receipt.parents[2]).observe(relative)
backup = Plan(receipt.parent / "original").observe(relative)
print(json.dumps(dict(record, current=asdict(current) if current else None,
                      backup=asdict(backup) if backup else None), indent=2))
PY
```

## 手动安装 Overlay

需要 Git、Bash、Python 3，以及官方 Trellis 0.6.17（上游 CLI 要求 Node.js ≥18.17.0）。对尚未初始化的科研项目，先运行官方初始化。以下启用三个平台。

```bash
npm install -g @mindfoldhq/trellis@0.6.17
cd /path/to/New_Research_Project
git init
trellis init --claude --codex --opencode --no-monorepo
```

已有 Git 和 Trellis 的项目不需要重新 `git init` 或 `trellis init`。要启用客户端 Hook，请先通过官方 Trellis 初始化启用相应平台，保留其注册设置；只有 Hook 文件不能代替注册。不要用 `--force` 更新一个正在使用的项目。先取得本仓库的工作副本，再预览和安装：

```bash
git clone https://github.com/lyuzhenhong/Research-Trellis.git
cd Research-Trellis
bash install.sh --dry-run /path/to/New_Research_Project
bash install.sh /path/to/New_Research_Project
```

手动 Overlay 安装器仅在目标项目已有 `.kiro/agents/trellis.json`（即先运行官方 `trellis init --kiro`）时安装 Kiro 的科研 Agent、Skills 与 Hooks；没有启用 Kiro 的项目不会被额外写入 `.kiro/`。仅对哈希匹配的官方 0.6.17 基线自动替换；其他不同内容预检报冲突，默认不写入任何文件。审阅 `diff` 后，可使用 `--replace 目标相对路径` 明确替换某一个清单文件，也可自行合并；不要删除现有定制来消除冲突。每个被改动的原文件备份至目标项目的 `.research-trellis-backups/`；不要将可能含有私有配置的备份提交到 Git。`--dry-run` 不创建文件或备份，重复运行不会再追加相同内容。

`AGENTS.md` 只在官方 `TRELLIS` 托管区之外追加独立的 `RESEARCH-TRELLIS` 科研约定，保留已有内容的原字节。**已安装项目更新这一模板时不会自动替换旧的 `RESEARCH-TRELLIS` 块**；若重新运行 `init` 报出 edited block 冲突，应先备份本地 `AGENTS.md`，再人工审核并合并新模板，保留原有 `TRELLIS` 区与其他项目自定义说明。之前手动添加的 `PROJECT-RESEARCH-SKILLS` 第三区块可以在内容已并入科研约定后人工移除，避免重复；不要让安装器替你删除。`--replace AGENTS.md` 不能绕过此保护。`config.yaml` 保留不动。安装后从目标项目根目录核对：

```bash
python3 .trellis/scripts/get_context.py --mode packages
python3 .trellis/scripts/get_context.py --mode phase
```

可在项目的 `AGENTS.md` 托管区之外说明自己的研究目录、常用运行环境及验证约定。科学结果先进入项目研究记录，再更新任务的 `handoff.md`；暂停或换 Agent 时保留 `in_progress`。只有用户明确确认研究任务完成时才执行完成／归档流程。

## 只安装 Research Spec：Custom Registry

`specs/` 是 Trellis 0.6.17 的 direct spec registry：文件下载到 `.trellis/spec/`，不包含 Workflow、Skills、Agents 或 Hooks。公开或能通过 HTTP 访问仓库时：

```bash
trellis init --registry gh:lyuzhenhong/Research-Trellis/specs
```

默认分支不是 `main` 时在来源末尾加 `#分支名`。如果使用私有镜像或未公开分支，0.6.17 的 `gh:` registry 探测不会自动使用 `gh auth login` 的凭据；配置有读权限的 GitHub SSH 后，可以让 0.6.17 使用 Git backend：

```bash
trellis init --registry 'git@github.com:lyuzhenhong/Research-Trellis/specs#main'
```

已有 `.trellis/spec/` 时，交互提示请选择 **Append**（默认 Skip 不会下载），或显式加 `--append`，不要覆盖其他规范。如果没有 SSH 访问，使用有权限的 Git/`gh` clone，人工预览后仅将 `specs/research/core/index.md` 加到目标的 `.trellis/spec/research/core/index.md`（已有同名文件时先合并）。不要把 Token 填进 registry URL 或写入项目文件。Registry 不会把上游默认软件工作流切换为科研工作流；需要完整行为时使用 `install.sh`。

## 内容与升级

- `specs/`：跨项目科研规范、证据标签、provenance 和接力规则。
- `overlay/`：科研 Workflow、Trellis runtime Agents、平台 Skills／Agents／Commands、Codex／Claude Code／OpenCode 的上下文注入 Hook，以及配套 `research-tree-markdown`。
- `tests/`：纯文件安装及官方 0.6.17 集成验证，不运行科研计算。

官方初始化生成的 `.trellis/scripts/`、版本及模板哈希文件、任务、Journal、身份、客户端设置与已有科研内容不是模板的一部分。三个平台的注册配置由官方 init 负责；本仓库替换特定 Hook 的科研提示，不复制整份客户端 settings。

在模板仓库根目录运行测试。使用已安装的 Trellis 0.6.17 和可运行的 `npx skills@1.8.1` 时，可启用一键安装的真实 CLI 集成用例。

```bash
python3 -B -m unittest discover -s tests -v
RESEARCH_SETUP_LIVE=1 python3 -B -m unittest discover -s tests -v
```

测试只使用临时项目，包含源文件与 Hook 语法检查、研究资料哈希、现有任务保护、网络失败模拟和写入回滚。集成用例覆盖九平台注册、Skills 复制与项目内链接，以及在自定义工作流上增补平台。

升级 Trellis 时先执行 `trellis update --dry-run`。对本仓库维护的 Workflow、Agents、Skills、Commands 和三个 Hook 选择保留，或输出 `.new` 后逐项合并；不要用 `--force` 或另选 workflow 覆盖科研定制。官方 runtime 与本模板的兼容性需要重新测试：检查版本、Hook 注入协议和平台路由、`packages`/`phase`、接力与冲突备份，再更新安装器的版本与基线清单。不得仅修改版本号就声明兼容。

上游与提取来源见 [NOTICE](NOTICE.md)，许可证为 [AGPL-3.0-only](LICENSE)。

### Kiro IDE 与 Kiro CLI V3 验证

Kiro 官方启动命令是 `kiro-cli`（不是 `kiro-code`）。在 Kiro IDE 打开已信任的项目，或从项目根目录运行 `kiro-cli --v3`；在 CLI 使用 `/config skills`、`/config hooks` 查看是否读到项目级 Skills 和两个科研 Hooks，在 IDE 的 Agent Steering & Skills、Agent Hooks 面板核对。主 Agent 可选择 `trellis`；也可直接使用默认 Agent（项目 `AGENTS.md` 和 standalone Hooks 会提供核心工作流）。尝试 `/trellis-start`，或要求读取 `.trellis/workflow.md` 和当前 `handoff.md`。这不等于已经真实测试子 Agent 的派发与接力；首次使用请单独做客户端冒烟测试。

`.kiro/hooks/research-trellis.json` 使用 Kiro IDE 1.x / CLI V3 的 `version: v1`、`SessionStart` 与 `UserPromptSubmit` 事件。IDE 1.4.86 用工作区设置覆盖旧 `.kiro.hook` 文件内的 `enabled` 字段，因此 `trellis-workflow-state.kiro.hook` 采用手动触发的空操作。科研 Agent 通过独立 Hook 文件加载上下文。已有修改过的同名文件会触发指纹冲突，先用 `--dry-run` 检查。
