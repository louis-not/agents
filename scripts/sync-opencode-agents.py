#!/usr/bin/env python3
"""Convert repo agents/*.md into OpenCode V2 native subagent definitions.

Also manages OpenCode model discovery (`opencode models`), validation, and
persistent tier/per-agent model mappings in `agents-models.json`.
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
from collections import defaultdict

# Roles that must never edit files (they still keep shell access for read-only checks/tests).
READ_ONLY_ROLES = {"checker", "reviewer", "risk-auditor", "troubleshooter"}
# Only the head orchestrator may launch specialist subagents.
DELEGATING_ROLES = {"head-orchestrator"}
# Roles that must not load any skills (only `skill "*" deny`).
NO_SKILL_ROLES = {"checker", "reviewer", "troubleshooter"}

# Curated role-specific skills added on top of each agent's `skills:` frontmatter.
CURATED_ROLE_SKILLS: dict[str, tuple[str, ...]] = {
    "head-orchestrator": ("backlog-delegation", "code-standards-gate", "parallel-build"),
    "tester": ("executor-base", "code-standards-gate", "e2e-verify"),
    "risk-auditor": ("merge-risk-gate",),
    "embedded-firmware-engineer": ("hardware-review",),
    "controls-engineer": ("hardware-review",),
    "comms-integration-engineer": ("hardware-review",),
    "hil-test-engineer": ("hardware-review",),
    "data-analyst": ("marketing-strategy",),
}

TIERS = ("haiku", "sonnet", "opus")
TIER_ENV = {
    "haiku": "OPENCODE_MODEL_HAIKU",
    "sonnet": "OPENCODE_MODEL_SONNET",
    "opus": "OPENCODE_MODEL_OPUS",
}
MODEL_RE = re.compile(r"^[^/\s]+/[^#\s]+(#[^\s#]+)?$")


def strip_model_variant(model: str) -> str:
    """Return the base provider/model ID without any `#variant` suffix."""
    return model.split("#", 1)[0]


def validate_model_format(model: str) -> str:
    """Validate model reference format `provider/model[#variant]` (multi-segment allowed)."""
    cleaned = model.strip()
    if not MODEL_RE.match(cleaned):
        raise ValueError(
            f"Invalid OpenCode model reference '{model}' "
            "(expected provider/model[#variant], e.g. opencode/deepseek-v4.1-flash-free#high)"
        )
    return cleaned


def discover_opencode_models(opencode_bin: str = "opencode") -> tuple[list[str] | None, str | None]:
    """Fetch available model IDs from `opencode models`.

    Returns `(models, None)` on success or `(None, warning_message)` if the binary
    is unavailable or fails.
    """
    try:
        proc = subprocess.run(
            [opencode_bin, "models"],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    except FileNotFoundError:
        return None, f"'{opencode_bin}' binary not found in PATH"
    except subprocess.TimeoutExpired:
        return None, f"'{opencode_bin} models' timed out"
    except OSError as exc:
        return None, f"failed to execute '{opencode_bin} models': {exc}"

    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()
        return None, f"'{opencode_bin} models' exited with status {proc.returncode}" + (
            f": {detail}" if detail else ""
        )

    models: list[str] = []
    seen: set[str] = set()
    for line in proc.stdout.splitlines():
        candidate = line.strip()
        if not candidate or not MODEL_RE.match(candidate):
            continue
        if candidate not in seen:
            seen.add(candidate)
            models.append(candidate)
    return models, None


def validate_model_reference(
    model: str,
    available_models: list[str] | None,
    allow_unknown: bool = False,
) -> str:
    """Validate format and (when live models are available) membership."""
    cleaned = validate_model_format(model)
    if available_models is not None and not allow_unknown:
        base = strip_model_variant(cleaned)
        available_bases = {strip_model_variant(m) for m in available_models}
        if base not in available_bases:
            raise ValueError(
                f"Unknown OpenCode model '{cleaned}' (base '{base}' not found in 'opencode models'). "
                "Run with --list-models to see available models, or pass --allow-unknown-models to override."
            )
    return cleaned


def default_models_config() -> dict:
    return {
        "tiers": {tier: "" for tier in TIERS},
        "agents": {},
    }


def load_models_config(path: pathlib.Path | None) -> dict:
    """Load persistent `agents-models.json` config, returning defaults if absent."""
    base = default_models_config()
    if path is None or not path.exists():
        return base

    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Failed to read models config '{path}': {exc}") from exc

    if not isinstance(raw, dict):
        raise ValueError(f"Invalid models config '{path}': expected JSON object")

    tiers_raw = raw.get("tiers", {})
    if not isinstance(tiers_raw, dict):
        raise ValueError(f"Invalid models config '{path}': 'tiers' must be an object")
    for tier in TIERS:
        val = tiers_raw.get(tier, "")
        if val is None:
            val = ""
        if not isinstance(val, str):
            raise ValueError(f"Invalid models config '{path}': tiers.{tier} must be a string")
        base["tiers"][tier] = val.strip()

    agents_raw = raw.get("agents", {})
    if not isinstance(agents_raw, dict):
        raise ValueError(f"Invalid models config '{path}': 'agents' must be an object")
    for role, val in agents_raw.items():
        if val is None or val == "":
            continue
        if not isinstance(val, str):
            raise ValueError(f"Invalid models config '{path}': agents.{role} must be a string")
        base["agents"][str(role)] = val.strip()

    if "skills" in raw:
        skills_raw = raw["skills"]
        if not isinstance(skills_raw, dict):
            raise ValueError(f"Invalid models config '{path}': 'skills' must be an object")
        normalized_skills: dict[str, list[str]] = {}
        for role, items in skills_raw.items():
            if not isinstance(items, list) or not all(isinstance(s, str) for s in items):
                raise ValueError(
                    f"Invalid models config '{path}': skills.{role} must be a list of strings"
                )
            normalized_skills[str(role)] = [s.strip() for s in items if s.strip()]
        base["skills"] = normalized_skills

    for key, val in raw.items():
        if key not in ("tiers", "agents", "skills"):
            base[key] = val

    return base


def save_models_config(path: pathlib.Path, config: dict) -> None:
    """Atomically persist `agents-models.json`."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload: dict = {
        "tiers": {tier: str(config.get("tiers", {}).get(tier, "") or "").strip() for tier in TIERS},
        "agents": {
            role: str(val).strip()
            for role, val in sorted(config.get("agents", {}).items())
            if val and str(val).strip()
        },
    }
    if "skills" in config and config["skills"]:
        payload["skills"] = {
            role: list(items) for role, items in sorted(config["skills"].items())
        }
    for key, val in config.items():
        if key not in ("tiers", "agents", "skills"):
            payload[key] = val

    tmp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=".agents-models.",
            suffix=".tmp",
            delete=False,
        ) as fh:
            tmp_path = fh.name
            json.dump(payload, fh, indent=2)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, path)
    except Exception:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
        raise


