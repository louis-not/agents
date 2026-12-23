#!/usr/bin/env bash
# install.sh - Cross-tool global loader for prompts, agents, and skills.
# Idempotent, zero external deps, supports --dry-run, --uninstall, --home, --target, --packs.

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TARGET_HOME="$HOME"
TOOL=""
TARGET_DIR=""
PACKS="core"
DRY_RUN=false
UNINSTALL=false
LIST_MODELS=false
CONFIGURE_MODELS=false
ALLOW_UNKNOWN_MODELS=false
MODELS_CONFIG=""
SET_MODELS=()

EMBEDDED_AGENTS="embedded-firmware-engineer controls-engineer comms-integration-engineer hil-test-engineer"
EMBEDDED_SKILLS="hardware-review"
DOMAIN_SKILLS="marketing-strategy hardware-review"

usage() {
  cat <<'EOF'
Usage: install.sh [OPTIONS]

Options:
  --tool <opencode|kilocode|claude|antigravity|all>  Target AI coding tool(s)
  --target <dir>                                     Custom target dir (AGENTS.md, agents/, skills/)
  --home <dir>                                       Override $HOME (for isolated/temp testing)
  --packs <core|all|embedded|domain>                 Pack selection (default: core)
  --list-models                                      List OpenCode models & current agent mappings
  --set-model <tier|agent>=<model>                   Persist OpenCode model mapping (repeatable; KEY= clears)
  --configure-models                                 Interactively pick OpenCode tier models
  --models-config <path>                             Override OpenCode agents-models.json path
  --allow-unknown-models                             Skip live `opencode models` membership check
  --dry-run                                          Print planned actions without writing
  --uninstall                                        Remove symlinks pointing into this repo
  -h, --help                                         Show this help
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --tool)
      [ $# -ge 2 ] || { echo "Error: --tool requires an argument" >&2; exit 1; }
      TOOL="$2"; shift 2 ;;
    --target)
      [ $# -ge 2 ] || { echo "Error: --target requires an argument" >&2; exit 1; }
      TARGET_DIR="$2"; shift 2 ;;
    --home)
      [ $# -ge 2 ] || { echo "Error: --home requires an argument" >&2; exit 1; }
      TARGET_HOME="$2"; shift 2 ;;
    --packs)
      [ $# -ge 2 ] || { echo "Error: --packs requires an argument" >&2; exit 1; }
      PACKS="$2"; shift 2 ;;
    --list-models)
      LIST_MODELS=true; shift ;;
    --set-model)
      [ $# -ge 2 ] || { echo "Error: --set-model requires an argument" >&2; exit 1; }
      SET_MODELS+=("$2"); shift 2 ;;
    --configure-models)
      CONFIGURE_MODELS=true; shift ;;
    --models-config)
      [ $# -ge 2 ] || { echo "Error: --models-config requires an argument" >&2; exit 1; }
      MODELS_CONFIG="$2"; shift 2 ;;
    --allow-unknown-models)
      ALLOW_UNKNOWN_MODELS=true; shift ;;
    --dry-run)
      DRY_RUN=true; shift ;;
    --uninstall)
      UNINSTALL=true; shift ;;
    -h|--help)
      usage; exit 0 ;;
    *)
      echo "Error: unknown option: $1" >&2; usage >&2; exit 1 ;;
  esac
done

if [ -z "$MODELS_CONFIG" ]; then
  MODELS_CONFIG="$TARGET_HOME/.config/opencode/agents-models.json"
fi

HAS_MODEL_ACTION=false
if [ "$LIST_MODELS" = true ] || [ "$CONFIGURE_MODELS" = true ] || [ "${#SET_MODELS[@]}" -gt 0 ]; then
  HAS_MODEL_ACTION=true
fi

