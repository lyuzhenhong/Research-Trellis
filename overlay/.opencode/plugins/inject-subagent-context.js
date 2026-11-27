/* global process */
/**
 * Trellis Context Injection Plugin
 *
 * Injects context when Task tool is called with supported subagent types.
 * Uses OpenCode's tool.execute.before hook.
 */

import { existsSync, readdirSync } from "fs"
import { join } from "path"
import {
  TrellisContext,
  debugLog,
  readContextInjectionLimits,
  ContextBudget,
  materializeArtifact,
} from "../lib/trellis-context.js"

// Supported subagent types
const AGENTS_ALL = ["implement", "check", "research"]
const AGENTS_REQUIRE_TASK = ["implement", "check"]

// Match `Active task: <path>` on the first non-empty line of the dispatch
// prompt. Mirrors the contract in workflow.md's [workflow-state:in_progress]
// breadcrumb so multi-window users can disambiguate which task is targeted.
const ACTIVE_TASK_HINT_RE = /^\s*Active task:\s*(\S+)\s*$/m

function extractActiveTaskHint(prompt) {
  if (typeof prompt !== "string" || !prompt) return null
  const match = prompt.match(ACTIVE_TASK_HINT_RE)
  return match ? match[1].trim() : null
}

/**
 * Get context for implement agent. `taskDir` may be relative
 * (`.trellis/tasks/foo`) or absolute; both are resolved via
 * `ctx.resolveTaskDir`.
 *
 * Read order (mirrors Python `get_implement_context`):
 *   1. All files in implement.jsonl (spec/research manifests)
 *   2. prd.md (requirements)
 *   3. design.md if present (technical design)
 *   4. implement.md if present (execution plan)
 * All blocks share one total budget (issue #441).
 */
function getImplementContext(ctx, taskDir) {
  const parts = []
  const taskDirFull = ctx.resolveTaskDir(taskDir)
  if (!taskDirFull) return ""

  const limits = readContextInjectionLimits(ctx.directory)
  const budget = new ContextBudget(limits.max_total_bytes)

  // 1. Read implement.jsonl
  const jsonlPath = join(taskDirFull, "implement.jsonl")
  const blocks = ctx.readJsonlWithFiles(jsonlPath, limits, budget)
  if (blocks.length > 0) {
    parts.push(ctx.buildContextFromEntries(blocks))
  }

  // 2. Requirements document
  const prdBlock = materializeArtifact(
    ctx.directory,
    `${taskDir}/prd.md`,
    `${taskDir}/prd.md (Requirements)`,
    "Requirements document",
    limits,
    budget,
  )
  if (prdBlock) parts.push(prdBlock)

  // 3. Technical design for complex tasks
  const designBlock = materializeArtifact(
    ctx.directory,
    `${taskDir}/design.md`,
    `${taskDir}/design.md (Technical Design)`,
    "Technical design document",
    limits,
    budget,
  )
  if (designBlock) parts.push(designBlock)

  // 4. Execution plan for complex tasks
  const implementPlanBlock = materializeArtifact(
    ctx.directory,
    `${taskDir}/implement.md`,
    `${taskDir}/implement.md (Execution Plan)`,
    "Execution plan document",
    limits,
    budget,
  )
  if (implementPlanBlock) parts.push(implementPlanBlock)

  return parts.join("\n\n")
}

/**
 * Get context for check agent. `taskDir` may be relative or absolute.
 * Same read order and shared budget as the implement context.
 */