def parse_frontmatter(fm_raw: str) -> dict:
    meta: dict = {}
    lines = fm_raw.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip() or line.lstrip().startswith("#"):
            i += 1
            continue
        m = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
        if not m:
            i += 1
            continue
        key, val = m.group(1), m.group(2).strip()
        if val in (">-", ">", "|", "|-"):
            block = []
            i += 1
            while i < len(lines) and (lines[i].startswith("  ") or not lines[i].strip()):
                block.append(lines[i].strip())
                i += 1
            meta[key] = " ".join(p for p in block if p)
            continue
        if val == "":
            items = []
            i += 1
            while i < len(lines) and (lines[i].startswith("  ") or lines[i].lstrip().startswith("- ")):
                s = lines[i].strip()
                if s.startswith("- "):
                    items.append(s[2:].strip().strip("\"'"))
                i += 1
            meta[key] = items
            continue
        if val.startswith("[") and val.endswith("]"):
            meta[key] = [x.strip().strip("\"'") for x in val[1:-1].split(",") if x.strip()]
            i += 1
            continue
        meta[key] = val.strip("\"'")
        i += 1
    return meta


def parse_agent_file(src: pathlib.Path) -> tuple[dict, str]:
    text = src.read_text(encoding="utf-8")
    match = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.DOTALL)
    if not match:
        raise ValueError(f"Missing YAML frontmatter in {src}")
    fm_raw, body = match.groups()
    return parse_frontmatter(fm_raw), body


