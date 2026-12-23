# Agent Index

Agent `description` fields handle routine routing. This file holds only pipelines, hard routing rules, and agent-vs-skill boundaries.

## Agents vs Skills
- **Agent** = needs isolated context, restricted tools, a specific model, or parallel execution.
- **Skill** = in-place procedure or domain knowledge; zero cost until invoked.

| Agents (`agents/`) | Model | Notes |
|---|---|---|
| `head-orchestrator` | sonnet | preloads `backlog-delegation`, `code-standards-gate` |
| `software-developer`, `database-administrator`, `data-analyst`, `ux-designer`, `ui-designer` | sonnet | builders; preload `executor-base` |
| `tester`, `memories-writer` | haiku | preload `executor-base` |
| `troubleshooter` | sonnet | read-only (`tools:`) |
| `risk-auditor` | sonnet | read-only (`tools:`); OWASP/CWE/CVE/SSDF/AV-EDR merge auditor |
| `checker` | haiku | blind, read-only; feeds `plan.py judge` |
| `reviewer` | opus | read-only; spec conformance, gap settling, claim verification |
| `embedded-firmware-engineer`, `controls-engineer`, `comms-integration-engineer`, `hil-test-engineer` | sonnet | optional `embedded` pack (drone/MCU projects) |

**Main-session skills:** `orchestrate`, `brief-intake`, `product-critique`, `split-and-brief`, `parallel-build`, `e2e-verify`, `merge-risk-gate`, plus optional `domain` pack (`marketing-strategy`, `hardware-review`).
**Head/executor skills:** `backlog-delegation`, `code-standards-gate`, `parallel-build` §3, `executor-base`.

## Pipelines
- **Feature:** `product-critique` → `brief-intake` → `ux-designer` → `ui-designer` → `software-developer` → `tester` (or `checker` + `plan.py judge`) → `memories-writer`
- **Bug (cause known):** `software-developer` (fix + regression test) → `tester` → `memories-writer`
- **Incident (cause unknown):** `troubleshooter` → `software-developer` / `database-administrator` → `tester` → `memories-writer`
- **DB change:** `database-administrator` → `tester` → `memories-writer`
- **Data → action:** `data-analyst` → `marketing-strategy` → `software-developer` (if recurring) → `memories-writer`
- **Embedded:** `hardware-review` → `controls-engineer` → `embedded-firmware-engineer` → `comms-integration-engineer` → `hil-test-engineer` → `memories-writer`
- **Merge to main/master/prod:** `merge-risk-gate` (`cve-scan.py` + 3 parallel `risk-auditor` passes) → `BLOCK` / `WARN` / `GO`

## Hard Routing Rules
- **"Done" requires independent verification:** `tester`, or `checker` + `plan.py judge`.
- **Postgres writes** always route through `database-administrator`.
- **Unknown cause** goes to `troubleshooter` first (read-only; live SQL routed via DBA evidence request).
- **Structure before surface:** `ux-designer` before `ui-designer`.
- **Merge to main/master/prod** always runs `merge-risk-gate` first; `BLOCK` halts merge unless user explicitly overrides.
- **Embedded verification** goes through `hil-test-engineer` (names test level reached); never power/flash/arm/fly hardware without explicit user confirmation.
- **Frozen contracts** change only by main-session ruling, announced to all affected agents.
- **Route sideways, not deeper:** product questions return to main session; flow issues found during styling go to `ux-designer`.