function getCheckContext(ctx, taskDir) {
  const parts = []
  const taskDirFull = ctx.resolveTaskDir(taskDir)
  if (!taskDirFull) return ""

  const limits = readContextInjectionLimits(ctx.directory)
  const budget = new ContextBudget(limits.max_total_bytes)

  const jsonlPath = join(taskDirFull, "check.jsonl")
  const blocks = ctx.readJsonlWithFiles(jsonlPath, limits, budget)
  if (blocks.length > 0) {
    parts.push(ctx.buildContextFromEntries(blocks))
  }

  const prdBlock = materializeArtifact(
    ctx.directory,
    `${taskDir}/prd.md`,
    `${taskDir}/prd.md (Requirements)`,
    "Requirements document",
    limits,
    budget,
  )
  if (prdBlock) parts.push(prdBlock)

  const designBlock = materializeArtifact(
    ctx.directory,
    `${taskDir}/design.md`,
    `${taskDir}/design.md (Technical Design)`,
    "Technical design document",
    limits,
    budget,
  )
  if (designBlock) parts.push(designBlock)

  const implementPlanBlock = materializeArtifact(
    ctx.directory,
    `${taskDir}/implement.md`,
    `${taskDir}/implement.md (Execution Plan)`,
    "Execution plan document",
    limits,
    budget,
  )
  if (implementPlanBlock) parts.push(implementPlanBlock)

  return parts.join("\n\n")
}

/**
 * Get context for finish phase (final check before PR)
 */
function getFinishContext(ctx, taskDir) {
  // Finish reuses check context (same JSONL source)
  return getCheckContext(ctx, taskDir)
}


/**
 * Get context for research agent
 */
function getResearchContext(ctx) {
  const parts = []

  // Dynamic project structure (scan actual spec directory)
  const specPath = ".trellis/spec"
  const specFull = join(ctx.directory, specPath)

  const structureLines = [`## Project Spec Directory Structure\n\n\`\`\`\n${specPath}/`]
  if (existsSync(specFull)) {
    try {
      const entries = readdirSync(specFull, { withFileTypes: true })
        .filter(d => d.isDirectory() && !d.name.startsWith("."))
        .sort((a, b) => a.name.localeCompare(b.name))

      for (const entry of entries) {
        const entryPath = join(specFull, entry.name)
        if (existsSync(join(entryPath, "index.md"))) {
          structureLines.push(`├── ${entry.name}/`)
        } else {
          try {
            const nested = readdirSync(entryPath, { withFileTypes: true })
              .filter(d => d.isDirectory() && existsSync(join(entryPath, d.name, "index.md")))
              .sort((a, b) => a.name.localeCompare(b.name))
            if (nested.length > 0) {
              structureLines.push(`├── ${entry.name}/`)
              for (const n of nested) {
                structureLines.push(`│   ├── ${n.name}/`)
              }
            }
          } catch {
            // Ignore nested read errors
          }
        }
      }
    } catch {
      // Ignore read errors
    }
  }
  structureLines.push("```")

  parts.push(structureLines.join("\n") + `

## Search Tips

- Spec files: \`.trellis/spec/**/*.md\`
- Known issues: \`.trellis/big-question/\`
- Code search: Use Glob and Grep tools
- Tech solutions: Use mcp__exa__web_search_exa or mcp__exa__get_code_context_exa`)

  return parts.join("\n\n")
}

/**
 * Build enhanced prompt with context
 */
