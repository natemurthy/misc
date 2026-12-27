#!/bin/sh
# Symlink this directory's OpenCode config into the global location.
#
#   ./install.sh                 link opencode.jsonc, cli.json and AGENTS.md into ~/.config/opencode
#   ./install.sh --share-rules   also link AGENTS.md as the global rules file for
#                                Claude Code, Codex, and Gemini/Antigravity
#   ./install.sh --dry-run       print what would happen (combine with the above)
#
# Existing real files are never overwritten; they are reported and skipped.
set -eu

here=$(cd "$(dirname "$0")" && pwd)
share=0
dry=0
for arg in "$@"; do
  case "$arg" in
    --share-rules) share=1 ;;
    --dry-run) dry=1 ;;
    *) echo "unknown option: $arg" >&2; exit 2 ;;
  esac
done

link() {
  src=$1
  dst=$2
  if [ -L "$dst" ]; then
    if [ "$(readlink "$dst")" = "$src" ]; then
      echo "ok       $dst"
      return
    fi
    echo "relink   $dst (was -> $(readlink "$dst"))"
  elif [ -e "$dst" ]; then
    echo "SKIPPED  $dst exists and is not a symlink; merge it by hand"
    return
  else
    echo "link     $dst -> $src"
  fi
  [ "$dry" -eq 1 ] && return
  mkdir -p "$(dirname "$dst")"
  ln -sfn "$src" "$dst"
}

cfg=${XDG_CONFIG_HOME:-$HOME/.config}/opencode
link "$here/opencode.jsonc" "$cfg/opencode.jsonc"
link "$here/cli.json" "$cfg/cli.json"
link "$here/AGENTS.md" "$cfg/AGENTS.md"

if [ "$share" -eq 1 ]; then
  link "$here/AGENTS.md" "$HOME/.claude/CLAUDE.md"
  link "$here/AGENTS.md" "$HOME/.codex/AGENTS.md"
  link "$here/AGENTS.md" "$HOME/.gemini/GEMINI.md"
fi

if ! command -v opencode >/dev/null 2>&1; then
  echo "note     opencode is not on PATH in this shell (expected at ~/.opencode/bin)"
fi
echo "next     opencode auth login openai   # choose 'API key', needed for the codex agent"
