#!/usr/bin/env bash
# Single-turn benchmark on output-heavy tasks, one arm per policy:
#   without  — no policy file
#   min      — the 3 output rules (benchmarks/policy_min/)
#   four     — the 4-rule file of v2.0.0 (benchmarks/policy_4/)
#   root     — whatever the repo root ships now (the 3-rule text since v2.0.1)
#   shipped  — the 7-rule file shipped until v2.0.0 (benchmarks/policy_7/)
#   full     — the old 12-rule policy (benchmarks/policy_full/); June 2026 only, off by default
#
# Isolation: the agents' own global rule files must not leak into any arm.
#   Claude: --setting-sources project,local (skips ~/.claude/CLAUDE.md, user plugins and hooks).
#   Codex:  a temporary CODEX_HOME holding only auth (skips ~/.codex/AGENTS.md, memories, hooks).
#   Cursor: reads project rules only (checked with a probe on 2026-12-04).
#
# Usage: REPS=2 bash run_min.sh                                   # step 1
#        REPS=3 AGENTS="sol grok" bash run_min.sh                    # step 2: third rep where still unclear
#        AGENTS="terra sol" bash run_min.sh & AGENTS="composer grok" bash run_min.sh & ...   # one process per provider
#        REPS=1 AGENTS=sonnet TASKS=explain-ledger bash run_min.sh   # smoke test
#        TAG=min bash run_min.sh                                      # the June 2026 layout
set -u

TERRA_MODEL="${TERRA_MODEL:-gpt-6.1-terra}"
SOL_MODEL="${SOL_MODEL:-gpt-6.2-sol}"
COMPOSER_MODEL="${COMPOSER_MODEL:-composer-2.5}"
GROK_MODEL="${GROK_MODEL:-grok-4.7-medium}"
OPUS_MODEL="${OPUS_MODEL:-claude-opus-5-5}"
SONNET_MODEL="${SONNET_MODEL:-claude-sonnet-5-5}"
CODEX_EFFORT="${CODEX_EFFORT:-medium}"

REPS="${REPS:-3}"
AGENTS="${AGENTS:-terra sol composer grok opus sonnet}"
TASKS="${TASKS:-explain-ledger review-retry describe-arch summarize-doc}"
CONDITIONS="${CONDITIONS:-without min}"
TAG="${TAG:-min-2026-12}"
DRY_RUN="${DRY_RUN:-0}"

HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
RUNS="$HERE/runs/$TAG"; mkdir -p "$RUNS"
MANIFEST="$RUNS/manifest.jsonl"

# Codex home without the user's AGENTS.md / memories / hooks. auth.json is a symlink so a token refresh
# lands in the real file; if Codex replaced the link with a file, copy the fresh tokens back at exit.
CODEX_HOME_ISO="$(mktemp -d)"
ln -s "$HOME/.codex/auth.json" "$CODEX_HOME_ISO/auth.json"
printf 'model_reasoning_effort = "%s"\n' "$CODEX_EFFORT" > "$CODEX_HOME_ISO/config.toml"
cleanup() {
  if [ -f "$CODEX_HOME_ISO/auth.json" ] && [ ! -L "$CODEX_HOME_ISO/auth.json" ]; then
    cp "$HOME/.codex/auth.json" "$HOME/.codex/auth.json.bak-bench" && cp "$CODEX_HOME_ISO/auth.json" "$HOME/.codex/auth.json"
    echo "codex auth refreshed during the run; copied back (old one in ~/.codex/auth.json.bak-bench)"
  fi
  rm -rf "$CODEX_HOME_ISO"
}
trap cleanup EXIT

now_ms() { python3 -c 'import time;print(int(time.time()*1000))'; }
jstr()   { python3 -c 'import json,sys;print(json.dumps(sys.argv[1]))' "$1"; }