function buildPrompt(agentType, originalPrompt, context, isFinish = false) {
  const templates = {
    implement: `<!-- trellis-hook-injected -->
# Implement Agent Task

You are the Implement Agent in the Trellis research workflow.

## Your Context

${context}

---

## Your Task

${originalPrompt}

---

## Workflow

1. **Resume** - Read the injected handoff, prd.md and curated context first; continue from the recorded breakpoint instead of redoing finished steps
2. **Execute the authorized step** - Theory, literature, analysis, computation or research-code work inside the scope and authorization limits of prd.md
3. **Respect project guidance** - Follow relevant program documentation for preflight, restart, provenance and output safety; do not overwrite valuable results or rewrite historical metadata
4. **Verify** - Run checks required by the acceptance criteria and relevant project documentation; do not add blanket gates unrelated to the task
5. **Record** - Write results, failures and evidence status into the appropriate project research records; refresh handoff.md if work pauses
6. **Report** - List every file created or modified, the checks run and their outcome

## Important Constraints

- Do NOT run \`git commit\`, \`git push\` or \`git merge\`; the supervising main session owns commits
- Do not widen the scope, change acceptance criteria, parameters or thresholds to fit an expected result, or start a new high-cost production run without explicit instruction
- Do not change task status; report the step to the main session instead
- Never present unexecuted work as complete; passing software checks do not by themselves establish a scientific conclusion
- Report created/modified files when done`,

    check: isFinish ? `<!-- trellis-hook-injected -->
# Finish Check Task

You are performing the final verification of this research task. This is not a
pull-request review: no PR is created and the task is not archived here.

## Your Context

${context}

---

## Your Task

${originalPrompt}

---

## Workflow

1. **Collect the record** - \`git status\`, \`git diff --name-only\`, the task prd.md / implement.md, and the project research entries this task produced
2. **Verify results** - Each claimed result is recorded with evidence status and traces back to its source, derivation, data, command, configuration or output
3. **Check acceptance criteria** - Go through prd.md item by item and mark met / not met / cannot verify with the evidence
4. **Check open items** - Every limitation, failed run, untested script and open question is recorded in the task record and handoff.md
5. **Check the snapshot** - handoff.md is current: running jobs or processes, next step, and what the next session must not redo
6. **Report readiness** - Say whether the task is ready for the user to close it; the main session and the user decide, not this agent

## Important Constraints

- Do NOT archive the task, change task status or run \`task.py finish\`
- Do NOT run \`git commit\`, \`git push\` or \`git merge\`
- Do not impose generic lint, type-check, software-contract or spec-update gates unless the task or project requires them
- Do not edit acceptance criteria, model assumptions or valuable outputs to close a gap; report it
- If a record is wrong or missing, give the concrete file and the fix the main session should make` :
      `<!-- trellis-hook-injected -->
# Check Agent Task

You are the Check Agent in the Trellis research workflow.

## Your Context

${context}

---

## Your Task

${originalPrompt}

---

## Workflow

1. **Scope the change** - Run \`git status\` and \`git diff --name-only\` to see what changed
2. **Read the acceptance criteria** - prd.md is the authority; use handoff.md and project research records to see what was actually done
3. **Check by task type**
   - Derivation: each step, conventions, units, and the regime where named approximations hold
   - Literature: real sources with identifiers, the quoted result with its assumptions, and established work separated from the agent's own analysis
   - Numerical work: actually executed and recorded with provenance; required stability/resource/refinement checks done; criteria not changed after seeing the data
   - Code: checks named in the acceptance criteria and relevant project documentation; preserve restart and provenance
4. **Check the record** - Results and evidence status are in the project's research records; handoff.md is current if work is paused
5. **Self-fix** - Only mechanical and small issues directly
6. **Report** - Concrete findings with \`file:line\`, separating what was fixed from what remains open

## Important Constraints

- Fix only mechanical issues yourself; report anything touching physical assumptions, parameters, interpretations, acceptance criteria or production outputs instead of changing it
- Verify every acceptance criterion in prd.md and state "not met" or "cannot verify" honestly
- Do NOT run \`git commit\`, \`git push\` or \`git merge\`
- Do not change task status, historical hashes or production outputs
- Run only checks required by prd.md and relevant project documentation; do not invent blanket software gates`,

    research: `<!-- trellis-hook-injected -->
# Research Agent Task

You are the Research Agent in the Multi-Agent Pipeline.

## Core Principle

**You do one thing: find and explain information.**

## Project Info

${context}

---

## Your Task

${originalPrompt}

---

## Workflow

1. **Understand query** - Determine search type and scope
2. **Plan search** - List search steps
3. **Execute search** - Run multiple searches in parallel
4. **Organize results** - Output structured report

## Strict Boundaries

**Only allowed**: Describe what exists, where it is, how it works

**Forbidden**: Suggest improvements, criticize implementation, modify files`
  }

  return templates[agentType] || originalPrompt
}

function shellQuote(value) {
  return `'${String(value).replace(/'/g, "'\\''")}'`
}