def discover_repo_roles(src_dir: pathlib.Path) -> list[str]:
    roles: list[str] = []
    for path in sorted(src_dir.glob("*.md")):
        if path.stem == "index":
            continue
        roles.append(path.stem)
    return roles


def discover_available_skills(
    repo_root: pathlib.Path,
    installed_skills_dir: pathlib.Path | None = None,
) -> set[str]:
    skills: set[str] = set()
    for base in (repo_root / "skills", installed_skills_dir):
        if base is None or not base.is_dir():
            continue
        for entry in base.iterdir():
            if entry.is_dir():
                skills.add(entry.name)
    return skills


def resolve_role_skills(
    role: str,
    frontmatter_skills: list[str],
    available_skills: set[str],
    config: dict | None = None,
) -> list[str]:
    """Return sorted, deduplicated skill IDs allowed for `role`."""
    custom_skills = (config or {}).get("skills")
    if isinstance(custom_skills, dict) and role in custom_skills:
        candidates = list(custom_skills[role])
    elif role in NO_SKILL_ROLES:
        return []
    else:
        candidates = list(frontmatter_skills) + list(CURATED_ROLE_SKILLS.get(role, ()))

    matched = {s for s in candidates if s in available_skills}
    return sorted(matched)


def resolve_role_model(
    role: str,
    raw_model: str | None,
    *,
    cli_tiers: dict[str, str],
    env_tiers: dict[str, str],
    config: dict,
) -> tuple[str | None, str]:
    """Resolve model for a role with documented precedence:

    1. Explicit CLI flag (`--model-<tier>`)
    2. Environment variable (`OPENCODE_MODEL_<TIER>`)
    3. Per-agent override (`config.agents[role]`)
    4. Persistent tier mapping (`config.tiers[tier]`)
    5. Direct `provider/model` in agent frontmatter
    6. Inherit parent session model (`None`)
    """
    raw = str(raw_model or "").strip()
    tier = raw if raw in TIERS else ""

    if tier and cli_tiers.get(tier):
        return cli_tiers[tier].strip(), "cli"
    if tier and env_tiers.get(tier):
        return env_tiers[tier].strip(), "env"
    agent_override = config.get("agents", {}).get(role, "")
    if agent_override:
        return str(agent_override).strip(), "agent"
    if tier and config.get("tiers", {}).get(tier):
        return str(config["tiers"][tier]).strip(), "tier"
    if "/" in raw:
        return raw, "frontmatter"
    return None, "inherit"


def convert_agent(
    src: pathlib.Path,
    repo_root: pathlib.Path,
    *,
    cli_tiers: dict[str, str],
    env_tiers: dict[str, str],
    config: dict,
    available_skills: set[str],
    available_models: list[str] | None = None,
    allow_unknown_models: bool = False,
) -> tuple[str, str | None]:
    meta, body = parse_agent_file(src)

    role = src.stem
    name = meta.get("name") or role
    description = " ".join(str(meta.get("description", "")).split())
    preloaded = meta.get("skills") or []
    if isinstance(preloaded, str):
        preloaded = [s.strip() for s in preloaded.split(",") if s.strip()]

    matched_skills = resolve_role_skills(role, preloaded, available_skills, config)

    permissions = []
    if role in READ_ONLY_ROLES:
        permissions.append({"action": "edit", "resource": "*", "effect": "deny"})
    if role not in DELEGATING_ROLES:
        permissions.append({"action": "subagent", "resource": "*", "effect": "deny"})
    permissions.append({"action": "question", "resource": "*", "effect": "deny"})
    permissions.append({"action": "skill", "resource": "*", "effect": "deny"})
    for skill_id in matched_skills:
        permissions.append({"action": "skill", "resource": skill_id, "effect": "allow"})

    model, _source = resolve_role_model(
        role,
        meta.get("model"),
        cli_tiers=cli_tiers,
        env_tiers=env_tiers,
        config=config,
    )
    if model is not None:
        model = validate_model_reference(model, available_models, allow_unknown=allow_unknown_models)

    fm_lines = [
        f"# managed-by: {repo_root}",
        f"name: {name}",
        f"description: {json.dumps(description)}",
        "mode: subagent",
    ]
    if model:
        fm_lines.append(f"model: {model}")
    if permissions:
        fm_lines.append("permissions:")
        for rule in permissions:
            fm_lines.append(f"  - action: {rule['action']}")
            fm_lines.append(f'    resource: "{rule["resource"]}"')
            fm_lines.append(f"    effect: {rule['effect']}")

    body = body.lstrip()
    return "---\n" + "\n".join(fm_lines) + "\n---\n\n" + body, model


