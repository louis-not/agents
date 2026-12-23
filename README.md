# agents

Cross-tool global prompts, specialist agents, skills, and verification scripts for three-tier AI coding orchestration (Claude Code, OpenCode, KiloCode, Antigravity).

> **Main session:** for tasks bigger than a small fix, invoke `orchestrate` first before reading code.

## Layout
- `prompts/GLOBAL.md`: OS/tool-agnostic global instructions (`prompts/CLAUDE.md` symlinks to it).
- `agents/`: specialist roles (`head-orchestrator`, builders, read-only `checker`, `reviewer`, `troubleshooter`, `risk-auditor`, plus optional embedded/drone roles). See [agents/index.md](agents/index.md).
- `skills/`: on-demand procedures (`orchestrate`, `brief-intake`, `product-critique`, `split-and-brief`, `parallel-build`, `backlog-delegation`, `code-standards-gate`, `e2e-verify`, `merge-risk-gate`, `executor-base`, plus optional domain skills).
- `scripts/`:
  - `install.sh`: cross-tool global symlink installer/uninstaller with pack selection.
  - `gate-runner.sh`: one-turn secrets, lint, typecheck, and test gate.
  - `cve-scan.py`: lockfile-hashed, 24h-cached multi-ecosystem CVE scanner (`test_cve_scan.py`).
  - `plan.py`: Track 3 plan-as-data engine (`test_plan.py`).

## Install (`scripts/install.sh`)
Zero external dependencies, idempotent, auto-detects repo root:

```bash
# Preview installation for all supported tools (core pack by default)
./scripts/install.sh --tool all --dry-run

# Install for a specific tool: opencode | kilocode | claude | antigravity | all
./scripts/install.sh --tool claude
./scripts/install.sh --tool opencode --packs all

# Install into a custom directory (creates AGENTS.md, agents/, skills/)
./scripts/install.sh --target /path/to/dir

# List available OpenCode models & current tier/agent mappings
./scripts/install.sh --list-models

# Persist OpenCode model mappings (tier or per-agent; KEY= clears to inherit)
./scripts/install.sh --set-model sonnet=anthropic/claude-sonnet-5-5#high --set-model tester=opencode/deepseek-v4.1-flash-free
./scripts/install.sh --configure-models   # interactive tier picker

# Pack options: core (default, lean) | embedded | domain | all
# Uninstall symlinks pointing into this repo (preserves agents-models.json):
./scripts/install.sh --tool all --uninstall
```

Tool target layouts:
- `opencode`: `~/.config/opencode/{AGENTS.md, agents/*.md, skills/*/}` — agents are generated as native V2 subagents (`mode: subagent`, read-only permissions for `checker`/`reviewer`/`risk-auditor`/`troubleshooter`, no delegation outside `head-orchestrator`, strict per-agent `skill` permissions denying `*` and allowing only matched role skills). Models are validated against `opencode models` (use `--allow-unknown-models` to bypass) and persisted in `~/.config/opencode/agents-models.json` (also supports optional `"skills": {"<role>": [...]}` overrides). Resolution precedence: CLI `--model-<tier>` > `OPENCODE_MODEL_<TIER>` env > `agents-models.json` `agents[role]` > `tiers[tier]` > inherit parent session model. Also links `~/.agents/{scripts,agents}` so skill script paths resolve globally.
- `kilocode`: `~/.kilocode/{rules/global.md, skills/*/}` and `~/.config/kilo/{agent/*.md, skills/*/}`
- `claude`: `~/.claude/{CLAUDE.md, agents/*.md, skills/*/}`
- `antigravity`: `~/.gemini/config/{GLOBAL.md, agents/*.md, skills/*/}`

Optional env vars: `AGENTS_HOME` (repo path for scripts), `AGENTS_CACHE_DIR` (default `~/.cache/agents`).

## Tracks & Parallel Builds
| Track | Scope | Execution |
|---|---|---|
| 1 Light | 1–2 files, bug fix, query | 1 specialist executor + `gate-runner.sh` |
| 2 Standard | 1 submodule | Main acts as head (`backlog-delegation` + `code-standards-gate`) |
| 3 Heavy | Multi-submodule / seams | `split-and-brief` → `parallel-build` (W0/G0 + `checker`/`plan.py judge`) → `e2e-verify` |

```bash
python3 scripts/plan.py lint <slice>/plan --agents agents
python3 scripts/plan.py status <slice>/plan
```

## Merge-to-Main Risk Gate
Before merging/applying to `main`, `master`, or production branches, `merge-risk-gate` runs:
1. `python3 scripts/cve-scan.py --repo . --compact` (auto-detects Node/Python/Rust/Go lockfiles, caches normalized JSON by SHA-256 lockfile hash with 24h TTL).
2. Three parallel read-only `risk-auditor` passes over the diff + CVE report: (1) Security/CVE Reachability/Supply Chain, (2) Logic/Regressions/Contracts, (3) Data/DB/Secrets/Config.
3. Consolidated verdict: `BLOCK` (halts merge unless explicitly overridden) | `WARN` | `GO`.

## Self-Tests
```bash
python3 -m unittest discover -s scripts -p 'test_plan.py'
python3 -m unittest discover -s scripts -p 'test_cve_scan.py'
python3 -m unittest discover -s scripts -p 'test_sync_opencode.py'
```
