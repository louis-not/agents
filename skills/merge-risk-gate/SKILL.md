---
name: merge-risk-gate
description: >-
  Main session, before merging/applying/promoting any branch to main, master, or production:
  runs cached CVE scan + 3 focused parallel read-only risk-auditor passes and returns BLOCK,
  WARN, or GO.
---

# Merge Risk Gate

Mandatory pre-merge cybersecurity and regression gate whenever merging, applying, or promoting a branch into `main`, `master`, or any production branch.

## 1. Run cached CVE scan
```bash
python3 "${AGENTS_HOME:-$HOME/.agents}/scripts/cve-scan.py" --repo . --compact
```
Uses the lockfile-hash cache if fresh (<24h TTL); rescans automatically if lockfiles changed or cache is stale. Pass `--refresh` if the user requests a forced rescan.

## 2. Gather merge diff
Collect once (read-only):
- Target branch (`main` / `master` / prod branch): `git diff --stat <target>...HEAD`
- Changed files + full diff: `git diff <target>...HEAD`
- Dependency/lockfile diff: `git diff <target>...HEAD -- '*lock*' 'package.json' 'requirements*.txt' 'pyproject.toml' 'Cargo.toml' 'go.mod'`

## 3. Run 3 parallel `risk-auditor` passes
Launch 3 read-only `risk-auditor` subagents in parallel, each receiving the diff scope + compact CVE report:
1. **Pass 1 — Security, CVE Reachability & Supply Chain:** OWASP Top 10 / CWE Top 25, CISA KEV / CVSS reachability on changed/imported paths, lockfile/typosquat/`postinstall`/obfuscation/binary anomalies.
2. **Pass 2 — Logic, Regressions & Breaking Changes:** API/schema/type contract breaks, auth/authz and state-machine edge cases, race conditions, error-handling regressions.
3. **Pass 3 — Data, DB, Secrets & Config Exposure:** hardcoded secrets/tokens, destructive/locking DB migrations, PII/credential logging leaks, weakened CORS/IAM/env/CI permissions.

## 4. Consolidate verdict
Merge findings from all 3 passes, deduplicated, and output:
```
## Merge Risk Gate: BLOCK | WARN | GO
**Target:** <head> -> <target> | **CVE scan:** <summary line>
**Findings:**
- [SEVERITY] [CWE/CVE] file:line | reachability | exploit/impact | fix
**Missing scanners / caveats:** <if any>
```
- **BLOCK:** any Critical/High reachable CVE, confirmed secret leak, auth/authz bypass, supply-chain red flag, or unguarded destructive DB/infra change. **Halt merge** unless the user explicitly overrides.
- **WARN:** Medium/Low findings or unreachable High CVEs — present clearly and ask user to confirm merge.
- **GO:** no confirmed issues — proceed once user confirms merge.
