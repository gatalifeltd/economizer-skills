#!/usr/bin/env bash
# CLAUDE.md is the only source of the rules text. This copies it into AGENTS.md, the Cursor rule and
# the skill, keeping each file's own frontmatter. `--check` writes nothing and exits 1 on drift (CI).
set -euo pipefail
cd "$(dirname "$0")/.."

src=CLAUDE.md
targets=(AGENTS.md .cursor/rules/token-economy.mdc skills/token-economy/SKILL.md)

render() { # $1 = target: its frontmatter (if any), a blank line, then the source body
  if head -1 "$1" | grep -qx -- '---'; then
    awk 'NR==1{print; next} /^---$/{print; exit} {print}' "$1"
    echo
  fi
  cat "$src"
}

drift=0
for t in "${targets[@]}"; do
  want="$(render "$t")"
  if [[ "$(cat "$t")" != "$want" ]]; then
    if [[ "${1:-}" == "--check" ]]; then
      echo "drift: $t differs from $src (run scripts/sync-rules.sh)"; drift=1
    else
      printf '%s\n' "$want" > "$t"; echo "synced $t"
    fi
  fi
done
exit $drift
