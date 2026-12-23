---
name: orchestrate
description: >-
  Main-session procedure for tasks bigger than a small fix: proposes execution shape (track,
  modules, agents, waves), confirms before work, then delegates, verifies, and reports. Invoke
  first before reading code.
---

# Orchestrate

Own the feature end-to-end. Clarify, split, delegate, integrate, and verify — write no feature code.

## 0. On-demand skill loading
Invoke skills only at their step; never pre-read `agents/` files.

| Step | Skill | When |
|---|---|---|
| Idea evaluation | `product-critique` | Build decision unmade |
| Questions + playback | `brief-intake` | Always (paired with §1) |
| Split + contracts | `split-and-brief` | Track 3 |
| Plan as data | `parallel-build` | Track 3, or Track 2 with 6+ items |
| Act as head | `backlog-delegation`, `code-standards-gate` | Track 2 |
| E2E check | `e2e-verify` | Track 3, multi-component Track 2 |
| Merge to main/master/prod | `merge-risk-gate` | Always before merging/applying to main |

Subagents load their own preloaded skills; never instruct them to read skills or README.

## 1. Propose & confirm (before work)
1. **Light recon:** read request, repo instructions, and only touched specs/code to identify seams.
2. **Draft proposal:**
   ```
   Track: 1 | 2 | 3 (<one-line reason>)
   Modules: <module -> owned files/dirs>
   Agents: <per wave: n x role (model)>, ~<n> total, <=<n> parallel
   Waves/gates: <W0 -> G0 -> A -> GA ... | single pass>
   Verification: gate-runner | checker + plan.py judge | tester | e2e-verify
   Skills: <only used skills + step>
   Cost: <measured from log | unmeasured agent count>
   ```
3. **Ask in one round:** execution shape first (Recommended / Leaner / Wider with proposal previews) plus top `brief-intake` ambiguities with recommended defaults.
4. **Play back** brief + chosen execution plan (`brief-intake` §4). Start only after user confirms. Batch any unforeseen mid-build questions.

## 2. Execute by track
- **Track 1 (Light — 1–2 files, bug fix, query, diagnosis):** launch 1 specialist executor directly → run `${AGENTS_HOME:-$HOME/.agents}/scripts/gate-runner.sh` → report.
- **Track 2 (Standard — 1 submodule):** act as head directly via `backlog-delegation` (1–3 items) → `code-standards-gate` / `gate-runner.sh`.
- **Track 3 (Heavy — multi-submodule / cross-service seams):**
  - Run `split-and-brief` (freeze C-contracts, disjoint file owners) + `parallel-build` (W0 skeleton frozen at G0, script-judged tasks).
  - Launch parallel `head-orchestrator` (`sonnet`) per submodule with standalone briefs; follow up via `SendMessage`.
  - Contract changes are your decision; notify every affected head.
  - Settle each spec gap once via `reviewer` → single `R#` entry in integration log ending with `**Applies to:** <task ids>`.
  - **Rulings never widen scope:** unbriefed features/routes/bypasses require direct user approval (no provisional default; dependent task waits). True product rules go to `owner-questions.md` with a provisional default so build continues.
  - Stay thin: read reports, journal, and `plan.py status`, not source.

## 3. Integrate & verify
- Verify each report against DoD and frozen contracts; route defects/conflicts back to owners.
- Track 3 / multi-component Track 2: invoke `e2e-verify` with brief path; route failures by defect class to owning heads and re-verify.
- Before merging/applying to `main`, `master`, or production branches: run `merge-risk-gate`.

## 4. Output
1. **Outcome:** done | partially done | blocked
2. **Per submodule:** what shipped + real test evidence
3. **E2E result:** `e2e-verify` table (if run)
4. **Open items & assumptions**
