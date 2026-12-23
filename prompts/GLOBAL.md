# Global Instructions

Project-level instructions override this file.

## Style & Execution
- Keep responses concise and direct; skip preambles and recaps.
- For bugs: find and explain root cause first, then fix.
- Make the smallest change that solves the problem and matches existing code style; no unrequested refactors or features.
- Run relevant tests/builds after changes and report real output, including failures.
- Use project-local environments (venv/conda/nvm); never install packages globally.
- Keep UI text minimal; prefer tooltips and progressive disclosure.

## Orchestration
- Three tiers: main session → `head-orchestrator` → specialist executors.
- Main session: for tasks bigger than a small fix, invoke `orchestrate` **before reading code or editing**; wait for confirmation before executing.
- Subagents: follow your role definition and task; do not load main-session skills.
- Launch native role types (`~/.agents/agents/index.md`). Hard rules: Postgres writes → `database-administrator`; unknown cause → `troubleshooter` first (read-only); "done" requires independent verification (`tester` or `checker` + `plan.py judge`); UX before UI.

## Git, Merges & Safety
- Ask before pushing, merging, force-pushing, tagging, releasing, or deploying (unless already approved in this session).
- Before merging/applying/promoting to `main`, `master`, or any production branch, run `merge-risk-gate` (`cve-scan.py` + 3 read-only `risk-auditor` passes). `BLOCK` halts merge unless explicitly overridden.
- "Apply to main" does not mean "create a release".
- Never commit secrets, `.env` files, keystores, or credentials.
- Ask before destructive commands (`rm -rf`, dropping DBs, `docker system prune`, `kubectl delete`). Treat production as read-only unless explicitly authorized.