def apply_set_models(
    specs: list[str],
    *,
    config: dict,
    valid_roles: set[str],
    available_models: list[str] | None,
    allow_unknown_models: bool,
) -> list[str]:
    """Apply repeatable `--set-model <tier|agent>=<model>` mutations to `config`."""
    changes: list[str] = []
    for spec in specs:
        if "=" not in spec:
            raise ValueError(
                f"Invalid --set-model argument '{spec}' (expected <tier|agent>=<model> or <tier|agent>= to clear)"
            )
        key, val = spec.split("=", 1)
        key = key.strip()
        val = val.strip()
        if key not in TIERS and key not in valid_roles:
            raise ValueError(
                f"Unknown tier or agent '{key}'. Valid tiers: {', '.join(TIERS)}; "
                f"valid agents: {', '.join(sorted(valid_roles))}"
            )
        if not val:
            if key in TIERS:
                config["tiers"][key] = ""
            else:
                config["agents"].pop(key, None)
            changes.append(f"{key} -> (inherit)")
        else:
            validated = validate_model_reference(
                val, available_models, allow_unknown=allow_unknown_models
            )
            if key in TIERS:
                config["tiers"][key] = validated
            else:
                config["agents"][key] = validated
            changes.append(f"{key} -> {validated}")
    return changes


def format_list_models(
    src_dir: pathlib.Path,
    roles: list[str],
    *,
    cli_tiers: dict[str, str],
    env_tiers: dict[str, str],
    config: dict,
    models_config_path: pathlib.Path | None,
    available_models: list[str] | None,
) -> str:
    lines: list[str] = []

    lines.append("Available OpenCode models:")
    if available_models is None:
        lines.append("  (unavailable — 'opencode models' could not be queried)")
    elif not available_models:
        lines.append("  (none returned by 'opencode models')")
    else:
        grouped: dict[str, list[str]] = defaultdict(list)
        for model_id in available_models:
            provider = model_id.split("/", 1)[0]
            grouped[provider].append(model_id)
        for provider in sorted(grouped):
            lines.append(f"  [{provider}] ({len(grouped[provider])})")
            for model_id in grouped[provider]:
                lines.append(f"    {model_id}")

    lines.append("")
    cfg_label = str(models_config_path) if models_config_path else "(none)"
    lines.append(f"Tier mappings (config: {cfg_label}):")
    lines.append(f"  {'TIER':<10} {'MODEL':<45} {'SOURCE'}")
    for tier in TIERS:
        if cli_tiers.get(tier):
            val, src = cli_tiers[tier], "cli"
        elif env_tiers.get(tier):
            val, src = env_tiers[tier], "env"
        elif config.get("tiers", {}).get(tier):
            val, src = config["tiers"][tier], "config"
        else:
            val, src = "(inherit)", "inherit"
        lines.append(f"  {tier:<10} {val:<45} {src}")

    lines.append("")
    lines.append("Resolved agent assignments:")
    lines.append(f"  {'AGENT':<30} {'TIER':<8} {'MODEL':<45} {'SOURCE'}")
    for role in roles:
        src_file = src_dir / f"{role}.md"
        if not src_file.is_file():
            continue
        meta, _ = parse_agent_file(src_file)
        raw_tier = str(meta.get("model", "") or "").strip() or "-"
        model, source = resolve_role_model(
            role,
            meta.get("model"),
            cli_tiers=cli_tiers,
            env_tiers=env_tiers,
            config=config,
        )
        display_model = model if model else "(inherit)"
        lines.append(f"  {role:<30} {raw_tier:<8} {display_model:<45} {source}")

    return "\n".join(lines)


