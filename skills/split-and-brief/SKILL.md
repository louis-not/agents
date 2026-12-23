---
name: split-and-brief
description: >-
  Main session, Track 3: split a confirmed brief along seams, freeze contracts, assign one
  owner per file, and write standalone head briefs.
---

# Split and Brief

## 1. Split along seams
Partition into independent submodules (2–8 backlog items each; merge smaller, split larger) across natural boundaries (API/domain, DB/migrations, frontend, pipeline, Android, infra). Assign every file/dir exactly one owner.

## 2. Freeze contracts
Define every cross-submodule boundary before building (save to `<n>-contracts.md` if planning dir exists; prefer enforceable schemas like OpenAPI/Pydantic/migrations):
```
### Contract C<n>: <provider> -> <consumer>
Kind: REST | event | schema | file | props | function
Shape: <exact request/response, fields/types, status/errors>
Owner: <submodule>
Notes: <auth, pagination, versioning>
```
Mid-build contract changes require main-session ruling and notice to every affected head.

## 3. Order waves
- **Wave 0:** contracts as code, test harness, walking skeleton, frozen at G0 (`parallel-build` §2).
- Group remaining submodules into waves (A = depends only on G0; B = depends on A). Cut dependency arrows before adding agents.
- Write `plan/config.json`, `plan/w0.json`, `plan/gates.json` and run `plan.py lint`.

## 4. Write standalone head briefs
```
## Submodule: <name>
Goal: <one sentence>
Context: <repo path, stack, key docs/files, user answers>
In scope / Out of scope: <...>
Owns: <files/dirs>
Contracts: <full C-contracts provided/consumed>
Constraints: <conventions, off-limits areas>
Definition of done: <acceptance criteria + required tests>
Plan: <slice>/plan/ (write only to plan/<head>.json; follow parallel-build) | none
Skills: <extra skills beyond preloaded, e.g. parallel-build>
Return: outcome, items with evidence, changed files, open issues
```

## 5. Launch
Launch one `head-orchestrator` (`sonnet`) per submodule in parallel per wave. Never substitute `general-purpose` for a missing role. Continue heads via `SendMessage`.
