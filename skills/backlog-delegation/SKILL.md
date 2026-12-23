---
name: backlog-delegation
description: >-
  Head (or main on Track 2): split a submodule into items with disjoint owned files and
  checkable criteria, pick agent/model/skills, and write minimal executor briefs.
---

# Backlog Delegation

## 1. Define items
Each item needs: **ID + title**, **Contract** (inputs/outputs/interfaces), **Owned files** (disjoint across parallel items), **Done when** (observable claims proven by tests named `<ID>: <claim>`), and **Depends on**. Split items that need "and".
- If a plan dir exists, write task records to `plan/<head>.json` per `parallel-build`, run `plan.py lint`, and skip §4.

## 2. Pick agent, model, skills
- **Agent:** match role descriptions and `agents/index.md` (`software-developer`, `tester`, `troubleshooter`, `database-administrator`, `ux-designer`, `ui-designer`, `data-analyst`, `memories-writer`, `risk-auditor`, `checker`, `reviewer`). Never substitute `general-purpose` for a missing native role; stop and report it.
- **Model:** `haiku` default (clear spec, 1–2 files, CRUD, tests, docs); `sonnet` for judgment, concurrency, security, migrations, multi-file changes, or after Haiku fails. Ladder: attempt 2 = one step up; attempt 3 = `opus` (high, never max); fail after 3.
- **Skills:** name only extra skills needed (or `none`). Native agents already preload `executor-base`.

## 3. Write minimal brief
```
## Backlog item: <id> <title>
Context: <repo path, stack, 2-5 key files>
Task: <what to do>
Contract: <interfaces/inputs/outputs>
Conventions: <patterns + 1 example file>
Skills: <names | none>
Done when: <checkable criteria>
Don't touch: <out-of-scope paths>
```

## 4. Run loop
- Launch independent items in parallel; launch dependents once accepted.
- Verify independently (`checker` + `plan.py judge` with plan dir, else `tester`), then `code-standards-gate`.
- On failure, `SendMessage` the same executor with failing output, expected behavior, and mistake class.
- Track: `todo -> in progress -> review -> accepted | blocked | escalated`.