def configure_models_interactive(
    *,
    config: dict,
    models_config_path: pathlib.Path,
    available_models: list[str] | None,
    allow_unknown_models: bool,
) -> None:
    """Interactive TTY prompt to map `haiku`, `sonnet`, `opus` tiers."""
    models = available_models or []
    if models:
        print("Available OpenCode models:")
        for idx, model_id in enumerate(models, start=1):
            print(f"  {idx:>3}. {model_id}")
        print("")
    else:
        print("Warning: no live models fetched; enter provider/model[#variant] manually.", file=sys.stderr)

    print("Configure tier models (number, /search, provider/model[#variant], '-' to inherit, Enter to keep):")
    displayed = list(models)
    for tier in TIERS:
        current = config.get("tiers", {}).get(tier, "")
        current_label = current if current else "(inherit)"
        while True:
            try:
                raw = input(f"  {tier} [{current_label}]: ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\nAborted without saving.", file=sys.stderr)
                return

            if raw == "":
                break
            if raw in ("-", "clear", "inherit"):
                config["tiers"][tier] = ""
                break
            if raw.startswith("/"):
                query = raw[1:].strip().lower()
                displayed = [m for m in models if query in m.lower()]
                if not displayed:
                    print(f"    No models matching '{query}'.")
                    displayed = list(models)
                else:
                    for idx, model_id in enumerate(displayed, start=1):
                        print(f"    {idx:>3}. {model_id}")
                continue
            if raw.isdigit() and displayed:
                idx = int(raw)
                if 1 <= idx <= len(displayed):
                    config["tiers"][tier] = displayed[idx - 1]
                    break
                print(f"    Enter a number between 1 and {len(displayed)}.")
                continue
            try:
                validated = validate_model_reference(
                    raw, available_models, allow_unknown=allow_unknown_models
                )
                config["tiers"][tier] = validated
                break
            except ValueError as exc:
                print(f"    Error: {exc}")

    save_models_config(models_config_path, config)
    print(f"Saved model configuration to {models_config_path}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Generate OpenCode V2 agents and manage OpenCode model mappings"
    )
    parser.add_argument("--src", required=True, help="Repo agents/ directory")
    parser.add_argument("--dst", default="", help="Target OpenCode agents directory")
    parser.add_argument("--roles", nargs="+", default=None, help="Role stems to sync")
    parser.add_argument(
        "--models-config",
        default="",
        help="Path to persistent agents-models.json (default: <dst>/../agents-models.json)",
    )
    parser.add_argument("--model-haiku", default=None, help="Explicit CLI override for haiku tier")
    parser.add_argument("--model-sonnet", default=None, help="Explicit CLI override for sonnet tier")
    parser.add_argument("--model-opus", default=None, help="Explicit CLI override for opus tier")
    parser.add_argument(
        "--allow-unknown-models",
        action="store_true",
        help="Allow models not present in `opencode models` output (format is still validated)",
    )
    parser.add_argument(
        "--list-models",
        action="store_true",
        help="Print available OpenCode models and current tier/agent assignments",
    )
    parser.add_argument(
        "--set-model",
        action="append",
        default=[],
        metavar="KEY=MODEL",
        help="Persist model mapping for a tier or agent (repeatable; KEY= clears)",
    )
    parser.add_argument(
        "--configure-models",
        action="store_true",
        help="Interactively select models for haiku, sonnet, and opus tiers",
    )
    args = parser.parse_args(argv)

    has_action = bool(args.dst or args.list_models or args.set_model or args.configure_models)
    if not has_action:
        parser.error("--dst is required unless using --list-models, --set-model, or --configure-models")

    src_dir = pathlib.Path(args.src)
    dst_dir = pathlib.Path(args.dst) if args.dst else None
    repo_root = src_dir.parent

    if args.models_config:
        models_config_path = pathlib.Path(args.models_config)
    elif dst_dir is not None:
        models_config_path = dst_dir.parent / "agents-models.json"
    else:
        models_config_path = pathlib.Path.home() / ".config" / "opencode" / "agents-models.json"

    all_repo_roles = discover_repo_roles(src_dir)
    roles = args.roles if args.roles else all_repo_roles

    cli_tiers = {
        "haiku": (args.model_haiku or "").strip(),
        "sonnet": (args.model_sonnet or "").strip(),
        "opus": (args.model_opus or "").strip(),
    }
    env_tiers = {
        tier: os.environ.get(TIER_ENV[tier], "").strip()
        for tier in TIERS
    }

    config = load_models_config(models_config_path)

    # Determine whether we need to query `opencode models`.
    need_discovery = bool(args.list_models or args.configure_models)
    if (
        args.set_model
        and not args.allow_unknown_models
        and any("=" in s and s.split("=", 1)[1].strip() for s in args.set_model)
    ):
        need_discovery = True
    if dst_dir is not None and not args.allow_unknown_models:
        has_configured_model = (
            any(cli_tiers.values())
            or any(env_tiers.values())
            or any(config.get("tiers", {}).values())
            or bool(config.get("agents"))
        )
        if has_configured_model:
            need_discovery = True

    available_models: list[str] | None = None
    if need_discovery:
        available_models, warning = discover_opencode_models()
        if warning:
            print(
                f"Warning: could not fetch models from 'opencode models' ({warning}); "
                "skipping live model validation.",
                file=sys.stderr,
            )

    if args.set_model:
        changes = apply_set_models(
            args.set_model,
            config=config,
            valid_roles=set(all_repo_roles),
            available_models=available_models,
            allow_unknown_models=args.allow_unknown_models,
        )
        save_models_config(models_config_path, config)
        print(f"Updated {models_config_path}: {', '.join(changes)}")

    if args.configure_models:
        configure_models_interactive(
            config=config,
            models_config_path=models_config_path,
            available_models=available_models,
            allow_unknown_models=args.allow_unknown_models,
        )

    if args.list_models:
        print(
            format_list_models(
                src_dir,
                roles,
                cli_tiers=cli_tiers,
                env_tiers=env_tiers,
                config=config,
                models_config_path=models_config_path,
                available_models=available_models,
            )
        )

    if dst_dir is None:
        return

    dst_dir.mkdir(parents=True, exist_ok=True)
    installed_skills_dir = dst_dir.parent / "skills"
    available_skills = discover_available_skills(repo_root, installed_skills_dir)

    marker = f"# managed-by: {repo_root}"
    wanted = {f"{role}.md" for role in roles}
    for existing in dst_dir.glob("*.md"):
        if existing.name in wanted:
            continue
        try:
            if marker in existing.read_text(encoding="utf-8", errors="ignore"):
                existing.unlink()
        except OSError:
            pass

    synced = []
    inherited = 0
    for role in roles:
        src = src_dir / f"{role}.md"
        if not src.is_file():
            continue
        content, model = convert_agent(
            src,
            repo_root,
            cli_tiers=cli_tiers,
            env_tiers=env_tiers,
            config=config,
            available_skills=available_skills,
            available_models=available_models,
            allow_unknown_models=args.allow_unknown_models,
        )
        if model is None:
            inherited += 1
        dst = dst_dir / f"{role}.md"
        if dst.is_symlink() or dst.exists():
            dst.unlink()
        dst.write_text(content, encoding="utf-8")
        synced.append(role)

    print(
        f"synced {len(synced)} OpenCode agents into {dst_dir}: {', '.join(synced)} "
        f"(model: {len(synced) - inherited} mapped, {inherited} inherited from parent)"
    )


if __name__ == "__main__":
    try:
        main()
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)
