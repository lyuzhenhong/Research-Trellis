---
name: trellis-break-loop
description: "Deep analysis of a repeated failure (code bug, numerical instability, broken restart, wrong analysis result) to break the fix-forget-repeat cycle. Analyzes root cause, why fixes failed and prevention, then records the lesson where it belongs (program README, research-tree or research spec). Use after the same class of problem was fixed more than once."
---

# Break the Loop - Deep Bug Analysis

When debug is complete, use this for deep analysis to break the "fix bug -> forget -> repeat" cycle.

---

## Analysis Framework

Analyze the bug you just fixed from these 5 dimensions:

### 1. Root Cause Category

Which category does this bug belong to?

| Category | Characteristics | Example |
|----------|-----------------|---------|
| **A. Missing Constraint** | Rule not written in the relevant program or research documentation | Restart accepted a checkpoint from a different parameter set |
| **B. Interface Mismatch** | Producer and consumer disagree on a format or convention | Analysis read `vel_half` as the integer-step velocity |
| **C. Change Propagation Failure** | Changed one place, missed others | Changed a grid convention, missed the analysis script |
| **D. Test Coverage Gap** | Unit test passes, real run fails | Synthetic field fine, production restart chain breaks |
| **E. Implicit Assumption** | Code or derivation relies on an unstated assumption | Coordinate time treated as proper time; $L$ as full box length |

### 2. Why Fixes Failed (if applicable)

If you tried multiple fixes before succeeding, analyze each failure:

- **Surface Fix**: Fixed symptom, not root cause
- **Incomplete Scope**: Found root cause, didn't cover all cases
- **Tool Limitation**: a check that could not see the problem (too small a grid, too short a run, sparse snapshots)
- **Mental Model**: kept looking in the code when the cause was in the model, units or data (or the reverse)

### 3. Prevention Mechanisms

What mechanisms would prevent this from happening again?

| Type | Description | Example |
|------|-------------|---------|
| **Documentation** | Write it down where it is read | Add the rule to the relevant program or research documentation |
| **Validation in code** | Reject bad input instead of continuing | Refuse a restart whose hash or parameters do not match |
| **Runtime checks** | Detect the failure during the run | Non-finite check, resource gate, first-steps IO check |
| **Test Coverage** | A test that reproduces the failure | Split-vs-continuous restart regression, synthetic field with known answer |
| **Physical cross-check** | An independent check on the result | Known limit, refinement comparison, literature value |
| **Review** | A checklist item for `trellis-check` | "Was the criterion fixed before the data were seen?" |

### 4. Systematic Expansion

What broader problems does this bug reveal?

- **Similar Issues**: Where else might this problem exist?
- **Design Flaw**: Is there a fundamental architecture issue?
- **Process Flaw**: Is there a development process improvement?
- **Knowledge Gap**: Is the team missing some understanding?

### 5. Knowledge Capture

Record the lesson in its single authoritative location (see `trellis-update-spec`):

- [ ] Program behavior, restart / provenance rule or required check → the relevant program documentation
- [ ] What happened, which runs were affected, how results were corrected → the project's established run/result record
- [ ] A rule every research task must follow → `.trellis/spec/research/core/index.md`
- [ ] Unresolved follow-up → task `prd.md` or `handoff.md`

---

## Output Format

Please output analysis in this format:

```markdown
## Bug Analysis: [Short Description]

### 1. Root Cause Category
- **Category**: [A/B/C/D/E] - [Category Name]
- **Specific Cause**: [Detailed description]

### 2. Why Fixes Failed (if applicable)
1. [First attempt]: [Why it failed]
2. [Second attempt]: [Why it failed]
...

### 3. Prevention Mechanisms
| Priority | Mechanism | Specific Action | Status |
|----------|-----------|-----------------|--------|
| P0 | ... | ... | TODO/DONE |

### 4. Systematic Expansion
- **Similar Issues**: [List places with similar problems]
- **Design Improvement**: [Architecture-level suggestions]
- **Process Improvement**: [Development process suggestions]

### 5. Knowledge Capture
- [ ] [Documents to update / tickets to create]
```

---

## Core Philosophy

> **The value of debugging is not in fixing the bug, but in making this class of bugs never happen again.**

Three levels of insight:
1. **Tactical**: How to fix THIS bug
2. **Strategic**: How to prevent THIS CLASS of bugs
3. **Philosophical**: How to expand thinking patterns

30 minutes of analysis saves 30 hours of future debugging.

## Thinking Framework: Bayesian Reasoning

When multiple root causes are plausible and evidence is incomplete, update your beliefs proportionally to new evidence rather than clinging to initial assumptions.

### Step 1: Establish Priors

Before investigating, state what you believe and why:

| Hypothesis | Prior | Reasoning |
|------------|-------|-----------|
| H1: [cause A] | 40% | Most common for this pattern |
| H2: [cause B] | 30% | Plausible given environment |
| H3: [other] | 30% | Catch-all |

Priors must sum to 100%. If you can't assign probabilities, investigate first.

### Step 2: Observe Evidence

Document what you found — be specific about reliability:

- What exactly did you observe?
- How reliable? (test output > log message > user report > hunch)
- Could multiple hypotheses explain this?

### Step 3: Update Beliefs

For each hypothesis, ask: **How likely is this evidence if this hypothesis were true?**

Direction of update matters more than calculation:
- Evidence strongly predicted by H1 → H1 probability increases
- Evidence contradicts H2 → H2 probability decreases
- Evidence equally likely under all → no update

### Step 4: Seek Discriminating Evidence

Don't gather more of the same. Find evidence that **differs strongly** between top hypotheses.

> If H1 and H3 are close: "What would I see if H1 is true but not if H3 is true?" Then check for that.

### Step 5: State Confidence

| Confidence | Action |
|------------|--------|
| 90%+ | Proceed with fix, monitor |
| 70-90% | Proceed, add fallback check |
| 50-70% | Test hypothesis before committing |
| <50% | Need more evidence, don't guess |

Never express binary certainty when evidence is incomplete. Use "most likely", "plausible but unlikely", "worth investigating".

### Common Fallacies

| Fallacy | Example | Correction |
|---------|---------|------------|
| **Base rate neglect** | "Test failed → code is broken" | How often do tests fail for other reasons? |
| **Confirmation bias** | "Must be a race condition, let me find race evidence" | Actively seek evidence AGAINST your top hypothesis |
| **Anchoring** | "Last time it was caching, probably caching again" | Establish priors from current context, not yesterday's bug |

---

## After Analysis: Immediate Actions

After completing the analysis, write the lesson into the locations listed under "5. Knowledge Capture" instead of leaving it in chat. Do not create `guides/`, layer or topic files under `.trellis/spec/`. If results already reported were affected by the failure, mark them in the Run Log (for example Superseded or Needs check) rather than deleting them. Commit through workflow Phase 3.4.