if [ -z "$TOOL" ] && [ -z "$TARGET_DIR" ] && [ "$HAS_MODEL_ACTION" = false ]; then
  echo "Error: specify --tool <opencode|kilocode|claude|antigravity|all>, --target <dir>, or a model option (--list-models|--set-model|--configure-models)" >&2
  usage >&2
  exit 1
fi

case "$PACKS" in
  core|all|embedded|domain) ;;
  *) echo "Error: invalid --packs '$PACKS' (expected: core|all|embedded|domain)" >&2; exit 1 ;;
esac

in_list() {
  local needle="$1"
  local haystack="$2"
  for item in $haystack; do
    [ "$item" = "$needle" ] && return 0
  done
  return 1
}

include_agent() {
  local name="$1"
  [ "$name" = "index" ] && return 1
  case "$PACKS" in
    all|embedded) return 0 ;;
    core|domain)
      if in_list "$name" "$EMBEDDED_AGENTS"; then return 1; fi
      return 0 ;;
  esac
}

include_skill() {
  local name="$1"
  case "$PACKS" in
    all) return 0 ;;
    embedded)
      if [ "$name" = "marketing-strategy" ]; then return 1; fi
      return 0 ;;
    domain) return 0 ;;
    core)
      if in_list "$name" "$DOMAIN_SKILLS"; then return 1; fi
      return 0 ;;
  esac
}

ensure_dir() {
  local dir="$1"
  if [ "$DRY_RUN" = true ]; then
    [ -d "$dir" ] || echo "[dry-run] mkdir -p $dir"
  else
    mkdir -p "$dir"
  fi
}

link_item() {
  local src="$1"
  local dst="$2"
  if [ "$DRY_RUN" = true ]; then
    echo "[dry-run] ln -sfn $src $dst"
  else
    mkdir -p "$(dirname "$dst")"
    ln -sfn "$src" "$dst"
    echo "linked: $dst -> $src"
  fi
}

unlink_if_repo() {
  local dst="$1"
  if [ -L "$dst" ]; then
    local target
    target="$(readlink "$dst")"
    case "$target" in
      "$REPO_ROOT"/*)
        if [ "$DRY_RUN" = true ]; then
          echo "[dry-run] rm $dst"
        else
          rm "$dst"
          echo "removed: $dst"
        fi
        ;;
    esac
  fi
}

uninstall_dir_links() {
  local dir="$1"
  [ -d "$dir" ] || return 0
  local entry
  for entry in "$dir"/*; do
    [ -L "$entry" ] || continue
    unlink_if_repo "$entry"
  done
}

uninstall_managed_files() {
  local dir="$1"
  [ -d "$dir" ] || return 0
  local entry
  for entry in "$dir"/*.md; do
    [ -f "$entry" ] || continue
    if grep -Fq "# managed-by: $REPO_ROOT" "$entry"; then
      if [ "$DRY_RUN" = true ]; then
        echo "[dry-run] rm $entry"
      else
        rm "$entry"
        echo "removed: $entry"
      fi
    fi
  done
}

install_runtime_links() {
  local runtime="$TARGET_HOME/.agents"
  ensure_dir "$runtime"
  local item dst
  for item in scripts agents; do
    dst="$runtime/$item"
    if [ -e "$dst" ] && [ ! -L "$dst" ]; then
      echo "skip: $dst exists and is not a symlink"
      continue
    fi
    link_item "$REPO_ROOT/$item" "$dst"
  done
}

uninstall_runtime_links() {
  local runtime="$TARGET_HOME/.agents"
  unlink_if_repo "$runtime/scripts"
  unlink_if_repo "$runtime/agents"
}

install_agents_into() {
  local dst_dir="$1"
  ensure_dir "$dst_dir"
  local f base name
  for f in "$REPO_ROOT"/agents/*.md; do
    [ -f "$f" ] || continue
    base="$(basename "$f")"
    name="${base%.md}"
    if include_agent "$name"; then
      link_item "$f" "$dst_dir/$base"
    fi
  done
}

install_skills_into() {
  local dst_dir="$1"
  ensure_dir "$dst_dir"
  local d name
  for d in "$REPO_ROOT"/skills/*/; do
    [ -d "$d" ] || continue
    name="$(basename "$d")"
    if include_skill "$name"; then
      link_item "${d%/}" "$dst_dir/$name"
    fi
  done
}