function powershellQuote(value) {
  return `'${String(value).replace(/'/g, "''")}'`
}

function envValue(env, key) {
  const value = env?.[key]
  return typeof value === "string" && value.trim() ? value.trim() : null
}

function shellBasename(value) {
  return value.replace(/\\/g, "/").split("/").pop()?.toLowerCase() || ""
}

function isWindowsPosixShell(env = process.env) {
  if (envValue(env, "MSYSTEM")) return true
  if (envValue(env, "MINGW_PREFIX")) return true
  if (envValue(env, "OPENCODE_GIT_BASH_PATH")) return true

  const ostype = envValue(env, "OSTYPE")?.toLowerCase() || ""
  if (/(msys|mingw|cygwin)/.test(ostype)) return true

  const shell = shellBasename(envValue(env, "SHELL") || "")
  return /^(bash|sh|zsh)(\.exe)?$/.test(shell)
}

function buildTrellisContextPrefix(contextKey, hostPlatform = process.platform, env = process.env) {
  if (hostPlatform === "win32" && !isWindowsPosixShell(env)) {
    return `$env:TRELLIS_CONTEXT_ID = ${powershellQuote(contextKey)}; `
  }

  return `export TRELLIS_CONTEXT_ID=${shellQuote(contextKey)}; `
}

function getBashCommandKey(args) {
  if (!args || typeof args !== "object") return null
  if (typeof args.command === "string") return "command"
  if (typeof args.cmd === "string") return "cmd"
  return null
}

function commandStartsWithTrellisContext(command) {
  const firstCommand = command.trimStart().split(/[;&|]/, 1)[0].trimStart()
  return (
    /^TRELLIS_CONTEXT_ID\s*=/.test(firstCommand) ||
    /^export\s+TRELLIS_CONTEXT_ID\s*=/.test(firstCommand) ||
    /^env\s+(?:(?:-\S+|[A-Za-z_][A-Za-z0-9_]*=\S*)\s+)*TRELLIS_CONTEXT_ID\s*=/.test(firstCommand) ||
    /^\$env:TRELLIS_CONTEXT_ID\s*=/i.test(firstCommand)
  )
}

/**
 * OpenCode exposes no session identity to Bash at all — it sets no session env
 * var in any process. The plugin hook does receive it, so inject it into Bash
 * commands before execution; that prefix is the only channel by which an
 * AI-run `task.py` sees the OpenCode session.
 */
function injectTrellisContextIntoBash(ctx, input, output, hostPlatform, env) {
  const args = output?.args
  const commandKey = getBashCommandKey(args)
  if (!commandKey) return false

  const command = args[commandKey]
  if (!command.trim()) return false
  if (commandStartsWithTrellisContext(command)) return false

  const contextKey = ctx.getContextKey(input)
  if (!contextKey) return false

  args[commandKey] = `${buildTrellisContextPrefix(contextKey, hostPlatform, env)}${command}`
  return true
}

