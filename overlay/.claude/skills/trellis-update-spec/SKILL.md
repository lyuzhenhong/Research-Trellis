---
name: trellis-update-spec
description: Decide where new research knowledge belongs and record it in the right place. Keep task state in the task handoff, durable findings in the project's existing research workspace, reusable program guidance with that program, and only cross-project principles in the Trellis research spec.
---

# Update the Research Record

Use this after a result, derivation, literature finding, numerical failure, or reusable lesson. First inspect the project structure and follow its conventions; do not create a new directory taxonomy just to record one result.

## Choose the destination

| Knowledge | Destination |
|---|---|
| Result, run fact, failure, interpretation, or evidence label | The existing project document that owns the study, dataset, or run |
| Derivation, convention, or model assumption | The relevant theory or methods note |
| Literature claim and source assessment | The relevant literature note or bibliography record |
| Interface, reproducibility rule, restart behavior, or numerical constraint of a shared program | Documentation maintained with that program |
| Current breakpoint, running jobs, immediate next step, or open authorization | `.trellis/tasks/<task>/handoff.md` |
| Principle useful across all research tasks in this project | `.trellis/spec/research/core/index.md` |

Do not duplicate detailed tables or historical logs in `handoff.md`; link to the durable project record. Do not promote a one-task conclusion into the core spec.

## Record honestly

- Include assumptions, conventions, identifiers, commands/configuration, provenance, and limitations needed to interpret the result.
- Distinguish a source's claim from your inference; mark unexecuted checks and runs as unverified.
- Preserve old records. Correct errors by adding a dated clarification or superseding result instead of silently rewriting provenance.
- Keep task status `in_progress` on pause or handoff. Do not archive unless the user confirms completion.