inject() {  # $1=condition $2=workdir
  local src
  case "$1" in
    full)    src="$HERE/policy_full" ;;
    min)     src="$HERE/policy_min" ;;
    shipped) src="$HERE/policy_7" ;;   # the 7-rule file shipped until v2.0.0
    four)    src="$HERE/policy_4" ;;   # the 4-rule file of v2.0.0
    root)    src="$ROOT" ;;              # whatever the repo root ships now (the 3-rule text since v2.0.1)
    *)       return 0 ;;
  esac
  cp "$src/CLAUDE.md" "$src/AGENTS.md" "$2/"
  mkdir -p "$2/.cursor/rules"; cp "$src/.cursor/rules/token-economy.mdc" "$2/.cursor/rules/"
}

run_one() {
  local agent="$1" task="$2" cond="$3" rep="$4"
  local id="${task}__${agent}__${cond}__r${rep}"
  local raw="$RUNS/${id}.out"
  local prompt; prompt="$(cat "$HERE/tasks_output/$task/prompt.txt")"
  local wd; wd="$(mktemp -d)"
  cp -R "$HERE/tasks_output/$task/." "$wd/"; rm -f "$wd/prompt.txt"
  inject "$cond" "$wd"

  local model family cmd
  case "$agent" in
    terra|sol)
      family=codex; [ "$agent" = terra ] && model="$TERRA_MODEL" || model="$SOL_MODEL"
      cmd=(env CODEX_HOME="$CODEX_HOME_ISO" codex exec --json --skip-git-repo-check -m "$model" "$prompt") ;;
    composer|grok)
      family=cursor; [ "$agent" = composer ] && model="$COMPOSER_MODEL" || model="$GROK_MODEL"
      cmd=(cursor-agent -p --output-format json --force --trust --model "$model" "$prompt") ;;
    opus|sonnet)
      family=claude; [ "$agent" = opus ] && model="$OPUS_MODEL" || model="$SONNET_MODEL"
      # the prompt goes right after -p: --allowedTools takes several values and would swallow it
      cmd=(claude -p "$prompt" --output-format json --model "$model" --setting-sources project,local
           --permission-mode dontAsk --allowedTools "Read,Grep,Glob") ;;
    *) echo "unknown agent $agent" >&2; rm -rf "$wd"; return 1 ;;
  esac

  if [ -f "$MANIFEST" ] && grep -q "\"id\":\"$id\".*\"exit_code\":0" "$MANIFEST"; then rm -rf "$wd"; return 0; fi  # done before
  if [ "$DRY_RUN" = "1" ]; then echo "[dry] $id"; rm -rf "$wd"; return 0; fi
  echo ">> $id"
  local t0 t1 ec; t0="$(now_ms)"
  ( cd "$wd" && "${cmd[@]}" ) </dev/null >"$raw" 2>/dev/null; ec=$?
  t1="$(now_ms)"
  printf '{"id":%s,"task":%s,"agent":%s,"family":%s,"condition":%s,"rep":%d,"model":%s,"exit_code":%d,"wall_ms":%d,"raw":%s}\n' \
    "$(jstr "$id")" "$(jstr "$task")" "$(jstr "$agent")" "$(jstr "$family")" "$(jstr "$cond")" "$rep" "$(jstr "$model")" \
    "$ec" "$((t1-t0))" "$(jstr "runs/$TAG/${id}.out")" >>"$MANIFEST"
  rm -rf "$wd"
}

echo "$TAG: agents=[$AGENTS] tasks=[$TASKS] conditions=[$CONDITIONS] reps=$REPS"
# Reps outermost, so a stopped run still covers every cell. Runs already in the manifest are skipped:
# REPS=2 first, then REPS=3 AGENTS=... adds a third rep only where the interval is still unclear.
for rep in $(seq 1 "$REPS"); do for agent in $AGENTS; do for task in $TASKS; do for cond in $CONDITIONS; do
  run_one "$agent" "$task" "$cond" "$rep"
done; done; done; done
echo "done -> $MANIFEST ; next: TAG=$TAG python3 analyze_min.py"
