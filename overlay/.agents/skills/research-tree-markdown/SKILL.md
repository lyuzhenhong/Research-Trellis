---
name: research-tree-markdown
description: Use when working in a research project whose durable context is organized in Markdown files and directories. First discover and follow the project's existing structure; help keep derivations, literature notes, code, data provenance, run records, results, and open questions connected without imposing a fixed Phase-based layout.
---

# Research Workspace in Markdown

Use this skill to preserve scientific context across sessions and agents. The project may organize work by topic, experiment, instrument, paper, phase, or another established scheme. Do not rename or restructure that organization unless asked.

## Before editing

1. Inspect the repository's top-level README, research notes, handoff documents, and relevant directory indexes.
2. Identify the project's existing home for each kind of content: theory and assumptions; literature and citations; code and program instructions; input data and provenance; run records; analysis and results.
3. Link to existing records instead of copying them. Preserve user edits and historical logs.
4. If the right destination is unclear, make a small, reversible addition to the closest relevant document and explain the choice; ask before a broad reorganization.

## Record research clearly

- State the question, assumptions, conventions, approximations, and validity range near a derivation or analysis.
- Give literature claims direct citations and distinguish what a source establishes from your own inference.
- For numerical work, record the code revision, configuration, units, initial conditions, random seed, command, input/output paths, environment, and relevant resource or convergence checks. Preserve failed and incomplete runs.
- Label epistemic status using the project's established vocabulary. If none exists, choose explicit labels such as established, inferred, preliminary, unverified, or superseded and define them briefly.
- Keep conclusions close to their evidence and state limitations. A plot or a passing software test alone does not establish a physical result.
- For research software, document the interfaces, numerical assumptions, restart/provenance rules, and task-relevant checks where future users will find them. Do not impose an elaborate software contract by default.

## Keep the handoff small

Trellis task folders hold scope and the current execution snapshot, not the only copy of research results. After a result-bearing step, before launching a long calculation, and before pausing or handing off, update the appropriate project research record and then refresh the task's `handoff.md`. Link to the durable record; do not paste extensive tables or discussion into the handoff.

## Conventions

- Follow local Markdown, citation, and equation conventions. If the project provides a math-writing guide, use it.
- Prefer stable relative links within the repository.
- Never fabricate run completion, source support, or validation. Mark unavailable data and unexecuted checks explicitly.
- Do not assume that every project needs a `Main Research Note`, roadmap, `Phase_X` folders, or a particular Run Log filename.
