#!/usr/bin/env python3
"""Convert repo agents/*.md into an Antigravity plugin (plugin.json + agents/*.md)."""
import argparse
import json
import pathlib
import re

TOOL_MAP = {
    "Read": ["read_file"],
    "Grep": ["read_file"],
    "Glob": ["read_file"],
    "Edit": ["edit_file"],
    "MultiEdit": ["edit_file"],
    "Write": ["write_file"],
    "Bash": ["run_command", "manage_task"],
    "WebSearch": ["search_web"],
    "WebFetch": ["search_web"],
}

ALL_WRITE_TOOLS = [
    "read_file",
    "edit_file",
    "write_file",
    "run_command",
    "manage_task",
    "search_web",
]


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


def map_tools(raw_tools, role_name: str) -> list[str]:
    if not raw_tools:
        tools = list(ALL_WRITE_TOOLS)
    else:
        items = (
            [t.strip() for t in raw_tools.split(",") if t.strip()]
            if isinstance(raw_tools, str)
            else [str(t).strip() for t in raw_tools]
        )
        tools = []
        for item in items:
            for mapped in TOOL_MAP.get(item, []):
                if mapped not in tools:
                    tools.append(mapped)
    if role_name == "head-orchestrator":
        for extra in ("invoke_subagent", "send_message", "manage_subagents"):
            if extra not in tools:
                tools.append(extra)
    return tools


def convert_agent(src: pathlib.Path, dst_dir: pathlib.Path, skills_dir: pathlib.Path) -> str:
    text = src.read_text(encoding="utf-8")
    match = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.DOTALL)
    if not match:
        raise ValueError(f"Missing YAML frontmatter in {src}")
    fm_raw, body = match.groups()
    meta = parse_frontmatter(fm_raw)

    role = src.stem
    name = meta.get("name") or role
    description = " ".join(str(meta.get("description", "")).split())
    tools = map_tools(meta.get("tools"), name)
    preloaded = meta.get("skills") or []
    if isinstance(preloaded, str):
        preloaded = [s.strip() for s in preloaded.split(",") if s.strip()]

    if preloaded:
        paths = [f"`{skills_dir / s / 'SKILL.md'}`" for s in preloaded]
        body = f"> **Preloaded role skills:** Read {', '.join(paths)} before starting work.\n\n" + body.lstrip()
    else:
        body = body.lstrip()

    fm_lines = [
        f"name: {name}",
        f"description: {json.dumps(description)}",
        "subagent: true",
        "mainAgent: false",
        f"tools: [{', '.join(tools)}]",
    ]
    dst = dst_dir / f"{role}.md"
    if dst.is_symlink() or dst.exists():
        dst.unlink()
    dst.write_text("---\n" + "\n".join(fm_lines) + "\n---\n\n" + body, encoding="utf-8")
    return role


def main() -> None:
    p = argparse.ArgumentParser(description="Generate Antigravity plugin from repo agents/*.md")
    p.add_argument("--src", required=True, help="Repo agents/ directory")
    p.add_argument("--plugin-dir", required=True, help="Target Antigravity plugin directory")
    p.add_argument("--skills-dir", required=True, help="Installed Antigravity skills directory")
    p.add_argument("--plugin-name", default="agents", help="Plugin name in plugin.json")
    p.add_argument("--roles", nargs="+", required=True, help="Role stems to sync")
    args = p.parse_args()

    src_dir = pathlib.Path(args.src)
    plugin_dir = pathlib.Path(args.plugin_dir)
    agents_dir = plugin_dir / "agents"
    skills_dir = pathlib.Path(args.skills_dir)

    agents_dir.mkdir(parents=True, exist_ok=True)
    plugin_json = plugin_dir / "plugin.json"
    plugin_json.write_text(
        json.dumps(
            {
                "name": args.plugin_name,
                "description": "Specialist orchestration and security audit roles synced from agents repo.",
                "version": "1.0.0",
                "managed_by": str(src_dir.parent),
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    # Remove stale role files no longer in selected pack
    wanted = {f"{r}.md" for r in args.roles}
    for existing in agents_dir.glob("*.md"):
        if existing.name not in wanted:
            existing.unlink()

    synced = []
    for role in args.roles:
        src = src_dir / f"{role}.md"
        if src.is_file():
            synced.append(convert_agent(src, agents_dir, skills_dir))
    print(f"synced {len(synced)} Antigravity agents into {agents_dir}: {', '.join(synced)}")


if __name__ == "__main__":
    main()
