---
name: parallel-build
description: >-
  Track 3 plan-as-data build: wave 0 skeleton frozen at G0; every task runs build, blind
  checker, plan.py judge, reviewer if flagged, ladder, and journal. Use as main or head when a
  plan dir is named.
---

# Parallel Build

`E="${AGENTS_HOME:-$HOME/.agents}/scripts/plan.py"` (or `agents/scripts/plan.py`). `P` = `<slice>/plan/`.
Invariants: **one writer per file, criteria provable from output, independent checker/judge, shared decisions frozen before fan-out.**

## 1. Main: author the plan
Slice layout: `<n>-brief.md`, `<n>-contracts.md`, `<n>-integration-log.md`, `plan/`, `questions/`, `change-requests/`, `reports/`, `owner-questions.md`, `handoff.md`.
- `plan/config.json`: `repo` (relative to `plan/`), `defaultCommands`, optional `testCommandPattern`.
- One writer per plan file: main writes `w0.json` + `gates.json`; each head writes `plan/<head>.json`.
- Task fields: `id`, `title`, `wave`, `agent`, `model` (`haiku|sonnet|opus`), `effort` (`low|medium|high|xhigh`, never `max`), `deps`, `owns`, `reads`, `criteria`, `commands`, `review`, `notes`. Gate fields: `id`, `after`, `commands`, `review`, `owner`, `provides`, `then`. Example: [templates/plan-example/](templates/plan-example/).
- Criteria must be observable claims with exact spec values, proven by tests named `<ID>: <criterion>` printing proof (use `review: ` prefix for human/reviewer-only clauses). No `; echo` or `|| true` in commands; never mutate command text mid-run.
- Run `python3 "$E" lint "$P" --agents "${AGENTS_HOME:-$HOME/.agents}/agents"` after every plan edit.

## 2. Wave 0 & G0
Wave 0 (strongest model, high effort) builds shared types, constants, test harness, and a **walking skeleton** where modules self-register (unbuilt modules return `501 not built: <area>.<op>`). G0 verifies typecheck/tests/build/smoke, reviews contracts, and freezes `provides`. Do not start Wave A until G0 is logged. After G0 + ~10 Wave-A tasks, measure tokens/task before scaling parallelism.

## 3. Head: run tasks on fixed path
Get ready tasks via `python3 "$E" status "$P"` (longest chain first); launch independent tasks in parallel:
1. `python3 "$E" record "$P" <ID> started --attempt N`
2. **Build:** `python3 "$E" ladder "$P" <ID> N` → run `python3 "$E" prompt "$P" build <ID> --attempt N [--feedback F] [--reason R]` verbatim.
3. If builder replies `blocked`: record `blocked` with question/change-request path and return to main; keep independent tasks running.
4. **Check:** save builder JSON to `P/runs/<ID>-<N>-build.json`. Launch `checker` (`haiku`) with `python3 "$E" prompt "$P" check <ID> --evidence <file>`. Save JSON to `P/runs/<ID>-<N>-check.json`.
5. **Judge:** `python3 "$E" judge "$P" <ID> P/runs/<ID>-<N>-check.json` (exit 0 = PASS). Never overrule.
6. **Review** (only if `review: true` after PASS): launch `reviewer` with `python3 "$E" prompt "$P" review <ID> [--earlier <file>]`. Any blocking item = FAIL.
7. **On FAIL:** write `why`/blocking classes to `P/runs/<ID>-<N>-feedback.md`, retry at `N+1` (ladder: attempt 2 one step up, attempt 3 `opus` high, fail after 3).
8. **On PASS:** run `code-standards-gate` on diff, then `python3 "$E" record "$P" <ID> passed --attempt N --model M --note "<evidence>"`. Do not re-read source to second-guess a PASS.

## 4. Gaps, rulings & owner
- **Spec gap (`questions/<ID>-<n>.md`):** main runs one `reviewer` call → appends `### R<n> <ID>: <question>` (`**Answer.**`, `**Spec files:**`, `**Applies to:** <task ids>`) to integration log → rebuilds with `--reason "R<n>"`.
- **Change request (`change-requests/<ID>-<n>.md`):** applied only by the file's owner.
- **Rulings never widen scope:** unbriefed features/routes/bypasses require direct user approval (no provisional default; dependent task waits). True product rules go to `owner-questions.md` with a provisional default so build continues.
- Hand back findings with mistake class + scan-all instruction so gate rounds shrink.

## 5. State, resume & stop
- State = `P/journal.jsonl` + working tree; agents never commit.
- **Resume:** run `status`; for `started` tasks with files on disk, run **Check** (step 4) first before rebuilding.
- **Stop:** refresh `handoff.md` ([templates/templates.md](templates/templates.md)) with status, half-done tasks, and resume commands. Never rebuild passing work.
- **Post-run:** log pass/fail/blocked counts, retry causes, and measured tokens in integration log; turn recurring retry causes into `notes`, `plan.py` rules, or lint checks.
