---
name: brief-intake
description: >-
  Main session: ask every open question in one batch with recommended defaults, then play back
  the brief and execution plan for confirmation. Called from orchestrate.
---

# Brief Intake

Eliminate ambiguity upfront so execution runs uninterrupted.

## 1. Recon
Read the request, repo instructions, specs/mockups, and touched code. Resolve anything already answered by code/conventions and log it as an assumption.

## 2. Audit ambiguities
Check where two reasonable engineers could diverge:
- **Goal & scope:** user, success metric, in-scope vs out-of-scope, MVP vs later.
- **Behavior & edges:** main/alt flows, empty/error/loading/limits/duplicates/permissions/offline.
- **Data & interfaces:** schemas, migrations, retention, APIs, auth, third-party limits.
- **UI & NFRs:** design source, copy/i18n, devices, performance, security, cost.
- **Delivery & testing:** environments, flags, acceptance criteria, test data.

## 3. Ask once
- Number questions grouped by category, highest-impact first, with a recommended default for each.
- Pair with `orchestrate` §1 execution-shape question in the same round.

## 4. Play back & gate
Output for confirmation (save to planning dir if repo uses one):
```
## Brief: <feature>
Track: 1 (Light) | 2 (Standard) | 3 (Heavy)
Goal: <one sentence>
In scope: <bullets>
Out of scope: <bullets>
Acceptance criteria:
  1. <observable, testable claim with exact value/output>
Execution: <chosen proposal block from orchestrate §1>
Assumptions: <defaults chosen without asking>
Open risks: <uncertainties + mitigation>
```
- Track 3: list shared decisions (types, constants, error codes, budgets) frozen in Wave 0 / G0.
- Start only after user confirms. Mid-build user-only product rules go to `owner-questions.md` with a provisional default so work continues.
