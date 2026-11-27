---
name: trellis-check
description: "Research verification of the current task: checks results against the prd.md acceptance criteria by task type (derivation, literature, numerical simulation, code), runs the tests a changed program requires, and confirms results and evidence labels are recorded in the research-tree. Use after a derivation, run, analysis or code change, before committing, or before reporting a step as done."
---

# Research Check

Verify the work against what the task promised. Scientific reliability is the standard; software-style checks are used only where the work actually includes code.

## Step 1: Scope what to check

```bash
git status
git diff --name-only HEAD
```

Read `prd.md` (acceptance criteria), `design.md` / `implement.md` if present, `handoff.md` if present, and `.trellis/spec/research/core/index.md` (Quality Check).

## Step 2: Check by task type

Apply the parts that match the work done in this task.

**Derivation / analytic work**
- Each step follows from the previous one; conventions, signs and units are stated and consistent.
- Limits, special cases or known results that the task or research-tree names are checked.
- Results not yet cross-checked are labeled Provisional or Needs check, not Established.

**Literature work**
- Every cited result points to a real source in `refs/` or a verifiable reference; nothing is invented.
- Assumptions and the regime of validity of quoted formulas are recorded with the formula.

**Numerical simulation / analysis**
- Every reported run was actually executed, its output exists, and the command, parameters and output directory are in the Run Log.
- Stability preflight, resource checks and any convergence or refinement comparisons named in the acceptance criteria are done and their outcome is reported as is.
- Criteria fixed before seeing the data were not changed afterwards; failed or incomplete runs are recorded, not hidden.

**Code changes**
- Run checks required by the acceptance criteria and relevant project/program documentation. Report the command and result; do not silently skip a named check or add blanket checks unrelated to the task.
- Relevant restart, provenance, reproducibility and output-safety rules still hold; preserve historical records and avoid overwriting valuable data.
- Unit tests passing is software verification only; it is not physical verification.

## Step 3: Check the records

- Results, run facts and interpretation are written in the research-tree with correct evidence labels.
- `handoff.md` reflects the current breakpoint if the work is paused or handed over.
- Unmet acceptance criteria are listed explicitly.

## Step 4: Fix or report

- Mechanical and local problems (a broken link, a typo in a command, a failing assertion caused by an obvious slip) → fix them, then re-run the relevant check.
- Research judgement (changing a criterion, a physical assumption, a parameter, or the interpretation of a result) → record the evidence and the recommendation and stop; do not rewrite it silently.
- A fix that would touch files outside the task scope → report it instead of widening the change.

Do not assume every research task needs linting, type-checking, a unit test for every function, or a software architecture review. Apply checks proportionate to the task and the project's stated constraints.
