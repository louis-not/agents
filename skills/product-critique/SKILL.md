---
name: product-critique
description: >-
  In conversation, before deciding to build: evaluates problem, desirability, viability,
  feasibility, smallest test, and gives a pursue / reshape / spike-first / drop verdict.
---

# Product Critique

Evaluate a product idea critically and directly before engineering starts. Lead with the verdict; skip non-applicable sections and state why. Never invent data — mark assumptions and propose the cheapest validation.

## Checklist
1. **Problem:** whose problem, how painful today, current workaround. (Unclear problem = first red flag.)
2. **Desirability:** evidence vs assumptions of demand; what falsifies it.
3. **Viability:** build/maintenance/opportunity cost vs value created.
4. **Feasibility:** technical risks, unknowns, dependencies; flag required spikes.
5. **Scope pressure-test:** smallest testable version; what to cut, defer, or fake.
6. **Risks:** abuse, privacy/compliance, scaling, support burden.

## Output
```
## Verdict: pursue | pursue-but-reshape | spike-first | drop
**Key reason:** <one sentence>
**Analysis:** <concise bullets/tables for applicable checklist items>
**Load-bearing assumptions:** <assumption -> validated|guess -> cheapest test>
**Open questions before building:** <numbered list>
```
If `pursue` or `reshape`, hand off to `brief-intake` (do not write a backlog here).