install_opencode_agents_into() {
  local dst_dir="$1"
  ensure_dir "$dst_dir"
  local roles=() f base name
  for f in "$REPO_ROOT"/agents/*.md; do
    [ -f "$f" ] || continue
    base="$(basename "$f")"
    name="${base%.md}"
    if include_agent "$name"; then
      roles+=("$name")
    fi
  done
  local cmd=(
    python3 "$REPO_ROOT/scripts/sync-opencode-agents.py"
    --src "$REPO_ROOT/agents"
    --dst "$dst_dir"
    --models-config "$MODELS_CONFIG"
    --roles "${roles[@]}"
  )
  if [ "$ALLOW_UNKNOWN_MODELS" = true ]; then
    cmd+=(--allow-unknown-models)
  fi
  if [ "$DRY_RUN" = true ]; then
    echo "[dry-run] ${cmd[*]}"
  else
    "${cmd[@]}"
  fi
}

run_opencode_model_actions() {
  local cmd=(
    python3 "$REPO_ROOT/scripts/sync-opencode-agents.py"
    --src "$REPO_ROOT/agents"
    --models-config "$MODELS_CONFIG"
  )
  if [ "$ALLOW_UNKNOWN_MODELS" = true ]; then
    cmd+=(--allow-unknown-models)
  fi
  if [ "${#SET_MODELS[@]}" -gt 0 ]; then
    local spec
    for spec in "${SET_MODELS[@]}"; do
      cmd+=(--set-model "$spec")
    done
  fi
  if [ "$CONFIGURE_MODELS" = true ]; then
    cmd+=(--configure-models)
  fi
  if [ "$LIST_MODELS" = true ]; then
    cmd+=(--list-models)
  fi
  if [ "$DRY_RUN" = true ]; then
    echo "[dry-run] ${cmd[*]}"
  else
    "${cmd[@]}"
  fi
}

handle_opencode() {
  local base="$TARGET_HOME/.config/opencode"
  if [ "$UNINSTALL" = true ]; then
    unlink_if_repo "$base/AGENTS.md"
    uninstall_dir_links "$base/agents"
    uninstall_managed_files "$base/agents"
    uninstall_dir_links "$base/skills"
    uninstall_runtime_links
  else
    link_item "$REPO_ROOT/prompts/GLOBAL.md" "$base/AGENTS.md"
    install_opencode_agents_into "$base/agents"
    install_skills_into "$base/skills"
    install_runtime_links
  fi
}

handle_kilocode() {
  local kilocode_dir="$TARGET_HOME/.kilocode"
  local kilo_dir="$TARGET_HOME/.config/kilo"
  if [ "$UNINSTALL" = true ]; then
    unlink_if_repo "$kilocode_dir/rules/global.md"
    uninstall_dir_links "$kilocode_dir/skills"
    uninstall_dir_links "$kilo_dir/agent"
    uninstall_dir_links "$kilo_dir/skills"
  else
    link_item "$REPO_ROOT/prompts/GLOBAL.md" "$kilocode_dir/rules/global.md"
    install_skills_into "$kilocode_dir/skills"
    install_agents_into "$kilo_dir/agent"
    install_skills_into "$kilo_dir/skills"
  fi
}

handle_claude() {
  local base="$TARGET_HOME/.claude"
  if [ "$UNINSTALL" = true ]; then
    unlink_if_repo "$base/CLAUDE.md"
    uninstall_dir_links "$base/agents"
    uninstall_dir_links "$base/skills"
  else
    link_item "$REPO_ROOT/prompts/GLOBAL.md" "$base/CLAUDE.md"
    install_agents_into "$base/agents"
    install_skills_into "$base/skills"
  fi
}

handle_antigravity() {
  local gemini_dir="$TARGET_HOME/.gemini"
  local config_dir="$gemini_dir/config"
  local skills_dir="$config_dir/skills"
  local plugin_name="agents"
  if [ -d "$config_dir/plugins/sml-agents" ]; then
    plugin_name="sml-agents"
  fi
  local plugin_dir="$config_dir/plugins/$plugin_name"

  if [ "$UNINSTALL" = true ]; then
    unlink_if_repo "$gemini_dir/GEMINI.md"
    uninstall_dir_links "$skills_dir"
    if [ -f "$plugin_dir/plugin.json" ] && grep -Fq "\"managed_by\": \"$REPO_ROOT\"" "$plugin_dir/plugin.json"; then
      if [ "$DRY_RUN" = true ]; then
        echo "[dry-run] rm -rf $plugin_dir/agents $plugin_dir/plugin.json"
      else
        rm -rf "$plugin_dir/agents" "$plugin_dir/plugin.json"
        echo "removed: Antigravity plugin files in $plugin_dir"
      fi
    fi
  else
    if [ -f "$gemini_dir/GEMINI.md" ] && [ ! -L "$gemini_dir/GEMINI.md" ]; then
      if [ "$DRY_RUN" = true ]; then
        echo "[dry-run] mv $gemini_dir/GEMINI.md $gemini_dir/GEMINI.md.bak"
      else
        mv "$gemini_dir/GEMINI.md" "$gemini_dir/GEMINI.md.bak"
        echo "backed up: $gemini_dir/GEMINI.md -> $gemini_dir/GEMINI.md.bak"
      fi
    fi
    link_item "$REPO_ROOT/prompts/GLOBAL.md" "$gemini_dir/GEMINI.md"
    install_skills_into "$skills_dir"

    local roles=()
    local f base name
    for f in "$REPO_ROOT"/agents/*.md; do
      [ -f "$f" ] || continue
      base="$(basename "$f")"
      name="${base%.md}"
      if include_agent "$name"; then
        roles+=("$name")
      fi
    done
    if [ "$DRY_RUN" = true ]; then
      echo "[dry-run] python3 $REPO_ROOT/scripts/sync-agy-agents.py --src $REPO_ROOT/agents --plugin-dir $plugin_dir --skills-dir $skills_dir --plugin-name $plugin_name --roles ${roles[*]}"
    else
      python3 "$REPO_ROOT/scripts/sync-agy-agents.py" \
        --src "$REPO_ROOT/agents" \
        --plugin-dir "$plugin_dir" \
        --skills-dir "$skills_dir" \
        --plugin-name "$plugin_name" \
        --roles "${roles[@]}"
    fi
  fi
}

handle_target() {
  local base="$1"
  if [ "$UNINSTALL" = true ]; then
    unlink_if_repo "$base/AGENTS.md"
    uninstall_dir_links "$base/agents"
    uninstall_dir_links "$base/skills"
  else
    link_item "$REPO_ROOT/prompts/GLOBAL.md" "$base/AGENTS.md"
    install_agents_into "$base/agents"
    install_skills_into "$base/skills"
  fi
}

if [ "$HAS_MODEL_ACTION" = true ]; then
  run_opencode_model_actions
fi

if [ -n "$TOOL" ]; then
  case "$TOOL" in
    opencode)    handle_opencode ;;
    kilocode)    handle_kilocode ;;
    claude)      handle_claude ;;
    antigravity) handle_antigravity ;;
    all)
      handle_opencode
      handle_kilocode
      handle_claude
      handle_antigravity
      ;;
    *)
      echo "Error: invalid --tool '$TOOL' (expected: opencode|kilocode|claude|antigravity|all)" >&2
      exit 1 ;;
  esac
fi

if [ -n "$TARGET_DIR" ]; then
  handle_target "$TARGET_DIR"
fi