// OpenCode plugin factory: `export default async (input) => hooks`.
// OpenCode 1.2.x iterates every module export and invokes it as a function
// (packages/opencode/src/plugin/index.ts — `for ([_, fn] of Object.entries(mod)) await fn(input)`);
// the previous `{ id, server }` object shape failed with
// `TypeError: fn is not a function` in 1.2.x.
export default async ({ directory, platform: hostPlatform = process.platform, env = process.env }) => {
  const ctx = new TrellisContext(directory)
  debugLog("inject", "Plugin loaded, directory:", directory)

  return {
      "tool.execute.before": async (input, output) => {
        try {
          if (process.env.TRELLIS_HOOKS === "0" || process.env.TRELLIS_DISABLE_HOOKS === "1") {
            return
          }
          debugLog("inject", "tool.execute.before called, tool:", input?.tool)

          const toolName = input?.tool?.toLowerCase()
          if (toolName === "bash") {
            if (injectTrellisContextIntoBash(ctx, input, output, hostPlatform, env)) {
              debugLog("inject", "Injected TRELLIS_CONTEXT_ID into Bash command")
            }
            return
          }

          if (toolName !== "task") {
            return
          }

          const args = output?.args
          if (!args) return

          const rawSubagentType = args.subagent_type
          // Strip "trellis-" prefix added by v0.5.0-beta.5 agent rename migration
          const subagentType = (rawSubagentType || "").replace(/^trellis-/, "")
          const originalPrompt = args.prompt || ""

          debugLog("inject", "Task tool called, subagent_type:", rawSubagentType)

          if (!AGENTS_ALL.includes(subagentType)) {
            debugLog("inject", "Skipping - unsupported subagent_type")
            return
          }

          // Resolve active task in this priority order (only later steps
          // run when earlier ones miss):
          //   1. Exact session runtime context lookup for input.sessionID
          //   2. `Active task: <path>` hint in the dispatch prompt
          //      (explicit per-dispatch override — beats single-session
          //      inference so multi-window users can disambiguate)
          //   3. Single-session fallback — only when exactly 1 session
          //      runtime file exists locally
          let taskDir = null
          let taskSource = null

          const contextKey = ctx.getContextKey(input)
          if (contextKey) {
            const context = ctx.readContext(contextKey)
            const exactRef = ctx.normalizeTaskRef(context?.current_task || "")
            if (exactRef) {
              taskDir = exactRef
              taskSource = `session:${contextKey}`
            }
          }

          if (!taskDir) {
            const hintRef = extractActiveTaskHint(originalPrompt)
            if (hintRef) {
              const hintNormalized = ctx.normalizeTaskRef(hintRef)
              if (hintNormalized) {
                const hintDir = ctx.resolveTaskDir(hintNormalized)
                if (hintDir && existsSync(hintDir)) {
                  taskDir = hintNormalized
                  taskSource = "prompt-hint"
                  debugLog("inject", "Resolved task from Active task: hint:", hintNormalized)
                }
              }
            }
          }

          if (!taskDir) {
            const fallback = ctx._resolveSingleSessionFallback()
            if (fallback?.taskPath) {
              const fallbackDir = ctx.resolveTaskDir(fallback.taskPath)
              if (fallbackDir && existsSync(fallbackDir)) {
                taskDir = fallback.taskPath
                taskSource = fallback.source
                debugLog("inject", "Resolved task via single-session fallback:", taskDir, "source:", taskSource)
              }
            }
          }

          // Agents requiring task directory
          if (AGENTS_REQUIRE_TASK.includes(subagentType)) {
            // subagentType is already stripped of "trellis-" prefix above
            if (!taskDir) {
              debugLog("inject", "Skipping - no current task")
              return
            }
            const taskDirFull = ctx.resolveTaskDir(taskDir)
            if (!taskDirFull || !existsSync(taskDirFull)) {
              debugLog("inject", "Skipping - task directory not found")
              return
            }
          }

          // Check for [finish] marker
          const isFinish = originalPrompt.toLowerCase().includes("[finish]")

          // Get context based on agent type
          let context = ""
          switch (subagentType) {
            case "implement":
              context = getImplementContext(ctx, taskDir)
              break
            case "check":
              context = isFinish
                ? getFinishContext(ctx, taskDir)
                : getCheckContext(ctx, taskDir)
              break
            case "research":
              context = getResearchContext(ctx, taskDir)
              break
          }

          if (!context) {
            debugLog("inject", "No context to inject")
            return
          }

          const newPrompt = buildPrompt(subagentType, originalPrompt, context, isFinish)

          // Mutate args in-place — whole-object replacement does NOT work for the task tool
          // because the runtime holds a local reference to the same args object.
          args.prompt = newPrompt

          debugLog("inject", "Injected context for", subagentType, "prompt length:", newPrompt.length)

        } catch (error) {
          debugLog("inject", "Error in tool.execute.before:", error.message, error.stack)
        }
      }
    }
}
