## Research project conventions

This is a scientific research project, not merely a software development repository.

### Responsibilities

- **research-tree-markdown** governs the organization and maintenance of durable scientific knowledge: research notes, derivations, literature, code, numerical experiments, results, provenance, and Markdown documentation. When this Skill is installed, load and follow it before making substantive changes to scientific content or research records.
- **Trellis** governs task planning, authorization boundaries, acceptance criteria, execution state, and agent handoff. Its task directories must not replace the project's existing research documents or directory structure.
- Keep using the project's established research folders and naming conventions. Do not impose a fixed phase layout or create a new research notebook structure solely to satisfy a template.

### Where context lives

- Read `.trellis/spec/research/core/index.md` before research work. Discover and read relevant project research notes, indexes and program instructions through `research-tree-markdown` when available.
- `.trellis/workflow.md` describes Trellis task phases and the route between tasks and Skills; `.trellis/tasks/` stores task scope, reviews, research notes when useful, and the current `handoff.md`. `.trellis/workspace/` keeps the developer's journal and session traces; this does not imply a team-collaboration workflow.
- The project's own research records are the durable source for scientific assumptions, commands, inputs, calculations, provenance, negative results, evidence limits, literature and conclusions.

### Skill routing

- The `.agents/skills/` directory contains both Trellis workflow Skills and personal research Skills. It is **not exclusively a Trellis Skills directory**. Other clients can use their own project Skills paths, such as `.claude/skills/` and `.kiro/skills/`.
- For scientific content or research record maintenance, follow the installed `research-tree-markdown` Skill. For literature surveys, mathematical writing, paper drafting, OCR and other focused work, use the relevant installed personal Skill.
- For task creation, plan approval, task status, phase transitions or cross-agent handoff, follow Trellis. Neither system overrides the user's current instructions or the project's existing evidence.

### Coordination and safety

- When both systems apply, use Trellis to determine **whether and within what scope** a task may proceed; use `research-tree-markdown` to determine **where and how** the scientific result is maintained.
- On takeover, resume the existing task and read `handoff.md` first. Keep scientific assumptions, commands, inputs, provenance, negative results and evidence limitations in the project research records. Record new scientific results there first, then refresh the concise Trellis handoff.
- Pausing, switching agents or ending a session is not task completion. Only finish or archive a Trellis research task after the user confirms.
- Run checks relevant to the research question and the changed program's documented constraints. Do not impose unrelated software release gates. Do not reorganize research directories, change physical assumptions, or start expensive runs without authorization.
- User instructions take precedence over these conventions.
