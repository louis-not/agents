---
name: code-standards-gate
description: >-
  Review a finished change against the coding checklist and run project checks; returns
  ACCEPT or REJECT with class-named issues.
---

# Code Standards Gate

## 1. Inspect diff
Run `git status` and `git diff` (or `git diff <base>...`). Judge the diff against the item's contract and "Done when", not the executor's claims.

## 2. Checklist
- **General:** strictly matches contract & owned files; matches codebase style; tests cover new/changed behavior + edge/error case; boundary validation & explicit error handling; no secrets/tokens/hardcoded URLs; no dead/commented code or stray debug prints; frozen contracts intact.
- **Python/FastAPI:** public type hints, Pydantic models, no blocking IO in `async def`, no bare `except:`, scoped DB sessions, parameterized queries, Alembic/DBA for schema changes.
- **TypeScript/React:** strict types (no unjustified `any`/`@ts-ignore`), generated OpenAPI types where used, valid hook deps/cleanup, server state in query cache, minimal UI text / i18n.
- **Kotlin/Android:** no main-thread IO, proper coroutine scopes, state in ViewModel, strings in resources, no secrets in `BuildConfig`.
- **SQL/migrations:** reversible down-migration, safe on live data, reviewed/applied by `database-administrator`.

## 3. Run checks (token-suppressed)
Run the automated gate first (resolve `AGENTS_HOME` or repo `scripts/`):
```bash
"${AGENTS_HOME:-$HOME/.agents}/scripts/gate-runner.sh"
```
If running manually, suppress passing stdout and print only failures (use project venv/conda; never install globally):
- Python: `pytest -q --tb=line > /tmp/test.log 2>&1 && echo "pytest: PASS" || tail -n 25 /tmp/test.log`, `ruff check .`
- Node: `npm run lint --silent`, `npx tsc --noEmit`, `npm test -- --silent`
- Android: `./gradlew lint testDebugUnitTest assembleDebug --quiet`

## 4. Output
```
Verdict: ACCEPT | REJECT
Item: <id>
Checks: <command -> PASS|FAIL>
Issues (if REJECT):
  - [<class>] <file:line> <what's wrong> -> <expected>; also at: <other file:line>
```
Reject on any failing check or material checklist gap. Never fix code yourself; name the **class** and all instances so the executor eliminates the class.
